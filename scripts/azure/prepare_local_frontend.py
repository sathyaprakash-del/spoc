"""Separate frontend working copy/cache so an existing user Vite process is untouched."""
import hashlib
import json
import shutil
import subprocess
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
source=ROOT/'frontend/roizor-studio'
target=ROOT/'.local-tests/frontend-runtime'
target.mkdir(parents=True,exist_ok=True)
files=subprocess.check_output(['git','ls-files','-z','frontend/roizor-studio'],cwd=ROOT).decode().split('\0')
for name in (name for name in files if name):
    relative=(ROOT/name).relative_to(source)
    destination=target/relative
    destination.parent.mkdir(parents=True,exist_ok=True)
    shutil.copy2(source/relative,destination)
digest=hashlib.sha256((target/'package-lock.json').read_bytes()).hexdigest()
marker=target/'.dependency-lock-sha256'
if not marker.exists() or marker.read_text()!=digest or not (target/'node_modules/vite').is_dir():
    subprocess.run(['npm.cmd','ci','--no-audit','--no-fund'],cwd=target,check=True)
    marker.write_text(digest)
print(json.dumps({'frontend_runtime':str(target),'source_preserved':True}))
