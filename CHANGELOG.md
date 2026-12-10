# Changelog

## 1.1.0 (branch `final-handover`, 10 Dec 2026)

Combined the official repository with the deployment copy and prepared it for handover to TIH
IIT Bombay. Commit list: `git log main..final-handover`. Reasons: `docs/DECISIONS.md`.

* Sign-in: authenticator app (TOTP) by default; e-mail and self-hosted SMS (SMS Gateway for
  Android, Kannel) selectable by `PRISM_OTP_PROVIDER`. Console and Twilio providers removed.
  Per-IP rate limit, `security_events` log, lender access re-checked on every request.
* Staff accounts table and `manage_users` command (seed-admin, add, list, disable, enable,
  reset-authenticator). Migration `0003`.
* Removed demo-only pages and routes, scratch scripts, untraceable sample PDFs and tracked bytecode.
  False security claims removed from the sign-in page.
* Upload type and size checks on every route; timeout for the optional Ollama parser;
  Content-Security-Policy; fonts bundled; unused frontend packages removed; npm audit clean.
* Packaging: `setup_docker.*`, `install_native.*`, `start_native.*`, `verify.*`, backup and
  restore scripts, offline bundle builder; complete `requirements.lock` used by Docker and CI.
* Synthetic `samples/`, end-to-end test covering the full borrower-to-lender flow, scorecard
  metric check against the paper.
* Documentation rewritten (`docs/README.md`); older reports moved to `docs/history/`.

## Earlier changes

All changes after the import of original PRISM `main@4369405`. Dates are 2026-11-13.
Commit hashes below are from the deployment copy's history (`D:\PRISM-Deployment`); the same changes were replayed onto `final-handover`; full messages: `git log`. File-level analysis:
[docs/history/deployment-COMPARISON_ORIGINAL_VS_DEPLOYMENT.md](docs/history/deployment-COMPARISON_ORIGINAL_VS_DEPLOYMENT.md).

## 1.0.0-deployment

* `aa1486d` Import original PRISM main@4369405 (thecamouflagedgeek/PRISM)
* `86ff244` Add Alembic migrations, validated configuration and new persistence models
* `55ebef0` Persistent OTP auth, SMS provider interface, logout and explicit consent
* `68d34df` Lender scoping, cross-applicant review, PDF metadata review, linear SHAP, readiness
* `7898eda` Root tests: add path conftest; preserve stale unit_test.py separately
* `013331d` Pin LF line endings repository-wide (.gitattributes)
* `669bd8c` Deployment: Docker Compose stack, env templates, setup scripts, CI, README, e2e smoke test
* `0ecc58c` Fix: load backend/.env before start-up configuration validation
* `f701a37` Fix consent page: required consents could not be ticked; bureau option made honest
* `bd8bee2` Security: upgrade pillow 13.0.0, cryptography 50.0.0, python-dotenv 1.2.2; npm audit fix
* `707c263` Fix platform-dependent artefact hashes and test isolation (found by fresh-clone run)
* `92ecf73` Documentation: changelog, testing report, comparison report, deployment manual, IIT Bombay TIH handover documents
* `537db3e` Fix OCR silently failing without Poppler (F11); run previously skipped OCR tests
* `5420067` Fix document-storage test isolation; cover encrypted-at-rest path (found inside Docker)
* `7d4b829` Record Docker Compose verification
* `0a6d67c` Require PRISM_ACCOUNT_REFERENCE_SALT in Compose; CI creates .env with generated secrets (found by first CI run)
* `decbb2e` CI: fix .env generation step
* (next commit) Record GitHub Actions results

### Highlights
* **Added:** Alembic migrations; DB-backed hashed OTP and sessions with lockout, cooldown, logout;
  Twilio SMS adapter; explicit append-only consent with withdrawal and document deletion; Fernet
  encryption at rest and a retention job; lender case scoping and masking; cross-applicant
  duplicate review; PDF metadata review; exact linear SHAP for the frozen card scorecard;
  `NOT_CONFIGURED` interfaces for EPFO/KYC/AML/bureau/AA; `/ready`, `/integrations/status`;
  Docker Compose, setup scripts, CI, e2e smoke test.
* **Fixed:** truncated wrapped bank narrations; unrecognised `Customer:` and pipe-separated identity
  fields; consent read from process memory in `/assess`; pre-ticked consent; required consents
  untickable; misleading bureau consent text; `.env` loaded too late; platform-dependent artefact
  hashes; test dependence on the developer's shell and `.env`; `GET /consent` 500; exception text in
  500 responses; vulnerable dependencies.
* **Removed from the app (kept in `backend/legacy/`):** ten never-mounted route modules (six returned
  hardcoded scores or validation results) and the broken `core/scorer.py`; suspicious `joLib`
  dependency; UTF-16 root `requirements.txt`.
* **Not imported:** 28 PDFs of unverified provenance and 4 bytecode files (see
  `docs/history/deployment-ORIGINAL_IMPORT.md`).
