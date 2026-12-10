"""Rebuild samples/identity_mismatch/Salary_Slip_2026-03_other_person.pdf.

Copies the text of the synthetic March 2026 salary slip line by line into a new PDF and
changes only the customer name, so the cross-document identity check has something to
catch. Run from the repository root:
    python samples/make_identity_mismatch_sample.py
"""
from pathlib import Path

import fitz  # PyMuPDF

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "borrower_dossier" / "Salary_Slip_2026-03.pdf"
TARGET = HERE / "identity_mismatch" / "Salary_Slip_2026-03_other_person.pdf"

with fitz.open(SOURCE) as source:
    lines = [line.replace("Aarav Mehta", "Kavya Rao")
             for page in source for line in page.get_text().splitlines()]
out = fitz.open()
page, y = out.new_page(), 50
for line in lines:
    if y > 800:
        page, y = out.new_page(), 50
    page.insert_text((40, y), line, fontsize=9, fontname="helv")
    y += 13
out.set_metadata({"title": "SYNTHETIC TEST DOCUMENT - identity mismatch sample", "producer": "PRISM samples"})
TARGET.parent.mkdir(exist_ok=True)
out.save(TARGET, garbage=4, deflate=True)
print(f"wrote {TARGET}")
