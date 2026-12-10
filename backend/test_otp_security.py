"""OTP security tests against the real (test) PostgreSQL database. No OTP is written to test output.

PRISM-Deployment rewrite of the original in-memory tests; every original
property is retained (secure 6-digit code, no stdout, single use, expiry,
development-only labelled logging, fail-closed outside development, no logging
under pytest) and lockout, cooldown, hashing and normalisation are added.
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


def test_development_console_logs_only_labelled_otp_and_message_is_honest(db):
    output = io.StringIO()
    handler = logging.StreamHandler(output)
    logger = logging.getLogger("auth.otp")
    logger.addHandler(handler)
    phone = _phone()
    env = {"PRISM_ENV": "development", "PRISM_OTP_LOGGING": "true", "PRISM_OTP_PROVIDER": "console"}
    try:
        with patch.dict(os.environ, env), patch("integrations.sms.os.getenv",
                side_effect=lambda k, d=None: None if k == "PYTEST_CURRENT_TEST" else os.environ.get(k, d)), \
             patch("auth.otp.secrets.randbelow", return_value=123456):
            response = service.signup(db, phone)
    finally:
        logger.removeHandler(handler)
        handler.close()
    logged = output.getvalue()
    assert "DEVELOPMENT-ONLY OTP: 223456" in logged
    assert phone not in logged and phone[-10:] not in logged
    assert "223456" not in response["message"]
    assert "No SMS was sent" in response["message"]


@pytest.mark.parametrize("env", [
    {"PRISM_ENV": "production", "PRISM_OTP_LOGGING": "true", "PRISM_OTP_PROVIDER": "console"},
    {"PRISM_ENV": "test", "PRISM_OTP_LOGGING": "true", "PRISM_OTP_PROVIDER": "console"},
    {"PRISM_ENV": "development", "PRISM_OTP_PROVIDER": "console"},
    {"PRISM_ENV": "development", "PRISM_OTP_PROVIDER": "twilio"},  # twilio without credentials
])
def test_unconfigured_delivery_fails_closed_without_creating_a_challenge(db, env):
    phone = _phone()
    with patch.dict(os.environ, env), patch("auth.otp.secrets.randbelow") as randbelow:
        with pytest.raises(HTTPException) as caught:
            service.signup(db, phone)
    assert caught.value.status_code == 503
    randbelow.assert_not_called()
    assert db.query(AuthOtpChallenge).filter_by(phone_e164=phone).count() == 0


def test_pytest_process_never_enables_console_otp_logging(db):
    output = io.StringIO()
    handler = logging.StreamHandler(output)
    logger = logging.getLogger("auth.otp")
    logger.addHandler(handler)
    try:
        with patch.dict(os.environ, {"PRISM_ENV": "development", "PRISM_OTP_LOGGING": "true",
                                     "PYTEST_CURRENT_TEST": "test-otp-policy"}):
            with pytest.raises(HTTPException) as caught:
                service.signup(db, _phone())
    finally:
        logger.removeHandler(handler)
        handler.close()
    assert caught.value.status_code == 503
    assert output.getvalue() == ""
