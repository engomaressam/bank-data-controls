import os

import pytest

from bankctl import access
from bankctl.generate import generate
from bankctl.pipeline import exceptions, load_core, load_warehouse, run_checks, score, stage
from bankctl.vault import Vault


@pytest.fixture(scope="session")
def data(tmp_path_factory):
    folder = tmp_path_factory.mktemp("data")
    generate(folder)
    return folder


class Bank:
    """The whole pipeline, run once for all database tests."""

    def __init__(self, data):
        from bankctl.db import mysql, postgres
        self.my, self.pg = mysql(), postgres()
        self.key = os.urandom(32)
        self.vault = Vault(self.key)
        stage(self.my, data)
        self.found = run_checks(self.my)
        self.score = {r["check"]: r for r in score(self.found, data)}
        self.exceptions = exceptions(self.my, self.found, data)
        load_core(self.my, self.vault)
        load_warehouse(self.my, self.pg)
        self.passwords = access.set_up(self.my)

    def one(self, sql, args=None, conn=None):
        with (conn or self.my).cursor() as cur:
            cur.execute(sql, args)
            return cur.fetchone()

    def run(self, sql, args=None, conn=None):
        with (conn or self.my).cursor() as cur:
            cur.execute(sql, args)


@pytest.fixture(scope="session")
def bank(data):
    if "MYSQL_ROOT_PASSWORD" not in os.environ or "PGPASSWORD" not in os.environ:
        pytest.skip("needs MySQL and PostgreSQL; see README, 'Run it'")
    return Bank(data)
