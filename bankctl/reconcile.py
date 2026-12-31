"""Prove that nothing was lost or changed on the way. Every comparison is exact: decimals, never floats."""
from __future__ import annotations

from decimal import Decimal

MYSQL = """SELECT DATE_FORMAT(t.value_date, '%Y-%m'), c.branch_code, t.type, COUNT(*), SUM(t.amount)
FROM bank_core.txn t JOIN bank_core.account a USING (account_no) JOIN bank_core.customer c USING (customer_id)
GROUP BY 1, 2, 3"""
POSTGRES = """SELECT to_char(d.day, 'YYYY-MM'), b.branch_code, f.type, COUNT(*), SUM(f.amount)
FROM dw.fact_transaction f JOIN dw.dim_date d USING (date_key) JOIN dw.dim_account a USING (account_key)
JOIN dw.dim_branch b USING (branch_key) GROUP BY 1, 2, 3"""


def totals(conn, sql: str) -> dict[tuple, tuple[int, Decimal]]:
    with conn.cursor() as cur:
        cur.execute(sql)
        return {tuple(r[:3]): (int(r[3]), Decimal(r[4])) for r in cur.fetchall()}


def differences(a: dict, b: dict) -> list[tuple]:
    return [(k, a.get(k), b.get(k)) for k in sorted(set(a) | set(b)) if a.get(k) != b.get(k)]


def books(my, pg) -> list[dict]:
    """Every group side by side: what MySQL has and what PostgreSQL has."""
    source, warehouse = totals(my, MYSQL), totals(pg, POSTGRES)
    nothing = (0, Decimal("0.00"))
    return [{"month": m, "branch": b, "type": t,
             "rows_mysql": source.get((m, b, t), nothing)[0], "rows_postgresql": warehouse.get((m, b, t), nothing)[0],
             "amount_mysql": source.get((m, b, t), nothing)[1], "amount_postgresql": warehouse.get((m, b, t), nothing)[1]}
            for m, b, t in sorted(set(source) | set(warehouse))]


def reconcile(my, pg) -> dict:
    """File = core + held, and MySQL = PostgreSQL for every month, branch and transaction type."""
    with my.cursor() as cur:
        cur.execute("""SELECT (SELECT COUNT(*) FROM bank_staging.txn), (SELECT COUNT(*) FROM bank_core.txn),
                              (SELECT COUNT(*) FROM bank_core.held), (SELECT COUNT(*) FROM bank_core.txn WHERE corrected_by IS NOT NULL)""")
        in_file, core, held, corrected = cur.fetchone()
        cur.execute("""SELECT (SELECT SUM(ABS(amount)) FROM bank_staging.txn)
                            - (SELECT SUM(amount) FROM bank_core.txn) - (SELECT SUM(ABS(amount)) FROM bank_core.held)""")
        unexplained = Decimal(cur.fetchone()[0])
    source, warehouse = totals(my, MYSQL), totals(pg, POSTGRES)
    diff = differences(source, warehouse)
    return {
        "rows in the file": in_file, "rows loaded": core, "of these corrected": corrected, "rows held for a person": held,
        "rows unexplained": in_file - core - held, "amount unexplained": str(unexplained),
        "groups compared (month, branch, type)": len(source), "groups that differ": len(diff),
        "total amount in MySQL": str(sum(v[1] for v in source.values())),
        "total amount in PostgreSQL": str(sum(v[1] for v in warehouse.values())),
        "ok": not diff and in_file == core + held and unexplained == 0,
    }
