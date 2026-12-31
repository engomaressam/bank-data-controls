"""Encrypt personal data in the application, so the database never sees the key.

- AES-256-GCM with a fresh nonce for every value: equal values do not look equal.
- The customer number and the field name are authenticated with each value: a ciphertext copied to another customer,
  or to another field, does not decrypt.
- A keyed hash (HMAC-SHA256) of the e-mail address allows an exact lookup without decrypting the table.
- Every value starts with the short name of its key, so old and new keys can work side by side while a key is replaced.
"""
from __future__ import annotations

import hashlib
import hmac
import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.hashes import SHA256

FIELDS = ("full_name", "email", "tax_ref", "birth_date")


NAME = 4      # bytes of a value that name its key
NONCE = 12


class Vault:
    """Encrypts with the current key; decrypts with it and with any old key that is still allowed."""

    def __init__(self, master_key: bytes, old_keys: tuple[bytes, ...] = ()):
        if any(len(k) != 32 for k in (master_key, *old_keys)):
            raise ValueError("a master key must be 32 bytes")
        self._aead = {self._derive(k, b"key-name")[:NAME]: AESGCM(self._derive(k, b"encrypt")) for k in (master_key, *old_keys)}
        self.key_name = self._derive(master_key, b"key-name")[:NAME]
        self._index_keys = [self._derive(k, b"email-index") for k in (master_key, *old_keys)]

    @staticmethod
    def _derive(key: bytes, purpose: bytes) -> bytes:
        return HKDF(algorithm=SHA256(), length=32, salt=None, info=b"bank-data-controls/" + purpose).derive(key)

    @classmethod
    def from_env(cls) -> "Vault":
        """BANK_DATA_KEY is the current key. BANK_DATA_KEY_OLD holds the key being replaced, while it is being replaced."""
        value, old = os.environ.get("BANK_DATA_KEY"), os.environ.get("BANK_DATA_KEY_OLD")
        if not value:
            raise SystemExit("BANK_DATA_KEY is not set (64 hex characters); see README, 'Run it'")
        return cls(bytes.fromhex(value), (bytes.fromhex(old),) if old else ())

    @staticmethod
    def _context(customer_id: int, field: str) -> bytes:
        if field not in FIELDS:
            raise ValueError(f"unknown field {field!r}")
        return f"{customer_id}|{field}".encode()

    def encrypt(self, customer_id: int, field: str, value: str) -> bytes:
        nonce = os.urandom(NONCE)
        return self.key_name + nonce + self._aead[self.key_name].encrypt(nonce, value.encode("utf-8"), self._context(customer_id, field))

    def decrypt(self, customer_id: int, field: str, blob: bytes) -> str:
        key = self._aead.get(bytes(blob[:NAME]))
        if key is None:
            raise UnknownKey("this value was encrypted with a key that is not loaded")
        nonce, sealed = blob[NAME:NAME + NONCE], blob[NAME + NONCE:]
        return key.decrypt(nonce, sealed, self._context(customer_id, field)).decode("utf-8")

    def email_index(self, email: str) -> bytes:
        return self.email_indexes(email)[0]

    def email_indexes(self, email: str) -> list[bytes]:
        """The current index first, then the ones made with old keys: search for all of them while a key is being replaced."""
        text = email.strip().lower().encode("utf-8")
        return [hmac.new(k, text, hashlib.sha256).digest() for k in self._index_keys]


class UnknownKey(Exception):
    pass


def rotate(my, vault: Vault, batch: int = 500, stop_after: int | None = None) -> int:
    """Move every value to the current key, a batch at a time. Safe to interrupt: run it again and it goes on with the rest.

    Returns the number of people moved. The old key can be destroyed when a run returns 0.
    """
    moved = 0
    with my.cursor() as cur:
        while stop_after is None or moved < stop_after:
            my.begin()
            cur.execute(f"""SELECT customer_id, {', '.join(FIELDS)} FROM bank_vault.customer_pii
                            WHERE LEFT(email, {NAME}) <> %s ORDER BY customer_id LIMIT %s FOR UPDATE""", (vault.key_name, batch))
            people = cur.fetchall()
            for customer, *blobs in people:
                plain = {f: vault.decrypt(customer, f, b) for f, b in zip(FIELDS, blobs)}
                cur.execute(f"""UPDATE bank_vault.customer_pii SET {', '.join(f + ' = %s' for f in FIELDS)}, email_index = %s
                                WHERE customer_id = %s""",
                            (*(vault.encrypt(customer, f, plain[f]) for f in FIELDS), vault.email_index(plain["email"]), customer))
            my.commit()
            moved += len(people)
            if not people:
                break
    return moved
