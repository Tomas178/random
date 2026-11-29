"""The brief's corpus check: every PDF present, unedited (SHA-256) and with the right page count.

python scripts/check_corpus.py
python scripts/check_corpus.py --fast        # checksums only, skip page counts
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # run from anywhere, without installing

from assistant.config import Settings  # noqa: E402
from assistant.corpus.manifest import Corpus


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--fast", action="store_true", help="checksums only")
    args = parser.parse_args(argv)
    corpus = Corpus.load(Settings.load().data_dir)
    issues = corpus.verify(check_pages=not args.fast)
    for issue in issues:
        print(f"FAIL {issue}")
    tiers = {tier: sum(1 for m in corpus if m.tier == tier) for tier in (1, 2, 3)}
    status = "OK" if not issues else f"{len(issues)} problem(s)"
    print(f"{status}: {len(corpus) - len(issues)}/{len(corpus)} manuals verified; tiers {tiers}")
    return 1 if issues else 0


if __name__ == "__main__":
    sys.exit(main())
