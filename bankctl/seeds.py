"""One data set could be luck, so score every check on ten of them.  python -m bankctl.seeds

Same rules, same number of planted errors, another random year each time. The first seed is the one in the README.
"""
from __future__ import annotations

import tempfile
from pathlib import Path

from .db import mysql
from .generate import SEED, generate
from .pipeline import run_checks, score, stage

SEEDS = range(SEED, SEED + 10)


def main() -> None:
    from .__main__ import RESULTS, write_csv
    my, rows = mysql(), []
    for seed in SEEDS:
        with tempfile.TemporaryDirectory() as folder:
            generate(Path(folder), seed)
            stage(my, Path(folder))
            rows += [{"seed": seed, **r} for r in score(run_checks(my), Path(folder))]
        print(seed, {r["check"]: (r["precision"], r["recall"]) for r in rows if r["seed"] == seed}, flush=True)
    write_csv(RESULTS / "seeds.csv", rows)


if __name__ == "__main__":
    main()
