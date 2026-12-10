"""Selection of the sign-in code provider from configuration (PRISM_OTP_PROVIDER).

``totp``                 authenticator app; nothing is sent (default: works with no extra hardware)
``email``                code sent by SMTP
``android_sms_gateway``  code sent by SMS through an Android phone running SMS Gateway for Android
``kannel``               code sent by SMS through a Kannel gateway (USB GSM modem or SMPP)
"""
from __future__ import annotations

from core.config import Settings
from integrations.sms import AndroidSmsGatewaySender, DeliveryError, KannelSender, OtpSender

CHANNELS = {"totp": "authenticator", "email": "email", "android_sms_gateway": "sms", "kannel": "sms"}


def describe(settings: Settings) -> dict:
    """Public description used by the web UI to show the right sign-in form."""
    provider = settings.otp_provider
    return {"provider": provider, "channel": CHANNELS.get(provider, "unknown"),
            "requires_email": provider == "email",
            "code_length": 6, "code_ttl_seconds": settings.otp_ttl_minutes * 60}


def get_sender(settings: Settings) -> OtpSender:
    """Sender for providers that deliver a code. Raises DeliveryError when not configured."""
    if settings.otp_provider == "email":
        from integrations.email_otp import SmtpEmailSender
        return SmtpEmailSender(settings)
    if settings.otp_provider == "android_sms_gateway":
        return AndroidSmsGatewaySender(settings)
    if settings.otp_provider == "kannel":
        return KannelSender(settings)
    raise DeliveryError(f"Provider {settings.otp_provider!r} does not deliver codes")
