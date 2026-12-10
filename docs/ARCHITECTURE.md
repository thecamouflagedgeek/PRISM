# Technical architecture and implementation

## 1. System overview

```
 Browser (React 19 + Vite SPA, EN/HI)
        │  HTTP (HTTPS when placed behind a TLS proxy), bearer token in "session-id" header
        ▼
 nginx (Docker) or scripts/serve_web.py (native) ── /api/* ──► FastAPI backend (uvicorn, non-root)
                                         │
             ┌───────────────────────────┼─────────────────────────────────┐
             ▼                           ▼                                 ▼
   PostgreSQL 16 (schema prism)   Document volume (Fernet-encrypted)   OCR toolchain
   users, applications, consents,  /data/documents/application_<id>/   Tesseract + Poppler
   documents, assessments, audit,
   auth_sessions, otp, staff, security
   events, fingerprints
                                         │
                       Sign-in code delivery (chosen by PRISM_OTP_PROVIDER): none for TOTP;
                       SMTP server, SMS Gateway for Android phone, or Kannel (see OTP_OPTIONS.md)
                       External services (interfaces only, NOT_CONFIGURED):
                       EPFO, KYC, AML, bureau, Account Aggregator
```

One backend process type. All state that must survive restarts (sessions, OTP challenges,
consent, documents, assessments, audit events) is in PostgreSQL or the documents volume. The
per-process session cache only holds transient data used by the legacy `/assess` route.

## 2. Backend modules (`backend/`)

| Module | Responsibility |
|---|---|
| `main.py` | App factory: configuration validation, CORS, request IDs, generic 500 handler, `/health`, `/ready` (database, migrations, model hashes, OCR status) |
| `core/config.py` | Every environment variable; production safety rules |
| `core/session_store.py` | DB-backed sessions (SHA-256 of token), revocation, purge |
| `core/document_crypto.py` | Fernet encryption at rest |
| `auth/` | Sign-in (`service.py`, `routes.py`), E.164 normalisation (`phone.py`), hashed codes and rate limits (`otp.py`), authenticator apps (`totp.py`), provider selection (`providers.py`), staff accounts (`staff.py`), security event log (`security_log.py`) |
| `integrations/sms.py`, `integrations/email_otp.py` | Code delivery: SMS Gateway for Android, Kannel, SMTP |
| `integrations/external.py` | EPFO / KYC / AML / bureau / AA / sentiment interfaces (`NOT_CONFIGURED`) |
| `route/consent.py` | Explicit, append-only consent; history; withdrawal with document deletion |
| `route/bank_cashflow_routes.py` | **Main workflow**: preview, assessment, history, detail, what-if, PDF, tenure comparison |
| `route/experimental_assessment_routes.py` | Credit-card statements → frozen shadow scorecard (+ linear SHAP) |
| `route/assessment_routes.py` | Legacy `/assess` (supporting-document intelligence; score withheld) |
| `route/lender_routes.py` | Lender case list/detail/updates/audit, case scoping, masking |
| `route/integrations.py` | `/integrations/status` |
| `ingestion/` | PDF text, native coordinate tables (`bank_layout.py`), OCR, classification, identity (`identity.py`) |
| `features/` | Bank Financial Health Index, snapshot, loan-obligation review, tenure comparison, cross-applicant review, sentiment status |
| `fraud/` | Rule-based transaction fraud indicators |
| `document_validation/` | Cross-document consistency, PDF metadata review (`pdf_metadata.py`) |
| `phase2/` | Research: credit-evidence contract, card parser, frozen shadow scorecard (hash-protected), `linear_shap.py` |
| `phase3/`, `phase4/` | Research artefact builders (need undistributed data; not mounted in the app) |
| `scoring/` | Legacy WoE-LR scorecard and validation utilities (synthetic training data) |
| `database/` | SQLAlchemy models, CRUD, Alembic migrations, legacy SQL files |
| `scripts/purge_expired.py` | Retention job |
| `scripts/manage_users.py` | Staff accounts: seed-admin, add, list, disable, enable, reset-authenticator |
| `legacy/` | Never-mounted original modules (mock routes, broken scorer), kept for provenance; not importable |

## 3. Main borrower workflow (bank cash-flow)

0. `GET /auth/method` → which sign-in method is active (authenticator, e-mail or SMS).
1. `POST /auth/signup` → with TOTP: first sign-in returns a QR code to enrol the app; otherwise a code is generated, stored hashed and sent by the provider.
2. `POST /auth/verify` → user and application created atomically; session token returned.
3. `POST /consent` → explicit bank + DPDPA consent (salary/utility optional) appended.
4. `POST /assess/bank-cashflow/preview` → extraction review, no score.
5. `POST /assess/bank-cashflow` (1–12 statements, optional supporting documents):
   per file: size/type check → durable encrypted copy → PDF metadata review → native-coordinate
   or text/OCR extraction → fingerprint recorded. Then: cross-document identity check
   (fail closed) → cross-applicant review → evidence gates (account linkage, period coverage,
   balance reconciliation, ordering, duplicates, transfers/refunds, quality ≥ 0.80) → index or
   snapshot, or an explicit insufficient-evidence result → fraud rules → loan-obligation review →
   idempotent persistence keyed by input hashes and every rule version → audit events.
6. Results, history, what-if (non-persistent), PDF report, tenure comparison.
7. `POST /consent/withdraw` → documents deleted, processing blocked. `POST /auth/logout` revokes.

## 4. Lender workflow

Staff accounts created with `manage_users` (or numbers in `PRISM_LENDER_PHONES`) sign in with the `lender` role; access is re-checked on every request. A lender sees unassigned
applications and those assigned to them. Viewing, assigning, notes and information requests are
audit events. Phone numbers are masked in all lender responses. Other lenders' cases return 403.

## 5. Scoring and explainability

* **Bank index:** `score = round(300 + 600 × Σ wᵢ·clip(fᵢ,0,1))`, renormalised over available
  factors. Each factor's point contribution is returned and persisted.
* **Card shadow scorecard:** frozen WoE bins and LR coefficients. PD = σ(intercept + Σβⱼ·WoEⱼ),
  with PDO presentation (600 at 20:1, PDO 50). **Exact SHAP**: φⱼ = βⱼ·(WoEⱼ − E[WoEⱼ]), where the
  expectation comes from the frozen training bin occupancy; additivity is tested to 1e-12.
* Reason codes and improvement steps are derived from the contributions.

## 6. API inventory

Interactive documentation: `/docs` (Swagger UI) on the running backend.

| Method | Path | Group |
|---|---|---|
| GET | `/` |  |
| POST | `/assess` | Assessment |
| POST | `/assess/bank-cashflow` | Experimental Bank Cashflow Assessment |
| GET | `/assess/bank-cashflow/history` | Experimental Bank Cashflow Assessment |
| GET | `/assess/bank-cashflow/latest` | Experimental Bank Cashflow Assessment |
| POST | `/assess/bank-cashflow/preview` | Experimental Bank Cashflow Assessment |
| POST | `/assess/bank-cashflow/tenure-comparison` | Experimental Bank Cashflow Assessment |
| GET | `/assess/bank-cashflow/{assessment_id}` | Experimental Bank Cashflow Assessment |
| GET | `/assess/bank-cashflow/{assessment_id}/report.pdf` | Experimental Bank Cashflow Assessment |
| POST | `/assess/bank-cashflow/{assessment_id}/what-if` | Experimental Bank Cashflow Assessment |
| GET | `/assess/credit-card-assessments/latest` | Experimental Credit Account Assessment |
| GET | `/assess/credit-card-assessments/{assessment_id}` | Experimental Credit Account Assessment |
| GET | `/assess/credit-card-assessments/{assessment_id}/report.pdf` | Experimental Credit Account Assessment |
| POST | `/assess/credit-card-assessments/{assessment_id}/what-if` | Experimental Credit Account Assessment |
| POST | `/assess/credit-card-statements` | Experimental Credit Account Assessment |
| GET | `/assess/financial-health/latest` | Assessment |
| POST | `/assess/whatif` | Assessment |
| POST | `/auth/logout` | Authentication |
| GET | `/auth/method` | Authentication |
| POST | `/auth/signup` | Authentication |
| POST | `/auth/verify` | Authentication |
| GET | `/consent` | Consent |
| POST | `/consent` | Consent |
| GET | `/consent/history` | Consent |
| POST | `/consent/withdraw` | Consent |
| POST | `/experimental/shadow-assess` | Experimental Shadow Scoring |
| POST | `/experimental/shadow-assess/debug` | Experimental Shadow Scoring |
| GET | `/experimental/shadow-golden-request` | Experimental Shadow Scoring |
| POST | `/experimental/shadow-simulate` | Experimental Shadow Scoring |
| GET | `/health` | Operations |
| GET | `/integrations/status` | Operations |
| GET | `/lender/applications` | Lender |
| GET | `/lender/applications/{application_id}` | Lender |
| POST | `/lender/applications/{application_id}/case-updates` | Lender |
| POST | `/lender/applications/{application_id}/tenure-comparison` | Lender |
| GET | `/lender/audit-events` | Lender |
| GET | `/lender/portfolio/sentiment` | Lender |
| GET | `/ready` | Operations |

This list was read from the running Docker stack (production settings) on 10 Dec 2026.
`/experimental/shadow-*` (research API) appears only with `ENABLE_EXPERIMENTAL_SHADOW_SCORING=true`.
The demo routes of earlier versions were removed (`DECISIONS.md` D11).

## 7. Frontend (`prism-frontend/`)

Single-page app coordinated by page state in `src/App.jsx` (session restored from
`sessionStorage`). API clients: `src/services/api.js` (`VITE_API_URL`; `/api` in the Docker
build). Contract logic: `src/assessmentContract.js`, `src/lenderAssessmentContract.js`,
`src/services/assessmentWorkflow.js` (13 Node tests). Localisation: `src/i18n.js` and
`public/locales/{en,hi}`. Deployment additions: `components/EvidenceIntegrityReview.jsx`, the
consent-withdrawal panel in `pages/BorrowerDashboard.jsx`, server-side logout, and unticked
consent defaults.

## 8. Security controls (summary)

Authenticator-app (TOTP) sign-in by default, with encrypted secrets and replay protection · hashed one-time codes (HMAC-SHA256) with expiry, lockout, cooldown, per-number and per-IP hourly caps · sign-in events in `security_events` without codes · hashed session tokens with expiry and
revocation · role and ownership checks on every borrower route · lender case scoping and masking
· append-only consent with withdrawal · Fernet encryption at rest · retention job · generic error
responses (no exception text) · request IDs · production configuration refusal · non-root
container · upload type and size checks · Content-Security-Policy and other security headers · no secrets in the repository (`.env*` ignored) ·
`pip-audit`/`npm audit` in CI.
