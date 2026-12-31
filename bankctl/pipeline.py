"""Files -> staging -> checks -> core and vault (MySQL) -> star schema (PostgreSQL)."""
from __future__ import annotations

import csv
from datetime import date, timedelta
from pathlib import Path

from .db import SQL, run_script, statements
from .vault import Vault

CHECKS = ["swapped_date", "negative_amount", "duplicate", "scale", "orphan_account", "bad_birth_date"]
COMPARISON = {"odd_date_naive": "swapped_date"}   # a weaker rule, scored against the same planted error
NO_CHECK = "wrong_account"                        # planted, and nothing in the data gives it away


def _rows(path: Path):
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        next(reader)
        yield from reader


def _insert(cur, table: str, rows, width: int, batch: int = 5_000) -> None:
    sql = f"INSERT INTO {table} VALUES ({', '.join(['%s'] * width)})"
    chunk = []
    for r in rows:
        chunk.append(r)
        if len(chunk) == batch:
            cur.executemany(sql, chunk)
            chunk = []
    if chunk:
        cur.executemany(sql, chunk)


def stage(my, data: Path) -> None:
    run_script(my, SQL / "mysql" / "01_schema.sql")
    with my.cursor() as cur:
        for table, width in (("branch", 3), ("customer", 8), ("account", 5), ("txn", 7)):
            _insert(cur, f"bank_staging.{table}", _rows(data / f"{table}.csv"), width)


def run_checks(my) -> dict[str, set[int]]:
    found = {}
    with my.cursor() as cur:
        for name in CHECKS + list(COMPARISON):
            cur.execute(statements(SQL / "mysql" / "checks" / f"{name}.sql")[0])
            found[name] = {r[0] for r in cur.fetchall()}
            cur.execute("SHOW WARNINGS")
            if warnings := cur.fetchall():      # MySQL hides a broken rule behind a warning and returns fewer rows
                raise RuntimeError(f"{name}.sql ran with warnings: {warnings[:3]}")
            if name in CHECKS:
                _insert(cur, "bank_staging.flag", [(name, i) for i in sorted(found[name])], 2)
    return found


def read_planted(data: Path) -> dict[str, set[int]]:
    planted: dict[str, set[int]] = {}
    for error, record in _rows(data / "planted_errors.csv"):
        planted.setdefault(error, set()).add(int(record))
    return planted


def score(found: dict[str, set[int]], data: Path) -> list[dict]:
    """Precision and recall of every check, measured against the list of planted errors."""
    planted = read_planted(data)
    table = []
    for name in CHECKS + list(COMPARISON):
        truth, hits = planted[COMPARISON.get(name, name)], found[name]
        right = len(truth & hits)
        table.append({"check": name, "planted": len(truth), "flagged": len(hits), "correct": right,
                      "precision": round(right / len(hits), 3) if hits else None, "recall": round(right / len(truth), 3)})
    any_check = set().union(*(found[c] for c in CHECKS if c != "bad_birth_date"))
    truth = planted[NO_CHECK]
    table.append({"check": f"(none) {NO_CHECK}", "planted": len(truth), "flagged": 0, "correct": len(truth & any_check),
                  "precision": None, "recall": round(len(truth & any_check) / len(truth), 3)})
    return table


def exceptions(my, found: dict[str, set[int]], data: Path) -> list[dict]:
    """One row per error found, missed or wrongly reported, with what happened to the transaction. Run it before load_core.

    Birth dates are left out: they belong to customers, not to transactions.
    """
    planted = read_planted(data)
    held = found["duplicate"] | found["scale"] | found["orphan_account"]
    corrected = found["swapped_date"] | found["negative_amount"]
    with my.cursor() as cur:
        cur.execute("""SELECT t.transaction_id, DATE(t.posted_at), c.branch_code, b.country, t.channel, t.type, t.amount
                       FROM bank_staging.txn t LEFT JOIN bank_staging.account a USING (account_no)
                       LEFT JOIN bank_staging.customer c USING (customer_id) LEFT JOIN bank_staging.branch b USING (branch_code)""")
        transaction = {r[0]: r[1:] for r in cur.fetchall()}
    table = []
    for error in [c for c in CHECKS if c != "bad_birth_date"] + [NO_CHECK]:
        truth, hits = planted[error], found.get(error, set())
        for i in sorted(truth | hits):
            day, branch, country, channel, kind, amount = transaction[i]
            table.append({
                "error": error, "transaction_id": i, "posted_on": day, "branch": branch or "unknown", "country": country or "unknown",
                "channel": channel, "type": kind, "amount_in_file": amount,
                "outcome": "found" if i in truth & hits else "missed" if i in truth else "false alarm",
                "what_happened": "held" if i in held else "corrected" if i in corrected else "loaded unchanged"})
    return table


def load_core(my, vault: Vault) -> None:
    run_script(my, SQL / "mysql" / "02_load_core.sql")
    with my.cursor() as cur:
        cur.execute("SELECT customer_id, full_name, email, tax_ref, birth_date FROM bank_staging.customer")
        people = [(i, vault.encrypt(i, "full_name", n), vault.encrypt(i, "email", e), vault.encrypt(i, "tax_ref", t),
                   vault.encrypt(i, "birth_date", b), vault.email_index(e)) for i, n, e, t, b in cur.fetchall()]
        _insert(cur, "bank_vault.customer_pii", people, 6, batch=1_000)
        cur.execute("DROP TABLE bank_staging.customer")   # the only readable copy of the personal data


def age_band(birth_year: int | None, year: int = 2025) -> str:
    if birth_year is None:
        return "unknown"
    age = year - birth_year
    return "under 30" if age < 30 else "30-44" if age < 45 else "45-59" if age < 60 else "60 and over"


def load_warehouse(my, pg) -> None:
    run_script(pg, SQL / "postgres" / "01_star.sql")
    with my.cursor() as m, pg.cursor() as p:
        m.execute("SELECT MIN(value_date), MAX(value_date) FROM bank_core.txn")
        first, last = m.fetchone()
        with p.copy("COPY dw.dim_date FROM STDIN") as copy:
            d = date(first.year, first.month, 1)
            while d <= last:
                copy.write_row((d.year * 10_000 + d.month * 100 + d.day, d, d.year, (d.month + 2) // 3, d.month, d.weekday() >= 5))
                d += timedelta(days=1)
        m.execute("SELECT branch_code, branch_name, country FROM bank_core.branch ORDER BY branch_code")
        with p.copy("COPY dw.dim_branch (branch_code, branch_name, country) FROM STDIN") as copy:
            for r in m.fetchall():
                copy.write_row(r)
        p.execute("SELECT branch_code, branch_key FROM dw.dim_branch")
        branch = dict(p.fetchall())
        m.execute("""SELECT a.account_no, a.account_type, c.branch_code, c.birth_year, c.country
                     FROM bank_core.account a JOIN bank_core.customer c USING (customer_id) ORDER BY a.account_no""")
        with p.copy("COPY dw.dim_account (account_no, account_type, branch_key, age_band, customer_country) FROM STDIN") as copy:
            for no, typ, code, born, country in m.fetchall():
                copy.write_row((no, typ, branch[code], age_band(born), country))
        p.execute("SELECT account_no, account_key FROM dw.dim_account")
        account = dict(p.fetchall())
        m.execute("SELECT transaction_id, value_date, account_no, type, channel, amount FROM bank_core.txn ORDER BY transaction_id")
        with p.copy("COPY dw.fact_transaction (transaction_id, date_key, account_key, type, channel, amount) FROM STDIN") as copy:
            for i, d, no, typ, chan, amount in m.fetchall():
                copy.write_row((i, d.year * 10_000 + d.month * 100 + d.day, account[no], typ, chan, amount))
        p.execute("ANALYZE")
