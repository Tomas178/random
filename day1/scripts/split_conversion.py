"""Split the Docling conversion between members, in batches of similar page count.

    python scripts/split_conversion.py --members 4
    python scripts/split_conversion.py --members 4 --tiers 2 3 --seconds-per-page 0.5

It prints one `python -m assistant.ingest --convert-only --files ...` command per member.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # run from anywhere, without installing

from assistant.config import Settings
from assistant.corpus.manifest import Corpus
from assistant.ingestion.batches import BatchPlanner


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--members", type=int, default=4, help="how many laptops convert (default 4)")
    parser.add_argument("--tiers", type=int, nargs="+", choices=(1, 2, 3), default=[2, 3])
    parser.add_argument("--seconds-per-page", type=float, help="from scripts/docling_speed.py, to estimate times")
    args = parser.parse_args(argv)
    corpus = Corpus.load(Settings.load().data_dir)
    try:
        batches = BatchPlanner().plan(corpus.select(tiers=args.tiers), args.members)
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 2
    for batch in batches:
        estimate = f", about {batch.pages * args.seconds_per_page / 60:.0f} min" if args.seconds_per_page else ""
        print(f"Batch {batch.name}: {len(batch.manuals)} manuals, {batch.pages:,} pages{estimate}")
        print(f"  {batch.command()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
