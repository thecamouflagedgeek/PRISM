#!/usr/bin/env sh
# Check that a running PRISM installation is healthy. Works for Docker and native installs.
#   sh scripts/verify.sh [http://localhost:8080]
# Exit code 0 = healthy. Needs curl.
set -u
cd "$(dirname "$0")/.."
URL=${1:-$(sed -n 's/^PRISM_PUBLIC_URL=//p' .env 2>/dev/null)}
URL=${URL:-http://localhost:8080}; URL=${URL%/}
FAILED=0
ok() { printf '  OK  %s\n' "$1"; }
warn() { printf '  !!  %s\n' "$1"; FAILED=$((FAILED + 1)); }
note() { printf '  !!  %s\n' "$1"; }
field() { printf '%s' "$1" | sed -n "s/.*\"$2\":\"\([^\"]*\)\".*/\1/p"; }

echo "Checking PRISM at $URL"
curl -fsS -m 15 "$URL/" | grep -q '<div id="root">' && ok "web UI loads" || warn "web UI not reachable"
curl -fsS -m 15 "$URL/api/health" >/dev/null && ok "backend is up (/api/health)" || warn "backend not reachable (/api/health)"
READY=$(curl -fsS -m 15 "$URL/api/ready" 2>/dev/null)
if [ -n "$READY" ]; then
  ok "database connected, migration $(field "$READY" migration); model files $(field "$READY" scorecard_artifacts); environment $(field "$READY" env)"
  [ "$(field "$READY" ocr)" = "available" ] && ok "OCR (Tesseract) available" || note "OCR: $(field "$READY" ocr)"
else
  warn "not ready (/api/ready). See: docker compose logs backend  (native: backend/backend.log)"
fi
METHOD_CODE=$(curl -sS -m 15 -o /dev/null -w '%{http_code}' "$URL/api/auth/method" 2>/dev/null)
case "$METHOD_CODE" in
  200) ok "sign-in method: $(field "$(curl -fsS -m 15 "$URL/api/auth/method" | tr -d ' ')" provider)" ;;
  404) warn "this server is an OLDER PRISM version without authenticator sign-in (it prints codes in the backend console). Another PRISM copy is probably using this port: run 'docker ps' and stop the old one (docs/TROUBLESHOOTING.md)" ;;
  *) warn "could not read the sign-in method (/api/auth/method -> $METHOD_CODE)" ;;
esac
STATUS=$(curl -fsS -m 15 "$URL/api/integrations/status" 2>/dev/null | tr -d ' ')
SIGN=$(printf '%s' "$STATUS" | sed -n 's/.*\({"key":"sign_in_codes"[^}]*}\).*/\1/p')
case "$SIGN" in
  *'"configured":true'*) ok "sign-in: $(field "$SIGN" provider) configured" ;;
  "") warn "could not read /api/integrations/status" ;;
  *) warn "sign-in provider '$(field "$SIGN" provider)' is not fully configured (docs/OTP_OPTIONS.md)" ;;
esac
if [ "$FAILED" -gt 0 ]; then echo "$FAILED problem(s) found. See docs/TROUBLESHOOTING.md"; exit 1; fi
echo "PRISM is healthy."
