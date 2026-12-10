"""Retention job: delete documents older than PRISM_DOCUMENT_RETENTION_DAYS, expired sessions and old OTP challenges.

Run daily (cron / scheduled task / `docker compose run --rm backend python -m scripts.purge_expired`).
Use --dry-run to report counts without deleting anything.
"""
import argparse
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.config import load_settings  # noqa: E402
from database.crud import save_audit_event  # noqa: E402
from database.db import SessionLocal  # noqa: E402
from database.models import AuthOtpChallenge, AuthSession, Document  # noqa: E402


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    settings = load_settings()
    now = datetime.utcnow()
    cutoff = now - timedelta(days=settings.document_retention_days)
    db = SessionLocal()
    try:
        docs = db.query(Document).filter(Document.deleted_at.is_(None), Document.upload_timestamp < cutoff).all()
        sessions = db.query(AuthSession).filter(AuthSession.expires_at < now - timedelta(days=1))
        otps = db.query(AuthOtpChallenge).filter(AuthOtpChallenge.created_at < now - timedelta(days=1))
        report = {"documents": len(docs), "sessions": sessions.count(), "otp_challenges": otps.count(),
                  "retention_days": settings.document_retention_days, "dry_run": args.dry_run}
        if not args.dry_run:
            for doc in docs:
                if doc.storage_path:
                    Path(doc.storage_path).unlink(missing_ok=True)
                doc.storage_path, doc.deleted_at, doc.processing_status = None, now, "DELETED"
                save_audit_event(db, doc.application_id, "document_retention_expired", "document", "success",
                                 {"document_id": doc.document_id}, commit=False)
            sessions.delete(); otps.delete()
            db.commit()
        print(report)
        return report
    finally:
        db.close()


if __name__ == "__main__":
    main()
