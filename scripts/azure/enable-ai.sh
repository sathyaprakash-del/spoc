#!/usr/bin/env bash
set -euo pipefail
[[ $EUID == 0 ]]
systemctl stop nginx
trap 'systemctl start gradient-api nginx' EXIT
python3 - <<'PY'
import sqlite3
with sqlite3.connect('/srv/gradient/runs/media-studio/studio.sqlite3') as db:
    assert not db.execute("SELECT 1 FROM objects WHERE kind='job' AND state IN ('queued','running','cancel_requested')").fetchone(), 'Drain worker first'
PY
systemctl stop gradient-api
sed -i 's/^MEDIA_ENABLE_MODEL=.*/MEDIA_ENABLE_MODEL=1/' /etc/gradient/app.env
systemctl start gradient-api nginx
curl -fsS --retry 15 --retry-connrefused --retry-delay 2 http://127.0.0.1:5173/api/media/health
trap - EXIT
