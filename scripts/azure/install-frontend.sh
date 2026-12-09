#!/usr/bin/env bash
set -euo pipefail
archive=${1:?frontend archive}
release=${2:?release id}
vm_ip=${3:?VM public IPv4}
operator_ip=${4:?single operator IPv4}
additional_operator=${5:-}
python3 - "$vm_ip" "$operator_ip" "$additional_operator" <<'PY'
import ipaddress,sys
for value in (v for v in sys.argv[1:] if v):
    assert ipaddress.ip_address(value).version==4
PY
[[ "$release" =~ ^[a-zA-Z0-9._-]+$ ]]
# Select a supported Node 24 LTS binary from the official Node release index.
version=$(curl -fsS https://nodejs.org/dist/index.json | jq -r '[.[] | select(.version | startswith("v24.")) | select(.lts != false)][0].version')
[[ "$version" =~ ^v24\.[0-9]+\.[0-9]+$ ]]
file=node-$version-linux-x64.tar.xz
if [[ ! -d /opt/node-$version-linux-x64 ]]; then
  install -d /opt/gradient/node-download
  cd /opt/gradient/node-download
  curl -fsSLO https://nodejs.org/dist/$version/$file
  curl -fsSLO https://nodejs.org/dist/$version/SHASUMS256.txt
  grep "  $file$" SHASUMS256.txt | sha256sum -c -
  tar -xJf "$file" -C /opt
fi
ln -sfn /opt/node-$version-linux-x64/bin/node /usr/local/bin/node
ln -sfn /opt/node-$version-linux-x64/bin/npm /usr/local/bin/npm
ln -sfn /opt/node-$version-linux-x64/bin/npx /usr/local/bin/npx
app=/opt/gradient/frontend/$release
mkdir -p "$app"
tar -xzf "$archive" -C "$app" --no-same-owner
chown -R gradient:gradient "$app"
cd "$app"
runuser -u gradient -- env HOME=/srv/gradient npm ci --no-audit --no-fund
runuser -u gradient -- env HOME=/srv/gradient npm run build
chown -R root:root "$app"
chmod -R a+rX "$app/dist"
ln -sfn "$app" /opt/gradient/frontend/current
python3 - "$vm_ip" "$operator_ip" "$additional_operator" <<'PY'
import sys
from pathlib import Path
vm,operator,additional=sys.argv[1:]
template=Path('/tmp/gradient-nginx-ip.conf').read_text()
template=template.replace('__VM_PUBLIC_IP__',vm).replace('__OPERATOR_IPV4__',operator).replace('__ADDITIONAL_OPERATOR_ALLOW__','    allow '+additional+';' if additional else '')
Path('/etc/nginx/sites-available/gradient-ip').write_text(template)
PY
ln -sfn /etc/nginx/sites-available/gradient-ip /etc/nginx/sites-enabled/gradient-ip
nginx -t
systemctl reload nginx
node --version
npm --version
cd /opt/gradient/current
.venv/bin/python --version
uv --version
.venv/bin/python -c 'import fastapi,uvicorn,pydantic; print("fastapi",fastapi.__version__,"uvicorn",uvicorn.__version__,"pydantic",pydantic.__version__)'
curl -fsS -H "Host: $vm_ip" http://127.0.0.1/api/media/health
