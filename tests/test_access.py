import pymysql
import pytest

from bankctl import access
from bankctl.db import mysql


@pytest.fixture(scope="module")
def matrix(bank):
    return access.matrix(bank.passwords)


@pytest.mark.parametrize("person", list(access.PEOPLE))
def test_each_person_can_do_exactly_what_the_job_needs(matrix, person):
    assert {action for action, ok in matrix[person].items() if ok} == access.ALLOWED[person]


def test_only_the_expected_accounts_can_read_the_vault(bank):
    readers = access.who_can_read(bank.my, "bank_vault", "customer_pii")
    assert set(readers) == {"root", "r_teller", "tariq_teller", "r_privacy", "pola_privacy"}
    assert readers["tariq_teller"] == {"role r_teller: table"}


def test_a_wide_grant_opens_the_vault_and_the_audit_sees_it(bank):
    """The classic mistake: a report tool gets SELECT on everything, and the vault's own grants still look clean."""
    bank.run("DROP USER IF EXISTS 'report_tool'@'%'")
    bank.run("CREATE USER 'report_tool'@'%%' IDENTIFIED BY %s", ("only-for-this-test",))
    try:
        bank.run("GRANT SELECT ON *.* TO 'report_tool'@'%'")
        on_the_table = bank.one("""SELECT COUNT(*) FROM information_schema.TABLE_PRIVILEGES
                                   WHERE TABLE_NAME = 'customer_pii' AND GRANTEE LIKE '%report_tool%'""")[0]
        assert on_the_table == 0
        with pytest.raises(pymysql.MySQLError):           # there is nothing at table level to take away
            bank.run("REVOKE SELECT ON bank_vault.customer_pii FROM 'report_tool'@'%'")

        conn = mysql("report_tool", "only-for-this-test")
        try:
            assert access.can(conn, access.READ_VAULT)     # so the vault is open...
            stolen = bank.one("SELECT email FROM bank_vault.customer_pii LIMIT 1", conn=conn)[0]
            assert b"@example" not in stolen               # ...but holds nothing readable without the key
        finally:
            conn.close()
        assert access.who_can_read(bank.my, "bank_vault", "customer_pii")["report_tool"] == {"everything (*.*)"}
    finally:
        bank.run("DROP USER 'report_tool'@'%'")


def test_the_analyst_never_sees_a_group_of_fewer_than_five(bank):
    small = bank.one("""SELECT COUNT(*) FROM bank_core.branch_month v JOIN (
          SELECT c.branch_code, DATE_FORMAT(t.value_date, '%Y-%m') AS month, t.type, COUNT(DISTINCT c.customer_id) AS people
          FROM bank_core.txn t JOIN bank_core.account a USING (account_no) JOIN bank_core.customer c USING (customer_id)
          GROUP BY 1, 2, 3) g USING (branch_code, month, type) WHERE g.people < 5""")[0]
    assert small == 0
