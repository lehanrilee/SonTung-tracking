#!/bin/bash
# Daily backup of the encrypted database, used by the update workflow: the first run of each day (Vietnam time)
# gives the commit it just saved on `data` a branch of its own, backup/YYYY-MM-DD (nothing is uploaded twice).
# Kept: the 7 newest backups and the first one of every month; older ones are removed only once today's exists.
#   scripts/backup-data.sh <commit> [YYYY-MM-DD]
set -euo pipefail
commit="${1:?thiếu commit}"
today="${2:-$(date '+%Y-%m-%d')}"
keep=7
backups() {
  git ls-remote --heads origin 'refs/heads/backup/*' | sed 's|.*refs/heads/backup/||' | grep -E '^[0-9]{4}-[0-9]{2}-[0-9]{2}$' | sort || true
}
if backups | grep -qx "$today"; then
  echo "backup: đã có bản ngày $today"
  exit 0
fi
git push origin "$commit:refs/heads/backup/$today"
all=$(backups)
echo "$all" | grep -qx "$today" || { echo "backup: chưa thấy bản ngày $today, không xoá bản cũ"; exit 1; }
newest=$(echo "$all" | tail -n "$keep")
monthly=$(echo "$all" | awk '{ m = substr($0, 1, 7) } !(m in seen) { seen[m] = 1; print }')
for day in $all; do
  if ! printf '%s\n%s\n' "$newest" "$monthly" | grep -qx "$day"; then
    git push origin --delete "refs/heads/backup/$day"
  fi
done
echo "backup: đã lưu bản ngày $today"
