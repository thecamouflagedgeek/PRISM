from fastapi import APIRouter

from core.config import load_settings
from integrations.external import integration_status

router = APIRouter(prefix="/integrations", tags=["Operations"])


@router.get("/status")
def status():
    """Which external services are connected. Not-configured services never produce results."""
    s = load_settings()
    sms = {"key": "sms_otp", "service": "SMS OTP delivery", "configured": s.otp_provider == "twilio",
           "status": "CONFIGURED" if s.otp_provider == "twilio" else "DEVELOPMENT_CONSOLE_ONLY",
           "requirement": "PRISM_OTP_PROVIDER=twilio with Twilio credentials"}
    return {"integrations": [sms] + integration_status()}
