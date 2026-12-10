"""Database-backed sign-in challenges, shared by every provider.

* A challenge is created for every sign-in request, so rate limits and attempt
  limits apply the same way to authenticator-app (TOTP), e-mail and SMS sign-in.
* Delivered codes: 6 digits from ``secrets``; only an HMAC-SHA256 keyed with
  PRISM_SECRET_KEY over (phone, created_at, code) is stored. Codes are never logged.
* Single use; expiry after PRISM_OTP_TTL_MINUTES.
* At most PRISM_OTP_MAX_ATTEMPTS verification attempts per challenge (then locked).
* Resend cooldown and an hourly cap per phone number, plus an hourly cap per client IP.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from core.config import Settings, load_settings
from database.models import AuthOtpChallenge, User

METHOD_CODE = "code"
METHOD_TOTP = "totp"


class OtpRateLimited(RuntimeError):
    def __init__(self, message: str, retry_after: int):
        super().__init__(message)
        self.retry_after = retry_after


class OtpLocked(RuntimeError):
    pass


def _digest(phone: str, created_at: datetime, otp: str, settings: Settings) -> str:
    key = (settings.secret_key or "").encode()
    return hmac.new(key, f"{phone}|{created_at.isoformat()}|{otp}".encode(), hashlib.sha256).hexdigest()


def _check_rate_limits(db: Session, phone_e164: str, client_ip: str | None, s: Settings, now: datetime):
    hour_ago = now - timedelta(hours=1)
    recent = (db.query(AuthOtpChallenge)
              .filter(AuthOtpChallenge.phone_e164 == phone_e164, AuthOtpChallenge.created_at >= hour_ago)
              .order_by(AuthOtpChallenge.created_at.desc()).all())
    if recent:
        elapsed = (now - recent[0].created_at).total_seconds()
        if elapsed < s.otp_resend_cooldown_seconds:
            raise OtpRateLimited("Please wait before requesting another code",
                                 int(s.otp_resend_cooldown_seconds - elapsed) + 1)
    if len(recent) >= s.otp_max_per_hour:
        raise OtpRateLimited("Too many codes requested for this number; try again later", 3600)
    if client_ip:
        from_ip = (db.query(AuthOtpChallenge)
                   .filter(AuthOtpChallenge.client_ip == client_ip, AuthOtpChallenge.created_at >= hour_ago).count())
        if from_ip >= s.otp_max_per_ip_per_hour:
            raise OtpRateLimited("Too many sign-in requests from this network; try again later", 3600)
    return recent


def generate_otp(db: Session, phone_e164: str, role: str, settings: Settings | None = None,
                 now: datetime | None = None, *, method: str = METHOD_CODE, destination: str | None = None,
                 client_ip: str | None = None) -> tuple[str | None, AuthOtpChallenge]:
    """Open a challenge. Returns the code to deliver (None for TOTP) and the challenge row."""
    s = settings or load_settings()
    now = now or datetime.utcnow()
    recent = _check_rate_limits(db, phone_e164, client_ip, s, now)
    for old in recent:  # an older unconsumed challenge is superseded
        if old.consumed_at is None:
            old.consumed_at = now
    otp = str(secrets.randbelow(900000) + 100000) if method == METHOD_CODE else None
    challenge = AuthOtpChallenge(phone_e164=phone_e164, role=role, created_at=now, method=method,
                                 destination=destination, client_ip=client_ip,
                                 expires_at=now + timedelta(minutes=s.otp_ttl_minutes),
                                 otp_hash=_digest(phone_e164, now, otp, s) if otp else None, attempts=0)
    db.add(challenge)
    db.flush()
    return otp, challenge


def open_challenge(db: Session, phone_e164: str, role: str):
    return (db.query(AuthOtpChallenge)
            .filter(AuthOtpChallenge.phone_e164 == phone_e164, AuthOtpChallenge.role == role,
                    AuthOtpChallenge.consumed_at.is_(None))
            .order_by(AuthOtpChallenge.created_at.desc()).with_for_update().first())


def verify_otp(db: Session, phone_e164: str, entered_otp: str, role: str,
               settings: Settings | None = None, now: datetime | None = None,
               challenge: AuthOtpChallenge | None = None) -> bool:
    """Count an attempt and check the code. The caller commits (also on failure)."""
    s = settings or load_settings()
    explicit_now = now
    now = now or datetime.utcnow()
    challenge = challenge or open_challenge(db, phone_e164, role)
    if challenge is None or now > challenge.expires_at:
        return False
    if challenge.attempts >= s.otp_max_attempts:
        raise OtpLocked("Too many incorrect attempts; request a new code")
    challenge.attempts += 1
    if challenge.method == METHOD_TOTP:
        from auth.totp import verify_user_code
        user = db.query(User).filter(User.phone == phone_e164).with_for_update().first()
        ok = verify_user_code(user, entered_otp, s, explicit_now)
    else:
        ok = isinstance(entered_otp, str) and challenge.otp_hash is not None and hmac.compare_digest(
            challenge.otp_hash, _digest(phone_e164, challenge.created_at, entered_otp, s))
    if ok:
        challenge.consumed_at = now
    db.flush()
    return ok
