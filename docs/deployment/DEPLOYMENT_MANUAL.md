# PRISM fresh-machine deployment manual

Audience: someone who has never seen PRISM. Follow **one** path: A (Docker, recommended for
servers) or B (local processes, verified on Windows 11 on 13 Nov 2026).

## 0. What you need

| Item | Path A (Docker) | Path B (local) |
|---|---|---|
| Git | yes | yes |
| Docker Engine 24+ with Compose v2 | yes | — |
| Python 3.12 | — | yes |
| Node.js 22 + npm 10 | — | yes |
| PostgreSQL 14+ | in Compose | your own, or the embedded dev server |
| Tesseract OCR + Poppler | in the image | optional (scans/images only) |
| Free ports | 8080 | 8000, 5173 (and a local Postgres port) |

Nothing else is needed: no pre-existing database, tables, `.env` from another developer, or demo
data. Synthetic test documents ship in `tests/fixtures/prism_demo_validated/`.

## Path A — Docker Compose

```sh
git clone <repository-url> prism
cd prism
cp .env.example .env
```

Edit `.env`:

* `POSTGRES_PASSWORD` — a strong password (required; Compose refuses to start without it).
* `PRISM_DOCUMENT_ENCRYPTION_KEY` — generate:
  `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`
* `PRISM_ACCOUNT_REFERENCE_SALT` — any long random string (`python -c "import secrets; print(secrets.token_urlsafe(32))"`).
  **Required** (Compose refuses to start without it): without it a borrower's statements cannot be
  linked to one account and every bank assessment fails closed with "Review Required".
* `PRISM_LENDER_PHONES` — lender mobile numbers allowed to sign in.

```sh
docker compose up --build -d --wait     # builds, migrates the DB, waits for health checks
curl http://localhost:8080/api/ready    # {"status":"ready","migration":"0002",...}
```

Open <http://localhost:8080>. Sign-in codes (development console provider):
`docker compose logs backend | grep "DEVELOPMENT-ONLY OTP"`.

End-to-end check with synthetic documents:
`python scripts/e2e_smoke.py --base-url http://localhost:8080/api --otp-command "docker compose logs backend"`
(needs `pip install httpx`). Expect `"failed": 0`.

> **Verification status:** verified on 13 Nov 2026 from a fresh clone (`main@5420067`, Docker
> Desktop 4.99 / Engine 29.9.3 / Compose 5.7.0): all services healthy, `/api/ready` ready, E2E
> 30/30, OCR and full backend tests inside the backend image passing. See
> TESTING_AND_VALIDATION_REPORT.md §8.

## Path B — local processes (verified)

Commands below are for Windows PowerShell or Git Bash; on Linux/macOS use `.venv/bin/` instead of `.venv/Scripts/`.

1. `git clone <repository-url> prism && cd prism`
2. `powershell -ExecutionPolicy Bypass -File scripts\setup_local.ps1` (or `sh scripts/setup_local.sh`).
   Creates `.venv`, installs `backend/requirements-dev.txt`, runs `npm ci`, and writes
   `backend/.env` with a generated encryption key and account salt.
3. Database:
   * your PostgreSQL: create an empty database and set
     `PRISM_DATABASE_URL=postgresql://USER:PASSWORD@HOST:5432/DBNAME` in `backend/.env`; or
   * evaluation only: `.venv/Scripts/python scripts/local_postgres.py` in a separate terminal (keep it
     running) and copy the printed `PRISM_DATABASE_URL=...` line into `backend/.env`.
4. `cd backend` → `../.venv/Scripts/alembic upgrade head` → expect `Running upgrade -> 0001` and `0001 -> 0002`.
5. `../.venv/Scripts/python -m uvicorn main:app --port 8000 2> backend.log` (keep running).
   Check <http://127.0.0.1:8000/ready> → `"status":"ready"`.
6. New terminal: `cd prism-frontend && npm run dev` → <http://localhost:5173>.
7. New terminal (repo root): `.venv/Scripts/python scripts/e2e_smoke.py --otp-log backend/backend.log` → `"failed": 0`.

## Production hardening checklist

- [ ] `PRISM_ENV=production` (the backend then refuses unsafe settings at start-up).
- [ ] `PRISM_OTP_PROVIDER=twilio` with credentials, `PRISM_OTP_LOGGING=false`. For India, confirm
      DLT sender registration with the SMS provider.
- [ ] `PRISM_DOCUMENT_ENCRYPTION_KEY` and `PRISM_ACCOUNT_REFERENCE_SALT` set and stored in a secret
      manager, backed up separately from the database.
- [ ] TLS in front of the `web` container (reverse proxy or load balancer); set `PRISM_CORS_ORIGINS`
      to the public origin.
- [ ] Demo flags off: `PRISM_DEMO_FIXTURES`, `ENABLE_PHASE4_DEMO`, and normally `ENABLE_EXPERIMENTAL_SHADOW_SCORING`.
- [ ] Daily retention job: `docker compose run --rm backend python -m scripts.purge_expired`.
- [ ] Database backups (`pg_dump`) plus the `documents` volume; test a restore.
- [ ] Monitoring on `/ready` (503 names the failing dependency).
- [ ] Legal review of the consent text and RBI/DPDPA references in the UI.
- [ ] Read [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md): scores are **not** validated for lending decisions.

## Upgrading

`git pull` → `docker compose up --build -d --wait` (migrations run automatically), or for Path B:
`pip install -r backend/requirements.txt`, `alembic upgrade head`, restart uvicorn, `npm ci && npm run build`.

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| Backend exits with `Invalid PRISM configuration: PRISM_DATABASE_URL is required` | `backend/.env` missing or not in `backend/`. (Before commit `0ecc58c`, `.env` was loaded too late; pull the latest code.) |
| `Invalid PRISM configuration: Console OTP delivery/logging is forbidden when PRISM_ENV=production` | Configure Twilio, or use `PRISM_ENV=development` for evaluation. |
| `POST /auth/signup` returns **503** "OTP delivery is not configured" | Development: set both `PRISM_ENV=development` and `PRISM_OTP_LOGGING=true` with `PRISM_OTP_PROVIDER=console`. Otherwise configure Twilio. No code is generated when delivery is unavailable. |
| Signup **429** | Resend cooldown (`PRISM_OTP_RESEND_COOLDOWN_SECONDS`) or hourly cap reached; wait. |
| Verify **429** "Too many incorrect attempts" | Five wrong codes; request a new code. |
| Lender signup **403** | Number not in `PRISM_LENDER_PHONES` (any format; normalised to +91 by default). |
| `/ready` 503 `database: ... not at head` | Run `alembic upgrade head`. |
| `/ready` 503 `artifact hash mismatch` | `backend/scoring/artifacts` was modified or checked out with CRLF. The repository pins LF in `.gitattributes`; re-clone, or run `git checkout -- backend/scoring/artifacts`. |
| Upload returns 403 "Recorded bank consent is required" | Record consent first (bank + DPDPA), or consent was withdrawn. |
| Upload returns 422 "IDENTITY_CHECK_FAILED" | Names on the uploaded documents differ or can't be read. Upload documents of one applicant with a readable holder name. |
| Upload returns 422 "Review Required: Account reference not verified across statements" | Several statements but no account-reference linkage: set `PRISM_ACCOUNT_REFERENCE_SALT`, or the statements belong to different accounts. |
| Scanned PDFs/images give "Document Could Not Be Read" | Install Tesseract and Poppler, or set `TESSERACT_CMD` / `POPPLER_PATH`. |
| Browser shows CORS errors | Add the UI origin to `PRISM_CORS_ORIGINS`, or use the nginx `/api` proxy (Docker path). |
| Tests fail with `PermissionError ... pytest-of-<user>` | Fixed in the harness (it uses its own temp directory). Pull the latest code. |
| Tests try to start PostgreSQL and fail | Install dev requirements (`pgserver`), or set `PRISM_TEST_DATABASE_URL` to a server you control. Tests never use `PRISM_DATABASE_URL`. |
| Existing database built from the original SQL files | See [DATABASE.md](DATABASE.md) → "Adopting a database created by the original SQL files" (`alembic stamp 0001`). |
