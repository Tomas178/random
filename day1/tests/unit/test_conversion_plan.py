"""Splitting the conversion between members, and the Docling speed check (a fake backend, no models)."""

from __future__ import annotations

from pathlib import Path

import pytest

from assistant.corpus.manifest import Corpus
from assistant.ingestion.batches import BatchPlanner
from assistant.ingestion.conversion import DoclingConverter
from assistant.ingestion.speed import SpeedCheck
from tests.fakes import FakeBackend, TickingClock


def test_the_tier_2_and_3_split_is_even_and_covers_every_manual_once() -> None:
    manuals = Corpus.load(Path("no-pdfs-needed")).select(tiers=[2, 3])
    batches = BatchPlanner().plan(manuals, members=4)
    assert [batch.name for batch in batches] == ["A", "B", "C", "D"]
    assert sorted(file for batch in batches for file in batch.files) == sorted(manual.file for manual in manuals)
    loads = [batch.pages for batch in batches]
    assert max(loads) - min(loads) <= max(manual.pages for manual in manuals)
    assert batches[0].command().startswith("python -m assistant.ingest --convert-only --files ")


def test_the_planner_refuses_an_impossible_team_size() -> None:
    with pytest.raises(ValueError):
        BatchPlanner().plan([], members=0)


def test_the_speed_check_times_the_sample_after_an_untimed_warm_up(fake_corpus: Corpus) -> None:
    backend = FakeBackend()
    check = SpeedCheck(
        fake_corpus, lambda folder: DoclingConverter(fake_corpus, folder, backend=backend, clock=TickingClock(2.0))
    )
    manual = fake_corpus.get("guide1.pdf")
    assert check.sample(manual, 20) == (11, 30) and check.sample(manual, 500) == (1, 40)
    record = check.run(manual, 20)
    assert backend.calls == [("guide1.pdf", (11, 11)), ("guide1.pdf", (11, 30))]
    assert (record.pages, record.seconds, record.seconds_per_page) == (20, 2.0, 0.1)


def test_the_projection_covers_tier_1_then_tiers_2_and_3_then_everything(fake_corpus: Corpus) -> None:
    check = SpeedCheck(fake_corpus, lambda folder: DoclingConverter(fake_corpus, folder, backend=FakeBackend()))
    rows = [(row.label, row.pages, round(row.minutes, 2)) for row in check.projection(0.6)]
    assert rows == [("Tier 1", 40, 0.4), ("Tiers 2-3", 50, 0.5), ("All 3 manuals", 90, 0.9)]
