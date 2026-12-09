"""Package tracked frontend source for an npm lockfile restore on the VM."""
import subprocess
import tarfile
from pathlib import Path

root=Path(__file__).resolve().parents[2]
prefix='frontend/roizor-studio/'
names=subprocess.check_output(['git','ls-files','-z',prefix],cwd=root).decode().split('\0')
with tarfile.open(root/'.azure/artifacts/frontend-source.tar.gz','w:gz') as archive:
    for name in names:
        if name:
            assert '_key' not in Path(name).parts and 'node_modules' not in Path(name).parts
            archive.add(root/name,arcname=name[len(prefix):],recursive=False)
print('Frontend source archive created from tracked files')
