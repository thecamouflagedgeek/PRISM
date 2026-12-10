"""HTTP integration checks for the active upload-to-assessment endpoint."""
import json
from pathlib import Path
import socket
import threading
import time
import urllib.error
import urllib.request
import uuid
import unittest

import shutil
from datetime import datetime

import pytest
import uvicorn

from core.session_store import create_session
from database.crud import save_consent
from database.db import SessionLocal
from database.models import Application, User
from main import app


ROOT = Path(__file__).parent
# PRISM-Deployment: the original used backend/temp/HDFC_Bank_Statement.pdf and temp/12.pdf, whose
# provenance is unverified (not imported). These labelled synthetic fixtures replace them.
FIXTURES = ROOT.parent / "tests" / "fixtures" / "prism_demo_validated"
SYNTHETIC_BANK = FIXTURES / "Bank_Statement_2026-03.pdf"   # > 180 days old relative to the audit date -> stale
SYNTHETIC_UTILITY = FIXTURES / "Utility_Bill_2026-03.pdf"


def scanned_copy(pdf_path: Path) -> bytes:
    """Rasterise a synthetic PDF into an image-only PDF (a genuine 'scanned' document, built at test time)."""
    import fitz
    source = fitz.open(pdf_path)
    out = fitz.open()
    for page in source:
        pix = page.get_pixmap(dpi=200)
        new = out.new_page(width=page.rect.width, height=page.rect.height)
        new.insert_image(new.rect, stream=pix.tobytes("png"))
    return out.tobytes()


def borrower_session(utility_consent: bool):
    db = SessionLocal()
    try:
        user = User(phone=f"+9197{uuid.uuid4().int % 10**8:08d}", created_at=datetime.utcnow())
        db.add(user); db.flush()
        application = Application(user_id=user.user_id, application_date=datetime.utcnow(), application_status="IN_PROGRESS")
        db.add(application); db.commit()
        save_consent(db, application.application_id, True, False, utility_consent, True)
        return create_session(user.phone, user_id=user.user_id, application_id=application.application_id, role="borrower")
    finally:
        db.close()


class AssessEndpointTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            cls.port = sock.getsockname()[1]
        cls.server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=cls.port, log_level="critical"))
        cls.thread = threading.Thread(target=cls.server.run, daemon=True)
        cls.thread.start()
        for _ in range(100):
            if cls.server.started:
                break
            time.sleep(0.1)
        if not cls.server.started:
            raise RuntimeError("Test ASGI server failed to start")

    @classmethod
    def tearDownClass(cls):
        cls.server.should_exit = True
        cls.thread.join(timeout=5)

    def post_assess(self, bank_bytes, utility_bytes=None):
        session = borrower_session(utility_consent=utility_bytes is not None)
        boundary = "----PRISM" + uuid.uuid4().hex
        parts = []
        files = [("bank_file", "bank.pdf", bank_bytes)]
        if utility_bytes is not None:
            files.append(("utility_file", "utility.pdf", utility_bytes))
        for field, filename, content in files:
            parts.append((f"--{boundary}\r\nContent-Disposition: form-data; name=\"{field}\"; filename=\"{filename}\"\r\n"
                "Content-Type: application/pdf\r\n\r\n").encode() + content + b"\r\n")
        parts.append(f"--{boundary}--\r\n".encode())
        request = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/assess", data=b"".join(parts), method="POST",
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}", "session-id": session.session_id})
        with urllib.request.urlopen(request, timeout=90) as response:
            return response.status, json.loads(response.read())

    def test_machine_readable_stale_bank_document_is_insufficient(self):
        bank = SYNTHETIC_BANK.read_bytes()
        http_status, body = self.post_assess(bank)
        self.assertEqual(http_status, 200)
        self.assertEqual(body["status"], "INSUFFICIENT_EXPERIMENTAL_EVIDENCE")
        self.assertIsNone(body["pd"])
        self.assertIsNone(body["display_score"])
        self.assertIn("CREDIT_CARD_STATEMENT_AND_REPAYMENT_HISTORY_REQUIRED", body["data_sufficiency"]["reasons"])
        self.assertIn("bank_document_stale", body["warnings"])
        # Synthetic fixture is parsed by the native coordinate table reader (original HDFC sample used text).
        self.assertIn(body["extraction"]["bank"]["method"], {"native_text", "native_coordinates"})

    @pytest.mark.skipif(shutil.which("tesseract") is None, reason="Tesseract OCR is not installed (installed in the Docker image)")
    def test_scanned_utility_uses_ocr_but_still_gates_on_history_and_quality(self):
        bank = SYNTHETIC_BANK.read_bytes()
        scanned_utility = scanned_copy(SYNTHETIC_UTILITY)
        http_status, body = self.post_assess(bank, scanned_utility)
        self.assertEqual(http_status, 200)
        self.assertEqual(body["status"], "INSUFFICIENT_EXPERIMENTAL_EVIDENCE")
        self.assertIsNone(body["pd"])
        metadata = body["extraction"]["utility"]
        self.assertTrue(metadata["ocr_used"])
        self.assertGreater(metadata["ocr_confidence"], 0)
        self.assertIn("insufficient_utility_history", body["warnings"])
        # The original asserted "quality low" for its unverified, poor-quality scan (temp/12.pdf, not
        # imported). This synthetic scan is clean, so check the gate itself: the warning must appear
        # exactly when the reported quality is below the configured minimum.
        from scoring.risk_scorer import SUFFICIENCY_CONFIG
        quality_low = float(metadata["quality_score"]) < SUFFICIENCY_CONFIG["minimum_extraction_quality"]
        self.assertEqual("utility_extraction_quality_low" in body["warnings"], quality_low)

    def test_malformed_document_returns_no_score(self):
        # Bytes that are not a PDF at all are refused before parsing (file-signature check).
        with self.assertRaises(urllib.error.HTTPError) as refused:
            self.post_assess(b"not a valid PDF")
        self.assertEqual(refused.exception.code, 415)
        # A damaged PDF reaches the parser and still produces no score.
        http_status, body = self.post_assess(b"%PDF-1.4 damaged synthetic file")
        self.assertEqual(http_status, 200)
        self.assertEqual(body["status"], "INSUFFICIENT_EXPERIMENTAL_EVIDENCE")
        self.assertIsNone(body["pd"])
        self.assertIsNone(body["display_score"])
        self.assertIn("bank_extraction_failed", body["warnings"])
        self.assertIn("warning", body["extraction"]["bank"])

    def test_response_uses_canonical_frontend_fields(self):
        bank = SYNTHETIC_BANK.read_bytes()
        _, body = self.post_assess(bank)
        for field in ("application_id", "assessment_id", "assessment_status", "model_version", "score",
                      "probability_of_default", "risk_tier", "feature_coverage", "feature_values",
                      "woe_values", "feature_contributions", "reason_codes", "improvement_recommendations",
                      "document_findings", "fraud_findings", "assessment_timestamp", "display_score",
                      "status", "data_sufficiency", "extraction", "warnings", "supporting_intelligence"):
            self.assertIn(field, body)
        self.assertEqual(body["assessment_status"], "INSUFFICIENT_EVIDENCE")
        self.assertIsNone(body["score"])
        self.assertIsNone(body["probability_of_default"])
        self.assertIsNone(body["risk_tier"])
        self.assertEqual(body["feature_coverage"], 0.0)
        self.assertNotIn("confidence", body)
        for alias in ("risk_score", "confidence_score", "shap_reasons"):
            self.assertNotIn(alias, body)


if __name__ == "__main__":
    unittest.main()
