import logging

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy.orm import Session

from auth import security_log
from auth.providers import describe
from auth.schemas import SignupRequest, VerifyOTPRequest
from auth.service import signup, verify
from core.config import load_settings
from core.session_store import get_session, revoke_session
from database.db import get_db

router = APIRouter(prefix="/auth", tags=["Authentication"])
logger = logging.getLogger("prism.auth")


def client_ip(request: Request) -> str | None:
    """Client address. X-Real-IP is only trusted behind PRISM's own reverse proxy (PRISM_TRUST_PROXY_HEADERS)."""
    if load_settings().trust_proxy_headers:
        forwarded = request.headers.get("x-real-ip")
        if forwarded:
            return forwarded.strip()[:64]
    return request.client.host if request.client else None


@router.get("/method")
def sign_in_method():
    """Which sign-in method is configured, so the web UI can show the right form."""
    return describe(load_settings())


@router.post("/signup")
def signup_user(payload: SignupRequest, request: Request, db: Session = Depends(get_db)):
    try:
        return signup(db, payload.phone_number, payload.role, payload.email, client_ip(request))
    except HTTPException:
        raise
    except Exception:
        logger.exception("sign-in request failed")
        raise HTTPException(status_code=500, detail="Sign-in is temporarily unavailable")


@router.post("/verify")
def verify_user(payload: VerifyOTPRequest, request: Request, db: Session = Depends(get_db)):
    result = verify(db, payload.phone_number, payload.otp, payload.role, client_ip(request))
    if result["status"] == "failed":
        raise HTTPException(status_code=400, detail=result["message"])
    return result


@router.post("/logout")
def logout(request: Request, session_id: str | None = Header(None)):
    """Revoke the caller's session. Idempotent: an unknown or revoked token returns 200 too."""
    if session_id:
        session = get_session(session_id)
        if revoke_session(session_id) and session is not None:
            security_log.record_independent("signed_out", "success", phone=session.phone_number,
                                            role=session.role, client_ip=client_ip(request))
    return {"status": "success", "message": "Signed out"}
