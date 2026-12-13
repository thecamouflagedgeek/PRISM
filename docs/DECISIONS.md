# Decisions made during the final handover (10 Dec 2026)

Work was done on the branch `final-handover` of the official repository (`D:\PRISM`). `main`
was not changed and nothing was pushed. Each entry gives the decision and the reason.

## How the two copies were combined

**D1. The deployment copy was taken as the base.** `D:\PRISM-Deployment` contained everything
in official `main` plus the deployment work (Alembic migrations, sessions in PostgreSQL,
Docker Compose, CI, tests). On official `main`, the backend tests gave 60 failed, 423 passed,
4 errors and one test module that could not load. On the deployment copy: 426 passed, 0 failed.
The 18 deployment commits were replayed onto `final-handover` one by one (same file trees,
clean commit messages), so the history shows each step.

**D2. One line in `ATTRIBUTION.md` was reworded** so it does not name a tool. The file tree is
otherwise identical to the deployment copy at that point.

**D3. Uncommitted files in `D:\PRISM` were kept, not committed.** They were copied to
`D:\PRISM_untracked_backup_2026-12-10` and also stashed (`git stash list` shows
"untracked files before final-handover"). They include `prism_db.backup` (a database dump
that may contain real data), a `docs.zip` attachment and draft handover notes. None of them
belong in git.

**D4. The three untracked guides in `D:\PRISM-Deployment\docs\deployment\IIT_BOMBAY_*.md` were
used as input for the new INSTALL and checklist documents, not copied.** They describe the
old console-OTP sign-in, which no longer exists. `docs/deployment.zip` is a duplicate archive
and was not merged.

## Sign-in codes

**D5. Default provider: authenticator app (TOTP).** It works on day one with no SIM, no phone
hardware, no mail server and no internet, and it is more secure than SMS. Email and two
self-hosted SMS gateways (SMS Gateway for Android, Kannel) are built and can be switched on
with one setting. Comparison: `docs/OTP_OPTIONS.md`.

**D6. The `console` and `twilio` providers were removed.** `console` wrote codes into the
server log, which is a development shortcut, not real delivery. Twilio is a paid commercial
service, which the open-source-only requirement rules out.

**D7. Lender and admin accounts are managed from the command line** (`scripts/manage_users.py`,
new `staff_accounts` table), not from a web admin page. A CLI was quicker to build and test
properly. An admin web page is listed as future work. The old `PRISM_LENDER_PHONES` list
still works, but lenders listed only there cannot use the authenticator app until an
administrator issues them a key with `manage_users add`.

**D8. Lender access is checked on every request**, so disabling an account takes effect
immediately and ends its sessions.

**D9. Rate limits per client IP address were added** (`PRISM_OTP_MAX_PER_IP_PER_HOUR`). The
backend trusts the `X-Real-IP` header only when `PRISM_TRUST_PROXY_HEADERS=true`. That is set
in Docker Compose (nginx sets the header and the backend port is not published) and in the
native install (the bundled web server sets it).

**D10. Sign-in events are written to a new `security_events` table** with a masked phone
number and never the code. The existing `audit_events` table remains for consent, document,
assessment and lender actions.

## Removing things that were fake, demo-only or unsafe to ship

**D11. Demo-only features were removed rather than hidden behind flags**: the demonstration
portal, the "load validated synthetic dossier" button and its backend routes, the
loan-stacking demo, the experimental evidence lab page, the Phase 4 demo mount and the
Playwright specs that only drove those demos. The synthetic documents themselves are kept
(`tests/fixtures/prism_demo_validated/`, copied to `samples/`).

**D12. The `/experimental` research API was kept, switched off by default**
(`ENABLE_EXPERIMENTAL_SHADOW_SCORING=false`, no page uses it). It is the documented research
interface for the frozen card scorecard. The card scorecard that the web UI uses is a
separate, working route (`/assess/credit-card-statements`).

**D13. Untraceable sample PDFs were removed from the working tree.** `data/sample/` and
`backend/temp*` held statements, payslips and bills (for example an HDFC statement and a
MSEDCL electricity bill) with no record of where they came from. They may be real people's
documents. They are still in git history, which cannot be rewritten (see
`KNOWN_LIMITATIONS.md`).

**D14. Scratch scripts were removed**, including `backend/diagnose.py`, which contained text
that looks like a real bank statement. It too remains in history.

**D15. False claims in the UI were removed.** The sign-in page said "AES-256 encrypted" and
"DPDPA 2023 aligned". Documents are encrypted with Fernet (AES-128-CBC with HMAC-SHA256), and
DPDPA compliance has not been legally reviewed. The page now lists only what is true:
explicit consent, one-time sign-in codes, sessions that expire.

## Hardening

**D16. Every upload is checked for its real file type** (PDF, JPEG or PNG magic bytes) and a
15 MB size limit, whatever its name says.

**D17. The optional local LLM salary parser (Ollama) was kept but given a timeout** and a clear
error. It is only used by the legacy `/assess` endpoint, not by the web workflow.

**D18. A Content-Security-Policy header was added**, and fonts are bundled with the app
(`@fontsource`, OFL-1.1) instead of loaded from Google Fonts, so the UI works offline and
loads nothing from outside servers.

**D19. Unused frontend packages were removed** (three.js and React Three, anime.js, axios,
recharts, i18next-http-backend). `cross-spawn` was updated to fix an npm audit finding.
`npm audit`: 0 vulnerabilities.

**D20. Accepted risk: protobuf 5.26.1** (PYSEC-2026-1805 and -1806). It is held back by
`ortools<9.12`, which optbinning 0.20.1 needs, which is needed to load the hash-protected
`scoring/artifacts/binning.pkl` used by the legacy `/assess` endpoint. PRISM never parses
protobuf from untrusted input. Upgrading means re-validating that artefact.

**D21. Development CORS origins (local Vite ports) are allowed only when
`PRISM_ENV=development`.** Production requires the exact web address.

## Packaging

**D22. Docker Compose is the main install path. The native install is the fallback.** Compose
gives the same PostgreSQL, Tesseract and nginx on Windows and Linux. The native install is
for machines where Docker is not allowed.

**D23. The native install uses an embedded PostgreSQL (`pgserver`, installed with pip) by
default.** It needs no administrator rights and no separate PostgreSQL install. An existing
PostgreSQL server can be used instead (`-DatabaseUrl`). The native web UI is served by a small
Python-standard-library proxy (`scripts/serve_web.py`) with the same security headers as
nginx, so no web server needs installing.

**D24. Container images have fixed names** (`prism-backend:1.0.0`, `prism-web:1.0.0`), so the
offline bundle can `docker load` them and Compose uses them without rebuilding.

**D25. The backend image installs from `requirements.lock`** (exact versions of every package)
instead of `requirements.txt`, so a rebuild gives the same packages. The lock file also holds
the test tools (pytest, pip-audit, aiosmtpd). They are small and unused at run time.

**D26. The offline bundle is kept outside git** (`D:\PRISM_offline_bundle`, several GB) and is
rebuilt with `scripts/build_offline_bundle.ps1`.

**D27. `scripts/setup_local.*` and `scripts/local_postgres.py` were replaced** by
`install_native.*`, `start_native.*` and `run_native.py`, which do the whole set-up in one step.

## Documentation and samples

**D28. Older reports were moved, not deleted**, to `docs/history/`. Presentations, planbook and
diagrams were moved to `docs/project-materials/`. They describe earlier stages, some of them
features removed above.

**D29. The Office handover files in `docs/handover/` were not edited.** They are templates for
the PI to complete. A note in `docs/handover/README.md` lists which of their statements are
now out of date.

**D30. Scorecard figures were checked, not changed.** `scripts/check_scorecard_metrics.py`
recomputes the paper's metrics with scikit-learn from the committed test predictions. All five
match the paper to its rounding (see `KNOWN_LIMITATIONS.md` for what this does and does not
show).

## Testing with real documents (13 Dec 2026)

A team member's set of real bank statements, a salary slip and a utility bill was used to test
a clean Docker install. The documents were never copied into the repository or committed, and
were deleted from the test database afterwards. The fixes below came out of that test.

**D31. Password-protected PDFs: supported for bank statements, not for supporting documents.**
Indian banks often e-mail statements as password-protected PDFs, and a borrower would upload
them exactly as received, so PRISM must open them. It already could: the upload page has a
"Bank PDF password" box, and the backend opens the file in memory with that password. The
password is sent with the upload only, is never written to the database, a file or a log, and
is not returned in any response (a test checks the response and the log). Nothing is stored for
a file that could not be opened. What changed: the message now says whether the password is
missing or wrong, instead of "could not be read". One password is used for all bank statements
in one upload, so statements with different passwords must be uploaded in separate runs.
Password-protected salary slips and utility bills are not opened; they are listed with the
finding `PASSWORD_PROTECTED_SUPPORTING_DOCUMENT_NOT_SUPPORTED` (see `KNOWN_LIMITATIONS.md`).

**D32. Masked account numbers link statements.** Some banks print the account number as
`1234XXXXXXX5678`. It is now accepted as the account reference that links one borrower's
statements (stored only as a salted HMAC, as before). Two different accounts with the same
first and last four digits would be linked by mistake; the holder-name check and the
balance-continuity checks still apply.

**D33. Bank statements alone are compared by holder name.** Before, names were compared only
when a salary slip or utility bill was uploaded. Now two statements showing different holder
names are refused even without them. Statements with no readable name are still accepted, as
before.

**D34. A statement without "Page X of Y" still cannot get the full-history index.** Five real
monthly statements of one account read correctly but carry no page numbers, so PRISM cannot
prove no page is missing. They get the observed-period snapshot score instead. This rule was
kept on purpose (fail closed).

**D35. Old PRISM copies on the same machine are detected, not removed.** `setup_docker` now
stops if another Docker container already publishes the web port and names its folder;
`verify` says when an older PRISM (without authenticator sign-in) is answering. The scripts do
not stop other copies themselves, because they may hold someone's data.

## System-level installs

None. Python packages went into the project's `.venv`, npm packages into
`prism-frontend/node_modules`. Docker Desktop, Python 3.12 (Anaconda), Node.js 22 and
Tesseract (`D:\tesseract`) were already on the machine.

## Files removed on this branch

Git keeps every one of these in history. Commit hashes refer to `final-handover`.

**7eeac9c Remove unverified sample PDFs and tracked bytecode** (32)
```
backend/explain/__pycache__/reasons.cpython-313.pyc
backend/fraud/__pycache__/checks.cpython-313.pyc
backend/ingestion/__pycache__/process.cpython-313.pyc
backend/scoring/__pycache__/rules.cpython-313.pyc
backend/temp/12.pdf
backend/temp/16.pdf
backend/temp/35.pdf
backend/temp/43.pdf
backend/temp/49.pdf
backend/temp/60.pdf
backend/temp/HDFC_Bank_Statement.pdf
backend/temp/mahavitaran_electricity_bill.pdf
backend/temp/salary slip.pdf
backend/temp_21.pdf
backend/temp_29.pdf
backend/temp_37.pdf
backend/temp_4.pdf
backend/temp_60.pdf
backend/temp_76.pdf
backend/temp_edf_company_payslip.pdf
backend/temp_salary slip.pdf
data/sample/Bank_Statements_Combined.pdf
data/sample/HDFC_Bank_Statement.pdf
data/sample/HSBC_UK_Bank_Statement.pdf
data/sample/edf_company_payslip.pdf
data/sample/elec bill.pdf
data/sample/mahavitaran_electricity_bill.pdf
data/sample/salary slip.pdf
data/sample/salary.pdf
data/sample/salary_slip.pdf
data/sample/sample_bank_statement.pdf
data/sample/water bill.pdf
```

**207bd36 Add Alembic migrations and central config validation** (1, from the deployment copy)
```
backend/auth/store.py
```

**e17df44 Remove scratch scripts and a diagnostic with real statement text** (9)
```
backend/diagnose.py
backend/gen.py
backend/patch_utility_woe.py
backend/stage3.py
backend/test.py
freia_scorer_diff.txt
math_verify.py
test_run.py
tests/test.py
```

**82f8d03 Remove demo-only routes, pages and fixture loader** (20)
```
backend/core/demo_receipt.py
backend/demo_integrated_assessment.py
backend/features/loan_stacking_demo.py
backend/route/demo_fixture_routes.py
backend/route/demo_loan_stacking.py
backend/test_demo_fixture_loader.py
backend/test_loan_stacking_demo.py
backend/verify_live_demo.py
backend/verify_validated_demo.py
prism-frontend/e2e/live-demo.spec.js
prism-frontend/e2e/real-bank-review.spec.js
prism-frontend/e2e/thin-file.spec.js
prism-frontend/playwright.config.js
prism-frontend/scripts/demo-backend.mjs
prism-frontend/src/pages/DemonstrationPortal.css
prism-frontend/src/pages/DemonstrationPortal.jsx
prism-frontend/src/pages/ExperimentalCreditEvidenceLab.css
prism-frontend/src/pages/ExperimentalCreditEvidenceLab.jsx
prism-frontend/src/pages/LoanStackingDemo.css
prism-frontend/src/pages/LoanStackingDemo.jsx
```

**b1b7808 Add synthetic sample documents and extend the end-to-end test** (3, replaced by the native install scripts)
```
scripts/local_postgres.py
scripts/setup_local.ps1
scripts/setup_local.sh
```

Files moved (not removed) are listed by `git diff --stat -M main..final-handover`.

Note: commit 769d3ae ("Pin every backend package in the lock file and build the image from it")
also contains the moves of older reports into `docs/history/` and `docs/project-materials/`.
They had been staged earlier and went into that commit by mistake. It was left as it is, not
amended, because history is not rewritten on this branch.
