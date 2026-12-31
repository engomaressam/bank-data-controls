"""Connections and small helpers. Addresses and passwords come from the environment."""
from __future__ import annotations

import os
import re
from pathlib import Path

import psycopg
import pymysql

SQL = Path(__file__).resolve().parents[1] / "sql"


def mysql(user: str | None = None, password: str | None = None):
    return pymysql.connect(
        host=os.environ.get("MYSQL_HOST", "127.0.0.1"), port=int(os.environ.get("MYSQL_PORT", "3306")),
        user=user or "root", password=os.environ["MYSQL_ROOT_PASSWORD"] if password is None else password,
        charset="utf8mb4", autocommit=True)


def postgres():
    return psycopg.connect(
        host=os.environ.get("PGHOST", "127.0.0.1"), port=int(os.environ.get("PGPORT", "5432")),
        user=os.environ.get("PGUSER", "postgres"), password=os.environ["PGPASSWORD"],
        dbname=os.environ.get("PGDATABASE", "postgres"), autocommit=True)


def statements(path: Path) -> list[str]:
    """The statements of a script. Comments go first; no script here has a semicolon inside a string."""
    text = re.sub(r"--[^\n]*", "", path.read_text(encoding="utf-8"))
    found = [s.strip() for s in text.split(";") if s.strip()]
    for s in found:
        if s.count("'") % 2:
            raise ValueError(f"{path.name}: a semicolon inside a string near {s[-60:]!r}")
    return found


def run_script(conn, path: Path) -> None:
    with conn.cursor() as cur:
        for s in statements(path):
            cur.execute(s)
