"""The tools: every lookup is exact and role-scoped; report_doc_gap appends one JSON line."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from assistant.core import InvalidRequestError
from assistant.corpus.manifest import Corpus
from assistant.toolbox.lookup_command import LookupCommandTool
from assistant.toolbox.lookup_message import LookupMessageTool
from assistant.toolbox.report_doc_gap import ReportDocGapTool
from assistant.toolbox.search_docs import SearchDocsTool
from tests.conftest import FakeStore, StaticRetriever, make_chunk

ISRE113 = make_chunk(
    "m1",
    text="ISRE113 Recovery failed",
    document="f54mc00_v2r5.pdf",
    tier=3,
    page=400,
    chunk_type="message",
    message_id="ISRE113",
)
IKJ = make_chunk(
    "m2",
    text="IKJ56500I command not found",
    document="ikjm100_v2r5.pdf",
    tier=3,
    page=700,
    chunk_type="message",
    message_id="IKJ56500I",
)
DISP = [
    make_chunk(
        f"d{i}",
        text=text,
        document="ieab600_v2r5.pdf",
        page=300 + i,
        chunk_type="jcl_statement",
        command="DISP",
        chunk_index=i,
    )
    for i, text in enumerate(
        [
            "DISP=NEW creates a data set.",
            "DISP=OLD gives exclusive use.",
            "DISP=SHR shares the data set.",
            "DISP=MOD adds records to the end.",
            "DISP=(,CATLG) catalogs it.",
            "Abnormal termination disposition.",
            "More on DISP.",
        ]
    )
]


def test_message_lookup_is_exact_and_scoped_to_the_role() -> None:
    tool = LookupMessageTool(FakeStore([ISRE113, IKJ]))
    assert tool.run("isre113", "system_programmer").found
    assert not tool.run("ISRE113", "zos_user").found  # the catalogue is tier 3
    assert not tool.run("ISRE114", "system_programmer").found  # never the near neighbour
    assert tool.run("IKJ56500", "system_programmer").message_id == "IKJ56500I"  # missing type letter
    with pytest.raises(InvalidRequestError):
        tool.run("ISRE-113!", "system_programmer")


def test_command_lookup_ranks_a_long_section_against_the_question() -> None:
    tool = LookupCommandTool(FakeStore(DISP))
    chunks = tool.chunks("DISP", "zos_user", question="What does DISP=MOD do?")
    assert len(chunks) == LookupCommandTool.MAX_CHUNKS
    assert chunks[0].text == "DISP=MOD adds records to the end."
    assert tool.run("NOSUCH", "zos_user").found is False


def test_search_docs_validates_its_inputs(corpus: Corpus) -> None:
    tool = SearchDocsTool(StaticRetriever([make_chunk("a")]), corpus)
    assert tool.run("allocate", "zos_user", 3).hits[0].document == "ikjc500_v2r5.pdf"
    for bad in [
        {"query": " "},
        {"query": "q", "k": 0},
        {"query": "q", "k": 21},
        {"query": "q", "manual": "x.pdf"},
        {"query": "q", "role": "root"},
    ]:
        with pytest.raises(InvalidRequestError):
            tool.run(**bad)  # type: ignore[arg-type]


def test_report_doc_gap_appends_one_line_per_report(tmp_path: Path) -> None:
    tool = ReportDocGapTool(tmp_path / "gaps" / "doc_gaps.jsonl")
    tool.run("How do I define a CICS transaction?", "zos_user", "t1")
    tool.run("What is new in z/OS 3.1?", "system_programmer")
    entries = [json.loads(line) for line in (tmp_path / "gaps" / "doc_gaps.jsonl").read_text().splitlines()]
    assert [e["role"] for e in entries] == ["zos_user", "system_programmer"]
    assert entries[0]["thread_id"] == "t1" and entries[0]["zos_release"] == "2.5"
