#!/usr/bin/env bash
set -euo pipefail
[[ $EUID == 0 ]]
systemctl stop nginx gradient-api gradient-backup.timer gradient-health.timer
test -s /srv/gradient/runs/model-integration/postgres-migration.json
python3 - <<'PY'
import json
from pathlib import Path
report=json.loads(Path('/srv/gradient/runs/model-integration/postgres-migration.json').read_text())
assert report['equal']
path=Path('/srv/gradient/runs/model-integration/sqlite-rollback.json')
assert not path.exists(), 'Cutover already attempted; inspect before repeat'
path.write_text(json.dumps({'release':str(Path('/opt/gradient/current').resolve()),'frontend':str(Path('/opt/gradient/frontend/current').resolve()),'environment_backup':'/etc/gradient/app.env.before-postgres'},indent=2)+'\n')
PY
cp -p /etc/gradient/app.env /etc/gradient/app.env.before-postgres
printf '\nMEDIA_DATABASE_PROVIDER=postgresql\n' >> /etc/gradient/app.env
install -m 755 /home/gradientadmin/hosting-checks/keyvault_env.py /usr/local/bin/gradient-keyvault-env
install -m 755 /home/gradientadmin/hosting-checks/backup.py /usr/local/bin/gradient-backup
install -m 755 /home/gradientadmin/hosting-checks/postgres_admin.py /home/gradientadmin/hosting-checks/postgres_backup.py /usr/local/lib/gradient/
install -m 755 /home/gradientadmin/hosting-checks/deploy-from-git.sh /usr/local/sbin/gradient-deploy-from-git
install -m 755 /home/gradientadmin/hosting-checks/deploy-from-git.sh /usr/local/bin/gradient-deploy-from-git
ln -sfn "$(readlink -f /opt/gradient/staged-postgres)" /opt/gradient/current
# Application UI did not change; retain the verified Linux-built frontend link.
systemctl start gradient-api
curl -fsS --retry 15 --retry-connrefused --retry-delay 2 http://127.0.0.1:8000/api/media/health
systemctl start nginx gradient-backup.timer gradient-health.timer
printf '\nPostgreSQL API active.\n'
