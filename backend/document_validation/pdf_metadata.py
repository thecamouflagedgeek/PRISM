"""Rule-based PDF metadata / structure review for document-authenticity triage.

Indicators only — none of these proves tampering, and their absence does not
prove authenticity. Bank-generated statements are usually produced by a
reporting engine in one pass; the indicators below flag files that were
re-saved or produced by consumer editing tools, which a reviewer should check
against the source (e.g. a fresh download or the account aggregator feed).

Indicators
* EDITING_TOOL_PRODUCER  – Creator/Producer names a common editor/converter.
* MODIFIED_AFTER_CREATION – ModDate later than CreationDate by more than 60 s.
* INCREMENTAL_UPDATES     – more than one %%EOF / xref section (saved again after creation).
* METADATA_MISSING        – no producer and no creation date at all.
* IMAGE_ONLY_DOCUMENT     – no extractable text layer (scan/photo); cannot be checked by text rules.

Pixel-level forensics (ELA, font-consistency, copy-move detection) are NOT
implemented; they need a labelled tampering dataset to validate.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta

RULE_VERSION = "PDF_METADATA_REVIEW_V1"
EDITOR_PATTERNS = re.compile(
    r"photoshop|gimp|illustrator|inkscape|canva|ilovepdf|smallpdf|sejda|pdfescape|foxit phantom|"
    r"nitro|pdf-?xchange editor|libreoffice|microsoft.? word|wps|pdfelement|acrobat pro|"
    r"online2pdf|pdf24|soda pdf", re.I)


def _pdf_date(value: str | None):
    if not value:
        return None
    m = re.match(r"D:(\d{4})(\d{2})?(\d{2})?(\d{2})?(\d{2})?(\d{2})?", value)
    if not m:
        return None
    parts = [int(p) if p else d for p, d in zip(m.groups(), (0, 1, 1, 0, 0, 0))]
    try:
        return datetime(*parts)
    except ValueError:
        return None


def review_pdf(path: str) -> dict:
    import fitz

    indicators = []
    try:
        raw = open(path, "rb").read()
        doc = fitz.open(path)
    except Exception:
        return {"rule_version": RULE_VERSION, "status": "NOT_REVIEWABLE", "indicators": [],
                "limitations": ["File could not be opened as a PDF."]}
    if doc.needs_pass:
        return {"rule_version": RULE_VERSION, "status": "NOT_REVIEWABLE", "indicators": [],
                "limitations": ["Encrypted PDF: metadata review requires the document password."]}
    meta = doc.metadata or {}
    producer = " ".join(filter(None, [meta.get("producer"), meta.get("creator")]))
    if producer and EDITOR_PATTERNS.search(producer):
        indicators.append({"code": "EDITING_TOOL_PRODUCER", "severity": "MEDIUM",
                           "detail": "Creator/producer names an editing or conversion tool."})
    created, modified = _pdf_date(meta.get("creationDate")), _pdf_date(meta.get("modDate"))
    if created and modified and modified - created > timedelta(seconds=60):
        indicators.append({"code": "MODIFIED_AFTER_CREATION", "severity": "MEDIUM",
                           "detail": "The file was modified after it was created."})
    eof_count = raw.count(b"%%EOF")
    if eof_count > 1:
        indicators.append({"code": "INCREMENTAL_UPDATES", "severity": "MEDIUM",
                           "detail": f"The file contains {eof_count} saved revisions."})
    if not producer and not created:
        indicators.append({"code": "METADATA_MISSING", "severity": "LOW",
                           "detail": "No producer or creation date is recorded."})
    text_chars = sum(len(page.get_text("text").strip()) for page in doc)
    if text_chars == 0:
        indicators.append({"code": "IMAGE_ONLY_DOCUMENT", "severity": "LOW",
                           "detail": "No text layer; the document is a scan or photo."})
    doc.close()
    return {"rule_version": RULE_VERSION,
            "status": "REVIEW_RECOMMENDED" if any(i["severity"] != "LOW" for i in indicators) else "NO_INDICATORS",
            "indicators": indicators, "decision_use": "MANUAL_REVIEW_SIGNAL_ONLY",
            "limitations": ["Metadata can be legitimately rewritten by banks, browsers and print-to-PDF; "
                            "indicators are triage aids, not evidence of fraud.",
                            "Pixel-level forensics are not implemented."]}
