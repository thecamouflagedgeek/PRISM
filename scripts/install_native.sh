#!/usr/bin/env sh
# PRISM native install for Linux (no Docker). Run from the repository root:
#   sh scripts/install_native.sh --admin-phone 98XXXXXXXX [--admin-email you@iitb.ac.in] [--bundle-dir DIR]
# Checks prerequisites, creates .venv, installs Python packages, puts the web UI build in
# place, writes backend/.env with generated secrets, creates the database (embedded
# PostgreSQL by default), runs migrations and creates the first administrator.
# Start PRISM afterwards with: sh scripts/start_native.sh
set -eu
cd "$(dirname "$0")/.."
ROOT=$(pwd)
ADMIN_PHONE=""; ADMIN_EMAIL=""; ADMIN_NAME="PRISM administrator"; BUNDLE_DIR="${PRISM_BUNDLE_DIR:-}"; DATABASE_URL="embedded"
while [ $# -gt 0 ]; do
  case "$1" in
    --admin-phone) ADMIN_PHONE=$2; shift 2 ;;
    --admin-email) ADMIN_EMAIL=$2; shift 2 ;;
    --admin-name) ADMIN_NAME=$2; shift 2 ;;
    --bundle-dir) BUNDLE_DIR=$2; shift 2 ;;
    --database-url) DATABASE_URL=$2; shift 2 ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
done
step() { printf '\n==> %s\n' "$1"; }
ok() { printf '  OK  %s\n' "$1"; }
warn() { printf '  !!  %s\n' "$1"; }
fail() { printf '  ERROR: %s\n' "$1" >&2; exit 1; }

step "Checking prerequisites"
PY=""
for candidate in python3.12 python3 python; do
  if command -v "$candidate" >/dev/null 2>&1 && [ "$("$candidate" -c 'import sys; print("%d.%d" % sys.version_info[:2])')" = "3.12" ]; then
    PY=$candidate; break
  fi
done
[ -n "$PY" ] || fail "Python 3.12 is required (Ubuntu 24.04: sudo apt install python3.12 python3.12-venv)."
ok "Python: $PY"
"$PY" -c "import venv, ensurepip" 2>/dev/null || fail "the Python venv module is missing (Ubuntu: sudo apt install python3.12-venv)."
if [ -z "$BUNDLE_DIR" ] && [ -d "$ROOT/../PRISM_offline_bundle" ]; then BUNDLE_DIR=$(cd "$ROOT/../PRISM_offline_bundle" && pwd); fi
[ -n "$BUNDLE_DIR" ] && ok "Offline bundle: $BUNDLE_DIR" || echo "  No offline bundle found; packages will be downloaded."
TESSERACT=$(command -v tesseract || true)
[ -n "$TESSERACT" ] && ok "Tesseract OCR: $TESSERACT" || warn "Tesseract OCR not found (sudo apt install tesseract-ocr). Scanned documents and photos will not be read."
command -v pdftoppm >/dev/null 2>&1 || warn "poppler-utils not found; PyMuPDF is used for scanned PDFs instead."

step "Creating the Python environment (.venv)"
[ -x .venv/bin/python ] || "$PY" -m venv .venv
if [ -n "$BUNDLE_DIR" ] && [ -d "$BUNDLE_DIR/wheels/linux" ]; then
  .venv/bin/python -m pip install --disable-pip-version-check --no-index --find-links "$BUNDLE_DIR/wheels/linux" -r backend/requirements.lock
else
  .venv/bin/python -m pip install --disable-pip-version-check -r backend/requirements.lock
fi
ok "Python packages installed"

step "Preparing the web UI"
if [ -n "$BUNDLE_DIR" ] && [ -f "$BUNDLE_DIR/web-dist/index.html" ]; then
  rm -rf prism-frontend/dist && cp -R "$BUNDLE_DIR/web-dist" prism-frontend/dist
  ok "Using the pre-built web UI from the bundle"
elif command -v npm >/dev/null 2>&1; then
  (cd prism-frontend && npm ci --no-audit --no-fund && VITE_API_URL=/api npm run build) || fail "web UI build failed"
  ok "Web UI built"
elif [ -f prism-frontend/dist/index.html ]; then
  ok "Using the existing web UI build"
else
  fail "No web UI build: use the offline bundle (--bundle-dir) or install Node.js 22."
fi

step "Writing backend/.env"
if [ -f backend/.env ]; then
  ok "backend/.env already exists; left unchanged"
else
  if [ -z "$ADMIN_PHONE" ]; then printf 'Administrator mobile number: '; read -r ADMIN_PHONE; fi
  PRISM_ADMIN_PHONE=$ADMIN_PHONE PRISM_ADMIN_EMAIL=$ADMIN_EMAIL PRISM_ADMIN_NAME=$ADMIN_NAME \
  PRISM_DB=$DATABASE_URL TESSERACT_PATH=$TESSERACT .venv/bin/python - <<'EOF'
import os, secrets
from cryptography.fernet import Fernet
values = {"PRISM_ENV": "production", "PRISM_DATABASE_URL": os.environ["PRISM_DB"],
          "PRISM_SECRET_KEY": secrets.token_urlsafe(48), "PRISM_ACCOUNT_REFERENCE_SALT": secrets.token_urlsafe(32),
          "PRISM_DOCUMENT_ENCRYPTION_KEY": Fernet.generate_key().decode(),
          "PRISM_CORS_ORIGINS": "http://localhost:8080", "PRISM_TRUST_PROXY_HEADERS": "true",
          "PRISM_ADMIN_PHONE": os.environ["PRISM_ADMIN_PHONE"], "PRISM_ADMIN_EMAIL": os.environ["PRISM_ADMIN_EMAIL"],
          "PRISM_ADMIN_NAME": os.environ["PRISM_ADMIN_NAME"]}
if os.environ.get("TESSERACT_PATH"):
    values["TESSERACT_CMD"] = os.environ["TESSERACT_PATH"]
lines, done = [], set()
for line in open("backend/.env.example", encoding="utf-8").read().splitlines():
    key = line.split("=", 1)[0] if "=" in line and not line.startswith("#") else None
    if key in values:
        lines.append(f"{key}={values[key]}"); done.add(key)
    else:
        lines.append(line)
lines += [f"{k}={v}" for k, v in values.items() if k not in done]
fd = os.open("backend/.env", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
with os.fdopen(fd, "w", encoding="utf-8") as f:
    f.write("\n".join(lines) + "\n")
EOF
  ok "backend/.env created with new random secrets (mode 600; keep it private and backed up)"
fi

step "Creating the database and the administrator"
.venv/bin/python scripts/run_native.py --migrate-only --seed-admin || fail "database set-up failed"

printf '\n'
ok "Installation finished."
echo "  Start PRISM:  sh scripts/start_native.sh"
echo "  Then open:    http://localhost:8080"
echo "  Sign in as the administrator on the Lender page with the authenticator app you just set up."
