"""How fast does Docling convert on this laptop? Run it on day 1, before the team splits the conversion.

    python scripts/docling_speed.py                               # 20 pages of the first Tier 1 manual
    python scripts/docling_speed.py --file ieab600_v2r5.pdf --pages 20

It converts into a temporary folder, so the shared build/docling/ cache is untouched. One page is
converted first and not timed, because the first conversion loads Docling's models (and downloads them once).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # run from anywhere, without installing

from assistant.config import Settings
from assistant.corpus.manifest import Corpus, CorpusError
from assistant.ingestion.conversion import DoclingConverter
from assistant.ingestion.speed import SpeedCheck


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--file", help="manual file name (default: the first Tier 1 manual)")
    parser.add_argument("--pages", type=int, default=20, help="pages to time (default 20)")
    args = parser.parse_args(argv)
    corpus = Corpus.load(Settings.load().data_dir)
    try:
        manual = corpus.get(args.file) if args.file else corpus.select(tiers=[1])[0]
    except CorpusError as exc:
        print(exc, file=sys.stderr)
        return 2
    issues = corpus.verify([manual], check_pages=False)
    if issues:
        print(f"FAIL {issues[0]}", file=sys.stderr)
        return 2
    check = SpeedCheck(corpus, lambda folder: DoclingConverter(corpus, folder))
    first, last = check.sample(manual, args.pages)
    print(f"Converting {manual.file} pages {first}-{last} after a one-page warm-up...", flush=True)
    record = check.run(manual, args.pages)
    print(f"{record.pages} pages in {record.seconds:.1f} s: {record.seconds_per_page:.2f} s/page on this laptop")
    for projection in check.projection(record.seconds_per_page):
        print(f"  {projection.label}: {projection.pages:,} pages, about {projection.minutes:.0f} min")
    print(
        "Record the speed in TEAM_PROCESS.md, then split Tiers 2-3: "
        f"python scripts/split_conversion.py --members <n> --seconds-per-page {record.seconds_per_page:.2f}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
