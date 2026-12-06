#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKUP_DIR="${ROOT_DIR}/backups"

if [[ $# -ne 1 ]]; then
  echo "Usage: $0 backups/expense_tracker_YYYYMMDDTHHMMSSZ.sql.gz" >&2
  exit 2
fi

mkdir -p "${BACKUP_DIR}"
cd "${ROOT_DIR}"
BACKUP_FILE="$(realpath "$1")"
BACKUP_ROOT="$(realpath "${BACKUP_DIR}")"

case "${BACKUP_FILE}" in
  "${BACKUP_ROOT}"/*) ;;
  *) echo "Refusing to restore a file outside ${BACKUP_ROOT}" >&2; exit 2 ;;
esac

if [[ ! -f "${BACKUP_FILE}" ]]; then
  echo "Backup file not found: ${BACKUP_FILE}" >&2
  exit 2
fi

gzip -t "${BACKUP_FILE}"
cd "${ROOT_DIR}"

TABLE_COUNT="$(docker compose exec -T db sh -c \
  'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Atqc "SELECT count(*) FROM information_schema.tables WHERE table_schema = '\''public'\'' AND table_type = '\''BASE TABLE'\'';"')"

if [[ "${TABLE_COUNT}" != "0" ]]; then
  echo "Refusing restore: target database contains ${TABLE_COUNT} public tables." >&2
  echo "Use a fresh empty database. This script never drops or overwrites existing tables." >&2
  exit 3
fi

echo "Restoring verified backup into an empty database..."
gzip -dc "${BACKUP_FILE}" | docker compose exec -T db sh -c \
  'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"'

RESTORED_TABLES="$(docker compose exec -T db sh -c \
  'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Atqc "SELECT count(*) FROM information_schema.tables WHERE table_schema = '\''public'\'' AND table_type = '\''BASE TABLE'\'';"')"

if [[ "${RESTORED_TABLES}" == "0" ]]; then
  echo "Restore verification failed: no public tables were restored." >&2
  exit 4
fi

echo "Restore completed. Public tables present: ${RESTORED_TABLES}"
