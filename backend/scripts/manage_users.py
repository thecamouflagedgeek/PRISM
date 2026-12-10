"""Manage PRISM staff accounts (lenders and administrators) from the command line.

Run from the backend folder (or inside the container: docker compose exec backend ...):

  python -m scripts.manage_users seed-admin            # from PRISM_ADMIN_PHONE / _EMAIL / _NAME
  python -m scripts.manage_users add --phone 98xxxxxxxx --role lender --name "Reviewer" [--email a@b.in]
  python -m scripts.manage_users list
  python -m scripts.manage_users disable --phone 98xxxxxxxx
  python -m scripts.manage_users enable  --phone 98xxxxxxxx
  python -m scripts.manage_users reset-authenticator --phone 98xxxxxxxx [--qr-file enrol.svg]

When PRISM_OTP_PROVIDER=totp, adding a staff account (or resetting it) creates an
authenticator secret and prints a QR code and key ONCE. Give them to the person in
private; they are not shown again. For a borrower, reset-authenticator clears the
secret so the borrower sets up the app again at the next sign-in.
"""
from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from auth import security_log  # noqa: E402
from auth.phone import InvalidPhoneNumber, mask_phone, normalize_phone  # noqa: E402
from auth.schemas import EMAIL_PATTERN  # noqa: E402
from auth.staff import STAFF_ROLES, upsert_staff  # noqa: E402
from auth.totp import encrypt_secret, new_secret, provisioning_uri  # noqa: E402
from core.config import load_settings, validate_startup  # noqa: E402
from database.db import SessionLocal  # noqa: E402
from database.models import StaffAccount, User  # noqa: E402


class UsageError(RuntimeError):
    pass


def _phone(raw: str, settings) -> str:
    try:
        return normalize_phone(raw, settings.default_country_code)
    except InvalidPhoneNumber as exc:
        raise UsageError(f"invalid phone number: {raw!r}") from exc


def _check_email(email: str | None, settings) -> str | None:
    import re
    if email and not re.fullmatch(EMAIL_PATTERN, email):
        raise UsageError(f"invalid e-mail address: {email!r}")
    return email


def _issue_authenticator(user: User, settings, qr_file: str | None, out=None) -> None:
    out = out or sys.stdout
    secret = new_secret()
    user.totp_secret_encrypted = encrypt_secret(secret, settings)
    user.totp_confirmed_at = None
    user.totp_last_step = None
    uri = provisioning_uri(secret, mask_phone(user.phone), settings)
    import segno
    qr = segno.make(uri, error="m")
    print("\nAuthenticator set-up (shown once; give it to the account holder privately):", file=out)
    print(f"  Account : {mask_phone(user.phone)}   Issuer: {settings.totp_issuer}", file=out)
    print(f"  Key     : {secret}", file=out)
    print(f"  URI     : {uri}", file=out)
    if qr_file:
        qr.save(qr_file, scale=6, border=2)
        print(f"  QR code saved to {qr_file} (delete the file after scanning)", file=out)
    else:
        try:
            qr.terminal(out=out, compact=True)
        except UnicodeEncodeError:  # e.g. a Windows console without UTF-8
            fallback = Path.cwd() / f"authenticator-{user.phone[-4:]}.svg"
            qr.save(str(fallback), scale=6, border=2)
            print(f"  QR code saved to {fallback} (delete the file after scanning)", file=out)


def add_staff(db, settings, phone_raw: str, role: str, name: str | None, email: str | None,
              qr_file: str | None = None, out=None) -> StaffAccount:
    out = out or sys.stdout
    phone = _phone(phone_raw, settings)
    email = _check_email(email, settings)
    if settings.otp_provider == "email" and not email:
        existing = db.query(User).filter(User.phone == phone).first()
        if not (existing and existing.email):
            raise UsageError("PRISM_OTP_PROVIDER=email: an e-mail address is required (--email)")
    staff, user, created = upsert_staff(db, phone, role, full_name=name, email=email)
    if settings.otp_provider == "totp" and (created or not user.totp_secret_encrypted):
        _issue_authenticator(user, settings, qr_file, out)
    security_log.record(db, "staff_account_saved", "success", phone=phone, role=role,
                        details={"created": created, "via": "manage_users"})
    db.commit()
    print(f"{'Created' if created else 'Updated'} {role} account {mask_phone(phone)}", file=out)
    return staff


def set_active(db, settings, phone_raw: str, active: bool, out=None) -> None:
    out = out or sys.stdout
    phone = _phone(phone_raw, settings)
    staff = db.query(StaffAccount).filter(StaffAccount.phone_e164 == phone).first()
    if staff is None:
        raise UsageError(f"no staff account for {mask_phone(phone)}")
    staff.active, staff.updated_at = active, datetime.utcnow()
    if not active:
        from database.models import AuthSession
        db.query(AuthSession).filter(AuthSession.phone_e164 == phone, AuthSession.role == "lender",
                                     AuthSession.revoked_at.is_(None)).update({"revoked_at": datetime.utcnow()})
    security_log.record(db, "staff_account_enabled" if active else "staff_account_disabled", "success",
                        phone=phone, role=staff.role, details={"via": "manage_users"})
    db.commit()
    print(f"{'Enabled' if active else 'Disabled'} {mask_phone(phone)}", file=out)


def reset_authenticator(db, settings, phone_raw: str, qr_file: str | None = None, out=None) -> None:
    out = out or sys.stdout
    phone = _phone(phone_raw, settings)
    user = db.query(User).filter(User.phone == phone).first()
    if user is None:
        raise UsageError(f"no user with phone {mask_phone(phone)}")
    staff = db.query(StaffAccount).filter(StaffAccount.phone_e164 == phone).first()
    if staff is not None:
        _issue_authenticator(user, settings, qr_file, out)
    else:
        user.totp_secret_encrypted = user.totp_confirmed_at = user.totp_last_step = None
        print("Borrower authenticator cleared: they will set it up again at their next sign-in.", file=out)
    security_log.record(db, "authenticator_reset", "success", phone=phone, role=staff.role if staff else "borrower",
                        details={"via": "manage_users"})
    db.commit()


def list_staff(db, out=None) -> None:
    out = out or sys.stdout
    rows = db.query(StaffAccount).order_by(StaffAccount.staff_id).all()
    print(f"{'phone':<16} {'role':<7} {'active':<7} {'authenticator':<14} name", file=out)
    for row in rows:
        user = db.query(User).filter(User.phone == row.phone_e164).first()
        factor = ("confirmed" if user and user.totp_confirmed_at else "issued" if user and user.totp_secret_encrypted
                  else "-")
        print(f"{mask_phone(row.phone_e164):<16} {row.role:<7} {str(row.active):<7} {factor:<14} {row.full_name or ''}",
              file=out)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Manage PRISM staff accounts")
    sub = parser.add_subparsers(dest="command", required=True)
    seed = sub.add_parser("seed-admin", help="create the administrator from PRISM_ADMIN_* variables")
    seed.add_argument("--qr-file")
    add = sub.add_parser("add", help="add or update a lender/admin account")
    add.add_argument("--phone", required=True)
    add.add_argument("--role", choices=sorted(STAFF_ROLES), default="lender")
    add.add_argument("--name")
    add.add_argument("--email")
    add.add_argument("--qr-file")
    sub.add_parser("list", help="list staff accounts")
    for name in ("disable", "enable"):
        p = sub.add_parser(name)
        p.add_argument("--phone", required=True)
    reset = sub.add_parser("reset-authenticator", help="issue a new authenticator secret (staff) or clear it (borrower)")
    reset.add_argument("--phone", required=True)
    reset.add_argument("--qr-file")
    args = parser.parse_args(argv)

    settings = validate_startup(load_settings())
    db = SessionLocal()
    try:
        if args.command == "seed-admin":
            phone = os.getenv("PRISM_ADMIN_PHONE", "").strip()
            if not phone:
                raise UsageError("set PRISM_ADMIN_PHONE (and PRISM_ADMIN_EMAIL when PRISM_OTP_PROVIDER=email)")
            existing = db.query(StaffAccount).filter(StaffAccount.phone_e164 == _phone(phone, settings)).first()
            if existing is not None and existing.role == "admin" and existing.active:
                print(f"Administrator {mask_phone(existing.phone_e164)} already exists; nothing changed.")
                return 0
            add_staff(db, settings, phone, "admin", os.getenv("PRISM_ADMIN_NAME") or "PRISM administrator",
                      os.getenv("PRISM_ADMIN_EMAIL") or None, args.qr_file)
        elif args.command == "add":
            add_staff(db, settings, args.phone, args.role, args.name, args.email, args.qr_file)
        elif args.command == "list":
            list_staff(db)
        elif args.command in ("disable", "enable"):
            set_active(db, settings, args.phone, args.command == "enable")
        elif args.command == "reset-authenticator":
            reset_authenticator(db, settings, args.phone, args.qr_file)
        return 0
    except UsageError as exc:
        db.rollback()
        print(f"error: {exc}", file=sys.stderr)
        return 2
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
