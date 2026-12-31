import os

import pymysql
import pytest

from bankctl.pipeline import CHECKS
from bankctl.reconcile import MYSQL, POSTGRES, differences, reconcile, totals
from bankctl.vault import UnknownKey, Vault, rotate


@pytest.mark.parametrize("check, precision, recall", [
    ("negative_amount", 1.0, 1.0), ("orphan_account", 1.0, 1.0), ("bad_birth_date", 1.0, 1.0),
    ("swapped_date", 0.95, 0.95), ("duplicate", 0.90, 0.95), ("scale", 0.70, 0.80)])
def test_each_check_is_good_enough(bank, check, precision, recall):
    assert bank.score[check]["precision"] >= precision
    assert bank.score[check]["recall"] >= recall


def test_the_simple_date_rule_would_accuse_honest_rows(bank):
    assert bank.score["odd_date_naive"]["precision"] < 0.5 < bank.score["swapped_date"]["precision"]


def test_every_row_of_the_file_is_loaded_or_held_never_both(bank):
    both = bank.one("SELECT COUNT(*) FROM bank_core.txn JOIN bank_core.held USING (transaction_id)")[0]
    neither = bank.one("""SELECT COUNT(*) FROM bank_staging.txn s LEFT JOIN bank_core.txn t USING (transaction_id)
                          LEFT JOIN bank_core.held h USING (transaction_id)
                          WHERE t.transaction_id IS NULL AND h.transaction_id IS NULL""")[0]
    assert (both, neither) == (0, 0)


@pytest.mark.parametrize("change, code", [
    ("amount = -5", 3819), ("value_date = '2030-01-01'", 3819), ("account_no = 'AC00000000'", 1452)])
def test_core_refuses_bad_rows_by_itself(bank, change, code):
    some = bank.one("SELECT MIN(transaction_id) FROM bank_core.txn")[0]
    with pytest.raises(pymysql.MySQLError) as e:
        bank.run(f"UPDATE bank_core.txn SET {change} WHERE transaction_id = {some}")
    assert e.value.args[0] == code


def test_the_books_reconcile(bank):
    report = reconcile(bank.my, bank.pg)
    assert report["ok"], report
    assert report["groups that differ"] == 0 and report["rows unexplained"] == 0


def test_one_cent_is_enough_to_fail(bank):
    row = bank.one("SELECT MIN(transaction_id) FROM dw.fact_transaction", conn=bank.pg)[0]
    try:
        bank.run(f"UPDATE dw.fact_transaction SET amount = amount + 0.01 WHERE transaction_id = {row}", conn=bank.pg)
        assert len(differences(totals(bank.my, MYSQL), totals(bank.pg, POSTGRES))) == 1
        assert not reconcile(bank.my, bank.pg)["ok"]
    finally:
        bank.run(f"UPDATE dw.fact_transaction SET amount = amount - 0.01 WHERE transaction_id = {row}", conn=bank.pg)
    assert reconcile(bank.my, bank.pg)["ok"]


def test_no_readable_personal_data_is_left_anywhere(bank):
    """Search every text and binary column of both databases for an e-mail address."""
    with bank.my.cursor() as cur:
        cur.execute("""SELECT TABLE_SCHEMA, TABLE_NAME, COLUMN_NAME FROM information_schema.COLUMNS
                       WHERE TABLE_SCHEMA LIKE 'bank%' AND DATA_TYPE IN ('varchar', 'char', 'text', 'varbinary', 'binary')""")
        columns = cur.fetchall()
    assert any(c[1] == "customer_pii" for c in columns)
    for schema, table, column in columns:
        assert bank.one(f"SELECT COUNT(*) FROM {schema}.{table} WHERE LOCATE('@example', {column}) > 0")[0] == 0, (table, column)
    with bank.pg.cursor() as cur:
        cur.execute("SELECT table_name, column_name FROM information_schema.columns WHERE table_schema = 'dw' AND data_type = 'text'")
        for table, column in cur.fetchall():
            assert bank.one(f"SELECT COUNT(*) FROM dw.{table} WHERE strpos({column}, '@example') > 0", conn=bank.pg)[0] == 0


def test_a_person_can_be_found_and_erased_without_touching_the_books(bank):
    before = totals(bank.my, MYSQL)
    customer, blob = bank.one("SELECT customer_id, email FROM bank_vault.customer_pii ORDER BY customer_id LIMIT 1")
    email = bank.vault.decrypt(customer, "email", blob)
    find = "SELECT customer_id FROM bank_vault.customer_pii WHERE email_index = %s"
    assert bank.one(find, (bank.vault.email_index(email.upper()),)) == (customer,)
    bank.my.begin()
    try:
        bank.run("DELETE FROM bank_vault.customer_pii WHERE customer_id = %s", (customer,))
        assert bank.one(find, (bank.vault.email_index(email),)) is None
        assert totals(bank.my, MYSQL) == before
    finally:
        bank.my.rollback()


def test_the_key_can_be_replaced_even_with_an_interruption(bank):
    """Stop halfway, look people up with half of them on each key, finish, and then the old key opens nothing."""
    everyone = "SELECT customer_id, email FROM bank_vault.customer_pii ORDER BY customer_id"
    old = bank.vault

    def emails(vault):
        with bank.my.cursor() as cur:
            cur.execute(everyone)
            return {c: vault.decrypt(c, "email", b) for c, b in cur.fetchall()}

    before, new_key = emails(old), os.urandom(32)
    both = Vault(new_key, (bank.key,))
    assert rotate(bank.my, both, stop_after=1_000) == 1_000
    assert emails(both) == before
    find = "SELECT customer_id FROM bank_vault.customer_pii WHERE email_index IN (%s, %s)"
    for customer in (min(before), max(before)):        # the first is on the new key, the last still on the old one
        assert bank.one(find, tuple(both.email_indexes(before[customer]))) == (customer,)
    assert rotate(bank.my, both) == len(before) - 1_000
    assert rotate(bank.my, both) == 0
    bank.vault, bank.key = Vault(new_key), new_key     # the old key is gone from here on
    assert emails(bank.vault) == before
    with pytest.raises(UnknownKey):
        emails(old)


def test_the_exceptions_file_tells_the_same_story_as_the_scores(bank):
    count = lambda error, outcome: sum(r["error"] == error and r["outcome"] == outcome for r in bank.exceptions)
    for check, r in bank.score.items():
        if check in ("bad_birth_date", "odd_date_naive") or check.startswith("(none)"):
            continue
        assert count(check, "found") == r["correct"] and count(check, "missed") == r["planted"] - r["correct"]
        assert count(check, "false alarm") == r["flagged"] - r["correct"]
    assert count("wrong_account", "found") == 0


def test_what_the_exceptions_file_says_happened_did_happen(bank):
    held, corrected = (
        {r[0] for r in rows(bank.my, sql)} for sql in
        ("SELECT transaction_id FROM bank_core.held", "SELECT transaction_id FROM bank_core.txn WHERE corrected_by IS NOT NULL"))
    for r in bank.exceptions:
        i = r["transaction_id"]
        assert r["what_happened"] == ("held" if i in held else "corrected" if i in corrected else "loaded unchanged")


def rows(conn, sql):
    with conn.cursor() as cur:
        cur.execute(sql)
        return cur.fetchall()


def test_every_check_has_run(bank):
    assert set(CHECKS) <= set(bank.found)


def test_the_tidy_looking_cast_that_finds_nothing(bank):
    """Why a warning stops the run: this expression is NULL for a perfectly good date (seen on MySQL 8.4.13)."""
    bank.run("CREATE TEMPORARY TABLE bank_staging.one_date (d VARCHAR(10))")
    bank.run("INSERT INTO bank_staging.one_date VALUES ('1980-01-31')")
    tidy, plain = bank.one("SELECT CAST(NULLIF(d, '') AS DATE), CAST(d AS DATE) FROM bank_staging.one_date")
    assert tidy is None and str(plain) == "1980-01-31"
