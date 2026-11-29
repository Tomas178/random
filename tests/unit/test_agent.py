"""The agent: routing, lookups first, the capped retry loop, refusal with deeper_role, memory, the gate.

The real LangGraph graph runs here; only the model (FakeGateway) and the store (FakeStore) are fakes.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from assistant.agent.agent_graph import AgentGraph
from assistant.agent.deeper_role import DeeperRoleFinder
from assistant.agent.routing import QuestionRouter, Route
from assistant.agent.toolkit import AgentToolkit
from assistant.core import REFUSAL
from assistant.generation.answer_generator import AnswerGenerator, GenerationOutput
from assistant.generation.grading import GradeOutput, RetrievalGrader
from assistant.generation.translation import (
    FollowUpContextualizer,
    MultiQueryTranslator,
    StandaloneQuestion,
    TranslatedQueries,
)
from assistant.pipelines.agentic_pipeline import AgenticPipeline
from assistant.pipelines.base import Query
from assistant.retrievers.base import RetrievedChunk
from assistant.toolbox.command_index import CommandIndex
from assistant.toolbox.lookup_command import LookupCommandTool
from assistant.toolbox.lookup_message import LookupMessageTool
from assistant.toolbox.report_doc_gap import ReportDocGapTool
from tests.conftest import FakeGateway, FakeStore, StaticRetriever, make_chunk

MESSAGE = make_chunk(
    "m1",
    text="ISRE113 Recovery failed - Unable to allocate target data set aaaaaaaa. Explanation: the volume ...",
    document="f54mc00_v2r5.pdf",
    tier=3,
    page=400,
    section="Chapter 2. ISPF messages starting with ISR > ISRE113",
    chunk_type="message",
    identifiers="|ISRE113|",
    message_id="ISRE113",
)
D_J = make_chunk(
    "j1",
    text="$D J displays information about specified jobs.",
    document="hasa200_v2r5.pdf",
    tier=2,
    page=300,
    chunk_type="command",
    command="$D J",
)
D_JES2 = make_chunk(
    "j2",
    text="$D JES2 displays the status of the JES2 address space.",
    document="hasa200_v2r5.pdf",
    tier=2,
    page=320,
    chunk_type="command",
    command="$D JES2",
)
PROSE = make_chunk(
    "p1",
    text="Use the ALLOCATE command to allocate a new data set.",
    document="ikjc200_v2r5.pdf",
    page=80,
    section="Allocating data sets",
)
APPLY = make_chunk(
    "s1",
    text="APPLY installs SYSMODs into the target libraries.",
    document="gim1000_v2r5.pdf",
    tier=3,
    page=120,
    section="APPLY command",
)


def relevant_if(*needles: str) -> Any:
    """A grader that passes the passages containing any of the needles."""

    def grade(prompt: str) -> GradeOutput:
        passages = prompt.split("<passage ")[1:]
        return GradeOutput(relevant_passages=[n for n, p in enumerate(passages, 1) if any(x in p for x in needles)])

    return grade


def build(
    tmp_path: Path, search: list[RetrievedChunk], gateway: FakeGateway, store: list[RetrievedChunk] | None = None
) -> tuple[AgentGraph, StaticRetriever]:
    source = FakeStore(store if store is not None else [MESSAGE, D_J, D_JES2])
    lookup_command = LookupCommandTool(source)
    retriever = StaticRetriever(search)
    grader = RetrievalGrader(gateway)
    tools = AgentToolkit(
        router=QuestionRouter(lambda: lookup_command.index),
        search=retriever,
        lookup_message=LookupMessageTool(source),
        lookup_command=lookup_command,
        grader=grader,
        rewriter=MultiQueryTranslator(gateway, 1),
        contextualizer=FollowUpContextualizer(gateway),
        generator=AnswerGenerator(gateway),
        deeper_roles=DeeperRoleFinder(retriever, grader),
        doc_gaps=ReportDocGapTool(tmp_path / "doc_gaps.jsonl"),
        max_iterations=3,
    )
    return AgentGraph(tools), retriever


def answering(text: str) -> GenerationOutput:
    return GenerationOutput(answerable=True, answer=text, cited_passages=[1])


# Routing -----------------------------------------------------------------------------------
def test_router_sends_identifiers_to_lookups_and_prose_to_search() -> None:
    index = CommandIndex({"$D J": [2], "$D JES2": [2], "ALLOCATE": [1], "DISP": [1]})
    router = QuestionRouter(index)
    assert router.route("What does ISPF message isre113 mean?") == Route("message", ("ISRE113",))
    assert router.route("What does $D JES2 show?") == Route("command", ("$D JES2",))
    assert router.route("What is the difference between $D J and $D JES2?") == Route("command", ("$D J", "$D JES2"))
    assert router.route("What does DISP=MOD do to an existing data set?") == Route("command", ("DISP",))
    assert router.route("What does the ALLOCATE command do?") == Route("command", ("ALLOCATE",))
    assert router.route("How do I allocate a new data set?") == Route("search")  # plain English: the User's Guide
    assert QuestionRouter().route("What does $D JES2 show?") == Route("command", ("$D JES2",))  # no index yet


def test_command_index_matches_whole_tokens_and_prefers_the_longest_name() -> None:
    index = CommandIndex({"$D J": [2], "$D JES2": [2]})
    assert index.resolve("$D JES2,ABEND") == "$D JES2"
    assert index.resolve("$d j") == "$D J"
    assert index.resolve("$DJ") is None and index.resolve("$D JOBQ") is None


# The graph -----------------------------------------------------------------------------------
def test_an_identifier_question_is_answered_from_the_exact_lookup(tmp_path: Path) -> None:
    gateway = FakeGateway({"generate": answering("ISRE113 means the recovery could not allocate the target.")})
    graph, retriever = build(tmp_path, [PROSE], gateway)
    state = graph.run("What does ISRE113 mean?", "system_programmer", "t1")
    assert state["tool_calls"] == ["lookup_message"] and retriever.calls == []
    assert not state["refused"] and state["citations"][0]["document"] == "f54mc00_v2r5.pdf"
    assert gateway.names() == ["generate"]  # an exact hit needs no grading


def test_near_neighbour_commands_are_not_confused(tmp_path: Path) -> None:
    gateway = FakeGateway({"generate": answering("$D JES2 displays JES2 status.")})
    graph, _ = build(tmp_path, [PROSE], gateway)
    state = graph.run("What does $D JES2 display?", "developer_operator", "t2")
    assert state["tool_calls"] == ["lookup_command"]
    assert [c["chunk_id"] for c in state["relevant"]] == ["j2"]


def test_without_relevant_chunks_the_loop_stops_at_three_rounds_and_names_the_deeper_role(tmp_path: Path) -> None:
    gateway = FakeGateway(
        {
            "grade": relevant_if("ISRE113 Recovery failed"),
            "translate": TranslatedQueries(queries=["ISPF message explanation"]),
        }
    )
    graph, retriever = build(tmp_path, [PROSE, MESSAGE], gateway)
    state = graph.run("What does ISRE113 mean?", "developer_operator", "t3")  # the catalogue is tier 3
    assert state["refused"] and state["answer"] == REFUSAL and state["citations"] == []
    assert state["tool_calls"] == ["lookup_message", "search_docs", "search_docs", "search_docs"]
    assert state["deeper_role"] == "system_programmer"
    assert all(role == "developer_operator" for _, role, _ in retriever.calls[:3])  # rewrites never widen tiers
    assert not (tmp_path / "doc_gaps.jsonl").exists()  # nobody approved a report


def test_a_doc_gap_is_reported_only_when_the_user_approves(tmp_path: Path) -> None:
    gateway = FakeGateway({"grade": GradeOutput(relevant_passages=[]), "translate": TranslatedQueries(queries=["x"])})
    graph, _ = build(tmp_path, [PROSE], gateway)
    asked: list[dict[str, Any]] = []

    def approve(payload: dict[str, Any]) -> bool:
        asked.append(payload)
        return True

    state = graph.run("How do I define a CICS transaction?", "zos_user", "t4", approve=approve)
    assert asked and asked[0]["question"] == "How do I define a CICS transaction?" and asked[0]["role"] == "zos_user"
    assert state["tool_calls"][-1] == "report_doc_gap"
    lines = (tmp_path / "doc_gaps.jsonl").read_text().splitlines()
    assert [json.loads(line)["question"] for line in lines] == ["How do I define a CICS transaction?"]
    graph.run("How do I define a CICS transaction?", "zos_user", "t5", approve=lambda p: False)
    assert len((tmp_path / "doc_gaps.jsonl").read_text().splitlines()) == 1  # a "no" writes nothing


def test_follow_ups_are_answered_from_memory_per_thread(tmp_path: Path) -> None:
    gateway = FakeGateway(
        {
            "grade": relevant_if("APPLY installs"),
            "generate": answering("APPLY installs SYSMODs into the target libraries."),
            "contextualize": StandaloneQuestion(question="How do I back out a SYSMOD installed with APPLY?"),
        }
    )
    graph, retriever = build(tmp_path, [APPLY], gateway)
    graph.run("Which SMP/E command installs a SYSMOD?", "system_programmer", "conversation")
    graph.run("And how do I back it out?", "system_programmer", "conversation")
    assert gateway.names().count("contextualize") == 1  # only the follow-up needed rewriting
    assert "APPLY installs SYSMODs" in next(c["input"] for c in gateway.calls if c["name"] == "contextualize")
    assert retriever.calls[-1][0] == "How do I back out a SYSMOD installed with APPLY?"
    assert len(graph.history("conversation")) == 2 and graph.history("someone-else") == []


def test_a_role_change_applies_from_the_next_turn(tmp_path: Path) -> None:
    gateway = FakeGateway(
        {
            "grade": relevant_if("ALLOCATE", "APPLY"),
            "generate": answering("ok"),
            "contextualize": StandaloneQuestion(question="next question"),
        }
    )
    graph, retriever = build(tmp_path, [PROSE, APPLY], gateway)
    graph.run("How do I allocate a data set?", "zos_user", "roles")
    graph.run("And how is software installed?", "system_programmer", "roles")
    assert [role for _, role, _ in retriever.calls] == ["zos_user", "system_programmer"]


def test_citations_must_point_at_a_chunk_the_answer_used(tmp_path: Path) -> None:
    graph, _ = build(tmp_path, [PROSE], FakeGateway())
    used = [PROSE.to_dict()]
    good = {"document": "ikjc200_v2r5.pdf", "page": 80, "section": "x"}
    bad = {"document": "ikjc200_v2r5.pdf", "page": 81, "section": "x"}
    assert graph.check_citations({"role": "zos_user", "relevant": used, "citations": [good, bad]}) == {
        "citations": [good]
    }
    assert graph.check_citations({"role": "zos_user", "relevant": used, "citations": [bad]}) == {"refused": True}


def test_the_agentic_pipeline_maps_the_graph_onto_the_contract(tmp_path: Path) -> None:
    gateway = FakeGateway({"generate": answering("ISRE113 explained.")})
    graph, _ = build(tmp_path, [PROSE], gateway)
    result = AgenticPipeline(graph).run(Query("What does ISRE113 mean?", "system_programmer", "agentic"))
    assert result.tool_calls == ["lookup_message"] and not result.refused
    assert result.citations[0].document == "f54mc00_v2r5.pdf"
    assert [c.chunk_id for c in result.retrieved] == ["m1"]
