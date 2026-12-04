#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
MARKER="# FAMILY_EXPENSE_TRACKER_BACKUP"

if ! command -v crontab >/dev/null 2>&1; then
  echo "crontab is not installed. Install cron first: apt-get install -y cron"
  exit 1
fi

JOB="0 2 * * * cd '${ROOT_DIR}' && /bin/bash '${ROOT_DIR}/scripts/backup_database.sh' >> /var/log/family-expense-tracker-backup.log 2>&1 ${MARKER}"
(
  crontab -l 2>/dev/null | grep -v "${MARKER}" || true
  printf '%s\n' "CRON_TZ=Asia/Yangon"
  printf '%s\n' "${JOB}"
) | crontab -

systemctl enable --now cron
echo "Daily backup scheduled for 02:00 Asia/Yangon time."
