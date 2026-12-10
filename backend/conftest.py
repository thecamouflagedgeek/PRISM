"""Test harness: an isolated, throw-away PostgreSQL database migrated with Alembic.

Database selection (never the developer's configured database):
* PRISM_TEST_DATABASE_URL (a server you control; a fresh database is created on it), or
* an embedded PostgreSQL started with ``pgserver`` (requirements-dev.txt).

Environment is fixed *before* any backend module is imported, because
``database.db`` reads PRISM_DATABASE_URL at import time.
"""
from __future__ import annotations

import os
import shutil
import tempfile
import uuid
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parent
_STATE: dict = {}

# Modules whose tests need research inputs that are not distributed with the
# repository (UCI/Berka source data, regenerated Phase 3/4 outputs, a missing
# Phase 2C baseline) or assert historical snapshot hashes of research phases.
RESEARCH_MODULES = {
    "phase2/tests/test_phase2b.py": "needs Berka/UCI-derived Phase 2A/2B cohort files (not distributed)",
    "phase2/tests/test_phase2c.py": "needs phase2/feature_compatibility/protected_hashes_before.json (missing in original)",
    "phase2/tests/test_semisynthetic.py": "needs Berka source cohort files (not distributed)",
    "phase2/tests/test_credit_evidence_contract.py::test_production_and_phase2b6_hashes_unchanged":
        "asserts a historical research-phase snapshot of production files",
    "phase2/tests/test_phase2f_shadow_scorecard.py::test_reference_phase2b6_test_predictions_reproduced_without_fitting":
        "needs Phase 2B.6 reference prediction file derived from UCI data (not distributed)",
    "phase3/tests/test_phase3s1.py": "needs regenerated Phase 3 outputs (not distributed)",
    "phase3/tests/test_phase3s2.py": "needs regenerated Phase 3 outputs (not distributed)",
    "phase3/tests/test_phase3s_outputs.py": "needs regenerated Phase 3 outputs (not distributed)",
    "phase4/tests/test_demo_api.py": "needs Phase 4 demo scenarios built from Phase 3 outputs (not distributed)",
}


def _test_database_url() -> str:
    base = os.getenv("PRISM_TEST_DATABASE_URL")
    if not base:
        import pgserver
        data_dir = tempfile.mkdtemp(prefix="prism-test-pg-")
        server = pgserver.get_server(data_dir, cleanup_mode="stop")
        _STATE["server"], _STATE["data_dir"] = server, data_dir
        base = server.get_uri()
    from sqlalchemy import create_engine, text
    from sqlalchemy.engine import make_url
    name = f"prism_test_{uuid.uuid4().hex[:10]}"
    admin = create_engine(base, isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text(f'CREATE DATABASE "{name}"'))
    admin.dispose()
    _STATE["admin_url"], _STATE["db_name"] = base, name
    return make_url(base).set(database=name).render_as_string(hide_password=False)


def pytest_configure(config):
    config.addinivalue_line("markers", "research: needs research inputs not distributed with the repository")
    if not config.option.basetemp:
        # Own temp root: avoids the shared %TEMP%/pytest-of-<user> folder, which locked-down hosts may deny.
        config.option.basetemp = tempfile.mkdtemp(prefix="prism-pytest-")
        _STATE["basetemp"] = config.option.basetemp
    storage = tempfile.mkdtemp(prefix="prism-test-storage-")
    _STATE["storage"] = storage
    os.environ.update({
        # Never read the developer's backend/.env during tests.
        "PRISM_SKIP_DOTENV": "1",
        "PRISM_ENV": "test",
        "PRISM_DOCUMENT_STORAGE_ROOT": storage,
        "PRISM_LENDER_PHONES": os.getenv("PRISM_LENDER_PHONES", "+919000000001"),
        "PRISM_OTP_RESEND_COOLDOWN_SECONDS": "0",
        # Test-only HMAC salt for account-reference linkage. Several original tests silently
        # depended on a salt being present in the developer's shell.
        "PRISM_ACCOUNT_REFERENCE_SALT": os.getenv("PRISM_ACCOUNT_REFERENCE_SALT", "prism-test-only-account-salt"),
        # Test-only secret. Sign-in tests that need another provider set it explicitly; the
        # rest replace the SMS sender with an in-memory one (auth.service.get_sender).
        "PRISM_SECRET_KEY": "prism-test-only-secret-key-not-for-any-real-deployment",
        "PRISM_OTP_PROVIDER": "android_sms_gateway",
        "PRISM_SMS_GATEWAY_URL": "http://127.0.0.1:9/message",
        "PRISM_SMS_GATEWAY_USERNAME": "test",
        "PRISM_SMS_GATEWAY_PASSWORD": "test",
    })
    url = _test_database_url()
    os.environ["PRISM_DATABASE_URL"] = url
    from alembic import command
    from alembic.config import Config
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.attributes["database_url"] = url
    command.upgrade(cfg, "head")


def pytest_unconfigure(config):
    try:
        from database.db import engine
        engine.dispose()
    except Exception:
        pass
    server = _STATE.get("server")
    if server is not None:
        try:
            server.cleanup()
        except Exception:
            pass
    for key in ("storage", "data_dir", "basetemp"):
        if _STATE.get(key):
            shutil.rmtree(_STATE[key], ignore_errors=True)


def pytest_collection_modifyitems(config, items):
    for item in items:
        rel = Path(str(item.fspath)).resolve().relative_to(BACKEND).as_posix() if BACKEND in Path(str(item.fspath)).resolve().parents else ""
        reason = RESEARCH_MODULES.get(f"{rel}::{item.name}") or RESEARCH_MODULES.get(rel)
        if reason:
            item.add_marker(pytest.mark.research(reason=reason))


PHASE2C_BASELINE = BACKEND / "phase2" / "feature_compatibility" / "protected_hashes_before.json"
UNCOLLECTABLE: list[str] = []


def pytest_ignore_collect(collection_path, config):
    path = Path(str(collection_path))
    # Legacy, never-mounted code is preserved for provenance only.
    if "legacy" in path.parts:
        return True
    # test_phase2c reads its baseline at import time; the file was never committed upstream.
    if path.name == "test_phase2c.py" and not PHASE2C_BASELINE.exists():
        UNCOLLECTABLE.append("phase2/tests/test_phase2c.py (missing protected_hashes_before.json in original repository)")
        return True
    return None


def pytest_terminal_summary(terminalreporter):
    for item in sorted(set(UNCOLLECTABLE)):
        terminalreporter.write_line(f"NOT COLLECTED (research input missing): {item}", yellow=True)
