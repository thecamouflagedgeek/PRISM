"""Delivery of one-time sign-in codes over channels that need no paid, proprietary API.

Providers (chosen with PRISM_OTP_PROVIDER, see docs/OTP_OPTIONS.md):

``email``                SMTP, for example the institute's own mail server (integrations/email_otp.py).
``android_sms_gateway``  "SMS Gateway for Android" (Apache-2.0) running on an Android phone with a SIM.
                         Local-server mode: POST http://<phone-ip>:8080/message with HTTP Basic auth.
``kannel``               Kannel smsbox (open source) with a USB GSM modem or an SMPP link:
                         GET http://<host>:<sendsms-port>/cgi-bin/sendsms.

``totp`` (authenticator app) sends nothing and does not use this module.

No sender fabricates delivery: ``send`` raises ``DeliveryError`` when the gateway did not
accept the message, and the sign-in API then answers HTTP 503. Codes are never logged.
"""
from __future__ import annotations

import logging

import httpx

from core.config import Settings

logger = logging.getLogger("prism.otp_delivery")

MESSAGE_TEMPLATE = "Your PRISM verification code is {code}. It expires in {minutes} minutes. Do not share it."


class DeliveryError(RuntimeError):
    pass


class OtpSender:
    """Sends a code to a destination (an E.164 phone number or an e-mail address)."""

    name = "abstract"
    channel = "abstract"

    def send(self, destination: str, otp: str) -> None:  # pragma: no cover - interface
        raise NotImplementedError


class AndroidSmsGatewaySender(OtpSender):
    """SMS Gateway for Android (github.com/capcom6/android-sms-gateway), local or private server mode."""

    name = "android_sms_gateway"
    channel = "sms"

    def __init__(self, settings: Settings, client: httpx.Client | None = None):
        self.url = settings.sms_gateway_url
        self.auth = (settings.sms_gateway_username or "", settings.sms_gateway_password or "")
        self.minutes = settings.otp_ttl_minutes
        if not (self.url and all(self.auth)):
            raise DeliveryError("The Android SMS gateway is not configured")
        self.client = client or httpx.Client(timeout=15)

    def send(self, destination: str, otp: str) -> None:
        body = {"textMessage": {"text": MESSAGE_TEMPLATE.format(code=otp, minutes=self.minutes)},
                "phoneNumbers": [destination]}
        try:
            response = self.client.post(self.url, json=body, auth=self.auth)
        except httpx.HTTPError as exc:
            logger.error("SMS gateway unreachable: %s", type(exc).__name__)
            raise DeliveryError("SMS gateway unreachable") from exc
        if response.status_code not in (200, 201, 202):
            logger.error("SMS gateway rejected the message: status=%s", response.status_code)
            raise DeliveryError("SMS gateway rejected the message")
        # The phone has queued the message. Whether the carrier delivers it is not known here.


class KannelSender(OtpSender):
    """Kannel smsbox HTTP 'sendsms' interface. 202 means accepted for delivery (or queued)."""

    name = "kannel"
    channel = "sms"

    def __init__(self, settings: Settings, client: httpx.Client | None = None):
        self.url = settings.kannel_url
        self.username = settings.kannel_username
        self.password = settings.kannel_password
        self.sender = settings.kannel_from
        self.minutes = settings.otp_ttl_minutes
        if not (self.url and self.username and self.password):
            raise DeliveryError("Kannel is not configured")
        self.client = client or httpx.Client(timeout=15)

    def send(self, destination: str, otp: str) -> None:
        params = {"username": self.username, "password": self.password, "to": destination,
                  "text": MESSAGE_TEMPLATE.format(code=otp, minutes=self.minutes)}
        if self.sender:
            params["from"] = self.sender
        try:
            response = self.client.get(self.url, params=params)
        except httpx.HTTPError as exc:
            logger.error("Kannel unreachable: %s", type(exc).__name__)
            raise DeliveryError("SMS gateway unreachable") from exc
        if response.status_code != 202:
            logger.error("Kannel rejected the message: status=%s", response.status_code)
            raise DeliveryError("SMS gateway rejected the message")
