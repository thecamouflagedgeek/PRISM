"""OTP delivery providers.

``console``  - development only: logs the OTP to the backend log. Refused unless
               PRISM_ENV=development and PRISM_OTP_LOGGING=true (and never in production).
``twilio``   - sends an SMS through the Twilio Messages REST API.

No provider fabricates delivery: ``send`` raises ``DeliveryError`` when the
message was not accepted, and the auth API then returns HTTP 503.
"""
from __future__ import annotations

import logging
import os

import httpx

from core.config import Settings

logger = logging.getLogger("prism.sms")
otp_logger = logging.getLogger("auth.otp")


class DeliveryError(RuntimeError):
    pass


class OtpSender:
    name = "abstract"
    #: True when the code is only shown to a developer, not delivered to the phone.
    development_only = False

    def send(self, phone_e164: str, otp: str) -> None:  # pragma: no cover - interface
        raise NotImplementedError


class ConsoleOtpSender(OtpSender):
    name = "console"
    development_only = True

    def __init__(self, settings: Settings):
        if settings.env != "development" or not settings.otp_logging or os.getenv("PYTEST_CURRENT_TEST"):
            raise DeliveryError("Console OTP delivery requires PRISM_ENV=development and PRISM_OTP_LOGGING=true")

    def send(self, phone_e164: str, otp: str) -> None:
        # The phone number is deliberately not logged.
        otp_logger.warning("DEVELOPMENT-ONLY OTP: %s", otp)


class TwilioOtpSender(OtpSender):
    name = "twilio"

    def __init__(self, settings: Settings, client: httpx.Client | None = None):
        self.sid = settings.twilio_account_sid
        self.token = settings.twilio_auth_token
        self.sender = settings.twilio_from_number
        if not (self.sid and self.token and self.sender):
            raise DeliveryError("Twilio OTP provider is not configured")
        self.client = client or httpx.Client(timeout=10)

    def send(self, phone_e164: str, otp: str) -> None:
        url = f"https://api.twilio.com/2010-04-01/Accounts/{self.sid}/Messages.json"
        try:
            response = self.client.post(url, auth=(self.sid, self.token), data={
                "To": phone_e164, "From": self.sender,
                "Body": f"Your PRISM verification code is {otp}. It expires in a few minutes. Do not share it."})
        except httpx.HTTPError as exc:
            raise DeliveryError("SMS provider unreachable") from exc
        if response.status_code not in (200, 201):
            logger.error("Twilio rejected OTP message: status=%s", response.status_code)
            raise DeliveryError("SMS provider rejected the message")


def get_sender(settings: Settings) -> OtpSender:
    if settings.otp_provider == "twilio":
        return TwilioOtpSender(settings)
    return ConsoleOtpSender(settings)
