# PRISM: Predictive Risk Insights and Scoring Model

PRISM is a research prototype for explainable credit-risk assessment from documents. A
borrower signs in, gives consent and uploads bank statements, salary slips, utility bills and
credit-card statements. PRISM reads them, checks they belong to the same person and fit together,
raises review flags, computes a cash-flow index and a scorecard probability of default (PD)
with reason codes, and passes the case to a lender for review. Every step is audited.

> **Research prototype. Results are labelled `NOT_FOR_CREDIT_DECISION`.** The cash-flow index is
> not validated against repayment, and the card scorecard was trained on Taiwanese card holders
> (2005), not Indian borrowers. See [docs/KNOWN_LIMITATIONS.md](docs/KNOWN_LIMITATIONS.md).

Stack: React 19 web UI, FastAPI backend (Python 3.12), PostgreSQL, Tesseract OCR. Sign-in uses
an authenticator app by default (no SMS hardware needed), with e-mail and self-hosted SMS as
options.

## Install

Docker Compose (recommended). Windows:
```
powershell -ExecutionPolicy Bypass -File scripts\setup_docker.ps1 -AdminPhone 98XXXXXXXX
```
Linux:
```
sh scripts/setup_docker.sh --admin-phone 98XXXXXXXX
```
Then open <http://localhost:8080>. The script prints a QR code for the administrator's
authenticator app; scan it straight away.

Without Docker: `scripts\install_native.ps1` / `scripts/install_native.sh`, then
`start_native`. Offline installation, prerequisites and options: [docs/INSTALL.md](docs/INSTALL.md).

Check a running installation: `scripts\verify.ps1` or `sh scripts/verify.sh`.

## Documentation

Start at [docs/README.md](docs/README.md). The most used:

* [INSTALL.md](docs/INSTALL.md): installing, with and without Docker, online or offline
* [ADMIN_GUIDE.md](docs/ADMIN_GUIDE.md): accounts, backups, retention, updates
* [TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md)
* [OTP_OPTIONS.md](docs/OTP_OPTIONS.md): how sign-in codes are delivered, and what each option needs
* [KNOWN_LIMITATIONS.md](docs/KNOWN_LIMITATIONS.md)
* [HANDOVER_CHECKLIST.md](docs/HANDOVER_CHECKLIST.md)

## Tests

```
cd backend
../.venv/Scripts/python -m pytest -q -rs          # uses its own throw-away PostgreSQL
cd ..
.venv/Scripts/python -m pytest -q tests --ignore=tests/legacy_stale -p no:cacheprovider
cd prism-frontend && npm run lint && npm test && npm run build
```
(On Linux use `.venv/bin/python`.) End-to-end test against a running installation, using the
synthetic documents in [samples/](samples/):
```
python scripts/e2e_smoke.py --base-url http://localhost:8080/api --lender-setup-command "docker compose exec -T backend python -m scripts.manage_users add --phone {phone} --role lender --name E2E"
```
Check the scorecard's metrics against the paper: `python scripts/check_scorecard_metrics.py`.

## Origin

PRISM was built for the Chanakya Fellowship (TIH, IIT Bombay). This repository combines the
original project with its deployment work. Authorship and provenance: [ATTRIBUTION.md](ATTRIBUTION.md).
Changes: [CHANGELOG.md](CHANGELOG.md). Decisions taken during handover: [docs/DECISIONS.md](docs/DECISIONS.md).

PRISM currently has no licence file. See [docs/LICENSES.md](docs/LICENSES.md) before sharing it.
