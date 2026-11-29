"""The agentic stage: a LangGraph graph over the role-scoped tools.

    START -> contextualize -> route
    route  -> lookup_message | lookup_command | search
    lookup -> generate (exact hit)  |  search (no hit in the role's tiers)
    search -> grade -> generate | rewrite -> search (at most `max_iterations` rounds) | refuse
    generate -> check_citations -> finish | refuse
    refuse -> propose_doc_gap (interrupt) -> report_doc_gap (approved only) -> finish -> END

The role comes from the state, never from a model; the model never writes the refusal or a
citation; code before `interrupt()` re-runs on resume, so the side effect has its own node.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Any, cast

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from assistant.agent.state import AgentState, chunks_to_dicts, dicts_to_chunks, merge_chunk_dicts
from assistant.core import REFUSAL, Citation, Role, as_role
from assistant.retrievers.base import RetrievedChunk, TierScope

if TYPE_CHECKING:
    from assistant.agent.toolkit import AgentToolkit
    from assistant.observability.tracing import Tracer


class AgentGraph:
    """Builds the graph once and runs turns; one instance holds every thread's memory."""

    RECURSION_LIMIT = 25  # a runaway loop stops here (a normal turn uses at most ~12 steps)
    MAX_RESUMES = 2

    def __init__(
        self, tools: AgentToolkit, tracer: Tracer | None = None, checkpointer: InMemorySaver | None = None
    ) -> None:
        from assistant.observability.tracing import Tracer

        self.tools = tools
        self.tracer = tracer or Tracer(enabled=False)
        self.checkpointer = checkpointer or InMemorySaver()
        self.graph = self._build()

    def _build(self) -> Any:
        graph = StateGraph(AgentState)
        for name, node in (
            ("contextualize", self.contextualize),
            ("route", self.route),
            ("lookup_message", self.lookup_message),
            ("lookup_command", self.lookup_command),
            ("search", self.search),
            ("grade", self.grade),
            ("rewrite", self.rewrite),
            ("generate", self.generate),
            ("check_citations", self.check_citations),
            ("refuse", self.refuse),
            ("propose_doc_gap", self.propose_doc_gap),
            ("report_doc_gap", self.report_doc_gap),
            ("finish", self.finish),
        ):
            graph.add_node(name, node)
        graph.add_edge(START, "contextualize")
        graph.add_edge("contextualize", "route")
        graph.add_conditional_edges("route", self.after_route, ["lookup_message", "lookup_command", "search"])
        graph.add_conditional_edges("lookup_message", self.after_lookup, ["generate", "search"])
        graph.add_conditional_edges("lookup_command", self.after_lookup, ["generate", "search"])
        graph.add_edge("search", "grade")
        graph.add_conditional_edges("grade", self.after_grade, ["generate", "rewrite", "refuse"])
        graph.add_edge("rewrite", "search")
        graph.add_conditional_edges("generate", self.after_generate, ["check_citations", "refuse"])
        graph.add_conditional_edges("check_citations", self.after_check, ["finish", "refuse"])
        graph.add_edge("refuse", "propose_doc_gap")
        graph.add_conditional_edges("propose_doc_gap", self.after_proposal, ["report_doc_gap", "finish"])
        graph.add_edge("report_doc_gap", "finish")
        graph.add_edge("finish", END)
        return graph.compile(checkpointer=self.checkpointer)

    # Nodes -------------------------------------------------------------------------------
    def contextualize(self, state: AgentState) -> dict[str, Any]:
        history = list(state.get("history", []))[-self.tools.history_turns :]
        question = state["question"]
        with self.tracer.span("contextualize", input={"question": question, "history_turns": len(history)}) as span:
            standalone = self.tools.contextualizer.standalone(question, history) if history else question
            span.update(output={"standalone_question": standalone})
        return {  # reset everything that belongs to one turn; history and thread survive
            "standalone_question": standalone,
            "query": standalone,
            "queries_tried": [],
            "iteration": 0,
            "route": "search",
            "identifiers": [],
            "candidates": [],
            "retrieved": [],
            "relevant": [],
            "answer": "",
            "citations": [],
            "refused": False,
            "deeper_role": None,
            "tool_calls": [],
            "gap_approved": False,
        }

    def route(self, state: AgentState) -> dict[str, Any]:
        decision = self.tools.router.route(state["standalone_question"])
        return {"route": decision.kind, "identifiers": list(decision.identifiers)}

    def lookup_message(self, state: AgentState) -> dict[str, Any]:
        role = as_role(state["role"])
        found: list[RetrievedChunk] = []
        with self.tracer.span("lookup_message", input={"ids": state.get("identifiers"), "role": role}) as span:
            for message_id in state.get("identifiers", []):
                found += self.tools.lookup_message.chunks(message_id, role)
            span.update(output={"chunks": len(found)})
        hits = chunks_to_dicts(found)
        return {
            "candidates": hits,
            "relevant": hits,
            "retrieved": merge_chunk_dicts(state.get("retrieved"), hits),
            "tool_calls": [*state.get("tool_calls", []), "lookup_message"],
        }

    def lookup_command(self, state: AgentState) -> dict[str, Any]:
        role = as_role(state["role"])
        found: list[RetrievedChunk] = []
        with self.tracer.span("lookup_command", input={"commands": state.get("identifiers"), "role": role}) as span:
            for command in state.get("identifiers", []):
                found += self.tools.lookup_command.chunks(command, role, question=state["standalone_question"])
            span.update(output={"chunks": len(found)})
        hits = merge_chunk_dicts([], chunks_to_dicts(found))
        return {
            "candidates": hits,
            "relevant": hits,
            "retrieved": merge_chunk_dicts(state.get("retrieved"), hits),
            "tool_calls": [*state.get("tool_calls", []), "lookup_command"],
        }

    def search(self, state: AgentState) -> dict[str, Any]:
        role = as_role(state["role"])
        query = state.get("query") or state["standalone_question"]
        with self.tracer.span("retrieve", input={"query": query, "role": role, "k": self.tools.k}) as span:
            chunks = self.tools.search.retrieve(query, role, self.tools.k)
            span.update(output=[{"document": c.document, "page": c.page_start, "tier": c.tier} for c in chunks])
        hits = chunks_to_dicts(chunks)
        return {
            "candidates": hits,
            "relevant": [],
            "retrieved": merge_chunk_dicts(state.get("retrieved"), hits),
            "iteration": state.get("iteration", 0) + 1,
            "queries_tried": [*state.get("queries_tried", []), query],
            "tool_calls": [*state.get("tool_calls", []), "search_docs"],
        }

    def grade(self, state: AgentState) -> dict[str, Any]:
        chunks = dicts_to_chunks(state.get("candidates"))
        with self.tracer.span("grade", input={"candidates": len(chunks)}) as span:
            relevant = self.tools.grader.grade(state["standalone_question"], chunks)
            span.update(output={"relevant": len(relevant)})
        return {"relevant": chunks_to_dicts(relevant)}

    def rewrite(self, state: AgentState) -> dict[str, Any]:
        tried = state.get("queries_tried", [])
        with self.tracer.span("rewrite", input={"tried": tried}) as span:
            query = self.tools.rewriter.rewrite(state["standalone_question"], tried)
            span.update(output={"query": query})
        return {"query": query}

    def generate(self, state: AgentState) -> dict[str, Any]:
        role = as_role(state["role"])
        chunks = dicts_to_chunks(state.get("relevant"))
        with self.tracer.span("generate", input={"passages": len(chunks)}) as span:
            generated = self.tools.generator.generate(state["standalone_question"], role, chunks)
            span.update(output={"refused": generated.refused, "citations": len(generated.citations)})
        return {
            "answer": generated.answer,
            "citations": [c.model_dump() for c in generated.citations],
            "refused": generated.refused,
        }

    def check_citations(self, state: AgentState) -> dict[str, Any]:
        """Every cited page must be a page of a chunk the answer was generated from, in a readable tier."""
        scope = TierScope.for_role(state["role"])
        used = dicts_to_chunks(state.get("relevant"))
        citations = [Citation(**c) for c in state.get("citations", [])]
        valid = [c for c in citations if any(u.covers(c.document, c.page) and scope.allows(u.tier) for u in used)]
        if not valid:
            return {"refused": True}
        return {"citations": [c.model_dump() for c in valid]}

    def refuse(self, state: AgentState) -> dict[str, Any]:
        role = as_role(state["role"])
        with self.tracer.span("deeper_role", input={"role": role}) as span:
            deeper = self.tools.deeper_roles.find(state["standalone_question"], role)
            span.update(output={"deeper_role": deeper})
        return {"answer": REFUSAL, "citations": [], "refused": True, "relevant": [], "deeper_role": deeper}

    def propose_doc_gap(self, state: AgentState) -> dict[str, Any]:
        # Nothing here may have a side effect: this node runs again when the graph resumes.
        decision = interrupt(
            {
                "action": "report this unanswered question to the documentation team (doc_gaps.jsonl)",
                "question": state["standalone_question"],
                "role": state["role"],
            }
        )
        return {"gap_approved": decision is True}

    def report_doc_gap(self, state: AgentState) -> dict[str, Any]:
        self.tools.doc_gaps.run(state["standalone_question"], as_role(state["role"]), state.get("thread_id"))
        return {"tool_calls": [*state.get("tool_calls", []), "report_doc_gap"]}

    def finish(self, state: AgentState) -> dict[str, Any]:
        turn = {"question": state["standalone_question"], "answer": state.get("answer", "")}
        return {"history": [*state.get("history", []), turn][-self.tools.history_turns :]}

    # Edges -------------------------------------------------------------------------------
    @staticmethod
    def after_route(state: AgentState) -> str:
        return {"message": "lookup_message", "command": "lookup_command"}.get(state.get("route", ""), "search")

    @staticmethod
    def after_lookup(state: AgentState) -> str:
        return "generate" if state.get("relevant") else "search"

    def after_grade(self, state: AgentState) -> str:
        if state.get("relevant"):
            return "generate"
        return "rewrite" if state.get("iteration", 0) < self.tools.max_iterations else "refuse"

    @staticmethod
    def after_generate(state: AgentState) -> str:
        return "refuse" if state.get("refused") else "check_citations"

    @staticmethod
    def after_check(state: AgentState) -> str:
        return "refuse" if state.get("refused") else "finish"

    @staticmethod
    def after_proposal(state: AgentState) -> str:
        return "report_doc_gap" if state.get("gap_approved") else "finish"

    # Running -----------------------------------------------------------------------------
    def run(
        self, question: str, role: Role, thread_id: str, approve: Callable[[dict[str, Any]], bool] | None = None
    ) -> AgentState:
        """One turn. An interrupt asks `approve`; without it the answer is "no", so nothing is reported."""
        config: dict[str, Any] = {"configurable": {"thread_id": thread_id}, "recursion_limit": self.RECURSION_LIMIT}
        result = self.graph.invoke({"question": question, "role": role, "thread_id": thread_id}, config)
        for _ in range(self.MAX_RESUMES):
            interrupts = result.get("__interrupt__") if isinstance(result, dict) else None
            if not interrupts:
                break
            approved = bool(approve(dict(interrupts[0].value))) if approve is not None else False
            result = self.graph.invoke(Command(resume=approved), config)
        return cast(AgentState, result)

    def history(self, thread_id: str) -> list[dict[str, str]]:
        snapshot = self.graph.get_state({"configurable": {"thread_id": thread_id}})
        return list(snapshot.values.get("history", []))

    def forget(self, thread_id: str) -> None:
        """Drop a thread's memory (used for one-off questions asked without a thread id)."""
        delete = getattr(self.checkpointer, "delete_thread", None)
        if callable(delete):
            delete(thread_id)
