"""`python -m assistant.ingest`: the brief's ingestion entry point.

Day 1 converts with Docling and stops there; chunking, embedding and storing arrive on day 2.

    python -m assistant.ingest --convert-only --tiers 1
    python -m assistant.ingest --convert-only --files hasa200_v2r5.pdf ieag100_v2r5.pdf
    python -m assistant.ingest --convert-only --files ieab600_v2r5.pdf --page-range 49 58

`python scripts/split_conversion.py` prints one such command per member for the Tier 2-3 split.
"""

from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Sequence

from assistant.config import Settings
from assistant.corpus.manifest import Corpus, CorpusError
from assistant.ingestion.conversion import DoclingConverter
from assistant.ingestion.pipeline import IngestionPipeline


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m assistant.ingest", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--convert-only", action="store_true", help="run the Docling conversion and stop (day 1)")
    parser.add_argument("--tiers", type=int, nargs="+", choices=(1, 2, 3))
    parser.add_argument("--files", nargs="+", help="manual file names, e.g. ieab600_v2r5.pdf")
    parser.add_argument(
        "--page-range", type=int, nargs=2, metavar=("FIRST", "LAST"), help="1-based PDF pages of one manual"
    )
    parser.add_argument("--reconvert", action="store_true", help="convert again even when cached")
    parser.add_argument("--no-verify", action="store_true", help="skip the checksum check")
    parser.add_argument("-v", "--verbose", action="store_true")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    if not args.convert_only:
        print("Day 1 converts only: add --convert-only. Chunking and indexing arrive on day 2.", file=sys.stderr)
        return 2
    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING, format="%(levelname)s %(name)s: %(message)s"
    )
    settings = Settings.load()
    corpus = Corpus.load(settings.data_dir)
    pipeline = IngestionPipeline(corpus, DoclingConverter(corpus, settings.docling_dir))
    try:
        manuals = pipeline.select(args.tiers, args.files)
        page_range = (args.page_range[0], args.page_range[1]) if args.page_range else None
        summary = pipeline.convert(manuals, page_range=page_range, verify=not args.no_verify, reconvert=args.reconvert)
    except CorpusError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    for record in summary.records:
        if record.cached:
            print(f"cached     {record.file} ({record.pages} pages)")
        else:
            print(
                f"converted  {record.file} ({record.pages} pages) in {record.seconds:.0f} s, {record.seconds_per_page:.2f} s/page"
            )
    for failure in summary.failures:
        print(f"FAILED     {failure}", file=sys.stderr)
    print(
        f"{len(summary.converted)} converted, {len(summary.cached)} already cached, "
        f"{len(summary.failures)} failed; JSON in {settings.docling_dir}"
    )
    return 1 if summary.failures else 0


if __name__ == "__main__":
    sys.exit(main())
