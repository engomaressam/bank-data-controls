import os

import pytest
from cryptography.exceptions import InvalidTag

from bankctl.vault import UnknownKey, Vault

KEY = os.urandom(32)


def test_a_value_comes_back():
    v = Vault(KEY)
    assert v.decrypt(1, "email", v.encrypt(1, "email", "mona@example.com")) == "mona@example.com"


def test_equal_values_do_not_look_equal():
    v = Vault(KEY)
    assert v.encrypt(1, "email", "x@example.com") != v.encrypt(1, "email", "x@example.com")


def test_another_key_opens_nothing():
    blob = Vault(KEY).encrypt(1, "email", "x@example.com")
    with pytest.raises(UnknownKey):
        Vault(os.urandom(32)).decrypt(1, "email", blob)


def test_a_forged_key_name_opens_nothing():
    blob, other = Vault(KEY).encrypt(1, "email", "x@example.com"), Vault(os.urandom(32))
    with pytest.raises(InvalidTag):
        other.decrypt(1, "email", other.key_name + blob[4:])


def test_old_and_new_key_work_side_by_side():
    old, new_key = Vault(KEY), os.urandom(32)
    both = Vault(new_key, (KEY,))
    assert both.decrypt(1, "email", old.encrypt(1, "email", "x@example.com")) == "x@example.com"
    assert Vault(new_key).decrypt(1, "email", both.encrypt(1, "email", "x@example.com")) == "x@example.com"
    assert both.email_indexes("x@example.com") == [Vault(new_key).email_index("x@example.com"), old.email_index("x@example.com")]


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
