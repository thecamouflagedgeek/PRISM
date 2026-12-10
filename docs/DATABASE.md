# Database and migrations

PostgreSQL 14+ (tested on 16 in Docker and on 16.2 embedded in `pgserver` for the native install). All objects live in schema `prism`. Migrations are managed by
**Alembic** (`backend/alembic.ini`, `backend/database/alembic/versions/`). The URL always comes
from `PRISM_DATABASE_URL`; it is never stored in the repository.

```sh
cd backend
alembic upgrade head        # create / upgrade
alembic current             # show the applied revision (stored in prism.alembic_version)
alembic downgrade 0001      # roll back to the original schema (destroys auth, staff and fingerprint tables)
```

The backend container and `scripts/run_native.py` run `alembic upgrade head` before starting, and `/ready` returns 503
unless the database is at the head revision.

## Revisions

| Revision | Content |
|---|---|
| `0001` | Baseline: the schema of original PRISM `main@4369405`. Equivalent to legacy SQL files 000–004, with INTEGER keys as in the ORM and the original live database. Tables: `users`, `applications`, `consents`, `documents`, `extracted_features`, `risk_scores`, `shap_explanations`, `assessment_details`, `audit_events`, `experimental_assessments`, `bank_cashflow_assessments`. |
| `0002` | Deployment hardening: `auth_otp_challenges` (hashed OTPs, attempt counter), `auth_sessions` (SHA-256 of bearer token, expiry, revocation), `document_fingerprints` (document hash + HMAC account token for cross-applicant review), `consents.withdrawn_at` and index for append-only history, `documents.storage_encryption` and `documents.deleted_at`. |
| `0003` | Sign-in providers and staff: `users.totp_secret_encrypted`, `totp_confirmed_at`, `totp_last_step` (authenticator app, replay protection); `auth_otp_challenges.method`, `destination`, `client_ip` and a per-IP index, `otp_hash` nullable for authenticator challenges; new tables `staff_accounts` (lender/admin accounts managed with `manage_users`) and `security_events` (sign-in and account events, masked phone, no codes). |

All revisions have tested downgrades (head to `0001` to base)
(`test_deployment_hardening.py::test_migrations_downgrade_and_upgrade_round_trip_on_a_fresh_database`).

## Adopting a database created by the original SQL files

The original instructions applied `backend/database/migrations/*.sql` in order. On a fresh
database that fails at `005`, which re-creates the tables from 002–004 without
`IF NOT EXISTS`. Those files are preserved in `backend/database/legacy_sql_migrations/`.

For an existing original database whose tables match revision 0001:

```sh
pg_dump --format=custom --file=prism_before_alembic.dump "$PRISM_DATABASE_URL"   # store outside the repo
cd backend
alembic stamp 0001
alembic upgrade head
```

Legacy-only tables observed in one original developer database (`pii_store`, `roles`,
`user_roles`, `validation_logs`, `audit_logs`) are not used by any code on `main` and are left
untouched by these migrations. Review and drop them manually only after confirming they hold
no data you must retain.

## Data-protection behaviour

* **Consent** rows are append-only. The latest row per application is authoritative; withdrawal
  inserts a row with `withdrawn_at` set and deletes stored documents (metadata rows are kept,
  marked `DELETED`, with an audit event).
* **Documents** are written to `PRISM_DOCUMENT_STORAGE_ROOT` (container volume `documents`),
  encrypted with Fernet when `PRISM_DOCUMENT_ENCRYPTION_KEY` is set (`storage_encryption = 'FERNET'`).
  Rotating the key makes existing files unreadable: re-encrypt before rotating.
* **Retention:** `python -m scripts.purge_expired` deletes documents older than
  `PRISM_DOCUMENT_RETENTION_DAYS`, sessions expired more than a day ago, and old OTP challenges.
* **Sessions and OTPs** store only hashes. Phone numbers are stored in E.164 form.

## Backups

Back up the database (`pg_dump`) and the documents volume together, and store the encryption
key separately from both. Never place dumps inside the repository; `*.backup`, `*.dump` and
`*.sql.gz` are ignored.
