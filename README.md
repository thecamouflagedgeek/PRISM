# PRISM — Predictive Risk Insights & Scoring Model (Deployment edition)

The goal of PRISM (from the original project README) is to build a credit scoring and risk
assessment platform that integrates the traditional bureau-based system with bank-statement
insights, utility records and behavioural indicators, using an AI/ML-driven approach, to provide
explainable and regulator-aligned risk decisions.

This repository, **PRISM-Deployment**, is a reproducible, deployment-ready derivative of the
original PRISM project (`github.com/thecamouflagedgeek/PRISM`, `main@4369405`). See
[ATTRIBUTION.md](ATTRIBUTION.md) for authorship and provenance, and
[docs/deployment/COMPARISON_ORIGINAL_VS_DEPLOYMENT.md](docs/deployment/COMPARISON_ORIGINAL_VS_DEPLOYMENT.md)
for exactly what changed.

> **Status: research prototype (TRL 3). Scores are experimental and labelled
> `NOT_FOR_CREDIT_DECISION`.** No model in PRISM has been validated on real Indian
> lending outcomes. See [docs/deployment/KNOWN_LIMITATIONS.md](docs/deployment/KNOWN_LIMITATIONS.md).

---

## Quick start A — Docker Compose (recommended)

Prerequisites: Docker Engine 24+ with Compose v2.

```sh
git clone <this repository> prism && cd prism
cp .env.example .env
# Edit .env: set POSTGRES_PASSWORD and PRISM_ACCOUNT_REFERENCE_SALT (both required; Compose
# refuses to start without them) and PRISM_DOCUMENT_ENCRYPTION_KEY (see "Configuration").
docker compose up --build -d --wait
```

* Web UI: <http://localhost:8080>
* API through the same origin: <http://localhost:8080/api/health>, `/api/ready`, `/api/docs`
* Database migrations run automatically when the backend container starts.
* With the default `PRISM_OTP_PROVIDER=console`, sign-in codes are printed to the backend log
  (**no SMS is sent**): `docker compose logs -f backend | grep "DEVELOPMENT-ONLY OTP"`.
* Lender sign-in only works for numbers listed in `PRISM_LENDER_PHONES`.

Verify the running stack end to end with synthetic documents:

```sh
pip install httpx
python scripts/e2e_smoke.py --base-url http://localhost:8080/api --otp-command "docker compose logs backend"
```

## Quick start B — local processes (no Docker)

Prerequisites: Python **3.12**, Node.js **22** (npm 10+), Git. Optional for scanned documents
and images: **Tesseract OCR** and **Poppler** on `PATH` (or set `TESSERACT_CMD` / `POPPLER_PATH`).
PostgreSQL 14+ (or use the embedded development database in step 2).

1. **Install** (creates `.venv`, installs dependencies, creates `backend/.env` with a generated
   encryption key and account salt):
   * Windows: `powershell -ExecutionPolicy Bypass -File scripts\setup_local.ps1`
   * Linux/macOS: `sh scripts/setup_local.sh`
2. **Database.** Either point `PRISM_DATABASE_URL` in `backend/.env` at your PostgreSQL
   (`postgresql://user:password@host:5432/prism`), **or** start the embedded development server in a
   separate terminal and copy the `PRISM_DATABASE_URL=...` line it prints into `backend/.env`:
   `.venv/Scripts/python scripts/local_postgres.py` (Linux/macOS: `.venv/bin/python ...`).
3. **Migrate** (from `backend/`): `../.venv/Scripts/alembic upgrade head` (Linux/macOS: `../.venv/bin/alembic upgrade head`).
4. **Run the API** (from `backend/`): `../.venv/Scripts/python -m uvicorn main:app --port 8000 2> backend.log`
   → <http://127.0.0.1:8000/ready> must return `"status": "ready"`.
5. **Run the web UI** (second terminal): `cd prism-frontend && npm run dev` → <http://localhost:5173>.
6. **Smoke test** (third terminal, repo root):
   `.venv/Scripts/python scripts/e2e_smoke.py --otp-log backend/backend.log`.

## Configuration

All variables are documented in [`backend/.env.example`](backend/.env.example) (local) and
[`.env.example`](.env.example) (Compose). The backend validates them at start-up
([`backend/core/config.py`](backend/core/config.py)) and **refuses to start with
`PRISM_ENV=production`** unless a real SMS provider is configured (`PRISM_OTP_PROVIDER=twilio`
plus credentials), console OTP logging is off, `PRISM_DOCUMENT_ENCRYPTION_KEY` and
`PRISM_ACCOUNT_REFERENCE_SALT` are set, and demo features are disabled.

| Variable | Required | Purpose |
|---|---|---|
| `PRISM_DATABASE_URL` | yes | PostgreSQL connection URL |
| `PRISM_ENV` | yes | `development`, `test`, `demo` or `production` |
| `PRISM_OTP_PROVIDER` | yes | `console` (development only) or `twilio` |
| `PRISM_LENDER_PHONES` | for lender access | Allow-listed lender mobile numbers |
| `PRISM_DOCUMENT_ENCRYPTION_KEY` | production | Fernet key for documents at rest |
| `PRISM_ACCOUNT_REFERENCE_SALT` | production | HMAC salt for account tokens |

## Tests

```sh
cd backend
../.venv/Scripts/python -m pytest -q -rs          # isolated throw-away PostgreSQL, migrated with Alembic
../.venv/Scripts/python -m pytest -q -m research  # research tests (need datasets not in the repo)
cd ..
.venv/Scripts/python -m pytest -q tests --ignore=tests/legacy_stale -p no:cacheprovider
cd prism-frontend && npm run lint && npm test && npm run build
```

The backend suite never touches the database in `backend/.env`: it starts an embedded PostgreSQL
(`pgserver`) or uses `PRISM_TEST_DATABASE_URL`, and creates a new database for every run.

## Operations

* `GET /health` — liveness. `GET /ready` — database reachable and at migration head, active model
  artefact hashes verified (503 naming the failing check otherwise).
* `GET /integrations/status` — which external services (SMS, EPFO, KYC, AML, bureau, Account
  Aggregator) are connected. Unconnected services return `NOT_CONFIGURED`; PRISM never fabricates them.
* Retention: `python -m scripts.purge_expired [--dry-run]` from `backend/` (run daily).
* Backups: `pg_dump` of the database plus the documents volume. Never commit dumps.

## Documentation

* [Deployment manual](docs/deployment/DEPLOYMENT_MANUAL.md) — step by step, troubleshooting
* [Technical architecture](docs/deployment/ARCHITECTURE.md)
* [Database and migrations](docs/deployment/DATABASE.md)
* [Testing and validation report](docs/deployment/TESTING_AND_VALIDATION_REPORT.md)
* [Known limitations and future work](docs/deployment/KNOWN_LIMITATIONS.md)
* [Original vs Deployment comparison](docs/deployment/COMPARISON_ORIGINAL_VS_DEPLOYMENT.md)
* [Change log](CHANGELOG.md) · [Attribution](ATTRIBUTION.md)
* IIT Bombay TIH handover documents: [docs/handover/](docs/handover/)
