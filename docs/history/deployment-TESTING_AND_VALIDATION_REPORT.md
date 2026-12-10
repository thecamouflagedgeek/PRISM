# Testing and validation report

* **Date:** 13 November 2026
* **Code under test:** PRISM-Deployment `main@707c263` for the local-process path (§2–§4);
  `main@537db3e` for native OCR; `main@5420067` for the Docker Compose path (§8).
* **Verification host:** Windows 11, CPython 3.12.7 (venvs built from the repository's requirement
  files), Node 22.12.0 / npm 11.0.0, embedded PostgreSQL 16.2 (`pgserver`). Native OCR: Tesseract
  (no Poppler; PyMuPDF rasterisation). Docker: Docker Desktop 4.99.0 (WSL 2), Engine 29.9.3,
  Compose 5.7.0.
* All documents used are labelled synthetic fixtures. No real personal or financial data was used.

## 1. Summary

| Check | Result |
|---|---|
| Fresh clone → documented setup → migrations → API ready | **Pass** |
| End-to-end HTTP workflow (borrower + lender), fresh clone | **30 / 30 steps passed** |
| Sessions survive a real backend restart; logout revokes | **Pass** |
| Browser: login → OTP → consent → upload page (fresh clone) | **Pass** (after a fix found by this test); file upload through the browser **not done** (see §6) |
| Backend test suite (default), clean venv | **422 passed, 0 failed, 6 skipped** (stated reasons), 89 research tests deselected |
| Backend test suite inside the fresh clone (with its real `backend/.env`) | **422 passed, 0 failed, 6 skipped** |
| Backend suite with native Tesseract (`537db3e`, OCR tests no longer skipped) | **425 passed, 0 failed, 4 skipped** (private samples) |
| Root unit tests | **4 passed** |
| Research test subset (`-m research`) | 32 passed, 54 failed, 3 errors: **expected**, needs undistributed datasets (§4) |
| Migrations: upgrade, downgrade to base, re-upgrade on an empty DB | **Pass** |
| Frontend lint / contract tests / production build | **0 problems / 13 of 13 / built** |
| `npm audit` | **0 vulnerabilities** (after `npm audit fix`) |
| `pip-audit` (backend runtime) | only protobuf PYSEC-2026-1805/1806 remain: accepted, documented risk |
| Secret scan of the new repository's full history | **No credentials** (5 pattern hits, all placeholders); no excluded documents |
| Docker Compose: fresh clone → `docker compose up --build -d --wait` | **Pass**: db, backend, web all healthy (§8) |
| `/api/health`, `/api/ready` through the nginx proxy | **Pass** (migration 0002, artefacts verified) |
| End-to-end workflow against the Compose stack | **30 / 30 steps passed** |
| OCR tests inside the backend container (Tesseract 5.5.0, Poppler 25.03) | **12 passed, 0 failed** |
| Full backend suite inside the backend container | **426 passed, 0 failed, 4 skipped** (private samples) |
| GitHub Actions CI (backend, frontend, Compose + E2E jobs) | **Pass** at `decbb2e` (§8); first run found defect 8 |

## 2. Fresh-machine procedure (as a new user would do it)

1. `git clone D:\PRISM-Deployment <empty dir>`: one branch (`main`), LF line endings.
2. `scripts\setup_local.ps1`: new `.venv`, all requirements installed, `npm ci`, `backend/.env`
   created with a generated encryption key and salt. Exit 0.
3. `scripts/local_postgres.py`: embedded PostgreSQL; URL copied into `backend/.env`.
4. `alembic upgrade head`: `-> 0001`, `0001 -> 0002`; `alembic current` = `0002 (head)`.
5. `uvicorn main:app`: `/ready` → `{"status":"ready","database":"connected","migration":"0002","scorecard_artifacts":"verified"}`.
6. `scripts/e2e_smoke.py --otp-log backend/backend.log`: exit 0.

**Defects found by this procedure and fixed (with regression tests):**

| # | Defect | Fix commit |
|---|---|---|
| 1 | API refused to start: `.env` was loaded after configuration validation | `0ecc58c` |
| 2 | Consent page: required consents could not be ticked once nothing was pre-ticked (browser test) | `f701a37` |
| 3 | Bureau consent option claimed CIBIL data would be added; no integration exists | `f701a37` |
| 4 | Hash-protected artefacts failed verification in any LF checkout (hashes recorded over CRLF bytes; also affects the original repository) | `707c263` |
| 5 | Tests read the developer's `backend/.env` (an encryption key changed a storage test) | `707c263` |
| 6 | F11: scanned PDFs silently not OCR'd when Poppler is absent (found by running OCR tests natively) | `537db3e` |
| 7 | Storage test still failed when the key came from the process environment (Docker container); encrypted path now has its own test | `5420067` |
| 8 | `.env.example` shipped `PRISM_ACCOUNT_REFERENCE_SALT` blank and Compose started anyway; every bank assessment then failed closed ("Account reference not verified"). Found by the first CI run (E2E 17 passed, 2 failed). Compose now requires the salt; CI generates secrets as the manual instructs | `0a6d67c`, `decbb2e` |

## 3. End-to-end workflow (`scripts/e2e_smoke.py`, fresh clone at `707c263`)

All against the real running API, real PostgreSQL and HTTP multipart uploads:

| # | Step | Result / observed value |
|---|---|---|
| 1–2 | `/health`, `/ready` | 200; migration 0002; artefacts verified |
| 3–4 | Borrower OTP request + verify | 200; "No SMS was sent" stated honestly |
| 5–6 | Consent: 404 before; explicit consent recorded | pass |
| 7 | Extraction preview (1 statement) | 8 transactions |
| 8 | Bank cash-flow assessment: 6 statements + 6 salary slips + 6 utility bills | **score 775**, `BANK_FINANCIAL_HEALTH_INDEX_V1` |
| 9–14 | Contributions, fraud findings, loan-obligation review, cross-applicant review, metadata review (6 documents), `NOT_FOR_CREDIT_DECISION` | present |
| 15–19 | Latest, history, what-if, PDF report (`%PDF`), tenure comparison | pass |
| 20 | Credit-card statements (6), frozen scorecard | `SCORED`, shadow score 454.64, **SHAP attached** |
| 21–22 | Lender OTP request + verify (allow-listed) | pass |
| 23–27 | Lender list (phone masked), detail with bank assessment, assign (`assigned_to_me`), audit events, borrower token refused on lender API (403) | pass |
| 28 | Consent withdrawal | **24 stored documents deleted** |
| 29 | Processing after withdrawal | 403 |
| 30 | Logged-out token | 401 |

The index value 775 is the same as the original project's own recorded regression value for this
synthetic six-month dossier (`test_native_bank_layout.py`). No code was tuned to produce it. It is a
fixture regression value, **not** evidence of predictive validity.

## 4. Backend tests in detail

* Harness: every run creates a new PostgreSQL database and migrates it with Alembic. It never uses
  `PRISM_DATABASE_URL` or `backend/.env`.
* **Skipped (6) at `707c263`, each with its stated reason:** Tesseract/Poppler not installed (2);
  private real-document compatibility samples not distributed (4). From `537db3e` the two OCR
  tests run (natively and in Docker); only the 4 private-sample skips remain.
* **Not collected (1):** `phase2/tests/test_phase2c.py`. Its baseline
  `protected_hashes_before.json` was never committed in the original repository.
* **Research subset** (`pytest -m research`, 89 tests): 32 passed, 54 failed, 3 errors. Failures
  are `FileNotFoundError` on UCI/Berka source data and regenerated Phase 3/4 outputs, which are not
  distributed (licence and size). Not faked, not silenced. Run them after restoring the inputs.
* **Original baseline for comparison:** on the original `main@4369405` (same host, DB unreachable):
  1 collection error; 412 passed, 57 failed, 20 errors. With the original code against its own
  schema (legacy SQL 000–004), the core bank-flow tests
  `test_exact_dossier_persistence_gates_and_repaired_bank`, `test_consented_preview_and_auto_index`
  and `test_latest_failed_history_does_not_hide_scored_bank` also failed, showing inherited defects
  rather than regressions. All three pass in PRISM-Deployment.

New tests added: `test_deployment_hardening.py` (18 tests: migrations round trip, persistent auth,
phone normalisation, lockout, lender allow-list, consent lifecycle, encryption, cross-applicant
review, metadata review, linear SHAP additivity, readiness, mock routes not served, integrations
status, production config refusal (3), Twilio failure handling, `.env` regression), plus a
DB-backed `test_otp_security.py` (13 tests) and 2 lender-scoping tests.

## 5. Security checks

* `pip-audit -r backend/requirements.txt`: initially pillow, cryptography, python-dotenv and
  protobuf advisories. After upgrades, only protobuf 5.26.1 (PYSEC-2026-1805/1806) remains. Accepted
  risk, explained in KNOWN_LIMITATIONS.md §7.
* `npm audit`: 5 → 0.
* Secret/PII scan of the new repository history: no credentials (only placeholders such as
  `change-me`), no `.env`, no database dumps, none of the 28 excluded PDFs, nothing from the original branch commit that holds real documents.
* Behavioural security tests: OTP lockout, cooldown and hourly cap; hashed OTP and session storage;
  logout revocation; role and ownership checks; lender cross-case 403; masking; consent withdrawal
  deleting files; production configuration refusal; generic 500 responses.

## 6. Not verified (honest gaps)

1. Docker Compose and OCR are **now verified** (§8). The GitHub Actions result is recorded in §8.
2. OCR accuracy on real-world scans: only synthetic fixtures were tested.
3. **Browser file upload and results screens.** The browser automation could not upload files from
   the repository folder (permission boundary), so that part was verified at HTTP level only.
   The original Playwright specs (`prism-frontend/e2e/`) were not run.
4. **Live SMS delivery** (Twilio adapter tested only against a mock transport).
5. **Model validity:** no outcome validation exists (see KNOWN_LIMITATIONS.md §1).
6. Load and performance testing.

## 7. How to reproduce

```sh
# backend (from backend/)
python -m pytest -q -rs
python -m pytest -q -m research
# root
python -m pytest -q tests --ignore=tests/legacy_stale -p no:cacheprovider
# frontend (from prism-frontend/)
npm run lint && npm test && npm run build && npm audit
# security
pip install pip-audit && pip-audit -r backend/requirements.txt
# end-to-end against a running stack
python scripts/e2e_smoke.py --otp-log backend/backend.log
```

Backend tests inside the Docker image (the image is built from `backend/` only, so the repo-root
`tests/` fixtures and `data/` are mounted read-only; pytest comes from `requirements-dev.txt`):

```sh
docker compose run --rm --no-deps -T \
  -v "$PWD/tests:/app/tests:ro" -v "$PWD/data:/app/data:ro" \
  -e PRISM_TEST_DATABASE_URL="postgresql://prism:<POSTGRES_PASSWORD>@db:5432/prism" \
  backend sh -c 'pip install -q --user -r requirements-dev.txt && ~/.local/bin/pytest -q -rs'
```

## 8. Docker Compose verification (13 November 2026)

Fresh `git clone` of `main@5420067`; `.env` from `.env.example` with a generated Postgres password,
Fernet key and salt. Logs: `PRISM-Deployment-logs/docker_compose_up_5420067.log`,
`e2e_docker_5420067.txt`, `ocr_and_backend_in_docker_5420067.txt` (kept outside the repository).

| Check | Result |
|---|---|
| `docker compose up --build -d --wait` | exit 0; `db`, `backend`, `web` **healthy** (Alembic ran `0001`, `0002` on start) |
| `GET /api/health` | `{"status":"ok","service":"prism-backend"}` |
| `GET /api/ready` | `ready`, database connected, migration `0002`, scorecard artefacts verified |
| `scripts/e2e_smoke.py --otp-command "docker compose logs backend"` | **30 passed, 0 failed** (consent withdrawal deleted 24 encrypted documents) |
| OCR tests in the backend image: `test_credit_card_document_assessment.py`, `test_document_upload_formats.py`, `test_ocr_rasterises_pdfs_without_poppler` | **12 passed** (Tesseract 5.5.0, Poppler `pdftoppm` 25.03.0) |
| Full backend suite in the backend image against the Compose PostgreSQL | **426 passed, 0 failed, 4 skipped** (private samples), 89 research deselected, 1 research file not collected |

The first in-container run (at `537db3e`) found one failure:
`test_uploaded_document_is_copied_to_application_scoped_durable_storage` expected plaintext on disk,
but the container sets `PRISM_DOCUMENT_ENCRYPTION_KEY`, so the file was correctly encrypted. This was
a test-isolation defect, not a product defect. Fixed in `5420067`, which also adds an
encrypted-at-rest test. The whole procedure was then repeated from a new clone (results above).

**GitHub Actions** (`github.com/feeqee66/PRISM-Deployment`, private, branch `main`):

| Commit | backend | frontend | compose | Note |
|---|---|---|---|---|
| `7d4b829` (first push) | pass | pass | **fail** | E2E 17/19: blank account-reference salt in `.env.example` (defect 8) |
| `0a6d67c` | pass | pass | **fail** | CI `.env` step: stray literal `
` in the new `sed` line (workflow typo) |
| `decbb2e` | **pass** | **pass** | **pass** | Compose up, `/api/ready`, E2E against the stack |

After the fix, the shipped `.env.example` used unchanged is refused by Compose with
`required variable PRISM_ACCOUNT_REFERENCE_SALT is missing a value`. The CI-style `.env` (generated
key and salt) gives E2E 30/30 locally on a fresh clone of `0a6d67c`.
