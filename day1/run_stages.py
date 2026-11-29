"""`python run_stages.py --stage <name>`: the staged evaluation (the brief's layout).

The harness arrives on day 2 with the baseline row. On day 1 this only knows the stages it will run.
"""

from __future__ import annotations

import argparse
import sys

from assistant.core import STAGES


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--stage", choices=STAGES)
    parser.parse_args(argv)
    print("The eval harness arrives on day 2: write goldens.jsonl first, then the baseline row.", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
