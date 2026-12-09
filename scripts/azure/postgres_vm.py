"""Operator bridge: named credentials in memory -> encrypted SSH stdin only."""
import json
import os
import secrets
import subprocess
import sys
import urllib.parse
from scripts.azure.store_ai_key import token, request, VAULT


def main():
    mode=sys.argv[1]
    access=token('https://vault.azure.net')
    base=f'https://{VAULT}.vault.azure.net/secrets/'
    admin=json.loads(request(base+'gradient-postgres-admin?api-version=7.4',access,'GET')['value'])
    payload={'admin':{**admin,'sslrootcert':'/etc/ssl/certs/ca-certificates.crt','connect_timeout':15}}
    if mode=='restore-drill':
        payload['backup']=sys.argv[2]
    if mode=='initialize':
        password='Ga!8'+secrets.token_urlsafe(36)
        url='postgresql://gradient_app:'+urllib.parse.quote(password,safe='')+'@'+admin['host']+'/gradient_media?sslmode=verify-full&sslrootcert=/etc/ssl/certs/ca-certificates.crt'
        result=request(base+'gradient-postgres-app?api-version=7.4',access,'PUT',{'value':url,'contentType':'application/x-postgresql-url','tags':{'database':'gradient_media','role':'gradient_app','purpose':'application-only'}})
        print(json.dumps({'app_secret_id':result['id']}),flush=True)
        payload['app_password']=password
    command=['ssh','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','UserKnownHostsFile=.azure/artifacts/known_hosts','-i',os.path.expanduser('~/.ssh/id_ed25519'),'gradientadmin@20.127.102.236',f'sudo /opt/gradient/staged-postgres/.venv/bin/python /home/gradientadmin/hosting-checks/postgres_admin.py {mode}']
    # The SSH command/argv contains no credentials. Remote helper suppresses errors.
    result=subprocess.run(command,input=json.dumps(payload),text=True,capture_output=True)
    for line in result.stdout.splitlines():
        try:
            print(json.dumps(json.loads(line)),flush=True)
        except json.JSONDecodeError:
            pass
    if result.returncode:
        print(json.dumps({'error':'VM admin operation failed','exit_code':result.returncode}))
        sys.exit(1)


if __name__=='__main__':
    try:
        main()
    except Exception as exc:
        print(json.dumps({'error_type':type(exc).__name__,'message':'Credential bridge failed; values omitted'}))
        sys.exit(1)
