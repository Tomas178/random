"""`python -m assistant.ingest`: parse, chunk, embed and store the corpus (the brief's assistant/ingest.py).

    python -m assistant.ingest                         # both chunkers, all 33 manuals and corpus_extra/
    python -m assistant.ingest --chunker pypdf --tiers 1
    python -m assistant.ingest --convert-only --files hasa200_v2r5.pdf ieag100_v2r5.pdf
    python -m assistant.ingest --chunker docling --files f54mc00_v2r5.pdf --page-range 396 405

A full run rebuilds each chunker's collection from scratch, so re-running leaves no orphaned
chunks. The work is done by `assistant.ingestion.pipeline.IngestionPipeline`; this module is
its command line.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from collections.abc import Sequence

from assistant.config import Settings
from assistant.corpus.manifest import CorpusError
from assistant.ingestion.pipeline import CHUNKER_CHOICES, IngestionPipeline


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m assistant.ingest", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--chunker", choices=[*CHUNKER_CHOICES, "all"], default="all")
    parser.add_argument("--tiers", type=int, nargs="+", choices=(1, 2, 3))
    parser.add_argument("--files", nargs="+", help="manual file names, e.g. ieab600_v2r5.pdf")
    parser.add_argument(
        "--page-range",
        type=int,
        nargs=2,
        metavar=("FIRST", "LAST"),
        help="1-based PDF pages (one manual only), for tuning and smoke tests",
    )
    parser.add_argument(
        "--convert-only", action="store_true", help="run Docling conversion and stop (split the corpus across laptops)"
    )
    parser.add_argument("--reconvert", action="store_true", help="ignore cached Docling JSON")
    parser.add_argument("--no-verify", action="store_true", help="skip the checksum and page-count check")
    parser.add_argument("-v", "--verbose", action="store_true")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING, format="%(levelname)s %(name)s: %(message)s"
    )
    pipeline = IngestionPipeline(Settings.load())
    chunkers = CHUNKER_CHOICES if args.chunker == "all" else (args.chunker,)
    try:
        results = pipeline.run(
            chunkers=chunkers,
            tiers=args.tiers,
            files=args.files,
            page_range=(args.page_range[0], args.page_range[1]) if args.page_range else None,
            convert_only=args.convert_only,
            verify=not args.no_verify,
            reconvert=args.reconvert,
        )
    except CorpusError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    failed = False
    for result in results:
        print(json.dumps(result.summary, indent=2))
        for problem in result.problems:
            failed = True
            print(f"PROBLEM [{result.chunker}]: {problem}", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
