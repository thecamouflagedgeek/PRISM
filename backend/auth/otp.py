"""Database-backed OTP challenges.

* 6-digit codes from ``secrets``; only a SHA-256 of (phone, created_at, code) is stored.
* Single use; expiry after PRISM_OTP_TTL_MINUTES.
* At most PRISM_OTP_MAX_ATTEMPTS verification attempts per challenge (then locked).
* Resend cooldown and an hourly cap per phone number.
"""
from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from core.config import Settings, load_settings
from database.models import AuthOtpChallenge


class OtpRateLimited(RuntimeError):
    def __init__(self, message: str, retry_after: int):
        super().__init__(message)
        self.retry_after = retry_after


class OtpLocked(RuntimeError):
    pass


def _digest(phone: str, created_at: datetime, otp: str) -> str:
    return hashlib.sha256(f"{phone}|{created_at.isoformat()}|{otp}".encode()).hexdigest()


def generate_otp(db: Session, phone_e164: str, role: str, settings: Settings | None = None,
                 now: datetime | None = None) -> tuple[str, AuthOtpChallenge]:
    s = settings or load_settings()
    now = now or datetime.utcnow()
    recent = (db.query(AuthOtpChallenge)
              .filter(AuthOtpChallenge.phone_e164 == phone_e164,
                      AuthOtpChallenge.created_at >= now - timedelta(hours=1))
              .order_by(AuthOtpChallenge.created_at.desc()).all())
    if recent:
        elapsed = (now - recent[0].created_at).total_seconds()
        if elapsed < s.otp_resend_cooldown_seconds:
            raise OtpRateLimited("Please wait before requesting another code",
                                 int(s.otp_resend_cooldown_seconds - elapsed) + 1)
    if len(recent) >= s.otp_max_per_hour:
        raise OtpRateLimited("Too many codes requested for this number; try again later", 3600)
    for old in recent:  # an older unconsumed challenge is superseded
        if old.consumed_at is None:
            old.consumed_at = now
    otp = str(secrets.randbelow(900000) + 100000)
    challenge = AuthOtpChallenge(phone_e164=phone_e164, role=role, created_at=now,
                                 expires_at=now + timedelta(minutes=s.otp_ttl_minutes),
                                 otp_hash=_digest(phone_e164, now, otp), attempts=0)
    db.add(challenge)
    db.flush()
    return otp, challenge


def verify_otp(db: Session, phone_e164: str, entered_otp: str, role: str,
               settings: Settings | None = None, now: datetime | None = None) -> bool:
    s = settings or load_settings()
    now = now or datetime.utcnow()
    challenge = (db.query(AuthOtpChallenge)
                 .filter(AuthOtpChallenge.phone_e164 == phone_e164, AuthOtpChallenge.role == role,
                         AuthOtpChallenge.consumed_at.is_(None))
                 .order_by(AuthOtpChallenge.created_at.desc()).with_for_update().first())
    if challenge is None or now > challenge.expires_at:
        return False
    if challenge.attempts >= s.otp_max_attempts:
        raise OtpLocked("Too many incorrect attempts; request a new code")
    challenge.attempts += 1
    ok = isinstance(entered_otp, str) and secrets.compare_digest(
        challenge.otp_hash, _digest(phone_e164, challenge.created_at, entered_otp))
    if ok:
        challenge.consumed_at = now
    db.flush()
    return ok
