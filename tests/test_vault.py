import os

import pytest
from cryptography.exceptions import InvalidTag

from bankctl.vault import Vault

KEY = os.urandom(32)


def test_a_value_comes_back():
    v = Vault(KEY)
    assert v.decrypt(1, "email", v.encrypt(1, "email", "mona@example.com")) == "mona@example.com"


def test_equal_values_do_not_look_equal():
    v = Vault(KEY)
    assert v.encrypt(1, "email", "x@example.com") != v.encrypt(1, "email", "x@example.com")


def test_another_key_opens_nothing():
    blob = Vault(KEY).encrypt(1, "email", "x@example.com")
    with pytest.raises(InvalidTag):
        Vault(os.urandom(32)).decrypt(1, "email", blob)


@pytest.mark.parametrize("customer, field", [(2, "email"), (1, "tax_ref")])
def test_a_ciphertext_cannot_be_moved(customer, field):
    v = Vault(KEY)
    with pytest.raises(InvalidTag):
        v.decrypt(customer, field, v.encrypt(1, "email", "x@example.com"))


def test_a_changed_byte_is_noticed():
    v = Vault(KEY)
    blob = bytearray(v.encrypt(1, "email", "x@example.com"))
    blob[-1] ^= 1
    with pytest.raises(InvalidTag):
        v.decrypt(1, "email", bytes(blob))


def test_the_email_index_needs_the_key_and_ignores_case():
    assert Vault(KEY).email_index(" Mona@Example.com ") == Vault(KEY).email_index("mona@example.com")
    assert Vault(KEY).email_index("mona@example.com") != Vault(os.urandom(32)).email_index("mona@example.com")


def test_a_short_key_is_refused():
    with pytest.raises(ValueError):
        Vault(b"short")
