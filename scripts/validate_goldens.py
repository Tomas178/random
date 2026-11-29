"""Check goldens.jsonl: schema, pages, role/tier consistency, evidence quotes and the brief's coverage.

python scripts/validate_goldens.py            # coverage gaps are warnings while you are writing
python scripts/validate_goldens.py --final    # coverage gaps are errors (day 3 onwards)
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # run from anywhere, without installing

from assistant.config import Settings  # noqa: E402
from assistant.corpus.manifest import Corpus
from assistant.evaluation.goldens import GoldenFileError, GoldenSet  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--final", action="store_true", help="treat coverage gaps as errors")
    parser.add_argument("--no-evidence", action="store_true", help="skip the evidence-quote check (faster)")
    args = parser.parse_args(argv)
    settings = Settings.load()
    try:
        goldens = GoldenSet.load(settings.goldens_path)
    except GoldenFileError as exc:
        print(exc, file=sys.stderr)
        return 1
    if not goldens:
        print(
            f"{settings.goldens_path.name} is empty or missing: write the team's goldens first (docs/goldens-guide.md)."
        )
        return 1
    corpus = Corpus.load(settings.data_dir)
    issues = goldens.validate(corpus, check_evidence=not args.no_evidence, final=args.final)
    for issue in issues:
        print(issue)
    kinds = Counter(case.kind for case in goldens)
    authors = Counter(case.author.strip().upper() for case in goldens)
    print(f"\n{len(goldens)} cases; kinds {dict(kinds)}; authors {dict(authors)}")
    errors = sum(issue.severity == "error" for issue in issues)
    print("OK" if not errors else f"{errors} error(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
