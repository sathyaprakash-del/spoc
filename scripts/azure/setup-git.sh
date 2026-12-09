#!/usr/bin/env bash
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
apt-get install -y -qq --no-install-recommends git
target=/home/gradientadmin/gradient_starter_repo
if [[ ! -d "$target/.git" ]]; then
  runuser -u gradientadmin -- git clone --branch media-updates /tmp/gradient-source.bundle "$target"
  runuser -u gradientadmin -- git -C "$target" remote rename origin spoc
  runuser -u gradientadmin -- git -C "$target" remote set-url spoc https://github.com/sathyaprakash-del/spoc.git
  runuser -u gradientadmin -- git -C "$target" config remote.pushDefault spoc
  runuser -u gradientadmin -- git -C "$target" config branch.media-updates.pushRemote spoc
fi
chmod 750 /home/gradientadmin
git --version
runuser -u gradientadmin -- git -C "$target" rev-parse HEAD
runuser -u gradientadmin -- git -C "$target" status --short --branch
runuser -u gradientadmin -- git -C "$target" remote -v
# Full review checkout is private to the administrator and outside the serving tree.
if runuser -u gradient -- test -r "$target/.git/config"; then
  echo 'Service account must not read administrator source checkout' >&2
  exit 1
fi
