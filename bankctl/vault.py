"""Encrypt personal data in the application, so the database never sees the key.

- AES-256-GCM with a fresh nonce for every value: equal values do not look equal.
- The customer number and the field name are authenticated with each value: a ciphertext copied to another customer,
  or to another field, does not decrypt.
- A keyed hash (HMAC-SHA256) of the e-mail address allows an exact lookup without decrypting the table.
"""
from __future__ import annotations

import hashlib
import hmac
import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.hashes import SHA256

FIELDS = ("full_name", "email", "tax_ref", "birth_date")


class Vault:
    def __init__(self, master_key: bytes):
        if len(master_key) != 32:
            raise ValueError("the master key must be 32 bytes")
        self._aead = AESGCM(self._derive(master_key, b"encrypt"))
        self._index_key = self._derive(master_key, b"email-index")

    @staticmethod
    def _derive(key: bytes, purpose: bytes) -> bytes:
        return HKDF(algorithm=SHA256(), length=32, salt=None, info=b"bank-data-controls/" + purpose).derive(key)

    @classmethod
    def from_env(cls) -> "Vault":
        value = os.environ.get("BANK_DATA_KEY")
        if not value:
            raise SystemExit("BANK_DATA_KEY is not set (64 hex characters); see README, 'Run it'")
        return cls(bytes.fromhex(value))

    @staticmethod
    def _context(customer_id: int, field: str) -> bytes:
        if field not in FIELDS:
            raise ValueError(f"unknown field {field!r}")
        return f"{customer_id}|{field}".encode()

    def encrypt(self, customer_id: int, field: str, value: str) -> bytes:
        nonce = os.urandom(12)
        return nonce + self._aead.encrypt(nonce, value.encode("utf-8"), self._context(customer_id, field))

    def decrypt(self, customer_id: int, field: str, blob: bytes) -> str:
        return self._aead.decrypt(blob[:12], blob[12:], self._context(customer_id, field)).decode("utf-8")

    def email_index(self, email: str) -> bytes:
        return hmac.new(self._index_key, email.strip().lower().encode("utf-8"), hashlib.sha256).digest()
