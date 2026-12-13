"""Tests for the PRISM-Deployment changes (all synthetic; no real personal data)."""
import os
import uuid
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import fitz
import pytest
from fastapi.testclient import TestClient

import conftest
from core import session_store
from core.config import ConfigurationError, load_settings, validate_startup
from database.db import SessionLocal
from database.models import Application, Document, User
from main import app

ROOT = Path(__file__).resolve().parent
FIXTURES = ROOT.parent / "tests" / "fixtures" / "prism_demo_validated"
client = TestClient(app)


class CapturingSender:
    name, development_only = "capture", False

    def __init__(self):
        self.sent = []

    def send(self, phone, otp):
        self.sent.append((phone, otp))


def _phone():
    return f"+9196{uuid.uuid4().int % 10**8:08d}"


def _login(phone=None, role="borrower"):
    phone = phone or _phone()
    sender = CapturingSender()
    with patch("auth.service.get_sender", return_value=sender):
        assert client.post("/auth/signup", json={"phone_number": phone, "role": role}).status_code == 200
    otp = sender.sent[-1][1]
    response = client.post("/auth/verify", json={"phone_number": phone, "otp": otp, "role": role})
    assert response.status_code == 200, response.text
    return response.json(), phone


# ---------- migrations ----------
def test_migrations_downgrade_and_upgrade_round_trip_on_a_fresh_database():
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine, inspect, text
    from sqlalchemy.engine import make_url
    name = f"prism_migr_{uuid.uuid4().hex[:8]}"
    admin = create_engine(conftest._STATE["admin_url"], isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(text(f'CREATE DATABASE "{name}"'))
    url = make_url(conftest._STATE["admin_url"]).set(database=name).render_as_string(hide_password=False)
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.attributes["database_url"] = url
    try:
        command.upgrade(cfg, "head")
        engine = create_engine(url)
        tables = set(inspect(engine).get_table_names(schema="prism"))
        assert {"users", "applications", "consents", "documents", "auth_sessions", "auth_otp_challenges",
                "document_fingerprints", "bank_cashflow_assessments", "experimental_assessments",
                "staff_accounts", "security_events"} <= tables
        command.downgrade(cfg, "0001")
        assert "auth_sessions" not in set(inspect(engine).get_table_names(schema="prism"))
        command.downgrade(cfg, "base")
        assert "users" not in set(inspect(engine).get_table_names(schema="prism"))
        command.upgrade(cfg, "head")
        with engine.connect() as c:
            assert c.execute(text("SELECT version_num FROM prism.alembic_version")).scalar() == "0003"
        engine.dispose()
    finally:
        with admin.connect() as c:
            c.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))
        admin.dispose()


# ---------- auth ----------
def test_otp_login_session_survives_process_cache_loss_and_logout_revokes():
    body, phone = _login()
    token = body["session_id"]
    assert body["application_id"] and body["role"] == "borrower"
    session_store._cache.clear()  # simulate a backend restart / another worker
    restored = session_store.get_session(token)
    assert restored is not None and restored.application_id == body["application_id"]
    assert client.post("/auth/logout", headers={"session-id": token}).status_code == 200
    assert session_store.get_session(token) is None
    assert client.get("/consent", headers={"session-id": token}).status_code == 401


def test_same_number_in_different_formats_is_one_borrower():
    phone = _phone()
    first, _ = _login(phone)
    second, _ = _login(phone[3:])  # 10-digit form without +91
    assert first["application_id"] == second["application_id"]
    assert second["is_returning_user"] is True


def test_verify_rejects_wrong_code_and_locks_after_limit():
    phone = _phone()
    with patch("auth.service.get_sender", return_value=CapturingSender()):
        client.post("/auth/signup", json={"phone_number": phone})
    codes = [client.post("/auth/verify", json={"phone_number": phone, "otp": "000000"}).status_code
             for _ in range(load_settings().otp_max_attempts + 1)]
    assert set(codes[:-1]) <= {400} and codes[-1] == 429


def test_lender_role_requires_allow_listed_number():
    response = client.post("/auth/signup", json={"phone_number": _phone(), "role": "lender"})
    assert response.status_code == 403


# ---------- consent ----------
def test_consent_is_explicit_append_only_and_withdrawal_deletes_documents():
    body, _ = _login()
    h = {"session-id": body["session_id"]}
    assert client.get("/consent", headers=h).status_code == 404
    # nothing is presumed: omitting fields means "not granted"
    assert client.post("/consent", json={"session_id": body["session_id"]}).status_code == 403
    assert client.post("/consent", json={"session_id": body["session_id"], "consent_bank": True,
                                         "consent_dpdpa": True}).status_code == 200
    assert client.post("/consent", json={"session_id": body["session_id"], "consent_bank": True,
                                         "consent_dpdpa": True, "consent_salary": True}).status_code == 200
    history = client.get("/consent/history", headers=h).json()["records"]
    assert len(history) == 2 and history[0]["salary"] is True and history[1]["salary"] is False
    upload = client.post("/assess/bank-cashflow/preview", headers=h,
                         files=[("statement_files", ("s.pdf", (FIXTURES / "Bank_Statement_2026-03.pdf").read_bytes(), "application/pdf"))])
    assert upload.status_code == 200, upload.text
    db = SessionLocal()
    try:
        docs = db.query(Document).filter_by(application_id=body["application_id"]).all()
        paths = [Path(d.storage_path) for d in docs]
        assert paths and all(p.exists() for p in paths)
    finally:
        db.close()
    withdrawn = client.post("/consent/withdraw", headers=h)
    assert withdrawn.status_code == 200 and withdrawn.json()["documents_deleted"] == len(paths)
    assert not any(p.exists() for p in paths)
    assert client.get("/consent", headers=h).json()["withdrawn"] is True
    blocked = client.post("/assess/bank-cashflow/preview", headers=h,
                          files=[("statement_files", ("s.pdf", b"%PDF-1.4", "application/pdf"))])
    assert blocked.status_code == 403


# ---------- documents ----------
def test_documents_are_encrypted_at_rest_when_a_key_is_configured(tmp_path):
    from cryptography.fernet import Fernet
    from core.document_crypto import decrypt_bytes
    from database.crud import save_document
    source = tmp_path / "synthetic.pdf"
    source.write_bytes((FIXTURES / "Bank_Statement_2026-03.pdf").read_bytes())
    db = SessionLocal()
    try:
        user = User(phone=_phone(), created_at=datetime.utcnow()); db.add(user); db.flush()
        application = Application(user_id=user.user_id, application_date=datetime.utcnow(), application_status="NEW")
        db.add(application); db.commit()
        with patch.dict(os.environ, {"PRISM_DOCUMENT_ENCRYPTION_KEY": Fernet.generate_key().decode()}):
            doc = save_document(db, application.application_id, "BANK_STATEMENT", "s.pdf", str(source))
            stored = Path(doc.storage_path).read_bytes()
            assert doc.storage_encryption == "FERNET" and stored != source.read_bytes()
            assert decrypt_bytes(stored, doc.storage_encryption) == source.read_bytes()
    finally:
        db.close()


# ---------- reviews ----------
def test_cross_application_review_flags_same_document_from_another_borrower():
    statement = [("statement_files", ("Bank_Statement_2026-03.pdf", (FIXTURES / "Bank_Statement_2026-03.pdf").read_bytes(), "application/pdf"))]
    results = []
    for _ in range(2):
        body, _ = _login()
        client.post("/consent", json={"session_id": body["session_id"], "consent_bank": True, "consent_dpdpa": True})
        response = client.post("/assess/bank-cashflow", headers={"session-id": body["session_id"]},
                               data={"assessment_profile": "auto"}, files=statement)
        assert response.status_code == 200, response.text
        results.append(response.json())
    second = results[1]["cross_application_review"]
    assert second["status"] == "REVIEW_REQUIRED"
    codes = {flag["code"] for flag in second["flags"]}
    assert {"DOCUMENT_SUBMITTED_BY_OTHER_BORROWER", "BANK_ACCOUNT_USED_BY_OTHER_BORROWER"} <= codes
    assert results[1]["score"] == results[0]["score"]  # review never changes the index
    assert results[1]["document_authenticity_review"][0]["rule_version"] == "PDF_METADATA_REVIEW_V1"


def test_pdf_metadata_review_flags_editor_and_incremental_save(tmp_path):
    from document_validation.pdf_metadata import review_pdf
    path = tmp_path / "edited.pdf"
    doc = fitz.open(); doc.new_page().insert_text((40, 40), "SYNTHETIC STATEMENT")
    doc.set_metadata({"producer": "iLovePDF", "creationDate": "D:20260301000000", "modDate": "D:20260305000000"})
    doc.save(path); doc.close()
    again = fitz.open(path); again[0].insert_text((40, 80), "edited"); again.saveIncr(); again.close()
    codes = {i["code"] for i in review_pdf(str(path))["indicators"]}
    assert {"EDITING_TOOL_PRODUCER", "MODIFIED_AFTER_CREATION", "INCREMENTAL_UPDATES"} <= codes
    clean = review_pdf(str(FIXTURES / "Bank_Statement_2026-03.pdf"))
    assert clean["status"] in {"NO_INDICATORS", "REVIEW_RECOMMENDED"} and clean["decision_use"] == "MANUAL_REVIEW_SIGNAL_ONLY"


def test_linear_shap_is_exact_and_additive_on_the_frozen_golden_trace():
    import json
    from phase2.shadow_scorecard.artifacts import load_scorecard
    from phase2.shadow_scorecard.linear_shap import shap_values
    trace = json.loads((ROOT / "phase2/outputs/phase2f/golden_shadow_trace.json").read_text())
    result = shap_values(trace["woe_values"] if "woe_values" in trace else
                         {k: v["woe"] for k, v in trace["feature_trace"].items()}, load_scorecard())
    assert result["additivity_error"] < 1e-12
    assert abs(result["logit"] - float(trace["logit"])) < 1e-9


# ---------- operations ----------
def test_ready_reports_migrated_database_and_verified_artifacts():
    response = client.get("/ready")
    assert response.status_code == 200, response.text
    assert response.json()["migration"] == "0003" and response.json()["scorecard_artifacts"] == "verified"


def test_no_legacy_mock_route_is_served():
    paths = set(app.openapi()["paths"])
    for mock in ("/upload", "/score", "/get-explanation", "/fraud", "/dashboard", "/validate",
                 "/parse/bank", "/parse/salary", "/parse/utility"):
        assert mock not in paths
        assert client.post(mock, json={}).status_code in {404, 405}


def test_integrations_report_not_configured_instead_of_fabricating():
    items = {i["key"]: i for i in client.get("/integrations/status").json()["integrations"]}
    for key in ("epfo_employment", "kyc", "aml_screening", "credit_bureau", "account_aggregator"):
        assert items[key]["status"] == "NOT_CONFIGURED"
    from integrations.external import REGISTRY
    assert REGISTRY["kyc"].verify({"name": "synthetic"}).status == "NOT_CONFIGURED"


@pytest.mark.parametrize("env,message", [
    ({"PRISM_OTP_PROVIDER": "twilio"}, "PRISM_OTP_PROVIDER must be one of"),
    ({"PRISM_OTP_PROVIDER": "email", "PRISM_SMTP_HOST": ""}, "requires PRISM_SMTP_HOST"),
    ({"PRISM_OTP_PROVIDER": "kannel", "PRISM_KANNEL_URL": ""}, "requires PRISM_KANNEL_URL"),
    ({"PRISM_SECRET_KEY": "short"}, "PRISM_SECRET_KEY is required"),
    ({"PRISM_ENV": "production", "PRISM_DOCUMENT_ENCRYPTION_KEY": ""}, "PRISM_DOCUMENT_ENCRYPTION_KEY is required"),
    ({"PRISM_ENV": "production", "PRISM_CORS_ORIGINS": "*"}, "PRISM_CORS_ORIGINS must list"),
    ({"PRISM_ENV": "staging"}, "PRISM_ENV must be"),
    ({"PRISM_ENV": "demo"}, "PRISM_ENV must be"),
])
def test_unsafe_or_incomplete_configuration_is_refused(env, message):
    with patch.dict(os.environ, env):
        with pytest.raises(ConfigurationError, match=message):
            validate_startup()


def test_complete_production_configuration_is_accepted():
    env = {"PRISM_ENV": "production", "PRISM_OTP_PROVIDER": "totp",
           "PRISM_DOCUMENT_ENCRYPTION_KEY": "x" * 44, "PRISM_ACCOUNT_REFERENCE_SALT": "salt-" * 8,
           "PRISM_CORS_ORIGINS": "https://prism.example.org"}
    with patch.dict(os.environ, env):
        assert validate_startup().is_production


def test_backend_env_file_is_loaded_before_startup_validation(tmp_path):
    """Regression (found by the fresh-clone test): main.py validated config before backend/.env was read."""
    import subprocess, sys, textwrap
    code = textwrap.dedent("""
        import os, sys
        os.environ.pop("PRISM_DATABASE_URL", None)
        from dotenv import load_dotenv
        import core.config as c
        sys.exit(0 if c.load_dotenv is load_dotenv else 1)
    """)
    assert subprocess.run([sys.executable, "-c", code], cwd=ROOT).returncode == 0
    source = (ROOT / "core" / "config.py").read_text()
    assert 'load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=False)' in source
    assert os.environ.get("PRISM_SKIP_DOTENV") == "1"  # tests are isolated from backend/.env
    assert source.index("load_dotenv(") < source.index("def load_settings")


def test_ocr_rasterises_pdfs_without_poppler(monkeypatch):
    """Regression (found when the skipped OCR tests were first run): without Poppler, pdf2image raised,
    the error was swallowed upstream and scanned PDFs were never OCR'd. PyMuPDF now renders the pages."""
    from services.ocr_service import OCRService
    monkeypatch.delenv("POPPLER_PATH", raising=False)
    monkeypatch.setattr("services.ocr_service.shutil.which", lambda name: None)
    with patch("services.ocr_service.convert_from_path", side_effect=AssertionError("Poppler must not be called")):
        pages = OCRService._rasterise_pages(str(FIXTURES / "Utility_Bill_2026-03.pdf"))
    assert len(pages) == 1
    assert pages[0].mode == "RGB" and pages[0].width > 1000  # 200 dpi render of an A4 page


def test_upload_with_wrong_file_signature_is_rejected():
    body, _ = _login()
    h = {"session-id": body["session_id"]}
    client.post("/consent", json={"session_id": body["session_id"], "consent_bank": True, "consent_dpdpa": True})
    fake = ("statement.pdf", b"MZ\x90\x00 this is not a PDF", "application/pdf")
    response = client.post("/assess/bank-cashflow", headers=h, files=[("statement_files", fake)])
    assert response.status_code == 415
    assert "does not match" in response.json()["detail"]


def test_web_server_never_lets_a_browser_keep_an_old_page():
    """After an update the browser must fetch the new index.html, not show the old app."""
    conf = (Path(__file__).resolve().parents[1] / "prism-frontend" / "nginx.conf").read_text(encoding="utf-8")
    assert 'default     "no-cache";' in conf
    assert "~^/assets/" in conf and "add_header Cache-Control $prism_cache_control always;" in conf
    # An add_header inside a location block would silently drop the server-level security headers.
    for block in conf.split("location ")[1:]:
        assert "add_header" not in block.split("}")[0]


def test_every_backend_setting_reaches_the_docker_container():
    """Settings the guides say to change in .env must be passed through by docker-compose.yml."""
    import re
    root = Path(__file__).resolve().parents[1]
    read = set(re.findall(r'"(PRISM_[A-Z0-9_]+)"', (root / "backend" / "core" / "config.py").read_text(encoding="utf-8")))
    compose = set(re.findall(r"^\s+(PRISM_[A-Z0-9_]+):", (root / "docker-compose.yml").read_text(encoding="utf-8"), re.M))
    internal = {"PRISM_SKIP_DOTENV", "PRISM_SQL_ECHO", "PRISM_DOCUMENT_STORAGE_ROOT", "PRISM_DATABASE_URL"}
    assert read - internal - compose == set()
