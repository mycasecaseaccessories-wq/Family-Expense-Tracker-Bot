#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKUP_DIR="${ROOT_DIR}/backups"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
FINAL_FILE="${BACKUP_DIR}/expense_tracker_${STAMP}.sql.gz"
TEMP_FILE="${FINAL_FILE}.tmp"

mkdir -p "${BACKUP_DIR}"
chmod 700 "${BACKUP_DIR}"
umask 077

cd "${ROOT_DIR}"
trap 'rm -f "${TEMP_FILE}"' EXIT

docker compose exec -T db sh -c 'pg_dump --no-owner --no-privileges -U "$POSTGRES_USER" "$POSTGRES_DB"' \
  | gzip -9 > "${TEMP_FILE}"

gzip -t "${TEMP_FILE}"
mv "${TEMP_FILE}" "${FINAL_FILE}"
find "${BACKUP_DIR}" -type f -name 'expense_tracker_*.sql.gz' -mtime +14 -delete
echo "Backup created and verified: ${FINAL_FILE}"
