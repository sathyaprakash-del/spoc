#!/usr/bin/env bash
set -euo pipefail
[[ $EUID == 0 ]]
systemctl stop nginx
trap 'systemctl start gradient-api nginx gradient-backup.timer' EXIT
python3 - <<'PY'
import sqlite3
with sqlite3.connect('/srv/gradient/runs/media-studio/studio.sqlite3') as db:
    assert not db.execute("SELECT 1 FROM objects WHERE kind='job' AND state IN ('queued','running','cancel_requested')").fetchone(), 'Drain the active worker before changing runtime'
PY
systemctl stop gradient-api gradient-backup.timer
cd /opt/gradient/current
before=$(sha256sum uv.lock)
UV_CACHE_DIR=/opt/gradient/uv-cache uv sync --frozen --no-dev --group demo --extra openai --python /usr/bin/python3
[[ "$before" == "$(sha256sum uv.lock)" ]]
install -d /usr/local/lib/gradient
install -m 755 /home/gradientadmin/hosting-checks/keyvault_env.py /usr/local/bin/gradient-keyvault-env
install -m 755 /home/gradientadmin/hosting-checks/model_smoke.py /usr/local/lib/gradient/model_smoke.py
install -m 755 /home/gradientadmin/hosting-checks/live_media_check.py /usr/local/lib/gradient/live_media_check.py
cp -p /etc/gradient/app.env /etc/gradient/app.env.before-azure
python3 - <<'PY'
from pathlib import Path
path=Path('/etc/gradient/app.env')
values=dict(line.split('=',1) for line in path.read_text().splitlines() if line and not line.startswith('#'))
assert 'AZURE_OPENAI_API_KEY' not in values, 'Secret must remain in runtime memory-backed environment file'
values.update({
    'MEDIA_ENABLE_MODEL':'0',
    'MODEL_PROVIDER':'azure',
    'MODEL_ID':'gradient-gpt-6-1-sol',
    'AZURE_OPENAI_ENDPOINT':'https://llmmodelsathya.openai.azure.com/',
    'GRADIENT_KEY_VAULT':'kvgrad7nh5lhizclxlm',
    'MODEL_PRICE_PER_MTOK':'2,10',
    'MODEL_BUDGET_USD':'0.50',
    'MODEL_TIMEOUT_S':'60',
})
path.write_text(''.join(k+'='+v+'\n' for k,v in values.items()))
path.chmod(0o640)
print({k:values[k] for k in ('MEDIA_ENABLE_MODEL','MODEL_PROVIDER','MODEL_ID','AZURE_OPENAI_ENDPOINT','MODEL_PRICE_PER_MTOK','MODEL_BUDGET_USD','MODEL_TIMEOUT_S')})
PY
chown root:gradient /etc/gradient/app.env
.venv/bin/python -c 'import openai; print("openai",openai.__version__)'
systemctl start gradient-api nginx gradient-backup.timer
curl -fsS --retry 10 --retry-connrefused --retry-delay 2 http://127.0.0.1:5173/api/media/health
trap - EXIT
