"""OTP security tests against the real (test) PostgreSQL database. No OTP is written to test output.

PRISM-Deployment rewrite of the original in-memory tests; every original
property is retained (secure 6-digit code, no stdout, single use, expiry,
no code in logs, fail-closed when delivery is not configured) and lockout, cooldown,
keyed hashing and normalisation are added.
"""
import io
import logging
import os
import uuid
from contextlib import redirect_stdout
from datetime import datetime, timedelta
from unittest.mock import patch

import pytest
from fastapi import HTTPException

from auth import service
from auth.otp import OtpLocked, OtpRateLimited, generate_otp, verify_otp
from auth.phone import InvalidPhoneNumber, mask_phone, normalize_phone
from core.config import load_settings
from database.db import SessionLocal
from database.models import AuthOtpChallenge


def _phone():
    return f"+9198{uuid.uuid4().int % 10**8:08d}"


@pytest.fixture
def db():
    session = SessionLocal()
    yield session
    session.rollback()
    session.close()


def test_otp_is_six_digits_secure_random_and_only_hash_is_stored(db):
    phone = _phone()
    with patch("auth.otp.secrets.randbelow", return_value=899999) as randbelow:
        otp, challenge = generate_otp(db, phone, "borrower")
    assert otp == "999999"
    randbelow.assert_called_once_with(900000)
    assert challenge.otp_hash != otp and len(challenge.otp_hash) == 64 and otp not in challenge.otp_hash


def test_generation_writes_nothing_to_stdout(db):
    output = io.StringIO()
    phone = _phone()
    with redirect_stdout(output):
        otp, _ = generate_otp(db, phone, "borrower")
    assert output.getvalue() == ""


def test_single_use_and_expiry(db):
    phone = _phone()
    otp, _ = generate_otp(db, phone, "borrower")
    assert verify_otp(db, phone, otp, "borrower") is True
    assert verify_otp(db, phone, otp, "borrower") is False
    phone2 = _phone()
    otp2, _ = generate_otp(db, phone2, "borrower")
    later = datetime.utcnow() + timedelta(minutes=load_settings().otp_ttl_minutes + 1)
    assert verify_otp(db, phone2, otp2, "borrower", now=later) is False


def test_lockout_after_max_attempts_even_with_correct_code(db):
    phone = _phone()
    otp, _ = generate_otp(db, phone, "borrower")
    wrong = "000000" if otp != "000000" else "111111"
    for _ in range(load_settings().otp_max_attempts):
        assert verify_otp(db, phone, wrong, "borrower") is False
    with pytest.raises(OtpLocked):
        verify_otp(db, phone, otp, "borrower")


def test_resend_cooldown_and_hourly_cap(db):
    phone = _phone()
    with patch.dict(os.environ, {"PRISM_OTP_RESEND_COOLDOWN_SECONDS": "30"}):
        generate_otp(db, phone, "borrower")
        with pytest.raises(OtpRateLimited):
            generate_otp(db, phone, "borrower")
    phone2 = _phone()
    start = datetime.utcnow()
    with patch.dict(os.environ, {"PRISM_OTP_RESEND_COOLDOWN_SECONDS": "0", "PRISM_OTP_MAX_PER_HOUR": "3"}):
        for i in range(3):
            generate_otp(db, phone2, "borrower", now=start + timedelta(seconds=i))
        with pytest.raises(OtpRateLimited):
            generate_otp(db, phone2, "borrower", now=start + timedelta(seconds=5))


def test_new_code_supersedes_old_one(db):
    phone = _phone()
    first, _ = generate_otp(db, phone, "borrower")
    second, _ = generate_otp(db, phone, "borrower", now=datetime.utcnow() + timedelta(seconds=1))
    if first != second:
        assert verify_otp(db, phone, first, "borrower") is False
    assert verify_otp(db, phone, second, "borrower") is True


def test_phone_normalisation_and_masking():
    assert normalize_phone("98765 43210") == "+919876543210"
    assert normalize_phone("+91-98765-43210") == "+919876543210"
    assert normalize_phone("0091 98765 43210") == "+919876543210"
    with pytest.raises(InvalidPhoneNumber):
        normalize_phone("synthetic-test-recipient")
    assert mask_phone("+919876543210") == "+91******3210"


@pytest.mark.parametrize("env", [
    {"PRISM_OTP_PROVIDER": "email", "PRISM_SMTP_HOST": "", "PRISM_SMTP_FROM": ""},
    {"PRISM_OTP_PROVIDER": "android_sms_gateway", "PRISM_SMS_GATEWAY_URL": ""},
    {"PRISM_OTP_PROVIDER": "kannel", "PRISM_KANNEL_URL": ""},
])
def test_unconfigured_delivery_fails_closed_without_creating_a_challenge(db, env):
    phone = _phone()
    with patch.dict(os.environ, env), patch("auth.otp.secrets.randbelow") as randbelow:
        with pytest.raises(HTTPException) as caught:
            service.signup(db, phone, email="synthetic.borrower@example.org")
    assert caught.value.status_code == 503
    randbelow.assert_not_called()
    assert db.query(AuthOtpChallenge).filter_by(phone_e164=phone).count() == 0


def test_no_code_is_ever_written_to_the_log(db, caplog):
    sent = []

    class Capture:
        name, channel = "capture", "sms"

        def send(self, destination, otp):
            sent.append(otp)

    phone = _phone()
    with caplog.at_level(logging.DEBUG), patch("auth.service.get_sender", return_value=Capture()):
        response = service.signup(db, phone)
        service.verify(db, phone, sent[-1])
    assert sent and sent[-1] not in caplog.text and sent[-1] not in str(response)
    assert phone not in caplog.text
