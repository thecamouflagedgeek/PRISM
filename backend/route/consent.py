from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from core.session_store import get_session
from database.crud import (delete_application_documents, latest_consent, save_audit_event, save_consent,
                           withdraw_consent)
from database.db import get_db
from database.models import Application, Consent

router = APIRouter(tags=["Consent"])


def _borrower_application(session_id: str | None, db: Session):
    session = get_session(session_id)
    if session is None:
        raise HTTPException(status_code=401, detail="Invalid or expired session")
    if session.role != "borrower" or not session.application_id or not session.user_id:
        raise HTTPException(status_code=403, detail="An active borrower application is required")
    app = db.query(Application).filter(Application.application_id == session.application_id).first()
    if app is None or app.user_id != session.user_id:
        raise HTTPException(status_code=403, detail="Borrower session is not authorized for this application")
    return session, app


def _as_dict(row: Consent) -> dict:
    return {"bank": bool(row.bank_consent), "salary": bool(row.salary_consent), "utility": bool(row.utility_consent),
            "dpdpa": bool(row.dpdpa_consent), "bureau": False, "version": row.consent_version,
            "recorded_at": row.consent_timestamp.isoformat() if row.consent_timestamp else None,
            "withdrawn": row.withdrawn_at is not None}


@router.get("/consent")
def current_consent(session_id: str | None = Header(None), db: Session = Depends(get_db)):
    _, application = _borrower_application(session_id, db)
    row = latest_consent(db, application.application_id)
    if row is None:
        raise HTTPException(status_code=404, detail="No consent has been recorded for this application")
    return _as_dict(row)


@router.get("/consent/history")
def consent_history(session_id: str | None = Header(None), db: Session = Depends(get_db)):
    _, application = _borrower_application(session_id, db)
    rows = (db.query(Consent).filter(Consent.application_id == application.application_id)
            .order_by(Consent.consent_timestamp.desc(), Consent.consent_id.desc()).all())
    return {"application_id": application.application_id, "records": [_as_dict(r) for r in rows]}


class ConsentReq(BaseModel):
    session_id: str
    # No consent is presumed: every category must be explicitly granted by the client.
    consent_bank: bool = False
    consent_salary: bool = False
    consent_utility: bool = False
    consent_dpdpa: bool = False


@router.post("/consent")
def consent(data: ConsentReq, db: Session = Depends(get_db)):
    session, application = _borrower_application(data.session_id, db)
    if not data.consent_bank or not data.consent_dpdpa:
        raise HTTPException(status_code=403, detail="Bank Statement and DPDPA consent are mandatory.")
    session.consent_bank = data.consent_bank
    session.consent_salary = data.consent_salary
    session.consent_utility = data.consent_utility
    session.consent_dpdpa = data.consent_dpdpa
    row = save_consent(db=db, application_id=application.application_id, bank_consent=data.consent_bank,
                       salary_consent=data.consent_salary, utility_consent=data.consent_utility,
                       dpdpa_consent=data.consent_dpdpa)
    save_audit_event(db, application.application_id, "consent_recorded", "consent", "success",
                     {"bank": data.consent_bank, "salary": data.consent_salary, "utility": data.consent_utility,
                      "dpdpa": data.consent_dpdpa, "consent_id": row.consent_id, "version": row.consent_version})
    return {"status": "success", "message": "Consent recorded successfully.", "session_id": session.session_id,
            "application_id": application.application_id, "consents": _as_dict(row)}


@router.post("/consent/withdraw")
def withdraw(session_id: str | None = Header(None), db: Session = Depends(get_db)):
    """Withdraw all processing consent and delete stored documents for this application.

    Saved assessment results are retained as records of decisions already made;
    no new processing can occur until consent is given again.
    """
    session, application = _borrower_application(session_id, db)
    row = withdraw_consent(db, application.application_id)
    deleted = delete_application_documents(db, application.application_id, reason="consent_withdrawn")
    session.consent_bank = session.consent_salary = session.consent_utility = session.consent_dpdpa = False
    save_audit_event(db, application.application_id, "consent_withdrawn", "consent", "success",
                     {"consent_id": row.consent_id, "documents_deleted": deleted})
    return {"status": "success", "documents_deleted": deleted, "consents": _as_dict(row)}
