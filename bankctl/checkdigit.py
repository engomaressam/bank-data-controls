"""What would a check digit have stopped?  python -m bankctl.checkdigit

A mistyped account number that belongs to somebody else leaves no trace, so no check on the data can find it. The place to
stop it is the entry screen. This measures how well that works: it takes a bank's account numbers, makes every possible typing
error of three kinds on every one of them, and counts where each error ends up. Nothing is sampled.
"""
from __future__ import annotations

from itertools import combinations

import numpy as np

N_ACCOUNTS = 6_500
FIRST = 10_234_567          # banks usually number accounts one after the other
SEED = 2026


def luhn_digit(body: np.ndarray) -> np.ndarray:
    total, rest, double = np.zeros_like(body), body.copy(), True
    while rest.any():
        d = rest % 10
        if double:
            d = np.where(d > 4, d * 2 - 9, d * 2)
        total, rest, double = total + d, rest // 10, not double
    return -total % 10


def mod97_digits(body: np.ndarray) -> np.ndarray:
    """ISO 7064 MOD 97-10, the two check digits of an IBAN."""
    return 98 - body * 100 % 97


SCHEMES = {   # name -> (consecutive?, number of check digits, how to compute them)
    "random, no check digit": (False, 0, None),
    "consecutive, no check digit": (True, 0, None),
    "consecutive + 1 check digit (Luhn)": (True, 1, luhn_digit),
    "consecutive + 2 check digits (mod 97)": (True, 2, mod97_digits),
}


def numbers(scheme: str, n: int = N_ACCOUNTS) -> np.ndarray:
    consecutive, k, digits = SCHEMES[scheme]
    if consecutive:
        body = np.arange(FIRST, FIRST + n, dtype=np.int64)
    else:
        body = np.sort(np.random.default_rng(SEED).choice(90_000_000, n, replace=False).astype(np.int64) + 10_000_000)
    return body * 10**k + digits(body) if k else body


def is_valid(scheme: str, typed: np.ndarray) -> np.ndarray:
    _, k, digits = SCHEMES[scheme]
    return digits(typed // 10**k) == typed % 10**k if k else np.ones(typed.shape, dtype=bool)


def _digit(number: np.ndarray, place: int) -> np.ndarray:
    return number // 10**place % 10


def one_wrong(number: np.ndarray, width: int):
    for p in range(width):
        for step in range(1, 10):
            old = _digit(number, p)
            yield number + ((old + step) % 10 - old) * 10**p


def neighbours_swapped(number: np.ndarray, width: int):
    for p in range(width - 1):
        low, high = _digit(number, p), _digit(number, p + 1)
        differ = low != high        # swapping two equal digits is not an error
        yield (number + (high - low) * 10**p + (low - high) * 10**(p + 1))[differ]


def two_wrong(number: np.ndarray, width: int):
    for p, q in combinations(range(width), 2):
        for step_p in range(1, 10):
            old = _digit(number, p)
            half = number + ((old + step_p) % 10 - old) * 10**p
            for step_q in range(1, 10):
                old_q = _digit(number, q)
                yield half + ((old_q + step_q) % 10 - old_q) * 10**q


ERRORS = {"one digit wrong": one_wrong, "two neighbours swapped": neighbours_swapped, "two digits wrong": two_wrong}


def measure(n: int = N_ACCOUNTS) -> list[dict]:
    table = []
    for scheme, (_, k, _) in SCHEMES.items():
        real = numbers(scheme, n)
        for error, make in ERRORS.items():
            made = refused = somebody = 0
            for typed in make(real, 8 + k):
                ok = is_valid(scheme, typed)
                at = np.minimum(np.searchsorted(real, typed), n - 1)
                made += typed.size
                refused += int((~ok).sum())
                somebody += int((ok & (real[at] == typed)).sum())
            table.append({"account numbers": scheme, "typing error": error, "errors made": made,
                          "refused while typing": refused, "no such account": made - refused - somebody,
                          "reaches somebody else's account": somebody, "share that reaches somebody else": f"{somebody / made:.4%}"})
    return table


if __name__ == "__main__":
    from .__main__ import RESULTS, write_csv
    rows = measure()
    write_csv(RESULTS / "check_digit.csv", rows)
    for r in rows:
        print(*r.values(), sep=" | ")
