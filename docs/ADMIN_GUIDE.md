# PRISM administrator guide

For the person who looks after a PRISM installation. Installation itself is in `INSTALL.md`.

Commands are given for both install types:

* **Docker**: run from the PRISM folder. Backend commands run inside the container with
  `docker compose exec backend ...`.
* **Native**: run from the PRISM folder. On Windows the Python is `.venv\Scripts\python.exe`, on
  Linux `.venv/bin/python`. Below it is written as `PY`.

## Everyday operation

| Task | Docker | Native |
|---|---|---|
| Start | `docker compose start` (starts again by itself after a reboot once Docker is running) | `scripts\start_native.ps1` or `sh scripts/start_native.sh`; keep the window open |
| Stop | `docker compose stop` | Ctrl+C in the PRISM window |
| Check health | `scripts\verify.ps1` or `sh scripts/verify.sh` | same |
| Logs | `docker compose logs --tail 200 backend` | `backend/backend.log` |
| Status | `docker compose ps` | the PRISM window |

`verify` checks the web page, `/api/health`, `/api/ready` (database connected and fully
migrated, model files unchanged), OCR and the sign-in provider. Exit code 0 means healthy.

## Accounts

There are three roles:

* **Borrower**: anyone who signs in on the main page with a mobile number. A borrower account
  is created at first sign-in.
* **Lender**: reviews applications. Only accounts an administrator creates can sign in as a lender.
* **Admin**: a lender who also manages accounts. The first admin is created by the setup script
  from `PRISM_ADMIN_PHONE`.

Account commands (`manage_users`):

| Task | Docker | Native |
|---|---|---|
| List staff | `docker compose exec backend python -m scripts.manage_users list` | `PY scripts/run_native.py manage list` |
| Add a lender | `docker compose exec backend python -m scripts.manage_users add --phone 98XXXXXXXX --role lender --name "A. Reviewer"` | `PY scripts/run_native.py manage add --phone 98XXXXXXXX --role lender --name "A. Reviewer"` |
| Add an admin | same with `--role admin` | same with `--role admin` |
| Disable (also ends their sessions) | `... manage_users disable --phone 98XXXXXXXX` | `... manage disable --phone 98XXXXXXXX` |
| Enable again | `... manage_users enable --phone 98XXXXXXXX` | `... manage enable --phone 98XXXXXXXX` |
| Lost phone / new authenticator | `... manage_users reset-authenticator --phone 98XXXXXXXX` | `... manage reset-authenticator --phone 98XXXXXXXX` |

Numbers without a country code get `+91` (`PRISM_DEFAULT_COUNTRY_CODE`). With the e-mail
provider, add `--email name@example.org`.

**Authenticator keys.** With the default authenticator-app sign-in, `add` and
`reset-authenticator` print a QR code and a key **once**. Give them to the person privately
(show the screen, or send the QR file with `--qr-file person.svg` and delete the file
afterwards). They scan it with an authenticator app (Google Authenticator, Microsoft
Authenticator, FreeOTP, Aegis...). The first code they enter confirms the set-up. If the QR code
does not show properly in the terminal, use `--qr-file` or type the key into the app by hand
(time-based, 6 digits, 30 seconds).

**Borrowers who lose their phone**: `reset-authenticator --phone <their number>`. They get a new
QR code at their next sign-in.

## Sign-in method

Set `PRISM_OTP_PROVIDER` in `.env` (Docker) or `backend/.env` (native), fill in that provider's
settings, then restart (`docker compose up -d`, or stop and start the native install). Options,
settings and what each needs: `OTP_OPTIONS.md`. `verify` reports whether the provider is fully
configured. PRISM refuses to start if a required setting is missing, and says which one.

## Backups

A backup is the database plus the uploaded documents. **The `.env` file is not included**:
keep a separate, private copy of it. Without `PRISM_DOCUMENT_ENCRYPTION_KEY` restored documents
cannot be opened. Without `PRISM_SECRET_KEY` every authenticator must be set up again.

| Task | Docker | Native |
|---|---|---|
| Back up | `scripts\backup_docker.ps1` or `sh scripts/backup_docker.sh` | `PY scripts/backup_native.py backup` |
| Restore | `scripts\backup_docker.ps1 -Restore backups\<folder>` or `sh scripts/backup_docker.sh --restore backups/<folder>` | stop PRISM, then `PY scripts/backup_native.py restore backups/<folder>` |

Backups go to `backups/<date-time>/` (`prism.dump` and `documents.tar.gz`). Copy them to another
disk. Restore **replaces** the current database and documents.

**Schedule backups.** Nothing runs them automatically. Examples:

* Windows (Docker), daily at 02:00:
  `schtasks /Create /TN "PRISM backup" /SC DAILY /ST 02:00 /TR "powershell -ExecutionPolicy Bypass -File D:\PRISM\scripts\backup_docker.ps1"`
* Linux (Docker), cron: `0 2 * * * cd /opt/PRISM && sh scripts/backup_docker.sh >> backups/backup.log 2>&1`

Delete old backup folders yourself. They are not removed automatically.

## Document retention

Documents older than `PRISM_DOCUMENT_RETENTION_DAYS` (180), expired sessions and old sign-in
codes are deleted by the retention job. Try it with `--dry-run` first:

* Docker: `docker compose exec backend python -m scripts.purge_expired --dry-run`
* Native: `PY scripts/run_native.py purge --dry-run`

Schedule it daily, like the backup. A borrower who withdraws consent has their documents
deleted at once.

## Audit records

* Consent, uploads, assessments and lender actions: `audit_events` table. Lenders see the events
  for their cases on the Lender page.
* Sign-in, sign-out, failed codes and account changes: `security_events` table (phone numbers
  masked, codes never stored).

To read them directly (Docker):
```
docker compose exec db psql -U prism -d prism -c "SELECT event_time, action, outcome, actor, client_ip FROM prism.security_events ORDER BY event_id DESC LIMIT 50;"
docker compose exec db psql -U prism -d prism -c "SELECT event_timestamp, action, status, application_id FROM prism.audit_events ORDER BY event_id DESC LIMIT 50;"
```

## Changing the address or port

Set `PRISM_PUBLIC_URL` (the address people type, for example `http://10.10.1.20:8080`) and
`PRISM_WEB_PORT` in `.env`, then `docker compose up -d`. The browser address must match
`PRISM_PUBLIC_URL` exactly, because the backend only accepts requests from that origin.
Native install: `start_native.ps1 -WebPort 8090`, and set `PRISM_CORS_ORIGINS` in `backend/.env`
if you open it under a different address than `http://localhost:8080`.

For use outside a closed lab network, put PRISM behind HTTPS (for example IIT's reverse proxy)
and set `PRISM_PUBLIC_URL` to the `https://` address.

## Updating PRISM

1. Back up (above).
2. Get the new code: `git pull`, or unpack the new release.
3. Docker: `docker compose up -d --build`. Native: run the installer again (it keeps
   `backend/.env`), then start.
4. Database migrations run automatically on start. Run `verify`.

## Secrets

All in `.env` / `backend/.env`, created by the setup scripts with random values:

| Setting | What it protects | If it is lost or changed |
|---|---|---|
| `PRISM_SECRET_KEY` | sign-in code hashes, authenticator secrets | every authenticator must be set up again |
| `PRISM_DOCUMENT_ENCRYPTION_KEY` | stored documents | stored documents cannot be read |
| `PRISM_ACCOUNT_REFERENCE_SALT` | account-number tokens used to link statements and spot duplicates | old and new applications no longer match each other |
| `POSTGRES_PASSWORD` (Docker) | the database | change it inside PostgreSQL as well, or the backend cannot connect |

Never commit `.env` to git (it is in `.gitignore`).
