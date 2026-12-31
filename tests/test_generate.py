import csv
import filecmp
from collections import Counter

from bankctl.generate import N_TRANSACTIONS, PLANTED, generate

SMALL = dict(n_customers=300, n_transactions=5_000, planted={k: 10 for k in PLANTED})


def rows(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def test_the_same_seed_gives_the_same_files(tmp_path, monkeypatch):
    for name in ("a", "b"):
        generate(tmp_path / name, **SMALL)
    generate(tmp_path / "c", seed=1, **SMALL)
    assert filecmp.cmp(tmp_path / "a/txn.csv", tmp_path / "b/txn.csv", shallow=False)
    assert filecmp.cmp(tmp_path / "a/customer.csv", tmp_path / "b/customer.csv", shallow=False)
    assert not filecmp.cmp(tmp_path / "a/txn.csv", tmp_path / "c/txn.csv", shallow=False)


def test_every_planted_error_is_on_the_list_once(data):
    planted = rows(data / "planted_errors.csv")
    assert Counter(r["error"] for r in planted) == PLANTED
    on_transactions = [r["record_id"] for r in planted if r["error"] != "bad_birth_date"]
    assert len(on_transactions) == len(set(on_transactions))
    assert len(rows(data / "txn.csv")) == N_TRANSACTIONS


def test_the_errors_are_really_in_the_files(data):
    txn = {r["transaction_id"]: r for r in rows(data / "txn.csv")}
    accounts = {r["account_no"] for r in rows(data / "account.csv")}
    for r in rows(data / "planted_errors.csv"):
        if r["error"] == "negative_amount":
            assert float(txn[r["record_id"]]["amount"]) < 0
        elif r["error"] == "orphan_account":
            assert txn[r["record_id"]]["account_no"] not in accounts
        elif r["error"] == "wrong_account":
            assert txn[r["record_id"]]["account_no"] in accounts
