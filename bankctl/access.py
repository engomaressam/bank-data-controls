"""Who can read what: tested by signing in as each person, and audited from the server's own grant tables."""
from __future__ import annotations

import secrets

import pymysql

from .db import SQL, mysql, run_script

PEOPLE = {"tariq_teller": "r_teller", "fatma_finance": "r_finance", "amal_analyst": "r_analyst", "pola_privacy": "r_privacy"}
DENIED = {1044, 1142, 1143, 1227}   # database, table, column and administrative rights refused

READ_VAULT = "SELECT customer_id, email FROM bank_vault.customer_pii LIMIT 1"
ACTIONS = {
    "read encrypted personal data": READ_VAULT,
    "erase a person": "DELETE FROM bank_vault.customer_pii WHERE customer_id = -1",
    "read customers (no names)": "SELECT customer_id, branch_code FROM bank_core.customer LIMIT 1",
    "read transactions": "SELECT transaction_id, amount FROM bank_core.txn LIMIT 1",
    "book a transaction": """INSERT INTO bank_core.txn (transaction_id, account_no, posted_at, value_date, type, channel, amount)
        SELECT -1, 'none', NOW(), CURDATE(), 'Deposit', 'Branch', 1 FROM DUAL WHERE FALSE""",
    "change an amount": "UPDATE bank_core.txn SET amount = 1 WHERE transaction_id = -1",
    "delete a transaction": "DELETE FROM bank_core.txn WHERE transaction_id = -1",
    "read held transactions": "SELECT transaction_id, reasons FROM bank_core.held LIMIT 1",
    "read totals by branch and month": "SELECT * FROM bank_core.branch_month LIMIT 1",
}
ALLOWED = {
    "tariq_teller": {"read encrypted personal data", "read customers (no names)", "read transactions", "book a transaction"},
    "fatma_finance": {"read transactions", "read held transactions"},
    "amal_analyst": {"read totals by branch and month"},
    "pola_privacy": {"read encrypted personal data", "erase a person"},
}


def set_up(my) -> dict[str, str]:
    """Create the roles and one account per person; returns the passwords, which are new every time and never stored."""
    run_script(my, SQL / "mysql" / "03_access.sql")
    passwords = {}
    with my.cursor() as cur:
        for person, role in PEOPLE.items():
            passwords[person] = secrets.token_urlsafe(18)
            cur.execute(f"DROP USER IF EXISTS '{person}'@'%'".replace("%", "%%"), ())
            cur.execute(f"CREATE USER '{person}'@'%%' IDENTIFIED BY %s", (passwords[person],))
            cur.execute(f"GRANT {role} TO '{person}'@'%'")
            cur.execute(f"SET DEFAULT ROLE {role} TO '{person}'@'%'")
    return passwords


def can(conn, statement: str) -> bool:
    try:
        with conn.cursor() as cur:
            cur.execute(statement)
            cur.fetchall()
        return True
    except pymysql.MySQLError as e:
        if e.args[0] in DENIED:
            return False
        raise


def matrix(passwords: dict[str, str]) -> dict[str, dict[str, bool]]:
    result = {}
    for person, password in passwords.items():
        conn = mysql(person, password)
        try:
            result[person] = {action: can(conn, sql) for action, sql in ACTIONS.items()}
        finally:
            conn.close()
    return result


def who_can_read(my, database: str, table: str) -> dict[str, set[str]]:
    """Every account and role that can read a table, by any route: global, database, table or column grant, or a role."""
    routes: dict[str, set[str]] = {}
    with my.cursor() as cur:
        for route, sql, args in (
            ("everything (*.*)", "SELECT GRANTEE FROM information_schema.USER_PRIVILEGES WHERE PRIVILEGE_TYPE = 'SELECT'", ()),
            ("whole database", "SELECT GRANTEE FROM information_schema.SCHEMA_PRIVILEGES WHERE PRIVILEGE_TYPE = 'SELECT' AND %s LIKE TABLE_SCHEMA", (database,)),
            ("table", "SELECT GRANTEE FROM information_schema.TABLE_PRIVILEGES WHERE PRIVILEGE_TYPE = 'SELECT' AND TABLE_SCHEMA = %s AND TABLE_NAME = %s", (database, table)),
            ("column", "SELECT GRANTEE FROM information_schema.COLUMN_PRIVILEGES WHERE PRIVILEGE_TYPE = 'SELECT' AND TABLE_SCHEMA = %s AND TABLE_NAME = %s", (database, table)),
        ):
            cur.execute(sql, args)
            for (grantee,) in cur.fetchall():
                routes.setdefault(grantee.split("@")[0].strip("'"), set()).add(route)
        cur.execute("SELECT FROM_USER, TO_USER FROM mysql.role_edges")
        edges = [tuple(x.decode() if isinstance(x, bytes) else x for x in r) for r in cur.fetchall()]
    grew = True
    while grew:                       # a role can be granted to another role
        grew = False
        for role, member in edges:
            for route in list(routes.get(role, ())):
                via = route if route.startswith("role ") else f"role {role}: {route}"
                if via not in routes.setdefault(member, set()):
                    routes[member].add(via)
                    grew = True
    return {k: v for k, v in routes.items() if not k.startswith("mysql.")}
