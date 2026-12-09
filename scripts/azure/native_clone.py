"""User-owned native PostgreSQL clone. All data/credentials stay under ignored paths."""
import getpass
import hashlib
import io
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import tarfile
from decimal import Decimal
from pathlib import Path
from urllib.parse import quote, urlencode
import psycopg
from psycopg import sql
from scripts.azure.postgres_admin import signature, grant

ROOT=Path(__file__).resolve().parents[2]
PRIVATE=ROOT/'.local-tests/native-postgres'
APP=ROOT/'.local-tests/native-clone/app'
BIN=Path(os.environ.get('GRADIENT_LOCAL_PG_BIN','C:/Program Files/PostgreSQL/17/bin'))


def protect(path, directory=False):
    identity=os.environ.get('USERDOMAIN','')+'\\'+getpass.getuser()
    grant_value=identity+(':(OI)(CI)F' if directory else ':(F)')
    subprocess.run(['icacls',str(path),'/inheritance:r','/grant:r',grant_value],check=True,capture_output=True)
    path.chmod(0o700 if directory else 0o600)


def admin():
    return json.loads((PRIVATE/'admin.json').read_text())


def pg_env(config):
    names={'host':'PGHOST','port':'PGPORT','user':'PGUSER','password':'PGPASSWORD','dbname':'PGDATABASE','sslmode':'PGSSLMODE','sslrootcert':'PGSSLROOTCERT'}
    return {**os.environ,**{names[k]:str(v) for k,v in config.items() if k in names}}


def extract(archive, target):
    for member in archive.getmembers():
        name=Path(member.name)
        assert not name.is_absolute() and '..' not in name.parts
        assert '_key' not in name.parts and member.name!='.env'
    archive.extractall(target,filter='data')


def stage_code(working_tree=False):
    names=['pyproject.toml','uv.lock','README.md','blocks','contract','usecase','demo/media_api','data/SCHEMA.md']
    if subprocess.run(['git','cat-file','-e','HEAD:demo/__init__.py'],cwd=ROOT,capture_output=True).returncode==0:
        names.append('demo/__init__.py')
    if working_tree:
        # Never replace a running worker's source fingerprint.
        config=json.loads((PRIVATE/'app.json').read_text())
        with psycopg.connect(**config) as db:
            assert not db.execute("SELECT 1 FROM objects WHERE kind='job' AND state IN ('queued','running','cancel_requested')").fetchone(),'Drain local jobs before refreshing source'
        files=subprocess.check_output(['git','ls-files','-z','--',*names],cwd=ROOT).decode().split('\0')
        for name in (name for name in files if name):
            destination=APP/name
            destination.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(ROOT/name,destination)
        print(json.dumps({'local_working_source_refreshed':True,'root':str(APP)}))
        return
    content=subprocess.check_output(['git','archive','HEAD',*names],cwd=ROOT)
    with tarfile.open(fileobj=io.BytesIO(content)) as archive:
        extract(archive,APP)


def initialize():
    PRIVATE.mkdir(parents=True,exist_ok=True)
    protect(PRIVATE,True)
    data=PRIVATE/'data'
    assert not data.exists(),'Native cluster exists; use start rather than reinitializing'
    with socket.socket() as check:
        check.bind(('127.0.0.1',15433))
    password='La!4'+secrets.token_urlsafe(36)
    config={'host':'localhost','hostaddr':'127.0.0.1','port':15433,'user':'gradientlocaladmin','password':password,'dbname':'postgres','sslmode':'verify-full','sslrootcert':(PRIVATE/'server.crt').as_posix(),'connect_timeout':10}
    (PRIVATE/'admin.json').write_text(json.dumps(config))
    protect(PRIVATE/'admin.json')
    temporary=PRIVATE/'init-password.tmp'
    temporary.write_text(password+'\n')
    protect(temporary)
    try:
        result=subprocess.run([str(BIN/'initdb.exe'),'-D',str(data),'--username=gradientlocaladmin','--encoding=UTF8','--locale=C','--auth-host=scram-sha-256','--auth-local=scram-sha-256','--pwfile='+str(temporary)],capture_output=True,text=True)
        if result.returncode:
            print(json.dumps({'phase':'initdb','diagnostic':result.stderr[-900:]}))
            raise RuntimeError('initdb failed')
    finally:
        temporary.unlink(missing_ok=True)
    openssl=Path('C:/Program Files/Git/usr/bin/openssl.exe')
    subprocess.run([str(openssl),'req','-new','-x509','-days','365','-nodes','-subj','/CN=localhost','-addext','subjectAltName=DNS:localhost,IP:127.0.0.1','-keyout',str(data/'server.key'),'-out',str(PRIVATE/'server.crt')],check=True,capture_output=True)
    protect(data/'server.key')
    with (data/'postgresql.conf').open('a') as stream:
        stream.write("\nlisten_addresses='127.0.0.1'\nport=15433\nmax_connections=30\nshared_buffers='128MB'\nssl=on\nssl_cert_file='"+(PRIVATE/'server.crt').as_posix()+"'\nssl_key_file='server.key'\nssl_min_protocol_version='TLSv1.2'\n")
    start()


def start():
    if subprocess.run([str(BIN/'pg_ctl.exe'),'-D',str(PRIVATE/'data'),'status'],capture_output=True).returncode==0:
        print(json.dumps({'native_cluster_already_running':True,'port':15433}))
        return
    # Windows server children may inherit a PIPE handle after pg_ctl exits.
    # A real log file prevents communicate() waiting for the daemon's lifetime.
    with (PRIVATE/'control.log').open('a') as log:
        result=subprocess.run([str(BIN/'pg_ctl.exe'),'-D',str(PRIVATE/'data'),'-l',str(PRIVATE/'server.log'),'-w','-t','45','start'],stdout=log,stderr=log,creationflags=subprocess.CREATE_NO_WINDOW,timeout=60)
    if result.returncode:
        print(json.dumps({'phase':'pg_ctl','diagnostic':'See protected native-postgres/control.log'}))
        raise RuntimeError('Native PostgreSQL did not start')
    with psycopg.connect(**admin()) as db:
        identity=db.execute('SELECT current_database(),current_user,inet_server_addr()::text,inet_server_port()').fetchone()
        tls=db.execute('SELECT ssl,version FROM pg_stat_ssl WHERE pid=pg_backend_pid()').fetchone()
    print(json.dumps({'native_cluster_started':True,'identity':identity,'tls':tls,'existing_service_untouched':True}))


def bind_paths(raw, kind):
    # Replace only allowed top-level JSON string tokens. Numeric lexemes,
    # whitespace, unrelated fields and monetary representations remain exact.
    allowed={'dataset':{'path','source'},'job':{'folder'}}.get(kind,set())
    decoder=json.JSONDecoder()
    cursor=raw.index('{')+1
    changes=[]
    while True:
        while raw[cursor].isspace(): cursor+=1
        if raw[cursor]=='}': break
        key,cursor=decoder.raw_decode(raw,cursor)
        while raw[cursor].isspace(): cursor+=1
        assert raw[cursor]==':'
        cursor+=1
        while raw[cursor].isspace(): cursor+=1
        begin=cursor
        value,cursor=decoder.raw_decode(raw,cursor)
        if key in allowed and isinstance(value,str):
            replacement=None
            if value.startswith('/srv/gradient/'):
                replacement=(APP/value.removeprefix('/srv/gradient/')).as_posix()
            elif value.startswith('/opt/gradient/releases/') and '/data/' in value:
                replacement=(APP/'data'/value.split('/data/',1)[1]).as_posix()
            if replacement is not None:
                assert Path(replacement).exists(), 'Required cloned path missing'
                changes.append((begin,cursor,key,value,replacement))
        while raw[cursor].isspace(): cursor+=1
        if raw[cursor]==',': cursor+=1
        elif raw[cursor]=='}': break
        else: raise ValueError('Invalid JSON separator')
    updated=raw
    for begin,end,key,old,new in reversed(changes):
        updated=updated[:begin]+json.dumps(new)+updated[end:]
    before=json.loads(raw,parse_float=Decimal)
    after=json.loads(updated,parse_float=Decimal)
    for _,_,key,old,new in changes:
        before[key]=new
    assert before==after
    return updated,[{'field':key,'old':old,'new':new} for _,_,key,old,new in changes]


def restore():
    assert not APP.exists(),'Clone destination exists; never overwrite it'
    APP.mkdir(parents=True)
    protect(APP,True)
    with tarfile.open(ROOT/'.local-tests/native-clone/source.tar.gz') as archive:
        extract(archive,APP)
    manifest=json.loads((APP/'manifest.json').read_text())
    for name,digest in manifest.items():
        assert hashlib.sha256((APP/name).read_bytes()).hexdigest()==digest,name
    expected=json.loads((APP/'postgres-state.json').read_text())
    config=admin()
    password='Lc!5'+secrets.token_urlsafe(36)
    with psycopg.connect(**config,autocommit=True) as db:
        assert not db.execute("SELECT 1 FROM pg_database WHERE datname='gradient_media'").fetchone()
        db.execute(sql.SQL('CREATE ROLE gradient_clone_app LOGIN PASSWORD {} NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION CONNECTION LIMIT 12').format(sql.Literal(password)))
        db.execute('CREATE DATABASE gradient_media')
        db.execute('REVOKE ALL ON DATABASE gradient_media FROM PUBLIC')
        db.execute('GRANT CONNECT ON DATABASE gradient_media TO gradient_clone_app')
    result=subprocess.run([str(BIN/'pg_restore.exe'),'--no-owner','--no-acl','--exit-on-error','--dbname','gradient_media',str(APP/'postgres.dump')],env=pg_env(config),capture_output=True,text=True)
    if result.returncode:
        print(json.dumps({'phase':'pg_restore','diagnostic':result.stderr[-900:]}))
        raise RuntimeError('Restore failed; local DB preserved for diagnosis')
    rebindings=[]
    with psycopg.connect(**{**config,'dbname':'gradient_media'}) as db:
        actual=signature(db)
        assert actual==expected,'Raw Azure/local row reconciliation failed'
        sequence=db.execute('SELECT last_value,is_called FROM events_seq_seq').fetchone()
        assert sequence[0]>=expected['max_event_seq']
        for kind,ident,raw in db.execute('SELECT kind,id,body FROM objects ORDER BY kind,id').fetchall():
            updated,changed=bind_paths(raw,kind)
            if changed:
                db.execute('UPDATE objects SET body=%s WHERE kind=%s AND id=%s',(updated,kind,ident))
                rebindings.append({'kind':kind,'id':ident,'fields':changed})
        grant(db,'gradient_clone_app')
        after=signature(db)
    stage_code()
    app_config={**config,'user':'gradient_clone_app','password':password,'dbname':'gradient_media'}
    (PRIVATE/'app.json').write_text(json.dumps(app_config))
    protect(PRIVATE/'app.json')
    report={'source_snapshot':expected,'local_before_rebinding':actual,'exact_match':True,'verified_files':len(manifest),'sequence':sequence,'path_rebindings':rebindings,'local_after_rebinding':after,'app_root':str(APP),'server_port':15433,'source_production_untouched':True}
    (ROOT/'.local-tests/native-clone/restore-report.json').write_text(json.dumps(report,indent=2)+'\n')
    environment()
    print(json.dumps({key:value for key,value in report.items() if key!='path_rebindings'}))
    print(json.dumps({'rebound_objects':len(rebindings),'root_fields_only':True,'numeric_lexemes_preserved':True,'history_code_fingerprints_not_resigned':True}))


def environment():
    config=json.loads((PRIVATE/'app.json').read_text())
    assert config['dbname']=='gradient_media'
    url='postgresql://gradient_clone_app:'+quote(config['password'],safe='')+'@localhost:15433/gradient_media?'+urlencode({'hostaddr':'127.0.0.1','sslmode':'verify-full','sslrootcert':config['sslrootcert']})
    target=ROOT/'.env'
    values={'MEDIA_DATABASE_URL':url,'MEDIA_DATABASE_PROVIDER':'postgresql','MEDIA_LOCAL_API_PORT':'18001','MEDIA_ENABLE_MODEL':'0'}
    lines=target.read_text().splitlines() if target.exists() else []
    kept=[line for line in lines if line.split('=',1)[0].strip() not in values]
    target.write_text('\n'.join(kept+[key+'='+json.dumps(value) for key,value in values.items()])+'\n')
    protect(target)
    print(json.dumps({'env_file':'.env','database':'gradient_media','host':'localhost','port':15433,'sslmode':'verify-full','model_enabled':False,'admin_credentials_in_env':False}))


def adopt_name():
    # The human selected Azure's exact DB name after the first local restore.
    # Rename only our new isolated clone; never overwrite an existing database.
    path=PRIVATE/'app.json'
    config=json.loads(path.read_text())
    if config['dbname']=='gradient_media_clone':
        with psycopg.connect(**admin(),autocommit=True) as db:
            assert not db.execute("SELECT 1 FROM pg_database WHERE datname='gradient_media'").fetchone()
            db.execute('ALTER DATABASE gradient_media_clone RENAME TO gradient_media')
        config['dbname']='gradient_media'
        path.write_text(json.dumps(config))
        protect(path)
    assert config['dbname']=='gradient_media'
    environment()
    with psycopg.connect(**config) as db:
        print(json.dumps({'local_database':db.execute('SELECT current_database()').fetchone()[0],'identity':db.execute('SELECT current_user,inet_server_addr()::text,inet_server_port()').fetchone(),'data':signature(db),'name_matches_azure':True}))


def check_idle():
    config=json.loads((PRIVATE/'app.json').read_text())
    assert config['host']=='localhost' and config['dbname']=='gradient_media'
    with psycopg.connect(**config) as db:
        assert not db.execute("SELECT 1 FROM objects WHERE kind='job' AND state IN ('queued','running','cancel_requested')").fetchone(),'A local worker is active; wait before stopping or refreshing'
    print(json.dumps({'native_local_workers_idle':True}))


if __name__=='__main__':
    try:
        {'init':initialize,'start':start,'restore':restore,'environment':environment,'adopt-name':adopt_name,'stage-code':lambda:stage_code(True),'check-idle':check_idle}[sys.argv[1]]()
    except Exception as exc:
        print(json.dumps({'error_type':type(exc).__name__,'sqlstate':getattr(exc,'sqlstate',None),'message':'Native clone operation failed; no credential values emitted'}))
        sys.exit(1)
