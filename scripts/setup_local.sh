#!/usr/bin/env sh
# PRISM local (non-Docker) setup for Linux/macOS. Run from the repository root: sh scripts/setup_local.sh
set -eu
PY=${PYTHON:-python3.12}
command -v "$PY" >/dev/null 2>&1 || PY=python3
"$PY" -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r backend/requirements-dev.txt
if [ ! -f backend/.env ]; then
  cp backend/.env.example backend/.env
  KEY=$(.venv/bin/python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())")
  SALT=$(.venv/bin/python -c "import secrets; print(secrets.token_urlsafe(32))")
  sed -i.bak -e "s|^PRISM_DOCUMENT_ENCRYPTION_KEY=$|PRISM_DOCUMENT_ENCRYPTION_KEY=$KEY|" \
             -e "s|^PRISM_ACCOUNT_REFERENCE_SALT=$|PRISM_ACCOUNT_REFERENCE_SALT=$SALT|" backend/.env && rm -f backend/.env.bak
  echo "Created backend/.env with generated encryption key and salt. Set PRISM_DATABASE_URL next."
fi
(cd prism-frontend && npm ci --no-audit --no-fund)
echo "Done. Next: set PRISM_DATABASE_URL in backend/.env, then: cd backend && ../.venv/bin/alembic upgrade head"
