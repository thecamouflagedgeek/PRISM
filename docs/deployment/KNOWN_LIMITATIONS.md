# Known limitations and future work

PRISM-Deployment makes the prototype **reproducible and safer to operate**. It does **not** make
PRISM's scores suitable for lending decisions. Everything below is a deliberate, documented
boundary rather than a hidden gap.

## 1. Model validity (most important)

| Output | What it is | Validation status |
|---|---|---|
| Bank Financial Health Index V1 (300–900) | Fixed, hand-set weights over five cash-flow factors (`features/bank_health_index.py`) | **Not trained and not outcome-validated.** Arithmetic is tested; predictive validity is unknown. The 300–900 range resembles bureau scores but is **not** comparable to them. |
| Cash-flow Snapshot V1 | Same family as above, for a single statement | As above |
| Credit-card shadow scorecard (Phase 2F) | Frozen WoE + logistic regression fit on the UCI Taiwan 2005 credit-card dataset | `PHASE_2B6_INCONCLUSIVE`. Balance bins are in NT$ from 2005 and are applied to INR statements without conversion. **Not valid for Indian borrowers.** |
| Legacy WoE-LR scorecard (`scoring/`) | Trained on synthetic data | Withheld from all routes (`UNVERIFIED_REAL_WORLD`). |

**Required before any decision use:** a licensed, consented Indian dataset with repayment
outcomes; out-of-time validation (discrimination, calibration, stability, fairness); an
independent model-risk review; and recalibration. All outputs remain labelled
`NOT_FOR_CREDIT_DECISION`.

## 2. External services: interfaces only

These need commercial or regulatory access PRISM does not have. Each has an interface in
`backend/integrations/` that returns `NOT_CONFIGURED`. None fabricates a result.

| Capability | Requirement to enable |
|---|---|
| SMS OTP | Twilio credentials (adapter implemented and unit-tested against a mock transport; **not tested against the live Twilio API**). An Indian DLT-registered sender or another provider (e.g. MSG91) may be needed for production in India. |
| EPFO employment verification | Authorised EPFO/UAN verification partner + borrower consent |
| KYC (CKYC/Aadhaar/PAN) | Regulated KYC provider; RBI KYC Master Direction compliance |
| AML / sanctions screening | Screening data provider |
| Credit bureau | Credit information company membership |
| Account Aggregator | Registration as an FIU; consent-artefact flow |
| Portfolio sentiment | Licensed, labelled loan-description corpus (the repository's 20-row CSV has no provenance) |

## 3. Fraud and authenticity signals are triage aids

* Transaction fraud rules, the loan-obligation stream review, the cross-applicant review and the
  PDF-metadata review are **manual-review indicators**, not evidence of fraud, and never change
  the index.
* Cross-applicant review sees only applications on the same PRISM instance (no bureau enquiry or
  lender-network data).
* Pixel-level document forensics (ELA, font consistency, copy-move) are **not implemented**. They
  need a labelled tampering dataset to validate.

## 4. Document parsing

* The coordinate parser handles digitally generated statements with Date / Narration / Debit /
  Credit / Balance columns. Unsupported or reflowed layouts fail closed ("Review Required").
  Broad bank-format coverage is **not** claimed.
* OCR (scans, images) depends on Tesseract, with Poppler preferred for PDF rasterisation (PyMuPDF
  is used when Poppler is absent). Both are in the Docker image; the OCR tests pass there and
  natively. Only synthetic scans were tested: OCR accuracy on real-world scans is not measured.
* Salary and utility documents are supporting evidence only. The legacy `/assess` salary parser
  can call a local Ollama LLM (`qwen2.5:7b`) when present. That path is not part of the main
  workflow and is not deployed by Compose.

## 5. Verification gaps in this handover

* Docker Compose **has been executed** (fresh clone, all services healthy, E2E 30/30; testing
  report §8). It was verified on Docker Desktop for Windows (WSL 2) only, not on a Linux server.
* The CI workflow (`.github/workflows/ci.yml`) passes on GitHub Actions (backend, frontend and
  Compose jobs; testing report §8). CI runs on Ubuntu runners, not on a production host.
* Browser-level end-to-end testing (Playwright specs under `prism-frontend/e2e/`) was not run. The
  end-to-end verification was done at HTTP level against real running processes (see the testing
  report).
* 89 research tests need datasets that are not distributed (UCI, Berka, regenerated Phase 3/4
  outputs). They are excluded from the default run and reported, not faked. One module
  (`test_phase2c.py`) cannot load because its baseline file was never committed upstream.

## 6. Operational limitations

* Single-region, single-database design; no horizontal scaling beyond multiple uvicorn workers.
* No admin UI for managing lender accounts (allow-list via `PRISM_LENDER_PHONES`) and no
  lender-organisation model. Scoping is per lender phone: unassigned cases are visible to every
  allow-listed lender.
* Sessions are bearer tokens kept in browser `sessionStorage` (cleared when the tab closes). An
  XSS flaw would expose them. A strict CSP is recommended in front of production.
* No rate limiting by IP. OTP abuse is limited per phone number (attempts, cooldown, hourly cap).
* RBI and DPDPA references in the UI need legal review before any compliance claim.

## 7. Dependency security (audit of 13 Nov 2026)

`pip-audit` initially reported advisories in pillow 12.3.0, cryptography 49.0.0, python-dotenv 1.2.1
and protobuf 5.26.1; `npm audit` reported 5 (axios, @babel/core and others). Fixed by upgrading to
pillow 13.0.0, cryptography 50.0.0, python-dotenv 1.2.2 and `npm audit fix` (npm: 0 remaining).

**Accepted risk: protobuf 5.26.1 (PYSEC-2026-1805, PYSEC-2026-1806).** It is pinned below 5.27 by
`ortools<9.12`, which is required by optbinning 0.20.1, which is needed to unpickle the hash-protected
`scoring/artifacts/binning.pkl`. PRISM never parses protobuf from untrusted input; protobuf is used
only inside the OR-Tools solver during model fitting. Upgrading optbinning to 1.0.0 requires
re-validating that the frozen binning artefact loads and transforms identically. That is future work.

## 8. Future work (priority order)

1. Deploy the verified Compose stack to a Linux host with TLS termination and backups.
2. Obtain a licensed Indian lending dataset; validate and recalibrate the index, or replace it
   with a trained model.
3. Integrate an RBI Account Aggregator feed to replace PDF parsing where possible.
4. Implement the provider adapters for SMS (India DLT), KYC, EPFO and bureau as access is obtained.
5. Add a lender-organisation model, admin console, IP rate limiting and CSP.
6. Browser end-to-end tests in CI (Playwright) against the Compose stack.
