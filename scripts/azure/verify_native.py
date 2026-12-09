"""Non-secret native-clone identity, data, routing and schema-file verification."""
import json
import os
import sys
import time
from pathlib import Path
import psycopg
from psycopg import sql
from dotenv import load_dotenv
from scripts.azure.native_clone import ROOT, PRIVATE, admin
from scripts.azure.postgres_admin import signature

load_dotenv(ROOT/'.env',override=True)
report={}
previous=ROOT/'.local-tests/native-clone/verification.json'
if previous.exists():
    old=json.loads(previous.read_text())
    if 'schema_export' in old:
        report['schema_export']=old['schema_export']
with psycopg.connect(os.environ['MEDIA_DATABASE_URL']) as db:
    identity=db.execute('SELECT current_database(),current_user,inet_server_addr()::text,inet_server_port(),version()').fetchone()
    assert identity[0]=='gradient_media' and identity[1]=='gradient_clone_app' and identity[2].startswith('127.0.0.1') and identity[3]==15433
    tls=db.execute('SELECT ssl,version FROM pg_stat_ssl WHERE pid=pg_backend_pid()').fetchone()
    assert tls[0]
    assert not db.execute("SELECT has_schema_privilege(current_user,'public','CREATE')").fetchone()[0]
    state=signature(db)
    report.update({'identity':identity,'tls':tls,'database':state,'native_no_ssh_required':True,'app_no_schema_create':True})
if len(sys.argv)>1 and sys.argv[1]=='schema':
    path=ROOT/'postgresql_schema.sql'
    text=path.read_text()
    assert 'CREATE TABLE public.objects' in text and 'CREATE TABLE public.events' in text
    assert 'COPY public.' not in text and 'INSERT INTO' not in text and 'OWNER TO' not in text and '\\restrict' not in text
    name='gradient_schema_check_'+str(int(time.time()))
    with psycopg.connect(**admin(),autocommit=True) as db:
        db.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier(name)))
        db.execute(sql.SQL('REVOKE ALL ON DATABASE {} FROM PUBLIC').format(sql.Identifier(name)))
    with psycopg.connect(**{**admin(),'dbname':name}) as db:
        if 'CREATE SCHEMA public;' in text:
            assert db.execute("SELECT count(*) FROM pg_tables WHERE schemaname='public'").fetchone()[0]==0
            db.execute('DROP SCHEMA public')
        db.execute(text)
        counts={table:db.execute('SELECT count(*) FROM information_schema.columns WHERE table_schema=%s AND table_name=%s',('public',table)).fetchone()[0] for table in ('objects','events')}
        assert counts=={'objects':7,'events':4}
        index_count=db.execute("SELECT count(*) FROM pg_indexes WHERE schemaname='public'").fetchone()[0]
        # information_schema.sequences excludes identity-owned generators.
        sequences=db.execute("SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE c.relkind='S' AND n.nspname='public'").fetchone()[0]
        assert index_count==4 and sequences==1
        # pg_dump intentionally sets an empty session search_path.
        assert db.execute('SELECT count(*) FROM public.objects').fetchone()[0]==0
        assert db.execute('SELECT count(*) FROM public.events').fetchone()[0]==0
    report['schema_export']={'file':'postgresql_schema.sql','validated_database':name,'columns':counts,'indexes':index_count,'sequences':sequences,'data_rows':0}
(ROOT/'.local-tests/native-clone/verification.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report))
