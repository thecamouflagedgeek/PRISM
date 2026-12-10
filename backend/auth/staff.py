"""Lender and administrator accounts.

A phone number may sign in as a lender when it is an active staff account
(managed with ``python -m scripts.manage_users``) or is listed in the
PRISM_LENDER_PHONES environment variable (kept for simple set-ups).
Administrators can do everything a lender can; account management itself is
done from the command line, not the web UI.
"""
from __future__ import annotations

from datetime import datetime

from auth.phone import InvalidPhoneNumber, normalize_phone
from database.models import StaffAccount, User

STAFF_ROLES = {"lender", "admin"}


def env_lender_phones(settings) -> set[str]:
    allowed = set()
    for value in settings.lender_phones:
        try:
            allowed.add(normalize_phone(value, settings.default_country_code))
        except InvalidPhoneNumber:
            continue
    return allowed


def active_staff(db, phone_e164: str) -> StaffAccount | None:
    return (db.query(StaffAccount)
            .filter(StaffAccount.phone_e164 == phone_e164, StaffAccount.active.is_(True)).first())


def may_sign_in_as_lender(db, phone_e164: str, settings) -> bool:
    if phone_e164 in env_lender_phones(settings):
        return True
    return active_staff(db, phone_e164) is not None


def upsert_staff(db, phone_e164: str, role: str, *, full_name: str | None = None,
                 email: str | None = None) -> tuple[StaffAccount, User, bool]:
    """Create or update a staff account and its user row. Returns (staff, user, created). Caller commits."""
    if role not in STAFF_ROLES:
        raise ValueError(f"role must be one of {sorted(STAFF_ROLES)}")
    now = datetime.utcnow()
    staff = db.query(StaffAccount).filter(StaffAccount.phone_e164 == phone_e164).first()
    created = staff is None
    if created:
        staff = StaffAccount(phone_e164=phone_e164, role=role, full_name=full_name, active=True,
                             created_at=now, updated_at=now)
        db.add(staff)
    else:
        staff.role, staff.active, staff.updated_at = role, True, now
        if full_name:
            staff.full_name = full_name
    user = db.query(User).filter(User.phone == phone_e164).first()
    if user is None:
        user = User(phone=phone_e164, created_at=now)
        db.add(user)
    if full_name:
        user.full_name = full_name
    if email:
        user.email = email
    db.flush()
    return staff, user, created
