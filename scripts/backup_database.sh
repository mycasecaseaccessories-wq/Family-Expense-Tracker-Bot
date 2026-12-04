#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKUP_DIR="${ROOT_DIR}/backups"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "${BACKUP_DIR}"
chmod 700 "${BACKUP_DIR}"
umask 077

cd "${ROOT_DIR}"
docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"' \
  | gzip -9 > "${BACKUP_DIR}/expense_tracker_${STAMP}.sql.gz"

gzip -t "${BACKUP_DIR}/expense_tracker_${STAMP}.sql.gz"
find "${BACKUP_DIR}" -type f -name 'expense_tracker_*.sql.gz' -mtime +14 -delete
echo "Backup created and verified: ${BACKUP_DIR}/expense_tracker_${STAMP}.sql.gz"
