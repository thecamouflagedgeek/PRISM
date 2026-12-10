from fastapi import HTTPException
from sqlalchemy.orm import Session

from auth.otp import OtpLocked, OtpRateLimited, generate_otp, verify_otp
from auth.phone import InvalidPhoneNumber, normalize_phone
from core.config import load_settings
from core.session_store import create_session
from database.crud import create_application, create_user, get_user_by_phone, latest_consent, save_audit_event
from database.models import Application, BankCashflowAssessment, ExperimentalAssessment, RiskScore
from integrations.sms import DeliveryError, get_sender


def _phone(raw: str, settings) -> str:
    try:
        return normalize_phone(raw, settings.default_country_code)
    except InvalidPhoneNumber as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def _allowed_lenders(settings) -> set[str]:
    allowed = set()
    for value in settings.lender_phones:
        try:
            allowed.add(normalize_phone(value, settings.default_country_code))
        except InvalidPhoneNumber:
            continue
    return allowed


def signup(db: Session, phone_number: str, role: str = "borrower"):
    settings = load_settings()
    phone = _phone(phone_number, settings)
    if role == "lender" and phone not in _allowed_lenders(settings):
        raise HTTPException(status_code=403, detail="This phone number is not authorized for lender access")
    try:
        sender = get_sender(settings)
    except DeliveryError as exc:
        raise HTTPException(status_code=503, detail="OTP delivery is not configured. No code was generated.") from exc
    try:
        otp, challenge = generate_otp(db, phone, role, settings)
    except OtpRateLimited as exc:
        db.rollback()
        raise HTTPException(status_code=429, detail=str(exc), headers={"Retry-After": str(exc.retry_after)}) from exc
    try:
        sender.send(phone, otp)
    except DeliveryError as exc:
        db.rollback()
        raise HTTPException(status_code=503, detail="The verification code could not be delivered. Try again later.") from exc
    db.commit()
    if sender.development_only:
        message = "OTP generated for local development; retrieve it from the backend console. No SMS was sent."
    else:
        message = "A verification code was sent by SMS."
    return {"status": "success", "message": message, "delivery": sender.name,
            "expires_in_seconds": settings.otp_ttl_minutes * 60}


def verify(db: Session, phone_number: str, otp: str, role: str = "borrower"):
    settings = load_settings()
    phone = _phone(phone_number, settings)
    if role == "lender" and phone not in _allowed_lenders(settings):
        return {"status": "failed", "message": "This phone number is not authorized for lender access"}
    try:
        verified = verify_otp(db, phone, otp, role, settings)
    except OtpLocked as exc:
        db.commit()
        raise HTTPException(status_code=429, detail=str(exc)) from exc
    if not verified:
        db.commit()  # persist the attempt counter
        return {"status": "failed", "message": "Invalid or expired OTP"}

    try:
        user = get_user_by_phone(db, phone)
        is_returning_user = user is not None
        if user is None:
            user = create_user(db, phone, commit=False)
        application = None
        has_prior_assessments = False
        has_recorded_consent = False
        if role == "borrower":
            applications = db.query(Application).filter(Application.user_id == user.user_id).all()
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
        # First-login user, application and audit persistence stay atomic.
        db.commit()
    except Exception:
        db.rollback()
        raise

    session = create_session(borrower_id=phone, user_id=user.user_id,
                             application_id=application.application_id if application else None, role=role)
    return {"status": "success", "message": "OTP verified", "session_id": session.session_id,
            "expires_at": session.expires_at.isoformat() + "Z",
            "application_id": application.application_id if application else None,
            "has_prior_assessments": has_prior_assessments, "is_returning_user": is_returning_user,
            "has_recorded_consent": has_recorded_consent, "role": role}
