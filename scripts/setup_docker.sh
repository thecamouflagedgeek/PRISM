#!/usr/bin/env sh
# PRISM set-up with Docker Compose on Linux. Run from the repository root:
#   sh scripts/setup_docker.sh --admin-phone 98XXXXXXXX [--admin-email you@iitb.ac.in]
#        [--public-url http://10.0.0.5:8080] [--bundle-dir DIR]
# Checks Docker, writes .env with generated secrets (never overwrites it), loads images from
# the offline bundle if there is one (otherwise builds them), starts the stack, waits until
# it is healthy, creates the first administrator and prints the address to open.
set -eu
# Git Bash on Windows would rewrite container paths such as /tmp/x; harmless on Linux.
export MSYS_NO_PATHCONV=1
cd "$(dirname "$0")/.."
ADMIN_PHONE=""; ADMIN_EMAIL=""; ADMIN_NAME="PRISM administrator"; PUBLIC_URL="http://localhost:8080"
BUNDLE_DIR="${PRISM_BUNDLE_DIR:-}"
while [ $# -gt 0 ]; do
  case "$1" in
    --admin-phone) ADMIN_PHONE=$2; shift 2 ;;
    --admin-email) ADMIN_EMAIL=$2; shift 2 ;;
    --admin-name) ADMIN_NAME=$2; shift 2 ;;
    --public-url) PUBLIC_URL=${2%/}; shift 2 ;;
    --bundle-dir) BUNDLE_DIR=$2; shift 2 ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
done
step() { printf '\n==> %s\n' "$1"; }
ok() { printf '  OK  %s\n' "$1"; }
fail() { printf '  ERROR: %s\n' "$1" >&2; exit 1; }
secret() { head -c "$1" /dev/urandom | base64 | tr '+/' '-_' | tr -d '=\n'; }

step "Checking prerequisites"
command -v docker >/dev/null 2>&1 || fail "Docker is not installed (see docs/INSTALL.md)."
docker info >/dev/null 2>&1 || fail "Docker is not running, or this user may not use it (try: sudo usermod -aG docker \$USER, then log in again)."
docker compose version >/dev/null 2>&1 || fail "the Docker Compose plugin is missing (Ubuntu: sudo apt install docker-compose-plugin)."
ok "Docker and Docker Compose are running"
if [ -z "$BUNDLE_DIR" ] && [ -d ../PRISM_offline_bundle ]; then BUNDLE_DIR=$(cd ../PRISM_offline_bundle && pwd); fi

step "Writing .env"
if [ -f .env ]; then
  ok ".env already exists; left unchanged"
else
  if [ -z "$ADMIN_PHONE" ]; then printf 'Administrator mobile number: '; read -r ADMIN_PHONE; fi
  PORT=$(printf '%s' "$PUBLIC_URL" | sed -n 's|.*:\([0-9][0-9]*\)$|\1|p'); PORT=${PORT:-80}
  FERNET=$(head -c 32 /dev/urandom | base64 | tr '+/' '-_' | tr -d '\n')
  umask 077
  sed -e "s|^POSTGRES_PASSWORD=.*|POSTGRES_PASSWORD=$(secret 24)|" \
      -e "s|^PRISM_SECRET_KEY=.*|PRISM_SECRET_KEY=$(secret 48)|" \
      -e "s|^PRISM_ACCOUNT_REFERENCE_SALT=.*|PRISM_ACCOUNT_REFERENCE_SALT=$(secret 32)|" \
      -e "s|^PRISM_DOCUMENT_ENCRYPTION_KEY=.*|PRISM_DOCUMENT_ENCRYPTION_KEY=$FERNET|" \
      -e "s|^PRISM_PUBLIC_URL=.*|PRISM_PUBLIC_URL=$PUBLIC_URL|" \
      -e "s|^PRISM_WEB_PORT=.*|PRISM_WEB_PORT=$PORT|" \
      -e "s|^PRISM_ADMIN_PHONE=.*|PRISM_ADMIN_PHONE=$ADMIN_PHONE|" \
      -e "s|^PRISM_ADMIN_EMAIL=.*|PRISM_ADMIN_EMAIL=$ADMIN_EMAIL|" \
      -e "s|^PRISM_ADMIN_NAME=.*|PRISM_ADMIN_NAME=$ADMIN_NAME|" .env.example > .env
  umask 022
  ok ".env created with new random secrets (mode 600; keep it private and backed up)"
fi

step "Checking that the web port is free"
WEB_PORT=$(sed -n 's/^PRISM_WEB_PORT=//p' .env); WEB_PORT=${WEB_PORT:-8080}
OWN=$(docker compose ps -q 2>/dev/null | cut -c1-12)
for id in $(docker ps -q --filter "publish=$WEB_PORT"); do
  case " $(echo $OWN) " in *" $(echo "$id" | cut -c1-12) "*) continue ;; esac
  NAME=$(docker inspect --format '{{.Name}}' "$id" | sed 's|^/||')
  FOLDER=$(docker inspect --format '{{index .Config.Labels "com.docker.compose.project.working_dir"}}' "$id")
  fail "port $WEB_PORT is already used by container '$NAME'${FOLDER:+ from $FOLDER}. This is often an older PRISM copy, and the browser would reach it instead of this one. Stop it first (cd to that folder, then: docker compose stop), or choose another port with PRISM_WEB_PORT in .env."
done
ok "no other container is using port $WEB_PORT"

step "Getting the container images"
BUILD=--build
if [ -n "$BUNDLE_DIR" ] && [ -f "$BUNDLE_DIR/images/prism-images.tar" ]; then
  docker load -i "$BUNDLE_DIR/images/prism-images.tar" || fail "docker load failed"
  BUILD=--no-build
  ok "Images loaded from $BUNDLE_DIR (no internet needed)"
else
  echo "  No offline bundle found; images will be built (needs internet the first time)."
fi

step "Starting PRISM"
docker compose up -d $BUILD || fail "docker compose up failed. See: docker compose logs"
i=0
while [ "$(docker compose ps --format '{{.Health}}' | grep -c '^healthy$')" -lt 3 ]; do
  i=$((i + 1)); [ $i -le 60 ] || { docker compose ps; fail "PRISM did not become healthy within 5 minutes. See: docker compose logs backend"; }
  sleep 5
done
ok "All three containers are healthy"

step "Creating the administrator"
TTY=""; [ -t 0 ] || TTY=-T
docker compose exec $TTY backend python -m scripts.manage_users seed-admin || fail "creating the administrator failed"

printf '\n'
ok "PRISM is running: $(sed -n 's/^PRISM_PUBLIC_URL=//p' .env)"
echo "  Check it any time:  sh scripts/verify.sh"
echo "  Stop / start:       docker compose stop   /   docker compose start"
