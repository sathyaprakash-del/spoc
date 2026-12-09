"""Actual preserved-source schema, current PG state, routing and artifact evidence."""
import hashlib
import json
import sqlite3
import subprocess
from pathlib import Path
import psycopg
from postgres_admin import signature
from postgres_backup import application_url

root=Path('/srv/gradient')
source=sqlite3.connect(f'file:{root}/runs/media-studio/studio.sqlite3?mode=ro',uri=True)
tables={}
for (name,) in source.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"):
    assert name in ('objects','events','sqlite_sequence')
    columns=[{'name':r[1],'type':r[2]} for r in source.execute(f'PRAGMA table_info({name})')]
    tables[name]={'columns':columns,'column_count':len(columns),'rows':source.execute(f'SELECT count(*) FROM {name}').fetchone()[0],'internal':name.startswith('sqlite_')}
baseline=json.loads((root/'runs/model-integration/postgres-migration.json').read_text())
source_state=signature(source)
assert source_state==baseline['source'],'Original SQLite changed after cutover'
with psycopg.connect(application_url()) as db:
    current=signature(db)
    schema={name:[{'name':r[0],'type':r[1]} for r in db.execute('SELECT column_name,data_type FROM information_schema.columns WHERE table_schema=%s AND table_name=%s ORDER BY ordinal_position',('public',name))] for name in ('objects','events')}
    sequence=db.execute('SELECT last_value,is_called FROM events_seq_seq').fetchone()
    spec=db.execute("SELECT id,body FROM objects WHERE kind='spec' AND body LIKE '%PostgreSQL routing verification%'").fetchone()
    assert spec and json.loads(spec[1])['title']=='PostgreSQL routing verification'
    assert not source.execute("SELECT 1 FROM objects WHERE kind='spec' AND id=?",(spec[0],)).fetchone()
    live=db.execute("SELECT body FROM objects WHERE kind='job' AND id='7a7becb857599c064621b166'").fetchone()
    live=json.loads(live[0])
    assert live['model_calls']>0
    event_count=db.execute("SELECT count(*) FROM events WHERE job='7a7becb857599c064621b166'").fetchone()[0]
    assert event_count>0
pid=subprocess.check_output(['systemctl','show','gradient-api','--property=MainPID','--value'],text=True).strip()
environment=dict(part.split(b'=',1) for part in Path('/proc/'+pid+'/environ').read_bytes().split(b'\x00') if b'=' in part)
selected={key:environment.get(key.encode(),b'').decode() for key in ('MEDIA_DATABASE_PROVIDER','MEDIA_ENABLE_MODEL','MODEL_PROVIDER','MODEL_ID','MODEL_BUDGET_USD')}
selected['database_credential_present']=bool(environment.get(b'MEDIA_DATABASE_URL'))
selected['model_credential_present']=bool(environment.get(b'AZURE_OPENAI_API_KEY'))
assert selected['MEDIA_DATABASE_PROVIDER']=='postgresql' and selected['database_credential_present']
files={str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted((root/'outbox').rglob('*')) if p.is_file()}
for p in sorted((root/'runs/media-studio/jobs').glob('*/results.json')):
    files[str(p.relative_to(root))]=hashlib.sha256(p.read_bytes()).hexdigest()
report={'sqlite_tables':tables,'application_table_count':2,'application_column_count':sum(v['column_count'] for v in tables.values() if not v['internal']),'source':source_state,'cutover_target':baseline['target'],'current_postgres':current,'postgres_schema':schema,'sequence':{'last_value':sequence[0],'is_called':sequence[1],'next_expected':sequence[0]+1 if sequence[1] else sequence[0]},'sqlite_unchanged_after_pg_writes':True,'api_created_pg_spec_id':spec[0],'pg_worker_run':{'id':'7a7becb857599c064621b166','events':event_count,'model_calls':live['model_calls'],'cost_usd':live['cost_usd']},'running_api_config':selected,'release':str(Path('/opt/gradient/current').resolve()),'sqlite_file_sha256':hashlib.sha256((root/'runs/media-studio/studio.sqlite3').read_bytes()).hexdigest(),'artifact_files':len(files),'artifact_sha256':hashlib.sha256(json.dumps(files,sort_keys=True).encode()).hexdigest()}
(root/'runs/model-integration/postgres-final-evidence.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report))
