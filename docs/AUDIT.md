# Production-readiness audit (10 Dec 2026)

Audit of the combined code on branch `final-handover`. Severity: **Critical** = unsafe or
misleading to ship; **High** = breaks a real installation or exposes data; **Medium** =
weakens security or reliability; **Low** = tidiness or minor risk.

Status: **Fixed** (changed and tested), **Removed** (taken out and recorded), **Accepted**
(left as is, with the reason), **Open** (needs a decision or resources from IIT; listed in
`KNOWN_LIMITATIONS.md` and `HANDOVER_CHECKLIST.md`).

| # | Item | Severity | Action | Status |
|---|---|---|---|---|
| 1 | Sign-in codes were written to the server log (`console` provider) as the default delivery method | Critical | Replaced with authenticator-app (TOTP) sign-in as the default; email and two self-hosted SMS gateways added; console provider deleted | Fixed |
| 2 | Only SMS option was Twilio, a paid commercial service, never tested live | High | Twilio adapter removed; open-source providers added (`OTP_OPTIONS.md`) | Removed |
| 3 | Demo-only pages, routes and a "load synthetic dossier" button shipped in the app | Critical | Removed with their tests and Playwright specs (`DECISIONS.md` D11) | Removed |
| 4 | Sign-in page claimed "AES-256 encrypted" and "DPDPA 2023 aligned"; neither is true or verified | High | Claims replaced with accurate statements | Fixed |
| 5 | Sample PDFs of unknown origin (possibly real statements and bills) tracked in git | Critical | Removed from the working tree. Still in history | Removed (history: Open) |
| 6 | `backend/diagnose.py` contained text that looks like a real bank statement; scratch scripts in repository root and backend | High | Removed. Still in history | Removed (history: Open) |
| 7 | Git history contains the files in 5 and 6 and, per the earlier deployment audit, a database password | High | Cannot rewrite history under handover rules. IIT to decide before publishing; change any exposed password | Open |
| 8 | Lender access checked only at sign-in; removing a lender left their session working | High | Lender status re-checked on every request; disabling an account ends its sessions | Fixed |
| 9 | No way to create lender or admin accounts except an environment-variable list | High | `staff_accounts` table and `manage_users` CLI (add, list, disable, enable, reset-authenticator, seed-admin) | Fixed |
| 10 | Sign-in rate limits per phone only; no limit per client address | Medium | Per-IP hourly cap added; IP taken from `X-Real-IP` only behind PRISM's own proxy | Fixed |
| 11 | Sign-in events not recorded | Medium | `security_events` table: sign-in requested, verified, failed, denied, logout, account changes; phone masked, no codes | Fixed |
| 12 | Uploaded files trusted by extension | High | Magic-byte check (PDF, JPEG, PNG) and 15 MB limit on every upload route | Fixed |
| 13 | Optional local LLM (Ollama) call had no timeout and failed obscurely | Medium | Timeout (`PRISM_OLLAMA_TIMEOUT_SECONDS`, 120 s) and a clear error; still only on the legacy `/assess` route | Fixed |
| 14 | No Content-Security-Policy | Medium | CSP added in nginx and in the native web server | Fixed |
| 15 | Web UI loaded fonts from Google at run time (breaks offline, leaks visitor IPs) | Medium | Fonts bundled (`@fontsource`, OFL-1.1) | Fixed |
| 16 | Unused frontend packages (three.js, React Three, anime.js, axios, recharts, i18next-http-backend) | Low | Removed | Fixed |
| 17 | npm audit finding in `cross-spawn` | Medium | Updated; `npm audit`: 0 vulnerabilities | Fixed |
| 18 | protobuf 5.26.1 advisories (PYSEC-2026-1805, -1806) | Medium | Held back by ortools/optbinning, needed for the hash-protected legacy binning artefact; protobuf never parses untrusted input. CI ignores only these two IDs | Accepted |
| 19 | Development CORS origins (local Vite ports) allowed in every environment | Medium | Allowed only when `PRISM_ENV=development` | Fixed |
| 20 | Backend accepted a missing or short secret key | High | `PRISM_SECRET_KEY` (at least 32 characters) required in every environment; production also requires encryption key, salt and exact CORS origins | Fixed |
| 21 | `requirements.lock` missed 18 indirect packages; an offline install would fail | High | Lock regenerated from a clean install; Docker image and CI install from it | Fixed |
| 22 | No one-step installer; setup needed manual database and `.env` work | High | `setup_docker.*`, `install_native.*`, `start_native.*` with generated secrets, migrations and admin creation; tested from fresh clones | Fixed |
| 23 | No backup or restore tooling | High | `backup_docker.*` and `backup_native.py`; restore tested (data added after the backup disappears, documents return) | Fixed |
| 24 | No single health check covering web, API, database, models, OCR and sign-in | Medium | `/ready` reports OCR; `verify.ps1` / `verify.sh` | Fixed |
| 25 | Native start died silently if the ports were taken, and failed after an unclean PostgreSQL stop | Medium | Port check with a clear message; retry while PostgreSQL recovers | Fixed |
| 26 | `.gitignore` did not cover tool folders, backups or authenticator QR files | Low | Added | Fixed |
| 27 | Tracked `__pycache__` bytecode | Low | Removed | Removed |
| 28 | PyMuPDF is AGPL-3.0; PRISM itself has no licence | High | Documented with options in `LICENSES.md` | Open |
| 29 | Research output JSON files record the original developer's local paths (`C:\Users\hp\...`) | Low | Provenance only, hash-protected, not used at run time | Accepted |
| 30 | `/experimental` research API present | Low | Kept, off by default (`ENABLE_EXPERIMENTAL_SHADOW_SCORING=false`), no UI | Accepted |
| 31 | Bank Financial Health Index not validated against repayment; card scorecard trained on Taiwan 2005 data | Critical (for decision use) | All results labelled `NOT_FOR_CREDIT_DECISION`; documented. Needs Indian outcome data | Open |
| 32 | Extraction accuracy and fraud-flag detection rates not measured | High (for decision use) | Documented. Needs labelled real documents | Open |
| 33 | Plain HTTP only | Medium | Documented: put behind HTTPS for use beyond a closed lab network | Open |
| 34 | Backups and retention clean-up not scheduled | Medium | Commands and scheduling examples in `ADMIN_GUIDE.md` | Open |
| 35 | Office handover documents (`docs/handover/`) contain dated statements that are now out of date (for example Twilio) | Low | Not edited (PI templates); note added listing what changed | Accepted |
| 36 | Audit logging coverage | Info | Checked: consent, uploads, assessments, lender views and case updates write `audit_events`; sign-in writes `security_events` | No change needed |

## How the audit was done

* Read all routes, auth, configuration, storage and the frontend pages. Searched for `demo`,
  `mock`, `fake`, `TODO`, `stub`, hard-coded paths, phone numbers and secrets.
* `pip-audit -r backend/requirements.lock` and `npm audit`.
* Ran the backend suite (435 passed, 4 skipped, 0 failed), root tests (4 passed), frontend lint,
  13 unit tests and build, and the end-to-end test against fresh native and Docker installs (44 of
  44 steps each). Commands and outputs are in the final report.
