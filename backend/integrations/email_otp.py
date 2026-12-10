"""E-mail delivery of sign-in codes over SMTP (Python standard library only)."""
from __future__ import annotations

import logging
import smtplib
import ssl
from email.message import EmailMessage

from core.config import Settings
from integrations.sms import MESSAGE_TEMPLATE, DeliveryError, OtpSender

logger = logging.getLogger("prism.otp_delivery")


class SmtpEmailSender(OtpSender):
    name = "email"
    channel = "email"

    def __init__(self, settings: Settings):
        if not (settings.smtp_host and settings.smtp_from):
            raise DeliveryError("E-mail delivery is not configured")
        self.settings = settings

    def _connect(self) -> smtplib.SMTP:
        s = self.settings
        context = ssl.create_default_context()
        if s.smtp_security == "ssl":
            return smtplib.SMTP_SSL(s.smtp_host, s.smtp_port, timeout=s.smtp_timeout_seconds, context=context)
        server = smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=s.smtp_timeout_seconds)
        if s.smtp_security == "starttls":
            server.starttls(context=context)
        return server

    def send(self, destination: str, otp: str) -> None:
        s = self.settings
        message = EmailMessage()
        message["Subject"] = "Your PRISM verification code"
        message["From"] = s.smtp_from
        message["To"] = destination
        message.set_content(MESSAGE_TEMPLATE.format(code=otp, minutes=s.otp_ttl_minutes)
                            + "\n\nIf you did not try to sign in to PRISM, ignore this e-mail.\n")
        try:
            with self._connect() as server:
                if s.smtp_username and s.smtp_password:
                    server.login(s.smtp_username, s.smtp_password)
                refused = server.send_message(message)
        except (smtplib.SMTPException, OSError) as exc:
            logger.error("SMTP delivery failed: %s", type(exc).__name__)
            raise DeliveryError("E-mail could not be sent") from exc
        if refused:
            logger.error("SMTP server refused the recipient")
            raise DeliveryError("E-mail recipient refused")
