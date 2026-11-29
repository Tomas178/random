"""Printed page numbers and 1-based PDF pages, both ways.

Goldens and citations use 1-based **PDF** pages (the "n of N" in your viewer), not the number printed in
the page footer. Convert with this before you write a golden.

    python scripts/page_of.py ieab600_v2r5.pdf --printed 154     # printed page -> PDF page
    python scripts/page_of.py ieab600_v2r5.pdf --pdf 202          # PDF page -> printed page
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # run from anywhere, without installing

from assistant.config import Settings
from assistant.corpus.manifest import Corpus, CorpusError


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("document", help="manual file name, e.g. ieab600_v2r5.pdf")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--printed", help="the page number printed in the manual")
    group.add_argument("--pdf", type=int, help="the 1-based PDF page")
    args = parser.parse_args(argv)
    corpus = Corpus.load(Settings.load().data_dir)
    try:
        manual = corpus.get(args.document)
        labels = corpus.page_labels(manual.file)
    except (CorpusError, OSError) as exc:
        print(exc, file=sys.stderr)
        return 2
    pdf_page = labels.pdf_page(args.printed) if args.printed is not None else args.pdf
    if pdf_page is None or not 1 <= pdf_page <= len(labels):
        print(f"{manual.file} has no page {args.printed if args.printed is not None else args.pdf}", file=sys.stderr)
        return 1
    print(
        f"{manual.file}: PDF page {pdf_page} of {len(labels)} (printed {labels.printed(pdf_page)}), tier {manual.tier}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
