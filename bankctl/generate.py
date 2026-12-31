"""Generate a year of bank data and plant known errors in it.

Every planted error is written to planted_errors.csv, so each check can be scored on what it really catches.
Everything is synthetic and seeded: the same seed gives the same files, byte for byte.
"""
from __future__ import annotations

import csv
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np

SEED = 2026
N_CUSTOMERS = 5_000
N_TRANSACTIONS = 200_000
YEAR = 2025
PLANTED = {
    "swapped_date": 300,     # day and month typed the wrong way round
    "negative_amount": 200,  # a withdrawal stored with a minus sign
    "duplicate": 250,        # the same transaction sent twice, seconds apart
    "scale": 120,            # the decimal point lost: 45.50 became 4550.00
    "orphan_account": 150,   # a mistyped account number that does not exist
    "wrong_account": 40,     # another customer's account number: valid, and wrong
    "bad_birth_date": 50,    # empty or impossible
}
LEGIT_BACKDATED = 400        # real corrections, valued 20 to 90 days back: they look like errors and are not
LEGIT_REPEATS = 120          # real customers who withdraw the same amount twice within minutes

FIRST = "Adam Alia Amir Anna Bilal Carla Dalia David Elena Farid Grace Hana Hugo Ines Jana Karim Laila Leo Lina Maha Marc Mona Nadia Noah Omar Paula Rami Rana Sara Tarek Vera Yara Youssef Zain".split()
LAST = "Abbott Adler Amari Baker Barros Castro Costa Darwish Diaz Farah Fischer Garcia Haddad Hassan Ito Jansen Khalil Lopez Mansour Meyer Nasser Novak Okafor Petrov Quinn Rossi Saleh Santos Silva Tanaka Weber Young Zaki".split()
COUNTRIES = ["Egypt", "Jordan", "Morocco", "Tunisia", "Lebanon"]
CHANNELS = ["Branch", "ATM", "Online", "Transfer"]


def _write(path: Path, header: list[str], rows) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)


def swap_day_month(d: date) -> date:
    return date(d.year, d.day, d.month)


def generate(out: Path, seed: int = SEED, n_customers: int = N_CUSTOMERS, n_transactions: int = N_TRANSACTIONS,
             planted: dict[str, int] | None = None) -> dict[str, int]:
    out.mkdir(parents=True, exist_ok=True)
    planted = dict(PLANTED if planted is None else planted)
    rng = np.random.default_rng(seed)
    errors: list[tuple[str, int]] = []

    branches = [(f"BR{i:03d}", f"Branch {i:03d}", COUNTRIES[i % len(COUNTRIES)]) for i in range(1, 26)]

    customers = []
    for i in range(n_customers):
        first, last = FIRST[rng.integers(len(FIRST))], LAST[rng.integers(len(LAST))]
        joined = date(2010, 1, 1) + timedelta(days=int(rng.integers(0, 5400)))
        born = joined - timedelta(days=int(rng.integers(18 * 366, 80 * 365)))
        branch = branches[rng.integers(len(branches))]
        customers.append([100_001 + i, f"{first} {last}", f"{first}.{last}.{i}@example.com".lower(),
                          f"T{rng.integers(10**9, 10**10)}", born.isoformat(), branch[2], branch[0], joined.isoformat()])
    for k, i in enumerate(rng.choice(n_customers, planted["bad_birth_date"], replace=False)):
        customers[i][4] = ["", "1890-01-01", "2031-05-14"][k % 3]
        errors.append(("bad_birth_date", customers[i][0]))

    accounts, numbers = [], set()
    for c in customers:
        for _ in range(1 + int(rng.random() < 0.3)):
            while (no := f"AC{rng.integers(10**7, 10**8)}") in numbers:
                pass
            numbers.add(no)
            accounts.append([no, c[0], ["Savings", "Current", "Business"][rng.choice(3, p=[.5, .4, .1])],
                             c[7], f"{rng.integers(0, 2_000_000) / 100:.2f}"])
    n_acc = len(accounts)
    log_mean = rng.normal(4.6, 0.6, n_acc)     # each account has its own usual amount...
    log_sd = rng.uniform(0.35, 1.0, n_acc)     # ...and its own spread
    weight = rng.gamma(2.0, 1.0, n_acc)

    planned_extra = planted["duplicate"] + LEGIT_REPEATS
    n_base = n_transactions - planned_extra
    seconds = np.sort(rng.integers(0, 365 * 86_400 - 3_600, n_base))
    acc = rng.choice(n_acc, n_base, p=weight / weight.sum())
    cents = np.maximum(100, np.round(np.exp(rng.normal(log_mean[acc], log_sd[acc])) * 100)).astype(np.int64)
    kind = np.where(rng.random(n_base) < 0.52, "Deposit", "Withdrawal")
    channel = rng.choice(CHANNELS, n_base, p=[.2, .35, .3, .15])
    back = rng.choice([0, 1, 2, 3], n_base, p=[.9, .05, .03, .02])
    start = datetime(YEAR, 1, 1)
    # [label, account, posted_at, value_date, type, channel, cents]
    rows = []
    for i in range(n_base):
        posted = start + timedelta(seconds=int(seconds[i]))
        rows.append(["", accounts[acc[i]][0], posted, posted.date() - timedelta(days=int(back[i])), str(kind[i]),
                     str(channel[i]), int(cents[i])])

    order = iter(rng.permutation(n_base))
    late = 0
    while late < LEGIT_BACKDATED:
        r = rows[next(order)]
        r[3] = r[2].date() - timedelta(days=int(rng.integers(20, 91)))
        r[0] = "legit"
        late += 1

    def take(ok) -> list:
        while True:
            r = rows[next(order)]
            if ok(r):
                return r

    known = [a[0] for a in accounts]
    for _ in range(planted["swapped_date"]):
        r = take(lambda r: r[3].year == YEAR and r[3].day <= 12 and r[3].day != r[3].month)
        r[0], r[3] = "swapped_date", swap_day_month(r[3])
    for _ in range(planted["negative_amount"]):
        r = take(lambda r: r[4] == "Withdrawal")
        r[0], r[6] = "negative_amount", -r[6]
    for _ in range(planted["scale"]):
        r = take(lambda r: True)
        r[0], r[6] = "scale", r[6] * 100
    for _ in range(planted["orphan_account"]):
        r = take(lambda r: True)
        while True:
            pos, digit = int(rng.integers(2, 10)), str(rng.integers(0, 10))
            typo = r[1][:pos] + digit + r[1][pos + 1:]
            if typo not in numbers:
                break
        r[0], r[1] = "orphan_account", typo
    for _ in range(planted["wrong_account"]):
        r = take(lambda r: True)
        while (other := known[rng.integers(n_acc)]) == r[1]:
            pass
        r[0], r[1] = "wrong_account", other
    copies = []
    for label, count, low, high in (("duplicate", planted["duplicate"], 1, 46), ("legit", LEGIT_REPEATS, 40, 600)):
        for _ in range(count):
            r = take(lambda r: r[0] == "")
            r[0] = "original"
            copies.append([label, r[1], r[2] + timedelta(seconds=int(rng.integers(low, high))), r[3], r[4], r[5], r[6]])
    rows += copies
    rows.sort(key=lambda r: r[2])

    txns = []
    for i, (label, account, posted, value, typ, chan, c) in enumerate(rows, 1):
        if label in planted:
            errors.append((label, i))
        txns.append([i, account, posted.isoformat(sep=" "), value.isoformat(), typ, chan, f"{c / 100:.2f}"])

    _write(out / "branch.csv", ["branch_code", "branch_name", "country"], branches)
    _write(out / "customer.csv", ["customer_id", "full_name", "email", "tax_ref", "birth_date", "country", "branch_code",
                                  "joined_on"], customers)
    _write(out / "account.csv", ["account_no", "customer_id", "account_type", "opened_on", "opening_balance"], accounts)
    _write(out / "txn.csv", ["transaction_id", "account_no", "posted_at", "value_date", "type", "channel", "amount"], txns)
    _write(out / "planted_errors.csv", ["error", "record_id"], sorted(errors))
    return {"branches": len(branches), "customers": len(customers), "accounts": n_acc, "transactions": len(txns),
            "planted_errors": len(errors)}
