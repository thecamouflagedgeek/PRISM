import asyncio
from io import BytesIO
from pathlib import Path

import pytest
from fastapi import HTTPException, UploadFile
from PIL import Image
import pytesseract

from route.assessment_routes import save_temp
from ingestion.universal_pipeline import TextExtractor


SIGNATURE = {".pdf": b"%PDF-1.7\n", ".jpg": b"\xff\xd8\xff\xe0", ".jpeg": b"\xff\xd8\xff\xe0", ".png": b"\x89PNG\r\n\x1a\n"}


@pytest.mark.parametrize("filename", ["statement.pdf", "statement.jpg", "statement.jpeg", "statement.png"])
def test_supported_upload_suffix_is_preserved(filename):
    content = SIGNATURE[Path(filename).suffix] + b"synthetic file bytes"
    path = asyncio.run(save_temp(UploadFile(filename=filename, file=BytesIO(content))))
    try:
        assert Path(path).suffix == Path(filename).suffix
    finally:
        Path(path).unlink(missing_ok=True)


def test_unsupported_upload_suffix_is_rejected():
    with pytest.raises(HTTPException) as error:
        asyncio.run(save_temp(UploadFile(filename="statement.csv", file=BytesIO(b"data"))))
    assert error.value.status_code == 415


@pytest.mark.parametrize("filename", ["statement.pdf", "statement.png"])
def test_content_that_does_not_match_the_extension_is_rejected(filename):
    with pytest.raises(HTTPException) as error:
        asyncio.run(save_temp(UploadFile(filename=filename, file=BytesIO(b"MZ\x90\x00 executable bytes"))))
    assert error.value.status_code == 415


@pytest.mark.parametrize("suffix", [".jpg", ".jpeg", ".png"])
def test_image_upload_uses_ocr_and_records_extraction_method(tmp_path, monkeypatch, suffix):
    path = tmp_path / f"statement{suffix}"
    Image.new("RGB", (8, 8), "white").save(path)
    monkeypatch.setattr(pytesseract, "image_to_string", lambda image: "Bank statement sample")
    monkeypatch.setattr(pytesseract, "image_to_data", lambda image, output_type: {"conf": [91, -1]})

    extractor = TextExtractor()
    assert extractor.extract(str(path)) == "Bank statement sample"
    assert extractor.last_metadata["method"] == "ocr_image"
    assert extractor.last_metadata["ocr_used"] is True
    assert extractor.last_metadata["ocr_confidence"] == pytest.approx(0.91)


def test_llm_extraction_fails_cleanly_when_ollama_is_missing(monkeypatch):
    import subprocess
    from llm import extractor

    def missing(*args, **kwargs):
        raise FileNotFoundError("ollama")

    monkeypatch.setattr(subprocess, "run", missing)
    with pytest.raises(extractor.LlmUnavailable):
        extractor.call_llm("system", "user")


def test_payslip_month_and_net_salary_without_colons_are_read():
    from route.bank_cashflow_routes import _salary_fields_without_colons
    photographed = ("NAME : MRS.USHA SHAH\nSALARY SLIP FOR THE MONTH OF SEPTEMBER, 2026\nBASIC SALARY 30000.00\n"
                    "TOTAL 52000.00\nDeductions:\nTOTAL 2000.00\n50000.00\nNET SALARY\n")
    found = _salary_fields_without_colons(photographed)
    assert found['salary_period'][0] == 'September 2026' and found['net_salary'][0] == 50000.0
    assert _salary_fields_without_colons("Net Pay INR 52,000.00")['net_salary'][0] == 52000.0
    assert 'net_salary' not in _salary_fields_without_colons("NET SALARY\nsee attached sheet\nNAME : X")

