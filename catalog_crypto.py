import base64
import binascii
import json
import os
from functools import lru_cache

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

_VERSION = b"\x01"
_NONCE_SIZE = 12


class CatalogEncryptionError(RuntimeError):
    pass


@lru_cache(maxsize=1)
def catalog_cipher():
    try:
        key = base64.b64decode(os.environ.get("PRODUCT_ENCRYPTION_KEY", ""), altchars=b"-_", validate=True)
    except (binascii.Error, ValueError):
        key = b""
    if len(key) != 32:
        raise CatalogEncryptionError("PRODUCT_ENCRYPTION_KEY must contain a base64-encoded 32-byte key.")
    return AESGCM(key)


def _aad(product_id: int, field: bytes) -> bytes:
    return b"greed/catalog/" + _VERSION + b"/" + str(product_id).encode("ascii") + b"/" + field


def encrypt(product_id: int, field: bytes, value: bytes) -> bytes:
    nonce = os.urandom(_NONCE_SIZE)
    return _VERSION + nonce + catalog_cipher().encrypt(nonce, value, _aad(product_id, field))


def decrypt(product_id: int, field: bytes, value: bytes) -> bytes:
    if not value.startswith(_VERSION) or len(value) < 1 + _NONCE_SIZE + 16:
        raise CatalogEncryptionError("Encrypted storage authentication failed.")
    nonce_end = 1 + _NONCE_SIZE
    try:
        return catalog_cipher().decrypt(value[1:nonce_end], value[nonce_end:], _aad(product_id, field))
    except InvalidTag:
        raise CatalogEncryptionError("Encrypted storage authentication failed.") from None


def encrypt_details(product_id: int, details: dict) -> bytes:
    data = json.dumps(details, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return encrypt(product_id, b"details", data)


def decrypt_details(product_id: int, encrypted_details: bytes) -> dict:
    return json.loads(decrypt(product_id, b"details", encrypted_details))
