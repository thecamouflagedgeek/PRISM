"""Shared checks for uploaded documents: allowed types, size limit and file signature."""
from __future__ import annotations

from fastapi import HTTPException

MAX_UPLOAD_BYTES = 15 * 1024 * 1024
ALLOWED_SUFFIXES = {".pdf", ".jpg", ".jpeg", ".png"}
_SIGNATURES = {".pdf": (b"%PDF",), ".jpg": (b"\xff\xd8\xff",), ".jpeg": (b"\xff\xd8\xff",),
               ".png": (b"\x89PNG\r\n\x1a\n",)}


def check_signature(suffix: str, data: bytes) -> None:
    """Reject a file whose content does not match its extension (e.g. an executable renamed to .pdf)."""
    suffix = suffix.lower()
    if suffix not in ALLOWED_SUFFIXES:
        raise HTTPException(415, "Supported document formats are PDF, JPG, JPEG and PNG")
    head = data[:1024]
    if suffix == ".pdf":
        ok = b"%PDF" in head  # the header may follow a few bytes of junk; damaged PDFs still reach the parser
    else:
        ok = any(head.startswith(sig) for sig in _SIGNATURES[suffix])
    if not ok:
        raise HTTPException(415, f"The file content does not match its {suffix} extension")
