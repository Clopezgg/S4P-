"""RFC 6238 TOTP with encrypted-at-rest secrets and replay protection."""

import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings

_STEP_SECONDS = 30
_DIGITS = 6


def _fernet() -> Fernet:
    key = hashlib.sha256(get_settings().secret_key.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(key))


def new_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def encrypt_secret(secret: str) -> str:
    return _fernet().encrypt(secret.encode("ascii")).decode("ascii")


def decrypt_secret(encrypted: str) -> str:
    try:
        return _fernet().decrypt(encrypted.encode("ascii")).decode("ascii")
    except InvalidToken as exc:
        raise ValueError("No se pudo descifrar el segundo factor") from exc


def provisioning_uri(*, secret: str, account: str) -> str:
    issuer = "S4P Enterprise"
    label = quote(f"{issuer}:{account}", safe="")
    return f"otpauth://totp/{label}?secret={secret}&issuer={quote(issuer, safe='')}&algorithm=SHA1&digits={_DIGITS}&period={_STEP_SECONDS}"


def _counter(now: int | None = None) -> int:
    return (int(time.time()) if now is None else now) // _STEP_SECONDS


def code_for(secret: str, counter: int) -> str:
    padded = secret + "=" * ((8 - len(secret) % 8) % 8)
    key = base64.b32decode(padded, casefold=True)
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    value = (struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF) % (10**_DIGITS)
    return str(value).zfill(_DIGITS)


def verify_code(
    secret: str,
    code: str,
    *,
    last_counter: int | None = None,
    now: int | None = None,
) -> int | None:
    if len(code) != _DIGITS or not code.isdigit():
        return None
    current = _counter(now)
    for candidate in (current - 1, current, current + 1):
        if last_counter is not None and candidate <= last_counter:
            continue
        if hmac.compare_digest(code_for(secret, candidate), code):
            return candidate
    return None
