import hashlib
from html import unescape


def normalize_tron_address(value: str) -> str:
    """Remove surrounding whitespace, including HTML-encoded spaces from copied text."""
    return unescape(value).strip()


def valid_tron_address(address: str) -> bool:
    """Check a Base58Check TRON address before showing it to customers."""
    if len(address) != 34 or not address.startswith("T"):
        return False
    alphabet = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
    number = 0
    for char in address:
        digit = alphabet.find(char)
        if digit < 0:
            return False
        number = number * 58 + digit
    decoded = number.to_bytes(25, "big")
    payload = decoded[:-4]
    checksum = hashlib.sha256(hashlib.sha256(payload).digest()).digest()[:4]
    return payload[0] == 0x41 and checksum == decoded[-4:]


def telegram_html_escape(string: str):
    return string.replace("<", "&lt;") \
        .replace(">", "&gt;") \
        .replace("&", "&amp;") \
        .replace('"', "&quot;")
