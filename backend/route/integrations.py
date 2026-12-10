from fastapi import APIRouter

from core.config import load_settings
from integrations.external import integration_status

router = APIRouter(prefix="/integrations", tags=["Operations"])


@router.get("/status")
def status():
    """Which external services are connected. Not-configured services never produce results."""
    s = load_settings()
    from auth.providers import describe
    from core.config import otp_provider_problems
    method = describe(s)
    problems = otp_provider_problems(s)
    sign_in = {"key": "sign_in_codes", "service": f"Sign-in codes ({method['channel']})",
               "provider": s.otp_provider, "configured": not problems,
               "status": "CONFIGURED" if not problems else "NOT_CONFIGURED",
               "requirement": "See docs/OTP_OPTIONS.md" if problems else None}
    return {"integrations": [sign_in] + integration_status()}
