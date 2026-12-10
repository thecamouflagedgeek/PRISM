#!/usr/bin/env sh
# Back up or restore a Docker Compose PRISM installation (database + uploaded documents).
#   sh scripts/backup_docker.sh                         # back up to backups/<time>
#   sh scripts/backup_docker.sh --restore backups/20261210-153000
# A backup folder holds prism.dump (pg_dump custom format) and documents.tar.gz. The .env file
# is NOT copied: keep your own safe copy. Without the same PRISM_DOCUMENT_ENCRYPTION_KEY the
# restored documents cannot be read; without the same PRISM_SECRET_KEY every authenticator has
# to be set up again. Restore replaces the current database and documents.
set -eu
# Git Bash on Windows would rewrite container paths such as /tmp/x; harmless on Linux.
export MSYS_NO_PATHCONV=1
cd "$(dirname "$0")/.."
USER_NAME=$(sed -n 's/^POSTGRES_USER=//p' .env 2>/dev/null); USER_NAME=${USER_NAME:-prism}
DB_NAME=$(sed -n 's/^POSTGRES_DB=//p' .env 2>/dev/null); DB_NAME=${DB_NAME:-prism}
fail() { printf '  ERROR: %s\n' "$1" >&2; exit 1; }

if [ "${1:-}" != "--restore" ]; then
  TARGET="backups/$(date +%Y%m%d-%H%M%S)"
  mkdir -p "$TARGET"
  echo "==> Backing up to $TARGET"
  docker compose exec -T db pg_dump -U "$USER_NAME" -d "$DB_NAME" -Fc -f /tmp/prism.dump || fail "database dump failed"
  docker compose cp db:/tmp/prism.dump "$TARGET/prism.dump" && docker compose exec -T db rm -f /tmp/prism.dump
  docker compose exec -T backend tar -C /data -czf /tmp/documents.tar.gz documents || fail "documents archive failed"
  docker compose cp backend:/tmp/documents.tar.gz "$TARGET/documents.tar.gz" && docker compose exec -T backend rm -f /tmp/documents.tar.gz
  ls -l "$TARGET"
  echo "Copy this folder somewhere safe (another disk). Keep .env separately and privately."
  exit 0
fi

SOURCE=${2:?give the backup folder}
[ -f "$SOURCE/prism.dump" ] && [ -f "$SOURCE/documents.tar.gz" ] || fail "$SOURCE must contain prism.dump and documents.tar.gz"
echo "==> Restoring from $SOURCE (current data will be replaced)"
docker compose stop web
docker compose cp "$SOURCE/prism.dump" db:/tmp/prism.dump
docker compose exec -T db pg_restore -U "$USER_NAME" -d "$DB_NAME" --clean --if-exists --no-owner --single-transaction /tmp/prism.dump \
  || fail "database restore failed"
docker compose exec -T db rm -f /tmp/prism.dump
docker compose cp "$SOURCE/documents.tar.gz" backend:/tmp/documents.tar.gz
docker compose exec -T backend sh -c "find /data/documents -mindepth 1 -delete && tar -C /data -xzf /tmp/documents.tar.gz" \
  || fail "documents restore failed"
docker compose exec -T -u root backend rm -f /tmp/documents.tar.gz  # docker compose cp writes it as root
docker compose restart backend
docker compose up -d web
echo "Restore finished. Run sh scripts/verify.sh to check."
