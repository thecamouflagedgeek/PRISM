"""Authenticator-app sign-in (RFC 6238 TOTP, 6 digits, 30-second steps) with pyotp.

* Secrets are stored Fernet-encrypted with a key derived from PRISM_SECRET_KEY.
* A code is accepted for the current step and one step either side (clock drift),
  and a step is never accepted twice (replay protection via ``users.totp_last_step``).
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import time
from datetime import datetime

import pyotp
import segno
from cryptography.fernet import Fernet, InvalidToken

from core.config import Settings

STEP_SECONDS = 30
DIGITS = 6
VALID_WINDOW = 1


def _fernet(settings: Settings) -> Fernet:
    if not settings.secret_key:
        raise RuntimeError("PRISM_SECRET_KEY is not configured")
    key = hashlib.sha256(b"prism-totp-v1|" + settings.secret_key.encode()).digest()
    return Fernet(base64.urlsafe_b64encode(key))


def new_secret() -> str:
    return pyotp.random_base32()


def encrypt_secret(secret: str, settings: Settings) -> str:
    return _fernet(settings).encrypt(secret.encode()).decode()


def decrypt_secret(token: str, settings: Settings) -> str:
    try:
        return _fernet(settings).decrypt(token.encode()).decode()
    except InvalidToken as exc:
        raise RuntimeError("TOTP secret cannot be decrypted; was PRISM_SECRET_KEY changed?") from exc


def provisioning_uri(secret: str, account_label: str, settings: Settings) -> str:
    return pyotp.TOTP(secret, digits=DIGITS, interval=STEP_SECONDS).provisioning_uri(
        name=account_label, issuer_name=settings.totp_issuer)


def enrollment_payload(secret: str, account_label: str, settings: Settings) -> dict:
    """What a person needs to add PRISM to an authenticator app: a QR code and the manual key."""
    uri = provisioning_uri(secret, account_label, settings)
    return {"otpauth_uri": uri, "secret": secret,
            "qr_svg_data_uri": segno.make(uri, error="m").svg_data_uri(scale=5, border=2)}


def matching_step(secret: str, code: str, now: float | None = None) -> int | None:
    """Time step the code belongs to (within the drift window), or None."""
    if not (isinstance(code, str) and code.isdigit() and len(code) == DIGITS):
        return None
    totp = pyotp.TOTP(secret, digits=DIGITS, interval=STEP_SECONDS)
    now = time.time() if now is None else now
    current = int(now // STEP_SECONDS)
    found = None
    for step in range(current - VALID_WINDOW, current + VALID_WINDOW + 1):
        if hmac.compare_digest(totp.at(step * STEP_SECONDS), code):
            found = step  # keep looping: constant work regardless of the match position
    return found


def verify_user_code(user, code: str, settings: Settings, now: datetime | None = None) -> bool:
    """Check a code against the user's secret and record the step. Caller commits."""
    if not user or not user.totp_secret_encrypted:
        return False
    timestamp = (now or datetime.utcnow()).timestamp() if now else time.time()
    step = matching_step(decrypt_secret(user.totp_secret_encrypted, settings), code, timestamp)
    if step is None or (user.totp_last_step is not None and step <= user.totp_last_step):
        return False
    user.totp_last_step = step
    if user.totp_confirmed_at is None:
        user.totp_confirmed_at = datetime.utcnow()
    return True
