"""Command line: generate a synthetic dataset.

python -m pulse.synthetic --scenario itsm --cases 100 --seed 20261214 --out DIR
"""

import argparse
import sys
from pathlib import Path

from pulse.synthetic.generator import WRITERS, generate, write_dataset
from pulse.synthetic.scenarios import SCENARIOS


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m pulse.synthetic", description=__doc__)
    parser.add_argument("--scenario", choices=sorted(SCENARIOS), required=True)
    parser.add_argument("--cases", type=int, required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--formats", default="csv,json,xes", help="comma-separated: csv,json,xes")
    args = parser.parse_args(argv)
    formats = tuple(name.strip() for name in args.formats.split(",") if name.strip())
    unknown = [name for name in formats if name not in WRITERS]
    if unknown:
        parser.error(f"unknown format(s): {', '.join(unknown)}")
    manifest = write_dataset(generate(args.scenario, args.cases, args.seed), args.out, formats)
    expected = manifest["expected"]
    sys.stdout.write(f"{args.out}: {expected['cases']} cases, {expected['events']} events\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
