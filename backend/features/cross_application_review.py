"""Cross-applicant duplicate-evidence review (loan-stacking / synthetic-identity indicator).

Compares privacy-preserving fingerprints of the documents in this application
with those of *other borrowers*:

* identical document bytes (SHA-256) submitted by a different user;
* the same bank account (HMAC account-reference token, available only when
  PRISM_ACCOUNT_REFERENCE_SALT is configured) used by a different user;
* the same borrower holding several applications with assessments in a short window.

These are manual-review indicators, never proof of fraud, and they never change
the cash-flow index. Raw account numbers are never stored or compared.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy.orm import Session

RULE_VERSION = "CROSS_APPLICATION_REVIEW_V1"
RECENT_WINDOW_DAYS = 30


def record_fingerprint(db: Session, *, document_id: int, application_id: int, user_id: int,
                       document_type: str, document_hash: str, account_reference_token: str | None) -> None:
    from database.models import DocumentFingerprint
    exists = (db.query(DocumentFingerprint)
              .filter_by(document_id=document_id, account_reference_token=account_reference_token).first())
    if exists is None:
        db.add(DocumentFingerprint(document_id=document_id, application_id=application_id, user_id=user_id,
                                   document_type=document_type, document_hash=document_hash,
                                   account_reference_token=account_reference_token,
                                   created_at=datetime.utcnow()))
        db.flush()


def review_cross_application(db: Session, *, application_id: int, user_id: int,
                             document_hashes: list[str], account_tokens: list[str | None],
                             now: datetime | None = None) -> dict:
    from database.models import Application, BankCashflowAssessment, DocumentFingerprint
    now = now or datetime.utcnow()
    tokens = sorted({t for t in account_tokens if t})
    hashes = sorted(set(document_hashes))
    flags = []
    shared_docs = (db.query(DocumentFingerprint.user_id).filter(DocumentFingerprint.document_hash.in_(hashes),
                   DocumentFingerprint.user_id != user_id).distinct().count()) if hashes else 0
    if shared_docs:
        flags.append({"code": "DOCUMENT_SUBMITTED_BY_OTHER_BORROWER", "severity": "HIGH",
                      "other_borrower_count": shared_docs,
                      "message": "An identical document was submitted by another borrower. Verify the applicant's identity and document ownership."})
    shared_accounts = (db.query(DocumentFingerprint.user_id).filter(DocumentFingerprint.account_reference_token.in_(tokens),
                       DocumentFingerprint.user_id != user_id).distinct().count()) if tokens else 0
    if shared_accounts:
        flags.append({"code": "BANK_ACCOUNT_USED_BY_OTHER_BORROWER", "severity": "HIGH",
                      "other_borrower_count": shared_accounts,
                      "message": "The same bank account appears in another borrower's application. Confirm account ownership."})
    own_apps = [a.application_id for a in db.query(Application.application_id).filter(Application.user_id == user_id).all()]
    recent_assessed = (db.query(BankCashflowAssessment.application_id)
                       .filter(BankCashflowAssessment.application_id.in_(own_apps),
                               BankCashflowAssessment.application_id != application_id,
                               BankCashflowAssessment.created_at >= now - timedelta(days=RECENT_WINDOW_DAYS))
                       .distinct().count()) if own_apps else 0
    if recent_assessed:
        flags.append({"code": "MULTIPLE_RECENT_APPLICATIONS", "severity": "MEDIUM",
                      "other_application_count": recent_assessed,
                      "message": f"This borrower has {recent_assessed} other assessed application(s) in the last {RECENT_WINDOW_DAYS} days."})
    limitations = ["Indicators compare only applications submitted to this PRISM instance; no credit-bureau or "
                   "lender-network enquiry data is available."]
    if not tokens:
        limitations.append("No account-reference token was available (PRISM_ACCOUNT_REFERENCE_SALT unset or account "
                           "number not extracted); shared-account matching was not performed.")
    return {"rule_version": RULE_VERSION, "status": "REVIEW_REQUIRED" if flags else "NO_MATCHES_FOUND",
            "flags": flags, "documents_compared": len(hashes), "account_tokens_compared": len(tokens),
            "decision_use": "MANUAL_REVIEW_SIGNAL_ONLY", "limitations": limitations}
