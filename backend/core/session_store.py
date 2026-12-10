"""Server-side sessions persisted in PostgreSQL (prism.auth_sessions).

The opaque bearer token is returned to the client once; only its SHA-256 is
stored, so sessions survive restarts and work with several worker processes.
Each process also caches the ``Session`` object so that transient data the
legacy ``/assess`` route keeps on it continues to work; authorisation is
always re-checked against the database row on every lookup.
"""
from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta

from core.config import load_settings

TTL_MINUTES = load_settings().session_ttl_minutes
_cache: dict = {}


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class Session:
    def __init__(self, session_id: str, borrower_id: str, user_id=None, application_id=None,
                 role: str = "borrower", created_at=None, expires_at=None):
        self.session_id = session_id
        self.borrower_id = borrower_id
        self.phone_number = borrower_id
        self.user_id = user_id
        self.application_id = application_id
        self.role = role
        self.is_authenticated = True
        self.created_at = created_at or datetime.utcnow()
        self.expires_at = expires_at or self.created_at + timedelta(minutes=TTL_MINUTES)
        # Transient, process-local data (never authoritative).
        self.consent_bank = self.consent_salary = self.consent_utility = self.consent_dpdpa = False
        self.bank_features = self.salary_features = self.utility_features = None
        self.result = None

    def expired(self):
        return datetime.utcnow() > self.expires_at


def _db():
    from database.db import SessionLocal
    return SessionLocal()


def create_session(borrower_id: str, user_id: int = None, application_id: int = None, role: str = "borrower"):
    from database.models import AuthSession
    token = secrets.token_urlsafe(32)
    now = datetime.utcnow()
    session = Session(token, borrower_id, user_id, application_id, role, now, now + timedelta(minutes=TTL_MINUTES))
    db = _db()
    try:
        db.add(AuthSession(token_sha256=_digest(token), phone_e164=borrower_id, role=role, user_id=user_id,
                           application_id=application_id, created_at=now, expires_at=session.expires_at))
        db.commit()
    finally:
        db.close()
    _cache[token] = session
    return session


def get_session(session_id):
    if not session_id or not isinstance(session_id, str):
        return None
    from database.models import AuthSession
    db = _db()
    try:
        row = db.get(AuthSession, _digest(session_id))
    finally:
        db.close()
    if row is None or row.revoked_at is not None or datetime.utcnow() > row.expires_at:
        _cache.pop(session_id, None)
        return None
    cached = _cache.get(session_id)
    if cached is not None and cached.user_id == row.user_id and cached.application_id == row.application_id:
        return cached
    session = Session(session_id, row.phone_e164, row.user_id, row.application_id, row.role,
                      row.created_at, row.expires_at)
    _cache[session_id] = session
    return session


def revoke_session(session_id: str) -> bool:
    from database.models import AuthSession
    _cache.pop(session_id, None)
    db = _db()
    try:
        row = db.get(AuthSession, _digest(session_id))
        if row is None or row.revoked_at is not None:
            return False
        row.revoked_at = datetime.utcnow()
        db.commit()
        return True
    finally:
        db.close()


def purge_expired_sessions(now: datetime | None = None) -> int:
    from database.models import AuthSession
    db = _db()
    try:
        count = db.query(AuthSession).filter(AuthSession.expires_at < (now or datetime.utcnow())).delete()
        db.commit()
        return count
    finally:
        db.close()
