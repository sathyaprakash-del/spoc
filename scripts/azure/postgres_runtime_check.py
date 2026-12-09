"""Non-secret TLS/network/privilege/state evidence using only the app secret."""
import json
import socket
import statistics
import time
import urllib.error
import urllib.request
import psycopg
from psycopg.conninfo import conninfo_to_dict
from postgres_backup import application_url
from postgres_admin import signature

dsn=application_url()
config=conninfo_to_dict(dsn)
with psycopg.connect(dsn) as db:
    identity=db.execute('SELECT current_database(),current_user,inet_server_addr()::text').fetchone()
    tls=db.execute('SELECT ssl,version,cipher FROM pg_stat_ssl WHERE pid=pg_backend_pid()').fetchone()
    times=[]
    for _ in range(10):
        start=time.perf_counter()
        db.execute('SELECT 1').fetchone()
        times.append((time.perf_counter()-start)*1000)
    privileges=db.execute("SELECT rolcreatedb,rolcreaterole,rolsuper FROM pg_roles WHERE rolname=current_user").fetchone()
    assert identity[:2]==('gradient_media','gradient_app') and tls[0] and not any(privileges)
    assert not db.execute("SELECT has_schema_privilege(current_user,'public','CREATE')").fetchone()[0]
    state=signature(db)
req=urllib.request.Request('http://169.254.169.254/metadata/identity/oauth2/token?api-version=2018-02-01&resource=https%3A%2F%2Fvault.azure.net',headers={'Metadata':'true'})
with urllib.request.urlopen(req,timeout=15) as response:
    token=json.load(response)['access_token']
isolation={}
for secret in ('gradient-sample-vm-ssh-private-key','gradient-postgres-admin'):
    req=urllib.request.Request(f'https://kvgrad7nh5lhizclxlm.vault.azure.net/secrets/{secret}?api-version=7.4',headers={'Authorization':'Bearer '+token})
    try:
        with urllib.request.urlopen(req,timeout=15):
            raise AssertionError('Administrator secret unexpectedly readable')
    except urllib.error.HTTPError as error:
        assert error.code==403
        isolation[secret]=403
print(json.dumps({'identity':identity,'dns_ipv4':socket.gethostbyname(config['host']),'sslmode':config['sslmode'],'tls':tls,'median_query_roundtrip_ms':round(statistics.median(times),3),'no_admin_or_schema_create':True,'administrator_secret_denials':isolation,'database':state}))
