"""Sign-in with a one-time code from the configured provider (see auth/providers.py)."""
from fastapi import HTTPException
from sqlalchemy.orm import Session

from auth import security_log
from auth.otp import METHOD_CODE, METHOD_TOTP, OtpLocked, OtpRateLimited, generate_otp, open_challenge, verify_otp
from auth.phone import InvalidPhoneNumber, mask_phone, normalize_phone
from auth.providers import get_sender
from auth.staff import may_sign_in_as_lender
from auth.totp import encrypt_secret, enrollment_payload, new_secret
from core.config import load_settings
from core.session_store import create_session
from database.crud import create_application, create_user, get_user_by_phone, latest_consent, save_audit_event
from database.models import Application, BankCashflowAssessment, ExperimentalAssessment, RiskScore
from integrations.sms import DeliveryError

LENDER_NOT_ALLOWED = "This phone number is not authorized for lender access"


def _phone(raw: str, settings) -> str:
    try:
        return normalize_phone(raw, settings.default_country_code)
    except InvalidPhoneNumber as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def mask_email(email: str) -> str:
    local, _, domain = email.partition("@")
    return (local[:1] + "***@" + domain) if domain else "***"


def _deny(status: int, detail: str, action: str, outcome: str, phone: str, role: str, client_ip: str | None):
    security_log.record_independent(action, outcome, phone=phone, role=role, client_ip=client_ip,
                                    details={"reason": detail})
    raise HTTPException(status_code=status, detail=detail)


def signup(db: Session, phone_number: str, role: str = "borrower", email: str | None = None,
           client_ip: str | None = None):
    settings = load_settings()
    phone = _phone(phone_number, settings)
    action = "sign_in_requested"
    if role == "lender" and not may_sign_in_as_lender(db, phone, settings):
        _deny(403, LENDER_NOT_ALLOWED, action, "denied", phone, role, client_ip)
    user = get_user_by_phone(db, phone)

    if settings.otp_provider == "totp":
        if role == "lender" and not (user and user.totp_secret_encrypted):
            _deny(403, "No authenticator app is set up for this account. Ask the PRISM administrator to enrol it.",
                  action, "denied", phone, role, client_ip)
        try:
            generate_otp(db, phone, role, settings, method=METHOD_TOTP, client_ip=client_ip)
        except OtpRateLimited as exc:
            db.rollback()
            security_log.record_independent(action, "rate_limited", phone=phone, role=role, client_ip=client_ip)
            raise HTTPException(status_code=429, detail=str(exc), headers={"Retry-After": str(exc.retry_after)}) from exc
        enrollment = None
        if role == "borrower" and (user is None or user.totp_confirmed_at is None):
            # First sign-in: a fresh secret every time until the first code confirms it.
            if user is None:
                user = create_user(db, phone, commit=False)
            secret = new_secret()
            user.totp_secret_encrypted = encrypt_secret(secret, settings)
            user.totp_last_step = None
            enrollment = enrollment_payload(secret, mask_phone(phone), settings)
        security_log.record(db, action, "success", phone=phone, role=role, client_ip=client_ip,
                            details={"method": "totp", "enrollment": enrollment is not None})
        db.commit()
        message = ("Scan the QR code with an authenticator app, then enter the 6-digit code it shows."
                   if enrollment else "Enter the 6-digit code from your authenticator app.")
        return {"status": "success", "message": message, "delivery": "authenticator",
                "enrollment": enrollment, "expires_in_seconds": settings.otp_ttl_minutes * 60}

    try:
        sender = get_sender(settings)
    except DeliveryError as exc:
        security_log.record_independent(action, "not_configured", phone=phone, role=role, client_ip=client_ip)
        raise HTTPException(status_code=503, detail="Code delivery is not configured. No code was generated.") from exc
    channel = getattr(sender, "channel", "sms")
    if channel == "email":
        if user is not None and user.email:
            destination = user.email
        elif role == "borrower" and email:
            destination = email.strip()
        elif role == "borrower":
            raise HTTPException(status_code=422, detail="Enter your e-mail address to receive the sign-in code.")
        else:
            _deny(403, "No e-mail address is registered for this account. Ask the PRISM administrator.",
                  action, "denied", phone, role, client_ip)
        shown = mask_email(destination)
    else:
        destination, shown = phone, mask_phone(phone)
    try:
        otp, _challenge = generate_otp(db, phone, role, settings, method=METHOD_CODE,
                                       destination=destination if channel == "email" else None, client_ip=client_ip)
    except OtpRateLimited as exc:
        db.rollback()
        security_log.record_independent(action, "rate_limited", phone=phone, role=role, client_ip=client_ip)
        raise HTTPException(status_code=429, detail=str(exc), headers={"Retry-After": str(exc.retry_after)}) from exc
    try:
        sender.send(destination, otp)
    except DeliveryError as exc:
        db.rollback()
        security_log.record_independent(action, "delivery_failed", phone=phone, role=role, client_ip=client_ip,
                                        details={"method": channel})
        raise HTTPException(status_code=503, detail="The verification code could not be delivered. Try again later.") from exc
    security_log.record(db, action, "success", phone=phone, role=role, client_ip=client_ip, details={"method": channel})
    db.commit()
    where = "e-mail" if channel == "email" else "SMS"
    return {"status": "success", "message": f"A verification code was sent by {where} to {shown}.",
            "delivery": getattr(sender, "name", channel), "enrollment": None,
            "expires_in_seconds": settings.otp_ttl_minutes * 60}


def verify(db: Session, phone_number: str, otp: str, role: str = "borrower", client_ip: str | None = None):
    settings = load_settings()
    phone = _phone(phone_number, settings)
    action = "sign_in_verified"
    if role == "lender" and not may_sign_in_as_lender(db, phone, settings):
        security_log.record_independent(action, "denied", phone=phone, role=role, client_ip=client_ip)
        return {"status": "failed", "message": LENDER_NOT_ALLOWED}
    user_before = get_user_by_phone(db, phone)
    was_confirmed = bool(user_before and (getattr(user_before, "totp_secret_encrypted", None) is None
                                          or getattr(user_before, "totp_confirmed_at", None)))
    challenge = open_challenge(db, phone, role)
    try:
        verified = verify_otp(db, phone, otp, role, settings)
    except OtpLocked as exc:
        security_log.record(db, action, "locked", phone=phone, role=role, client_ip=client_ip)
        db.commit()
        raise HTTPException(status_code=429, detail=str(exc)) from exc
    if not verified:
        security_log.record(db, action, "failed", phone=phone, role=role, client_ip=client_ip)
        db.commit()  # persist the attempt counter
        return {"status": "failed", "message": "Invalid or expired code"}

    try:
        user = get_user_by_phone(db, phone)
        is_returning_user = user is not None and was_confirmed
        if user is None:
            user = create_user(db, phone, commit=False)
        if challenge is not None and challenge.destination and not getattr(user, "email", None):
            user.email = challenge.destination  # the code reached this address, so it is verified
        application = None
        has_prior_assessments = False
        has_recorded_consent = False
        if role == "borrower":
            applications = db.query(Application).filter(Application.user_id == user.user_id).all()
            is_returning_user = is_returning_user or bool(applications)
            application_ids = {row.application_id for row in applications}
            saved_runs = []
            if application_ids:
                for model in (BankCashflowAssessment, ExperimentalAssessment):
                    saved_runs.extend(db.query(model.application_id, model.created_at)
                        .filter(model.application_id.in_(application_ids), model.user_id == user.user_id).all())
                saved_runs.extend(db.query(RiskScore.application_id, RiskScore.generated_at)
                    .filter(RiskScore.application_id.in_(application_ids)).all())
            has_prior_assessments = bool(saved_runs)
            assessed_application_id = (max(saved_runs, key=lambda row: (row[1].timestamp() if row[1] else 0, row[0]))[0]
                                       if saved_runs else None)
            application = (db.query(Application).filter(Application.application_id == assessed_application_id).first()
                           if assessed_application_id is not None else None)
            if application is None and applications:
                application = max(applications, key=lambda row: row.application_id)
            if application is None:
                application = create_application(db, user.user_id, commit=False)
                save_audit_event(db, application.application_id, "application_created", "application", "success", commit=False)
            consent = latest_consent(db, application.application_id)
            has_recorded_consent = bool(consent and consent.dpdpa_consent and consent.withdrawn_at is None)
        security_log.record(db, action, "success", phone=phone, role=role, client_ip=client_ip,
                            details={"method": getattr(challenge, "method", None)})
        # First-login user, application and audit persistence stay atomic.
        db.commit()
    except Exception:
        db.rollback()
        raise

    session = create_session(borrower_id=phone, user_id=user.user_id,
                             application_id=application.application_id if application else None, role=role)
    return {"status": "success", "message": "Code verified", "session_id": session.session_id,
            "expires_at": session.expires_at.isoformat() + "Z",
            "application_id": application.application_id if application else None,
            "has_prior_assessments": has_prior_assessments, "is_returning_user": is_returning_user,
            "has_recorded_consent": has_recorded_consent, "role": role}
