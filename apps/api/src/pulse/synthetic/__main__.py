"""Command line: generate a synthetic dataset.

python -m pulse.synthetic --scenario itsm --cases 100 --seed 20261214 --out DIR

With ``--noisy``, the same log with labelled changes of order (``change-labels.json``).
"""

import argparse
import sys
from pathlib import Path

from pulse.synthetic.generator import WRITERS, generate, write_dataset
from pulse.synthetic.noise import CHANGE_RATE, PLANTS, Changer
from pulse.synthetic.scenarios import SCENARIOS


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m pulse.synthetic", description=__doc__)
    parser.add_argument("--scenario", choices=sorted(SCENARIOS), required=True)
    parser.add_argument("--cases", type=int, required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--formats", default="csv,json,xes", help="comma-separated: csv,json,xes")
    parser.add_argument("--noisy", action="store_true", help="add labelled changes of order")
    parser.add_argument(
        "--change-rate",
        type=float,
        help=f"with --noisy: the probability that a case is changed (default {CHANGE_RATE})",
    )
    args = parser.parse_args(argv)
    changer = None
    if args.noisy:
        if args.scenario not in PLANTS:
            parser.error(f"--noisy is not defined for the scenario {args.scenario}")
        rate = CHANGE_RATE if args.change_rate is None else args.change_rate
        if not 0 <= rate <= 1:
            parser.error("--change-rate must be between 0 and 1")
        changer = Changer(args.scenario, args.seed, rate)
    elif args.change_rate is not None:
        parser.error("--change-rate needs --noisy")
    formats = tuple(name.strip() for name in args.formats.split(",") if name.strip())
    unknown = [name for name in formats if name not in WRITERS]
    if unknown:
        parser.error(f"unknown format(s): {', '.join(unknown)}")
    try:
        log = generate(args.scenario, args.cases, args.seed, changer=changer)
    except ValueError as error:  # too few cases for the planted changes
        parser.error(str(error))
    manifest = write_dataset(log, args.out, formats)
    expected = manifest["expected"]
    sys.stdout.write(f"{args.out}: {expected['cases']} cases, {expected['events']} events\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
