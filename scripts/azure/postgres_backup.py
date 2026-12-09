"""Quiesced PostgreSQL custom dump + matching artifacts, with seven-copy retention."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
import psycopg
from psycopg.conninfo import conninfo_to_dict
from postgres_admin import signature

ROOT=Path('/srv/gradient')


def application_url():
    req=urllib.request.Request('http://169.254.169.254/metadata/identity/oauth2/token?api-version=2018-02-01&resource=https%3A%2F%2Fvault.azure.net',headers={'Metadata':'true'})
    with urllib.request.urlopen(req,timeout=15) as response:
        token=json.load(response)['access_token']
    req=urllib.request.Request('https://kvgrad7nh5lhizclxlm.vault.azure.net/secrets/gradient-postgres-app?api-version=7.4',headers={'Authorization':'Bearer '+token})
    with urllib.request.urlopen(req,timeout=15) as response:
        return json.load(response)['value']


def pg_environment(config):
    names={'host':'PGHOST','port':'PGPORT','user':'PGUSER','password':'PGPASSWORD','dbname':'PGDATABASE','sslmode':'PGSSLMODE','sslrootcert':'PGSSLROOTCERT'}
    return {**os.environ,**{names[k]:v for k,v in config.items() if k in names}}


def main():
    completed=sorted(p for p in (ROOT/'backups').iterdir() if (p/'manifest.json').is_file())
    today=datetime.now(timezone.utc).strftime('%Y%m%d')
    if '--force' not in sys.argv and any(p.name.startswith(today) and (p/'postgres.dump').is_file() for p in completed):
        print(json.dumps({'status':'PostgreSQL backup already completed today'}))
        return
    dsn=application_url()
    web=subprocess.run(['systemctl','is-active','--quiet','nginx']).returncode==0
    api=subprocess.run(['systemctl','is-active','--quiet','gradient-api']).returncode==0
    folder=ROOT/'backups'/(datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-postgres')
    try:
        if web:
            subprocess.run(['systemctl','stop','nginx'],check=True)
        with psycopg.connect(dsn) as db:
            assert not db.execute("SELECT 1 FROM objects WHERE kind='job' AND state IN ('queued','running','cancel_requested')").fetchone(),'Active worker: defer backup'
        if api:
            subprocess.run(['systemctl','stop','gradient-api'],check=True)
        folder.mkdir(mode=0o750)
        for name in ('data','runs','outbox'):
            shutil.copytree(ROOT/name,folder/name,ignore=shutil.ignore_patterns('studio.sqlite3','studio.sqlite3-wal','studio.sqlite3-shm'))
        with psycopg.connect(dsn) as db:
            state=signature(db)
        (folder/'postgres-state.json').write_text(json.dumps(state,indent=2)+'\n')
        subprocess.run(['pg_dump','--format=custom','--no-owner','--no-acl','--file',str(folder/'postgres.dump')],env=pg_environment(conninfo_to_dict(dsn)),check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        manifest={str(p.relative_to(folder)):hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.rglob('*') if p.is_file()}
        (folder/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    finally:
        if api:
            subprocess.run(['systemctl','start','gradient-api'],check=True)
        if web:
            subprocess.run(['systemctl','start','nginx'],check=True)
    completed=sorted(p for p in (ROOT/'backups').iterdir() if (p/'manifest.json').is_file())
    # Keep all SQLite rollback copies during this migration. Bound only PG copies.
    for old in [p for p in completed if (p/'postgres.dump').is_file()][:-7]:
        shutil.rmtree(old)
    print(json.dumps({'backup':str(folder),'files':len(manifest),'database':state,'format':'PostgreSQL custom dump'}))


if __name__=='__main__':
    try:
        main()
    except Exception as exc:
        print(json.dumps({'error_type':type(exc).__name__,'message':'PostgreSQL backup failed; no credentials logged'}))
        sys.exit(1)
