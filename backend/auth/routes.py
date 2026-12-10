import logging

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.orm import Session

from auth.schemas import SignupRequest, VerifyOTPRequest
from auth.service import signup, verify
from core.session_store import revoke_session
from database.db import get_db

router = APIRouter(prefix="/auth", tags=["Authentication"])
logger = logging.getLogger("prism.auth")


@router.post("/signup")
def signup_user(request: SignupRequest, db: Session = Depends(get_db)):
    try:
        return signup(db, request.phone_number, request.role)
    except HTTPException:
        raise
    except Exception:
        logger.exception("signup failed")
        raise HTTPException(status_code=500, detail="Sign-in is temporarily unavailable")


@router.post("/verify")
def verify_user(request: VerifyOTPRequest, db: Session = Depends(get_db)):
    result = verify(db, request.phone_number, request.otp, request.role)
    if result["status"] == "failed":
        raise HTTPException(status_code=400, detail=result["message"])
    return result


@router.post("/logout")
def logout(session_id: str | None = Header(None)):
    """Revoke the caller's session. Idempotent: an unknown or revoked token returns 200 too."""
    if session_id:
        revoke_session(session_id)
    return {"status": "success", "message": "Signed out"}
