#!/usr/bin/env bash
# Run as root after uploading serving archive. Never formats an existing filesystem.
set -euo pipefail
archive=${1:?archive path}
release=${2:?immutable release id}
vault=${3:?key vault name}
[[ "$release" =~ ^[a-zA-Z0-9._-]+$ ]]
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq nginx python3-venv python3-pip sqlite3 rsync curl jq
device=/dev/disk/azure/scsi1/lun0
for attempt in {1..30}; do [[ -b "$device" ]] && break; sleep 2; done
[[ -b "$device" ]]
if ! blkid "$device" >/dev/null; then
  # Refuse to format disks with an existing partition table.
  [[ $(lsblk -nro TYPE "$device" | wc -l) -eq 1 ]]
  mkfs.ext4 -L gradient-data "$device"
fi
[[ $(blkid -s TYPE -o value "$device") == ext4 ]]
mkdir -p /srv/gradient
uuid=$(blkid -s UUID -o value "$device")
grep -q "UUID=$uuid " /etc/fstab || echo "UUID=$uuid /srv/gradient ext4 defaults 0 2" >>/etc/fstab
mountpoint -q /srv/gradient || mount /srv/gradient
mountpoint -q /srv/gradient
id gradient >/dev/null 2>&1 || useradd --system --home /srv/gradient --shell /usr/sbin/nologin gradient
mkdir -p /srv/gradient/{data,runs,outbox,backups} /opt/gradient/releases /etc/gradient
chmod 750 /srv/gradient/{runs,outbox,backups} /etc/gradient
app=/opt/gradient/releases/$release
if [[ ! -d "$app" ]]; then
  mkdir "$app"
  tar -xzf "$archive" -C "$app" --no-same-owner
fi
if systemctl is-active --quiet gradient-api; then
  systemctl stop nginx
  trap 'systemctl start nginx' EXIT
  # Any release change must be drained; never kill a busy worker to deploy.
  /opt/gradient/current/.venv/bin/python - <<'PY'
import sqlite3
db=sqlite3.connect('/srv/gradient/runs/media-studio/studio.sqlite3')
assert not db.execute("SELECT 1 FROM objects WHERE kind='job' AND state IN ('queued','running','cancel_requested')").fetchone(), 'Drain active jobs before deploying'
PY
  systemctl stop gradient-api
fi
rsync -a --ignore-existing "$app/data/" /srv/gradient/data/
rm -rf -- "$app/data"
ln -s /srv/gradient/data "$app/data"
ln -sfn /srv/gradient/runs "$app/runs"
ln -sfn /srv/gradient/outbox "$app/outbox"
# Linux-native dependency environment, locked resolution; no Windows venv copied.
if [[ ! -x /usr/local/bin/uv ]]; then
  python3 -m venv /opt/gradient/uv
  /opt/gradient/uv/bin/pip install 'uv==0.12.9'
  ln -s /opt/gradient/uv/bin/uv /usr/local/bin/uv
fi
cd "$app"
model_extras=()
if [[ -f /etc/gradient/app.env ]] && grep -qx 'MODEL_PROVIDER=azure' /etc/gradient/app.env; then
  model_extras=(--extra openai)
fi
if [[ -f /etc/gradient/app.env ]] && grep -qx 'MEDIA_DATABASE_PROVIDER=postgresql' /etc/gradient/app.env; then model_extras+=(--extra postgres); fi
UV_CACHE_DIR=/opt/gradient/uv-cache uv sync --frozen --no-dev --group demo "${model_extras[@]}" --python /usr/bin/python3
chown -R gradient:gradient /srv/gradient
chown -R root:root "$app"
chmod -R a+rX "$app"
if [[ ! -f /etc/gradient/app.env ]]; then
  cat >/etc/gradient/app.env <<'ENV'
MEDIA_ENABLE_MODEL=0
MEDIA_ALLOW_LOCAL_STUDIO_SESSION=1
MEDIA_PROGRAMMING_HEAD_EMAILS=programming.head@example.test
PYTHONDONTWRITEBYTECODE=1
ENV
  printf 'GRADIENT_KEY_VAULT=%s\n' "$vault" >>/etc/gradient/app.env
fi
chmod 640 /etc/gradient/app.env
chown root:gradient /etc/gradient/app.env
install -m 755 "$app/scripts/azure/keyvault_env.py" /usr/local/bin/gradient-keyvault-env
install -m 755 "$app/scripts/azure/backup.py" /usr/local/bin/gradient-backup
install -m 755 "$app/scripts/azure/healthcheck.sh" /usr/local/bin/gradient-healthcheck
ln -sfn "$app" /opt/gradient/current
cp "$app/scripts/azure/gradient-api.service" /etc/systemd/system/
cp "$app/scripts/azure/gradient-backup.service" /etc/systemd/system/
cp "$app/scripts/azure/gradient-backup.timer" /etc/systemd/system/
cp "$app/scripts/azure/gradient-health.service" /etc/systemd/system/
cp "$app/scripts/azure/gradient-health.timer" /etc/systemd/system/
cp "$app/scripts/azure/nginx.conf" /etc/nginx/sites-available/gradient
ln -sfn /etc/nginx/sites-available/gradient /etc/nginx/sites-enabled/gradient
rm -f /etc/nginx/sites-enabled/default
nginx -t
systemctl daemon-reload
systemctl enable --now gradient-api gradient-backup.timer gradient-health.timer nginx
systemctl reload nginx
trap - EXIT
curl --fail --retry 10 --retry-connrefused --retry-delay 2 http://127.0.0.1:5173/api/media/health
echo
findmnt /srv/gradient
df -h /srv/gradient
