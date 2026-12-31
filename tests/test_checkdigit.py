import numpy as np
import pytest

from bankctl.checkdigit import SCHEMES, is_valid, luhn_digit, measure, mod97_digits, numbers


@pytest.fixture(scope="module")
def table():
    return {(r["account numbers"], r["typing error"]): r for r in measure(500)}


def test_known_check_digits():
    assert luhn_digit(np.array([7992739871]))[0] == 3                    # the usual textbook example
    assert (np.array([794]) * 100 + mod97_digits(np.array([794])))[0] == 79444      # the example in ISO 7064


@pytest.mark.parametrize("scheme", SCHEMES)
def test_every_issued_number_is_valid_and_unique(scheme):
    issued = numbers(scheme)
    assert is_valid(scheme, issued).all() and len(np.unique(issued)) == len(issued)


@pytest.mark.parametrize("scheme", [s for s in SCHEMES if "+" in s])
def test_a_single_wrong_digit_is_always_refused(table, scheme):
    r = table[scheme, "one digit wrong"]
    assert r["refused while typing"] == r["errors made"] > 0


def test_mod97_also_refuses_every_swap_of_neighbours(table):
    r = table["consecutive + 2 check digits (mod 97)", "two neighbours swapped"]
    assert r["refused while typing"] == r["errors made"] > 0


def test_without_check_digits_consecutive_numbers_are_the_dangerous_ones(table):
    share = lambda s: table[s, "one digit wrong"]["reaches somebody else's account"] / table[s, "one digit wrong"]["errors made"]
    assert share("consecutive, no check digit") > 0.2 > 0.001 > share("random, no check digit")


def test_every_error_is_counted_once(table):
    for r in table.values():
        assert r["errors made"] == r["refused while typing"] + r["no such account"] + r["reaches somebody else's account"]
