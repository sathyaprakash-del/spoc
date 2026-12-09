"""VM-side actual application schema export; no rows, owners or privileges."""
import json
import subprocess
import sys
from pathlib import Path
import psycopg
from psycopg.conninfo import conninfo_to_dict
from postgres_backup import application_url, pg_environment

target=Path(sys.argv[1])
assert not target.exists(),'Preserve existing schema export; choose a new path'
dsn=application_url()
subprocess.run(['pg_dump','--schema-only','--no-owner','--no-privileges','--schema=public','--file',str(target)],env=pg_environment(conninfo_to_dict(dsn)),check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
with psycopg.connect(dsn) as db:
    columns={table:[r[0] for r in db.execute('SELECT column_name FROM information_schema.columns WHERE table_schema=%s AND table_name=%s ORDER BY ordinal_position',('public',table))] for table in ('objects','events')}
print(json.dumps({'export':str(target),'source_database':'gradient_media','tables':columns,'application_columns':sum(map(len,columns.values())),'schema_only':True,'owners_and_privileges':False}))
