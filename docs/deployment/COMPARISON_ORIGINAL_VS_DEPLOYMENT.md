# Original PRISM vs PRISM-Deployment — comparison report

| | Original PRISM | PRISM-Deployment |
|---|---|---|
| Repository | `github.com/thecamouflagedgeek/PRISM` | Local repository `PRISM-Deployment` (single branch `main`; not yet pushed) |
| Baseline | `main@4369405` | Import commit `aa1486d` = original tree minus 28 unverified PDFs + 4 bytecode files |
| Branches | `main` + 5 local + 4 unmerged remote | `main` only |
| Scale of change | — | 102 files changed (+3,519 / −543 lines, excluding the npm lockfile): 46 added, 36 modified, 20 moved (legacy/dependency files), 1 deleted (`auth/store.py`) |

The original repository was **not modified** at any point (all access was read-only: `git
archive`, `ls-remote`, `log`, `diff`). Evidence for every claim below is in
[TESTING_AND_VALIDATION_REPORT.md](TESTING_AND_VALIDATION_REPORT.md).

---

## 1. Feature status: before and after

| Capability | Original status (audited) | Deployment status | What changed |
|---|---|---|---|
| Fresh-machine setup | Not possible: README two lines; no `.env.example`; dependency list incomplete (`python-dotenv` missing) and UTF-16 root file | **Verified (local path)**; Docker path written, not yet executed | Setup scripts, env templates, Compose, README, manual |
| Database schema | SQL files 000–005 conflict on a fresh DB; no version tracking; drift in live DB | **Alembic 0001–0002, upgrade/downgrade tested** | `database/alembic/*` |
| OTP authentication | In-memory; no attempt limit; console only; lost on restart | **DB-backed, hashed, lockout, cooldown, hourly cap; survives restart** | `auth/*`, `core/session_store.py` |
| SMS delivery | None (twilio listed in a dependency file only) | **Twilio adapter + interface** (mock-transport tested; live API untested) | `integrations/sms.py` |
| Logout | None | `POST /auth/logout`, UI revokes session | `auth/routes.py`, `App.jsx` |
| Consent | Pre-ticked in UI; overwritten in place; GET returned 500 when absent | **Explicit (unticked), append-only, history, withdrawal deletes documents** | `route/consent.py`, `crud.py`, `ConsentPage.jsx`, `BorrowerDashboard.jsx` |
| Document storage | Plaintext, no retention | **Fernet encryption at rest; retention job; deletion on withdrawal** | `core/document_crypto.py`, `crud.py`, `scripts/purge_expired.py` |
| Bank parsing | Wrapped narrations truncated (ground-truth test failed) | **Fixed; ground-truth test passes** | `ingestion/bank_layout.py` |
| Identity check | Did not read "Customer:" or pipe-separated fields; the synthetic dossier failed | **Fixed** | `ingestion/identity.py` |
| Bank cash-flow index | Implemented (heuristic, experimental) | Unchanged formula; new review signals attached | — |
| Legacy `/assess` | Never scores; read consent from memory; NameError in dead helper | Consent from DB; ownership enforced; explicit 409 on what-if; debug prints removed | `route/assessment_routes.py` |
| Card shadow scorecard | Frozen LR; contributions only | Unchanged (hash-protected) + **exact linear SHAP** | `phase2/shadow_scorecard/linear_shap.py`, `experimental_assessment_routes.py` |
| SHAP | Not used at runtime (`shap_value` NULL) | Exact SHAP for the card scorecard; bank index stays contribution-based (not a model) | as above |
| Fraud rules | Implemented | Unchanged | — |
| Loan stacking | Single-applicant repayment-stream review + synthetic demo | **+ cross-applicant duplicate document / shared account / repeated applications** | `features/cross_application_review.py`, migration 0002 |
| Document authenticity | Only a mock route returning `validated: true, confidence: 0.91` | **Rule-based PDF metadata review** (indicators only); pixel forensics not implemented | `document_validation/pdf_metadata.py` |
| EPFO / KYC / AML / bureau / AA | Missing | **Interfaces returning NOT_CONFIGURED** + `/integrations/status` | `integrations/external.py`, `route/integrations.py` |
| Sentiment | Disabled (UNAVAILABLE) | Unchanged (correctly disabled) | — |
| Lender access | Every lender saw every application with full borrower phone | **Case scoping (unassigned or own), masked phones, scoped audit list** | `route/lender_routes.py` |
| Readiness probe | Checked the Phase 4 demo SQLite; always 503 on a clone | **DB at migration head + artefact hashes** | `main.py` |
| Error handling | `str(e)` returned on 500 | Generic 500 handler, request IDs, structured logging | `main.py`, `auth/routes.py` |
| Configuration | Scattered `os.getenv`, no validation | Central validated config; production refuses unsafe settings | `core/config.py` |
| Tests | 1 collection error; 412 pass / 57 fail / 20 error (DB isolated); several DB tests depended on the developer's shell salt | **422 pass / 0 fail / 6 skip (stated reasons)**; research tests separated and reported | `conftest.py`, `pytest.ini`, tests |
| Dependencies | Suspicious `joLib==0.0.1`; vulnerable pillow/cryptography/dotenv; npm 5 advisories | Removed / upgraded; npm 0; protobuf accepted risk documented | `requirements*.txt`, `package*.json` |
| Containers / CI | None | Dockerfiles, Compose, GitHub Actions (not yet run) | new files |

## 2. Change log by area (exact files)

### 2.1 Database and migrations
* **Added:** `backend/alembic.ini`, `backend/database/alembic/env.py`, `script.py.mako`,
  `versions/0001_baseline_original_schema.py`, `versions/0002_deployment_hardening.py`.
* **Moved:** `backend/database/migrations/` → `backend/database/legacy_sql_migrations/` (unchanged content).
* **Modified:** `backend/database/models.py` (+`AuthOtpChallenge`, `AuthSession`,
  `DocumentFingerprint`; `Consent.withdrawn_at`; `Document.storage_encryption`, `deleted_at`),
  `backend/database/crud.py` (`latest_consent`, `has_active_consent`, append-only `save_consent`,
  `withdraw_consent`, encrypted `save_document`, `delete_application_documents`).

**Schema delta (0001 → 0002):** new tables `auth_otp_challenges`, `auth_sessions`,
`document_fingerprints`; new columns `consents.withdrawn_at`, `documents.storage_encryption`
(default `NONE`), `documents.deleted_at`; new index `ix_consents_application_time`. No existing
column was dropped or retyped. Existing databases adopt via `alembic stamp 0001` (see DATABASE.md).

### 2.2 Authentication and sessions
* **Rewritten:** `auth/otp.py`, `auth/service.py`, `auth/routes.py`, `auth/schemas.py`, `core/session_store.py`.
* **Added:** `auth/phone.py`, `integrations/sms.py`, `integrations/__init__.py`.
* **Deleted:** `auth/store.py` (in-memory OTP/session dictionaries).

### 2.3 Consent, privacy and documents
* **Rewritten:** `route/consent.py`. **Added:** `core/document_crypto.py`, `backend/scripts/purge_expired.py`.
* **Modified:** consent lookups in `route/bank_cashflow_routes.py`,
  `route/experimental_assessment_routes.py`, `route/lender_routes.py`, `route/assessment_routes.py`.

### 2.4 Assessment, explainability and review signals
* **Added:** `features/cross_application_review.py`, `document_validation/pdf_metadata.py`,
  `phase2/shadow_scorecard/linear_shap.py`.
* **Modified:** `route/bank_cashflow_routes.py` (metadata review, fingerprints, cross-applicant
  review, coverage note, versions in the idempotency key), `route/experimental_assessment_routes.py`
  (SHAP in the payload), `ingestion/bank_layout.py` (wrapped-narration fix),
  `ingestion/identity.py` (field splitting, `Customer` label), `route/assessment_routes.py`.
* **Not modified (hash-protected):** `phase2/shadow_scorecard/scorer.py`, `artifacts.py`, all frozen
  artefacts in `phase2/outputs/` and `scoring/artifacts/`.

### 2.5 Lender workflow
* **Modified:** `route/lender_routes.py` (`_assert_case_access`, `_public_snapshot`, masking, scoped list and audit).

### 2.6 Operations and configuration
* **Added:** `core/config.py`, `route/integrations.py`, `integrations/external.py`.
* **Rewritten:** `main.py`. **Modified:** `route/routes.py`.

### 2.7 Removed from the running application (preserved in `backend/legacy/`)
`route/upload.py`, `scoring.py`, `dashboard.py`, `explain.py`, `fraud.py`, `validation.py` (all
mocks returning hardcoded values); `route/features.py`, `salary_routes.py`, `utility_routes.py`,
`bank_routes.py` (superseded, with a path-traversal risk); `core/scorer.py` (broken). **None of
these was mounted in the original either.** The move changes no runtime behaviour, but stops
anyone mounting fabricated outputs by accident.

### 2.8 Frontend
* **Modified:** `src/App.jsx` (unticked consent defaults, server logout), `src/pages/ConsentPage.jsx`
  (required items tickable, bureau option honest, keyboard access), `src/pages/BorrowerDashboard.jsx`
  (withdrawal panel), `src/pages/ResultsPage.jsx`, `src/pages/LenderDashboard.jsx` (integrity panel),
  `src/services/api.js` (logout, consent history/withdraw, integrations status),
  `public/locales/{en,hi}/translation.json` (2 strings), `package.json` (test script, unused deps removed).
* **Added:** `src/components/EvidenceIntegrityReview.jsx`, `Dockerfile`, `nginx.conf`, `.dockerignore`, `.env.example`.

### 2.9 Tests
* **Added:** `backend/conftest.py`, `backend/pytest.ini`, `backend/test_deployment_hardening.py`
  (18 tests), `tests/conftest.py`.
* **Rewritten:** `backend/test_otp_security.py` (all original properties kept; DB-backed).
* **Adapted:** `test_phase1_assess_endpoint.py` (synthetic fixtures replace unverified PDFs; real
  application + consent), `test_lender_case_workflow.py` (masking, +2 scoping tests),
  `test_auth_atomicity.py` (valid phone), `test_portfolio_sentiment.py` and
  `test_repayment_tenure.py` (session revocation API), `test_credit_card_document_assessment.py`
  (explicit OCR-dependency skip).
* **Moved:** `tests/unit_test.py` → `tests/legacy_stale/` (targets removed functions; never collected).

### 2.10 Deployment, docs and repository hygiene
`docker-compose.yml`, `backend/Dockerfile`, `.env.example`, `backend/.env.example`,
`scripts/setup_local.{ps1,sh}`, `scripts/local_postgres.py`, `scripts/e2e_smoke.py`,
`.github/workflows/ci.yml`, `.gitattributes` (LF), `.gitignore` (+dumps, local DB),
`README.md`, `ATTRIBUTION.md`, `CHANGELOG.md`, `docs/deployment/*`, `docs/handover/*`. Dependency
files: new `backend/requirements.txt`, `requirements-dev.txt`, `requirements.lock`; originals moved
to `backend/legacy/`.

## 3. API changes

| Endpoint | Change |
|---|---|
| `POST /auth/signup` | Phone normalised to E.164; **429** on cooldown/hourly cap; 503 when delivery unavailable (no code generated); response adds `delivery`, `expires_in_seconds` |
| `POST /auth/verify` | **429** after 5 wrong codes; response adds `expires_at`; `otp` must be 6 digits |
| `POST /auth/logout` | **New** |
| `GET /consent` | **404** when none (was 500); adds `version`, `recorded_at`, `withdrawn` |
| `POST /consent` | Fields default to `false` (were `true` for bank/DPDPA); appends a row |
| `GET /consent/history`, `POST /consent/withdraw` | **New** |
| `POST /assess` | Requires borrower role, application and recorded DB consent (was in-memory flag) |
| `POST /assess/whatif` | 409 with explanation (was 400) |
| `POST /assess/bank-cashflow` | Adds `cross_application_review`, `document_authenticity_review`, `fraud_findings.coverage.identity_and_loan_stacking`; per-document `authenticity_review` |
| `GET /assess/credit-card-assessments/*` | Adds `shap_explanation` when scored |
| `GET /lender/applications` | Hides other lenders' cases; masks `borrower_phone`; `review.assigned_to` masked, adds `assigned_to_me` |
| `GET /lender/applications/{id}`, `POST .../case-updates`, `.../tenure-comparison` | **403** for another lender's case; masked phones |
| `GET /lender/audit-events` | Scoped to accessible applications; phone fields masked |
| `GET /ready` | Checks DB migration head and artefact hashes (was the Phase 4 demo DB) |
| `GET /phase4/ready` | **New** (only with `ENABLE_PHASE4_DEMO`) |
| `GET /integrations/status` | **New** |

**Breaking for existing clients:** consent defaults, masked phone fields, `assigned_to` masking,
and 429 responses. The bundled frontend is updated accordingly.

## 4. Still incomplete (unchanged from the original or only interfaced)

Outcome-validated credit model · EPFO, KYC/AML, bureau and Account Aggregator integrations (interfaces
only) · live SMS verification · pixel-level document forensics · sentiment model · Docker Compose and
CI not yet executed · browser end-to-end tests not run · OCR paths not exercised on the verification
machine · 89 research tests need undistributed data. Details: [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md).

## 5. Evidence per change

| Change | Evidence |
|---|---|
| Migrations | `test_migrations_downgrade_and_upgrade_round_trip_on_a_fresh_database`; every test run migrates a new DB; fresh-clone `alembic upgrade head` |
| Persistent auth | `test_otp_login_session_survives_process_cache_loss_and_logout_revokes`, `test_otp_security.py` (13 tests), e2e steps 3–4, 21–22, 30 |
| Consent | `test_consent_is_explicit_append_only_and_withdrawal_deletes_documents`; e2e "consent absent (404)", "withdrawal deletes stored documents" (24 deleted); browser test (boxes unticked) |
| Encryption | `test_documents_are_encrypted_at_rest_when_a_key_is_configured` |
| Cross-applicant review | `test_cross_application_review_flags_same_document_from_another_borrower`; e2e step |
| Metadata review | `test_pdf_metadata_review_flags_editor_and_incremental_save`; e2e step |
| Linear SHAP | `test_linear_shap_is_exact_and_additive_on_the_frozen_golden_trace` (additivity < 1e-12, matches golden logit); e2e card step `shap=yes` |
| Lender scoping | `test_assigned_case_is_hidden_and_forbidden_for_another_lender`, `test_borrower_phone_is_masked_for_lenders`; e2e lender steps |
| Narration fix | `test_scorecard_recovery.py::test_original_bank_rows_match_all_ground_truth` (failed on original, passes now) |
| Identity fix | `test_scorecard_recovery.py::test_exact_dossier_persistence_gates_and_repaired_bank`, `test_validated_demo_dossier.py` (failed on the original with a proper DB, pass now) |
| `.env` loading fix | Fresh-clone start-up failure reproduced, then fixed; `test_backend_env_file_is_loaded_before_startup_validation` |
| Consent page fix | Browser test on the fresh clone (required boxes could not be ticked), then fixed and re-verified |
| Readiness | `test_ready_reports_migrated_database_and_verified_artifacts`; fresh-clone `/ready` |
| Mock routes not served | `test_no_legacy_mock_route_is_served` |
| Production config refusal | `test_production_configuration_is_refused_when_unsafe` |
| Dependency security | `pip-audit` (only the accepted protobuf IDs remain), `npm audit` (0) |

## 6. Recommendations for selective integration into the original repository

Review these individually; most are independent. Do **not** merge PRISM-Deployment wholesale.

| Priority | Change | Why | Risk when back-porting |
|---|---|---|---|
| **Do first** (independent of this repo) | Purge the real documents and the DB password from the original remote branches (see the non-published audit report); rotate that password | Personal data and a credential are exposed in hosted history | Requires owner approval and force-push |
| High | `ingestion/bank_layout.py` wrapped-narration fix | Fixes a failing ground-truth test; small, local | Low |
| High | `ingestion/identity.py` field splitting / `Customer` label | Unblocks the synthetic dossier identity check | Low; review the matching policy |
| High | Consent: unticked defaults, `ConsentPage.jsx` toggle fix, append-only rows, withdrawal | DPDPA affirmative consent | Medium: schema change (migration 0002 or equivalent) |
| High | `core/config.py` + `.env.example` + `requirements.txt` corrections (`python-dotenv`, remove `joLib`, security upgrades) | Fresh setup and supply-chain safety | Low |
| High | Alembic (0001 baseline + `stamp`) | Repeatable schema | Medium: adopt with `alembic stamp 0001` on existing DBs |
| High | Move mock routes out of `route/` | Prevents fabricated outputs being mounted | Low |
| Medium | DB-backed OTP and sessions, logout, lockout | Security; restarts | Medium: touches auth and tests |
| Medium | Lender scoping and masking | Data minimisation | Medium: changes the API contract |
| Medium | Document encryption and retention | DPDPA storage limitation | Medium: key management |
| Medium | `/ready` rewrite, error handler, request IDs | Operability | Low |
| Medium | Test harness (`conftest.py`, research markers) | Reproducible tests | Low |
| Optional | Cross-applicant review, PDF metadata review, linear SHAP, integration interfaces | New functionality | Low to medium; product decision |
| Optional | Docker/Compose/CI | Deployment | Low |
