#!/usr/bin/env bash
set -euo pipefail
if ! curl -fsS --max-time 5 http://127.0.0.1:5173/api/media/health >/dev/null; then
  logger -p daemon.err -t gradient-health 'Media API health check failed'
  exit 1
fi
available=$(df -P /srv/gradient | awk 'NR==2 {print $5}' | tr -d '%')
if (( available > 85 )); then logger -p daemon.warning -t gradient-health 'Persistent disk usage exceeds 85 percent'; fi
if systemctl is-failed --quiet gradient-backup.service; then logger -p daemon.err -t gradient-health 'Consistent backup failed; inspect gradient-backup service'; fi
