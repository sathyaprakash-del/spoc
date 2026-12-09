#!/usr/bin/env bash
# Hosting helper only: build an immutable serving release from a reviewed checkout.
set -euo pipefail
repo=/home/gradientadmin/gradient_starter_repo
git_read() { git -c safe.directory="$repo" -C "$repo" "$@"; }
revision=$(git_read rev-parse HEAD)
[[ "$revision" =~ ^[0-9a-f]{40}$ ]]
[[ $(git_read branch --show-current) == media-updates ]]
[[ $(git_read remote get-url spoc) == https://github.com/sathyaprakash-del/spoc.git ]]
[[ -z $(git_read status --porcelain) ]] || { echo 'Commit or preserve maintenance checkout changes before deployment' >&2; exit 1; }
if grep -qx 'MEDIA_DATABASE_PROVIDER=postgresql' /etc/gradient/app.env; then
  git_read show "$revision:pyproject.toml" | grep -q '^postgres = ' || { echo 'This Git revision predates PostgreSQL support. Commit/push/pull the approved persistence change before deploying.' >&2; exit 1; }
  git_read show "$revision:demo/media_api/repository.py" | grep -q MEDIA_DATABASE_URL || { echo 'Refusing a release without the PostgreSQL adapter' >&2; exit 1; }
fi
schema=$(git_read show "$revision:data/SCHEMA.md" | sha256sum | cut -d' ' -f1)
[[ "$schema" == $(sha256sum /srv/gradient/data/SCHEMA.md | cut -d' ' -f1) ]] || { echo 'Data schema changed: review compatibility and migration before release' >&2; exit 1; }
if [[ ${1:---check} == --check ]]; then
  printf 'Ready to build reviewed revision %s; running release %s\n' "$revision" "$(readlink -f /opt/gradient/current)"
  echo 'git pull updates the maintenance checkout only. Run this helper with --deploy to build and switch the serving release.'
  exit 0
fi
[[ ${1:-} == --deploy && $EUID == 0 ]] || { echo 'Usage: sudo gradient-deploy-from-git --check|--deploy' >&2; exit 2; }
release=/opt/gradient/releases/$revision
[[ ! -e "$release" ]] || { echo 'Immutable release already exists; inspect/reuse it explicitly rather than overwriting' >&2; exit 1; }
mkdir "$release"
git_read archive "$revision" pyproject.toml uv.lock README.md blocks contract usecase demo/media_api data/SCHEMA.md frontend/roizor-studio scripts/azure | tar -x -C "$release"
# Full evaluator/research checkout remains private to the administrator.
mv "$release/data" "$release/data-schema-reference"
ln -s /srv/gradient/data "$release/data"
ln -s /srv/gradient/runs "$release/runs"
ln -s /srv/gradient/outbox "$release/outbox"
chown -R gradient:gradient "$release"
model_extra=''
db_extra=''
if grep -qx 'MODEL_PROVIDER=azure' /etc/gradient/app.env; then model_extra=openai; fi
if grep -qx 'MEDIA_DATABASE_PROVIDER=postgresql' /etc/gradient/app.env; then db_extra=postgres; fi
runuser -u gradient -- env HOME=/srv/gradient UV_CACHE_DIR=/srv/gradient/.cache/uv bash -c 'set -e; cd "$1"; extras=(); if [[ ${2:-} == openai ]]; then extras+=(--extra openai); fi; if [[ ${3:-} == postgres ]]; then extras+=(--extra postgres); fi; uv sync --frozen --no-dev --group demo "${extras[@]}" --python /usr/bin/python3; cd frontend/roizor-studio; npm ci --no-audit --no-fund; npm run build' _ "$release" "$model_extra" "$db_extra"
chown -R root:root "$release"
chmod -R a+rX "$release"
# Quiesce browser admission; never change the code fingerprint during a worker job.
old=$(readlink -f /opt/gradient/current)
old_front=$(readlink -f /opt/gradient/frontend/current)
switched=0
recover() {
  result=$?
  if (( result != 0 && switched )); then
    ln -sfn "$old" /opt/gradient/current
    ln -sfn "$old_front" /opt/gradient/frontend/current
  fi
  systemctl start gradient-api nginx
  exit "$result"
}
trap recover EXIT
systemctl stop nginx
/opt/gradient/current/.venv/bin/python - <<'PY'
import sqlite3
from pathlib import Path
if 'MEDIA_DATABASE_PROVIDER=postgresql' in Path('/etc/gradient/app.env').read_text().splitlines():
    import sys
    sys.path.insert(0,'/usr/local/lib/gradient')
    import psycopg
    from postgres_backup import application_url
    connection=psycopg.connect(application_url())
else:
    connection=sqlite3.connect('/srv/gradient/runs/media-studio/studio.sqlite3')
with connection as db:
    assert not db.execute("SELECT 1 FROM objects WHERE kind='job' AND state IN ('queued','running','cancel_requested')").fetchone(), 'A worker is active; retry after it finishes'
PY
systemctl stop gradient-api
# Backup runs with services already stopped, leaving matching database/artifacts.
python3 /usr/local/bin/gradient-backup --force
ln -sfn "$release" /opt/gradient/current
ln -sfn "$release/frontend/roizor-studio" /opt/gradient/frontend/current
switched=1
systemctl start gradient-api nginx
curl -fsS --retry 10 --retry-connrefused --retry-delay 2 http://127.0.0.1:5173/api/media/health
printf '\nServing revision %s. Previous release: %s\n' "$revision" "$old"
trap - EXIT
