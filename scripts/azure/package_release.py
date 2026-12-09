"""Build a serving-only archive; evaluator keys and local credentials never enter it."""
import hashlib
import json
import subprocess
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main():
    tracked = subprocess.check_output(['git', 'ls-files', '-z'], cwd=ROOT).decode().split('\0')
    roots = ('blocks/', 'contract/', 'usecase/', 'demo/media_api/')
    exact = {'pyproject.toml', 'uv.lock', 'README.md', 'data/SCHEMA.md', 'demo/__init__.py'}
    names = {n for n in tracked if n and (n.startswith(roots) or n in exact)}
    # Static files are built locally from the checked-in npm lock.
    names.update(p.relative_to(ROOT).as_posix() for p in (ROOT/'frontend/roizor-studio/dist').rglob('*') if p.is_file())
    # Canonical public dataset only. No evaluator _key, research, existing runs or sessions.
    from demo.media_api.datasets import public_files
    names.update(p.relative_to(ROOT).as_posix() for p in public_files(ROOT/'data/out'))
    names.update(p.relative_to(ROOT).as_posix() for p in (ROOT/'scripts/azure').glob('*') if p.is_file())
    assert names and all('_key' not in Path(n).parts and not n.endswith(('.env', '.pem')) for n in names)
    assert 'frontend/roizor-studio/dist/index.html' in names
    revision = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    manifest = {'git_revision': revision, 'files': {n: hashlib.sha256((ROOT/n).read_bytes()).hexdigest() for n in sorted(names)}}
    target = ROOT/'.azure/artifacts'
    target.mkdir(parents=True, exist_ok=True)
    (target/'release-manifest.json').write_text(json.dumps(manifest, indent=2)+'\n')
    archive = target/'gradient-release.tar.gz'
    with tarfile.open(archive, 'w:gz') as out:
        for n in sorted(names):
            out.add(ROOT/n, arcname=n, recursive=False)
        out.add(target/'release-manifest.json', arcname='release-manifest.json')
    print(json.dumps({'archive': str(archive), 'files': len(names), 'bytes': archive.stat().st_size, 'sha256': hashlib.sha256(archive.read_bytes()).hexdigest(), 'git_revision': revision}))


if __name__ == '__main__':
    main()
