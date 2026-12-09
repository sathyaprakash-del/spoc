#!/usr/bin/env python3
"""Quiesce writers, capture SQLite + matching artifacts; restore drill never overwrites live data."""
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path('/srv/gradient')


def backup(force=False):
    completed = sorted(p for p in (ROOT/'backups').iterdir() if (p/'manifest.json').is_file())
    if not force and completed and completed[-1].name.startswith(datetime.now(timezone.utc).strftime('%Y%m%d')):
        print(json.dumps({'backup':str(completed[-1]),'status':'already completed today'}))
        return
    dbpath = ROOT/'runs/media-studio/studio.sqlite3'
    was_active = subprocess.run(['systemctl','is-active','--quiet','gradient-api']).returncode == 0
    web_active = subprocess.run(['systemctl','is-active','--quiet','nginx']).returncode == 0
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    folder = ROOT/'backups'/stamp
    try:
        # Remove browser admission before checking for active jobs; API is loopback-only.
        if web_active:
            subprocess.run(['systemctl','stop','nginx'], check=True)
        with sqlite3.connect(dbpath) as db:
            if db.execute("SELECT 1 FROM objects WHERE kind='job' AND state IN ('queued','running','cancel_requested')").fetchone():
                raise RuntimeError('Backup deferred: a job is active; retry at next timer interval')
        if was_active:
            subprocess.run(['systemctl','stop','gradient-api'], check=True)
        folder.mkdir()
        for name in ('data','runs','outbox'):
            shutil.copytree(ROOT/name, folder/name, ignore=shutil.ignore_patterns('studio.sqlite3','studio.sqlite3-wal','studio.sqlite3-shm'))
        source=sqlite3.connect(dbpath)
        dest=sqlite3.connect(folder/'runs/media-studio/studio.sqlite3')
        try:
            source.backup(dest)
            dest.execute('PRAGMA wal_checkpoint(TRUNCATE)')
            dest.execute('PRAGMA journal_mode=DELETE')
            assert dest.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
        finally:
            dest.close()
            source.close()
        manifest = {str(p.relative_to(folder)):hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.rglob('*') if p.is_file()}
        (folder/'manifest.json').write_text(json.dumps(manifest, indent=2)+'\n')
    finally:
        if was_active:
            subprocess.run(['systemctl','start','gradient-api'], check=True)
        if web_active:
            subprocess.run(['systemctl','start','nginx'], check=True)
    # Bounded sample retention: seven successfully completed local copies.
    completed = sorted(p for p in (ROOT/'backups').iterdir() if (p/'manifest.json').is_file())
    for old in completed[:-7]:
        shutil.rmtree(old)
    print(json.dumps({'backup':str(folder),'files':len(manifest)}))


def restore_drill(source):
    source = source.resolve()
    assert source.parent == ROOT/'backups' and (source/'manifest.json').is_file()
    dest = ROOT/('restore-drill-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    shutil.copytree(source,dest)
    manifest=json.loads((dest/'manifest.json').read_text())
    for name,digest in manifest.items():
        assert hashlib.sha256((dest/name).read_bytes()).hexdigest()==digest,name
    with sqlite3.connect(dest/'runs/media-studio/studio.sqlite3') as db:
        assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
        counts=dict(db.execute('SELECT kind,count(*) FROM objects GROUP BY kind'))
    print(json.dumps({'restored':str(dest),'integrity':'ok','verified_files':len(manifest),'objects':counts}))


if __name__=='__main__':
    if 'MEDIA_DATABASE_PROVIDER=postgresql' in Path('/etc/gradient/app.env').read_text().splitlines() and (len(sys.argv)==1 or sys.argv[1]=='--force'):
        os.execv('/opt/gradient/current/.venv/bin/python',['/opt/gradient/current/.venv/bin/python','/usr/local/lib/gradient/postgres_backup.py',*sys.argv[1:]])
    if len(sys.argv)>1 and sys.argv[1]=='--force':
        backup(force=True)
    elif len(sys.argv)>1:
        restore_drill(Path(sys.argv[1]))
    else:
        backup()
