"""Append-only security event log (prism.security_events).

Sign-in, sign-out and account-management actions are recorded with the masked
phone number of the actor. Codes, secrets, tokens and e-mail addresses are never
written here.
"""
from __future__ import annotations

import logging
from datetime import datetime

from auth.phone import mask_phone
from database.models import SecurityEvent

logger = logging.getLogger("prism.security")


def record(db, action: str, outcome: str, *, phone: str | None = None, role: str | None = None,
           client_ip: str | None = None, details: dict | None = None, commit: bool = False) -> None:
    """Add a security event to the caller's transaction (commit=True writes it immediately)."""
    db.add(SecurityEvent(event_time=datetime.utcnow(), action=action, outcome=outcome,
                         actor=mask_phone(phone), role=role, client_ip=client_ip, details=details or {}))
    if commit:
        db.commit()
    logger.info("security event action=%s outcome=%s actor=%s role=%s", action, outcome, mask_phone(phone), role)


def record_independent(action: str, outcome: str, **kwargs) -> None:
    """Write an event in its own transaction (used where the caller's transaction is rolled back)."""
    from database.db import SessionLocal
    db = SessionLocal()
    try:
        record(db, action, outcome, commit=True, **kwargs)
    except Exception:
        db.rollback()
        logger.exception("could not write security event %s", action)
    finally:
        db.close()
