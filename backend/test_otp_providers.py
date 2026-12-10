"""Sign-in providers end to end through the HTTP API (synthetic phone numbers and addresses only).

* TOTP: the test acts as the authenticator app, computing codes from the enrolment secret.
* E-mail: a real SMTP server (aiosmtpd) on localhost receives the message.
* SMS: the Android SMS gateway and Kannel adapters talk to real local HTTP servers that
  imitate the gateways' documented interfaces. No SIM or carrier is involved, so actual
  SMS delivery is NOT tested here (see docs/OTP_OPTIONS.md).
"""
import io
import json
import os
import re
import threading
import time
import uuid
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

import pyotp
import pytest
from fastapi.testclient import TestClient

from core.config import load_settings
from database.db import SessionLocal
from database.models import AuthOtpChallenge, SecurityEvent, StaffAccount, User
from main import app

client = TestClient(app)


def _phone():
    return f"+9195{uuid.uuid4().int % 10**8:08d}"


def _totp_code(secret: str, offset_steps: int = 0) -> str:
    return pyotp.TOTP(secret).at(time.time() + offset_steps * 30)


@contextmanager
def provider(name: str, **extra):
    with patch.dict(os.environ, {"PRISM_OTP_PROVIDER": name, **extra}):
        yield


# ---------------------------------------------------------------- method endpoint
def test_method_endpoint_describes_configured_provider():
    with provider("totp"):
        body = client.get("/auth/method").json()
    assert body == {"provider": "totp", "channel": "authenticator", "requires_email": False,
                    "code_length": 6, "code_ttl_seconds": load_settings().otp_ttl_minutes * 60}
    with provider("email", PRISM_SMTP_HOST="127.0.0.1", PRISM_SMTP_FROM="prism@example.org"):
        assert client.get("/auth/method").json()["requires_email"] is True


# ---------------------------------------------------------------- TOTP
def test_totp_borrower_enrols_signs_in_and_codes_cannot_be_replayed():
    phone = _phone()
    with provider("totp"):
        first = client.post("/auth/signup", json={"phone_number": phone})
        assert first.status_code == 200, first.text
        enrolment = first.json()["enrollment"]
        assert enrolment["otpauth_uri"].startswith("otpauth://totp/PRISM:")
        assert enrolment["qr_svg_data_uri"].startswith("data:image/svg+xml")
        secret = enrolment["secret"]
        db = SessionLocal()
        try:
            stored = db.query(User).filter(User.phone == phone).one().totp_secret_encrypted
            assert secret not in stored  # encrypted at rest
        finally:
            db.close()
        code = _totp_code(secret)
        ok = client.post("/auth/verify", json={"phone_number": phone, "otp": code})
        assert ok.status_code == 200, ok.text
        assert ok.json()["session_id"] and ok.json()["is_returning_user"] is False

        # Second sign-in: no new QR code; the same code (same time step) is refused as a replay.
        again = client.post("/auth/signup", json={"phone_number": phone})
        assert again.status_code == 200 and again.json()["enrollment"] is None
        replay = client.post("/auth/verify", json={"phone_number": phone, "otp": code})
        assert replay.status_code == 400
        # The next time step's code is accepted (clock-drift window), and the user is now returning.
        fresh = client.post("/auth/verify", json={"phone_number": phone, "otp": _totp_code(secret, 1)})
        assert fresh.status_code == 200, fresh.text
        assert fresh.json()["is_returning_user"] is True


def test_totp_verify_without_a_sign_in_request_and_wrong_codes_are_refused_then_locked():
    phone = _phone()
    with provider("totp"):
        assert client.post("/auth/verify", json={"phone_number": phone, "otp": "123456"}).status_code == 400
        secret = client.post("/auth/signup", json={"phone_number": phone}).json()["enrollment"]["secret"]
        good = _totp_code(secret)
        wrong = "000000" if good != "000000" else "111111"
        codes = [client.post("/auth/verify", json={"phone_number": phone, "otp": wrong}).status_code
                 for _ in range(load_settings().otp_max_attempts)]
        assert set(codes) == {400}
        locked = client.post("/auth/verify", json={"phone_number": phone, "otp": good})
        assert locked.status_code == 429


def test_totp_lender_cannot_self_enrol_and_admin_cli_enrolment_works():
    from scripts import manage_users
    phone = _phone()
    with provider("totp"):
        # Not a staff account at all.
        assert client.post("/auth/signup", json={"phone_number": phone, "role": "lender"}).status_code == 403
        out = io.StringIO()
        db = SessionLocal()
        try:
            manage_users.add_staff(db, load_settings(), phone, "lender", "Synthetic Reviewer", None, out=out)
        finally:
            db.close()
        secret = re.search(r"Key\s+:\s+([A-Z2-7]+)", out.getvalue()).group(1)
        start = client.post("/auth/signup", json={"phone_number": phone, "role": "lender"})
        assert start.status_code == 200 and start.json()["enrollment"] is None
        ok = client.post("/auth/verify", json={"phone_number": phone, "otp": _totp_code(secret), "role": "lender"})
        assert ok.status_code == 200, ok.text
        token = ok.json()["session_id"]
        assert client.get("/lender/applications", headers={"session-id": token}).status_code == 200

        # Disabling the account revokes its sessions and blocks new sign-ins.
        db = SessionLocal()
        try:
            manage_users.set_active(db, load_settings(), phone, False, out=io.StringIO())
        finally:
            db.close()
        assert client.get("/lender/applications", headers={"session-id": token}).status_code == 401
        assert client.post("/auth/signup", json={"phone_number": phone, "role": "lender"}).status_code == 403


def test_seed_admin_is_idempotent_and_borrower_reset_clears_the_secret(monkeypatch, capsys):
    from scripts import manage_users
    admin = _phone()
    monkeypatch.setenv("PRISM_OTP_PROVIDER", "totp")
    monkeypatch.setenv("PRISM_ADMIN_PHONE", admin)
    monkeypatch.setenv("PRISM_ADMIN_NAME", "Synthetic Admin")
    assert manage_users.main(["seed-admin"]) == 0
    assert "Key" in capsys.readouterr().out
    assert manage_users.main(["seed-admin"]) == 0
    assert "already exists" in capsys.readouterr().out
    db = SessionLocal()
    try:
        assert db.query(StaffAccount).filter_by(phone_e164=admin).one().role == "admin"
    finally:
        db.close()
    assert manage_users.main(["list"]) == 0 and "admin" in capsys.readouterr().out

    borrower = _phone()
    with provider("totp"):
        client.post("/auth/signup", json={"phone_number": borrower})
    assert manage_users.main(["reset-authenticator", "--phone", borrower]) == 0
    db = SessionLocal()
    try:
        assert db.query(User).filter_by(phone=borrower).one().totp_secret_encrypted is None
    finally:
        db.close()


# ---------------------------------------------------------------- e-mail over SMTP
@pytest.fixture
def smtp_server():
    from aiosmtpd.controller import Controller

    class Inbox:
        def __init__(self):
            self.messages = []

        async def handle_DATA(self, server, session, envelope):
            self.messages.append((envelope.rcpt_tos, envelope.content.decode("utf-8", "replace")))
            return "250 Message accepted"

    import socket
    with socket.socket() as probe:  # aiosmtpd needs a concrete port
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    inbox = Inbox()
    controller = Controller(inbox, hostname="127.0.0.1", port=port)
    controller.start()
    try:
        yield inbox, port
    finally:
        controller.stop()


def _code_from(message: str) -> str:
    return re.search(r"verification code is (\d{6})", message).group(1)


def test_email_otp_first_sign_in_registers_address_and_later_uses_it(smtp_server):
    inbox, port = smtp_server
    phone = _phone()
    env = {"PRISM_SMTP_HOST": "127.0.0.1", "PRISM_SMTP_PORT": str(port), "PRISM_SMTP_SECURITY": "none",
           "PRISM_SMTP_FROM": "prism-test@example.org"}
    with provider("email", **env):
        missing = client.post("/auth/signup", json={"phone_number": phone})
        assert missing.status_code == 422
        sent = client.post("/auth/signup", json={"phone_number": phone, "email": "synthetic.borrower@example.org"})
        assert sent.status_code == 200, sent.text
        assert "s***@example.org" in sent.json()["message"]
        rcpt, body = inbox.messages[-1]
        assert rcpt == ["synthetic.borrower@example.org"]
        code = _code_from(body)
        db = SessionLocal()
        try:
            challenge = db.query(AuthOtpChallenge).filter_by(phone_e164=phone).one()
            assert challenge.otp_hash and code not in challenge.otp_hash
        finally:
            db.close()
        assert client.post("/auth/verify", json={"phone_number": phone, "otp": code}).status_code == 200

        # Returning borrower: the code goes to the verified address, not to one typed in now.
        client.post("/auth/signup", json={"phone_number": phone, "email": "someone.else@example.org"})
        assert inbox.messages[-1][0] == ["synthetic.borrower@example.org"]


def test_email_delivery_failure_returns_503_and_keeps_no_challenge():
    phone = _phone()
    env = {"PRISM_SMTP_HOST": "127.0.0.1", "PRISM_SMTP_PORT": "9", "PRISM_SMTP_SECURITY": "none",
           "PRISM_SMTP_FROM": "prism-test@example.org", "PRISM_SMTP_TIMEOUT_SECONDS": "3"}
    with provider("email", **env):
        response = client.post("/auth/signup", json={"phone_number": phone, "email": "synthetic@example.org"})
    assert response.status_code == 503
    db = SessionLocal()
    try:
        assert db.query(AuthOtpChallenge).filter_by(phone_e164=phone).count() == 0
        assert db.query(SecurityEvent).filter_by(action="sign_in_requested", outcome="delivery_failed").count() >= 1
    finally:
        db.close()


# ---------------------------------------------------------------- self-hosted SMS gateways
@contextmanager
def fake_gateway(status: int):
    """A local HTTP server that records requests the way a gateway would receive them."""
    received = []

    class Handler(BaseHTTPRequestHandler):
        def _reply(self):
            length = int(self.headers.get("content-length") or 0)
            received.append({"method": self.command, "path": self.path, "auth": self.headers.get("authorization"),
                             "body": self.rfile.read(length).decode() if length else ""})
            self.send_response(status)
            self.end_headers()
            self.wfile.write(b'{"id":"synthetic","state":"Pending"}' if status < 300 else b"error")

        do_GET = do_POST = _reply

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}", received
    finally:
        server.shutdown()
        server.server_close()


def test_android_sms_gateway_sends_documented_request_and_code_signs_in():
    phone = _phone()
    with fake_gateway(202) as (base, received):
        env = {"PRISM_SMS_GATEWAY_URL": base + "/message", "PRISM_SMS_GATEWAY_USERNAME": "sms",
               "PRISM_SMS_GATEWAY_PASSWORD": "synthetic-password"}
        with provider("android_sms_gateway", **env):
            response = client.post("/auth/signup", json={"phone_number": phone})
            assert response.status_code == 200, response.text
            request = received[-1]
            assert request["method"] == "POST" and request["path"] == "/message"
            assert request["auth"].startswith("Basic ")
            body = json.loads(request["body"])
            assert body["phoneNumbers"] == [phone]
            code = _code_from(body["textMessage"]["text"])
            assert client.post("/auth/verify", json={"phone_number": phone, "otp": code}).status_code == 200


def test_android_sms_gateway_rejection_is_reported_not_hidden():
    with fake_gateway(401) as (base, _received):
        env = {"PRISM_SMS_GATEWAY_URL": base + "/message", "PRISM_SMS_GATEWAY_USERNAME": "sms",
               "PRISM_SMS_GATEWAY_PASSWORD": "wrong"}
        with provider("android_sms_gateway", **env):
            assert client.post("/auth/signup", json={"phone_number": _phone()}).status_code == 503


def test_kannel_sendsms_request_and_status_handling():
    phone = _phone()
    with fake_gateway(202) as (base, received):
        env = {"PRISM_KANNEL_URL": base + "/cgi-bin/sendsms", "PRISM_KANNEL_USERNAME": "prism",
               "PRISM_KANNEL_PASSWORD": "synthetic", "PRISM_KANNEL_FROM": "PRISM"}
        with provider("kannel", **env):
            assert client.post("/auth/signup", json={"phone_number": phone}).status_code == 200
        url = urlparse(received[-1]["path"])
        query = parse_qs(url.query)
        assert url.path == "/cgi-bin/sendsms" and query["to"] == [phone] and query["from"] == ["PRISM"]
        code = _code_from(query["text"][0])
        with provider("kannel", **env):
            assert client.post("/auth/verify", json={"phone_number": phone, "otp": code}).status_code == 200
    with fake_gateway(503) as (base, _received):
        env = {"PRISM_KANNEL_URL": base + "/cgi-bin/sendsms", "PRISM_KANNEL_USERNAME": "prism",
               "PRISM_KANNEL_PASSWORD": "synthetic"}
        with provider("kannel", **env):
            assert client.post("/auth/signup", json={"phone_number": _phone()}).status_code == 503


# ---------------------------------------------------------------- rate limit per client address
def test_requests_from_one_address_are_capped(monkeypatch):
    monkeypatch.setenv("PRISM_OTP_PROVIDER", "totp")
    monkeypatch.setenv("PRISM_OTP_MAX_PER_IP_PER_HOUR", "2")
    monkeypatch.setenv("PRISM_TRUST_PROXY_HEADERS", "true")
    headers = {"x-real-ip": f"198.51.100.{uuid.uuid4().int % 250}"}
    codes = [client.post("/auth/signup", json={"phone_number": _phone()}, headers=headers).status_code
             for _ in range(3)]
    assert codes == [200, 200, 429]


def test_security_events_never_contain_codes_or_full_phone_numbers():
    phone = _phone()
    with provider("totp"):
        secret = client.post("/auth/signup", json={"phone_number": phone}).json()["enrollment"]["secret"]
        code = _totp_code(secret)
        client.post("/auth/verify", json={"phone_number": phone, "otp": code})
    db = SessionLocal()
    try:
        events = db.query(SecurityEvent).filter(SecurityEvent.actor == "+91******" + phone[-4:]).all()
        assert {e.action for e in events} >= {"sign_in_requested", "sign_in_verified"}
        dump = json.dumps([[e.actor, e.details] for e in events])
        assert phone not in dump and code not in dump and secret not in dump
    finally:
        db.close()
