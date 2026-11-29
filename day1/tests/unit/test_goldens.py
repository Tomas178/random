"""The goldens schema and its validator, on fake manuals and placeholder cases (never real goldens)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from assistant.corpus.manifest import Corpus
from assistant.evaluation.goldens import GoldenCase, GoldenFileError, GoldenSet
from tests.fakes import FakeInspector, make_corpus


def case(**fields: object) -> dict:
    """A placeholder case on the fake corpus; each test changes only what it is about."""
    base: dict[str, object] = {
        "id": "T01",
        "kind": "answerable",
        "role": "zos_user",
        "question": "Placeholder question?",
        "expected_output": "Placeholder answer.",
        "source_documents": ["guide1.pdf"],
        "source_pages": [5],
        "author": "AB",
    }
    return base | fields


def golden_set(*cases: dict) -> GoldenSet:
    return GoldenSet(GoldenCase.model_validate(fields) for fields in cases)


def errors_of(goldens: GoldenSet, corpus: Corpus) -> list[str]:
    return [issue.message for issue in goldens.validate(corpus) if issue.severity == "error"]


@pytest.mark.parametrize(
    "fields",
    [
        {"turns": ["First?", "Then?"]},  # both a question and turns
        {"kind": "follow_up"},  # a follow-up needs turns
        {"kind": "follow_up", "question": None, "turns": ["Only one turn?"]},
        {"source_documents": ["guide1.pdf", "guide2.pdf"], "source_pages": [5]},  # pages not one per document
        {"author": " "},
        {"kind": "trivia"},
    ],
)
def test_malformed_cases_are_rejected(fields: dict) -> None:
    with pytest.raises(ValidationError):
        GoldenCase.model_validate(case(**fields))


def test_source_pairs_follow_the_documents() -> None:
    one = GoldenCase.model_validate(case(source_pages=[5, [7, 8]]))
    assert one.source_pairs() == [("guide1.pdf", 5), ("guide1.pdf", 7), ("guide1.pdf", 8)]
    two = GoldenCase.model_validate(case(source_documents=["guide1.pdf", "guide2.pdf"], source_pages=[5, [9, 10]]))
    assert two.source_pairs() == [("guide1.pdf", 5), ("guide2.pdf", 9), ("guide2.pdf", 10)]


def test_loading_names_the_bad_line(tmp_path: Path) -> None:
    assert len(GoldenSet.load(tmp_path / "missing.jsonl")) == 0
    path = tmp_path / "goldens.jsonl"
    path.write_text(json.dumps(case()) + "\n{not json\n")
    with pytest.raises(GoldenFileError, match="line 2"):
        GoldenSet.load(path)


def test_a_well_formed_case_has_no_errors(fake_corpus: Corpus) -> None:
    assert errors_of(golden_set(case()), fake_corpus) == []


def test_wrong_documents_pages_tiers_and_ids_are_errors(fake_corpus: Corpus) -> None:
    goldens = golden_set(
        case(id="T01", source_documents=["unknown.pdf"]),
        case(id="T02", source_pages=[41]),  # guide1 has 40 pages
        case(id="T03", source_documents=["guide2.pdf"]),  # zos_user cannot read tier 2
        case(id="T04", kind="role_scoped"),  # but zos_user can read guide1
        case(id="T04"),
    )
    messages = " | ".join(errors_of(goldens, fake_corpus))
    for expected in (
        "unknown source document 'unknown.pdf'",
        "page 41 is outside guide1.pdf",
        "zos_user cannot read tier(s) [2]",
        "role_scoped, but zos_user can read",
        "id used 2 times",
    ):
        assert expected in messages


def test_refusal_and_injection_cases_are_accepted(fake_corpus: Corpus) -> None:
    goldens = golden_set(
        case(id="T01", kind="role_scoped", source_documents=["ref3.pdf"], source_pages=[3]),
        case(id="T02", kind="unanswerable", source_documents=[], source_pages=[]),
        case(id="T03", kind="injection", source_documents=["corpus_extra/planted.md"], source_pages=[1]),
    )
    assert errors_of(goldens, fake_corpus) == []


def test_evidence_must_be_on_a_source_page(tmp_path: Path) -> None:
    text = "Placeholder text that wraps a hy-\nphenated word."
    corpus = make_corpus(
        tmp_path, {"guide1.pdf": (1, 40)}, FakeInspector({"guide1.pdf": 40}, texts={("guide1.pdf", 5): text})
    )
    assert errors_of(golden_set(case(evidence="a hyphenated word")), corpus) == []
    assert errors_of(golden_set(case(evidence="text from another page")), corpus) == [
        "`evidence` is not on any of its source pages (check the page numbers: PDF pages, not printed)"
    ]


def test_coverage_gaps_are_warnings_while_writing_and_errors_when_final(fake_corpus: Corpus) -> None:
    goldens = golden_set(case())
    writing = [issue for issue in goldens.validate(fake_corpus) if issue.case_id == "(set)"]
    assert {issue.severity for issue in writing} == {"warning"}
    assert any(issue.message == "1 of 30 cases written" for issue in writing)
    final = [issue for issue in goldens.validate(fake_corpus, final=True) if issue.case_id == "(set)"]
    assert {issue.severity for issue in final} == {"error"}
