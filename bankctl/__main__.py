"""python -m bankctl [data folder]: the whole run, from the generator to the reports in results/."""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

from . import access
from .db import mysql, postgres
from .generate import generate
from .pipeline import exceptions, load_core, load_warehouse, run_checks, score, stage
from .reconcile import books, reconcile
from .vault import Vault

RESULTS = Path(__file__).resolve().parents[1] / "results"


def write_csv(path: Path, rows: list[dict]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def main() -> int:
    data = Path(sys.argv[1] if len(sys.argv) > 1 else "data")
    RESULTS.mkdir(exist_ok=True)
    print("generated", generate(data))
    my, pg = mysql(), postgres()
    stage(my, data)
    found = run_checks(my)
    detection = score(found, data)
    write_csv(RESULTS / "detection.csv", detection)
    for r in detection:
        print("  ", r)
    write_csv(RESULTS / "exceptions.csv", exceptions(my, found, data))
    load_core(my, Vault.from_env())
    load_warehouse(my, pg)
    report = reconcile(my, pg)
    (RESULTS / "reconciliation.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    write_csv(RESULTS / "books.csv", books(my, pg))
    table = access.matrix(access.set_up(my))
    write_csv(RESULTS / "access.csv", [{"action": a, **{p: "yes" if table[p][a] else "no" for p in table}} for a in access.ACTIONS])
    right = all({a for a, ok in table[p].items() if ok} == access.ALLOWED[p] for p in table)
    print("access rules hold:", right)
    return 0 if report["ok"] and right else 1


if __name__ == "__main__":
    raise SystemExit(main())
