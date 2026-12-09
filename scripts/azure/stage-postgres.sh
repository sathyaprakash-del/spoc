#!/usr/bin/env bash
set -euo pipefail
[[ $EUID == 0 ]]
archive=/home/gradientadmin/hosting-checks/gradient-postgres.tar.gz
digest=$(sha256sum "$archive" | cut -c1-12)
release=/opt/gradient/releases/postgres-$digest
[[ ! -e "$release" ]]
systemctl stop nginx gradient-api gradient-health.timer gradient-backup.timer
python3 /usr/local/bin/gradient-backup --force
mkdir "$release"
tar -xzf "$archive" -C "$release"
mv "$release/data" "$release/data-schema-reference"
ln -s /srv/gradient/data "$release/data"
ln -s /srv/gradient/runs "$release/runs"
ln -s /srv/gradient/outbox "$release/outbox"
cd "$release"
UV_CACHE_DIR=/opt/gradient/uv-cache uv sync --frozen --no-dev --group demo --extra openai --extra postgres --python /usr/bin/python3
chown -R root:root "$release"
chmod -R a+rX "$release"
ln -sfn "$release" /opt/gradient/staged-postgres
install -m 755 /home/gradientadmin/hosting-checks/postgres_admin.py /usr/local/lib/gradient/postgres_admin.py
apt-get update -qq
DEBIAN_FRONTEND=noninteractive apt-get install -y -qq postgresql-client-16
printf 'Staged %s; serving links unchanged and writers stopped.\n' "$release"
