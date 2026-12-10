"""At-rest encryption for stored borrower documents (Fernet: AES-128-CBC + HMAC-SHA256).

Set PRISM_DOCUMENT_ENCRYPTION_KEY to a key from
``python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"``.
Without a key (development only) files are stored as-is and labelled ``NONE``;
production start-up refuses to run without a key (core/config.py).
"""
import os

from cryptography.fernet import Fernet, InvalidToken


def _fernet():
    key = os.getenv("PRISM_DOCUMENT_ENCRYPTION_KEY")
    return Fernet(key.encode()) if key else None


def encryption_label() -> str:
    return "FERNET" if _fernet() else "NONE"


def encrypt_bytes(data: bytes) -> bytes:
    f = _fernet()
    return f.encrypt(data) if f else data


def decrypt_bytes(data: bytes, label: str) -> bytes:
    if label == "NONE":
        return data
    f = _fernet()
    if f is None:
        raise RuntimeError("Document is encrypted but PRISM_DOCUMENT_ENCRYPTION_KEY is not configured")
    try:
        return f.decrypt(data)
    except InvalidToken as exc:
        raise RuntimeError("Stored document could not be decrypted with the configured key") from exc
