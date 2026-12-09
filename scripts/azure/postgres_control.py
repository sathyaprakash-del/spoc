"""Secure named-secret bootstrap + ARM validation/deployment. Never emit parameters."""
import json
import secrets
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from scripts.azure.store_ai_key import token, request, SUB, VAULT

SECRET='gradient-postgres-admin'
BASE=f'https://management.azure.com/subscriptions/{SUB}/resourceGroups/rg-hack-prism/providers/Microsoft.Resources/deployments/gradient-postgres'


def main():
    mode=sys.argv[1]
    vault_token=token('https://vault.azure.net')
    url=f'https://{VAULT}.vault.azure.net/secrets/{SECRET}?api-version=7.4'
    if mode=='prepare-secret':
        # First invocation only; do not rotate a live server password.
        value=json.dumps({'host':'gradient-sample-pg-7nh5lh.postgres.database.azure.com','user':'gradientadmin','password':'Gd!9'+secrets.token_urlsafe(36),'dbname':'postgres','sslmode':'verify-full'})
        result=request(url,vault_token,'PUT',{'value':value,'contentType':'application/json','tags':{'purpose':'postgres-admin','application':'Gradient-Media-Studio'}})
        print(json.dumps({'secret_id':result['id'],'enabled':result['attributes']['enabled']}))
        return
    credential=json.loads(request(url,vault_token,'GET')['value'])
    payload={'properties':{'mode':'Incremental','template':json.loads(Path('.azure/artifacts/postgres.json').read_text()),'parameters':{'adminPassword':{'value':credential['password']}}}}
    network=json.loads(Path('.azure/network-access.local.json').read_text())
    for name in ('dbVnetCidr','dbSubnetCidr','vmPrivateCidr'):
        payload['properties']['parameters'][name]={'value':network[name]}
    access=token('https://management.azure.com/')
    if mode=='validate':
        result=request(BASE+'/validate?api-version=2025-04-01',access,'POST',payload)
        print(json.dumps({'status':result.get('properties',{}).get('provisioningState'),'error':result.get('error')}))
        return
    if mode=='what-if':
        req=urllib.request.Request(BASE+'/whatIf?api-version=2025-04-01',method='POST',headers={'Authorization':'Bearer '+access,'Content-Type':'application/json'},data=json.dumps(payload).encode())
        with urllib.request.urlopen(req,timeout=60) as response:
            body=response.read()
            result=json.loads(body) if body else {'status':'Accepted'}
            poll=response.headers.get('Location') or response.headers.get('Azure-AsyncOperation')
        for _ in range(60):
            if result.get('status') not in ('Running','Accepted'):
                break
            time.sleep(5)
            result=request(poll,access,'GET')
        changes=[{'id':c['resourceId'],'change':c['changeType']} for c in result.get('properties',{}).get('changes',[])]
        Path('.azure/artifacts/postgres-what-if.json').write_text(json.dumps({'status':result.get('status'),'changes':changes},indent=2)+'\n')
        print(json.dumps({'status':result.get('status'),'changes':changes}))
        assert result.get('status')=='Succeeded'
        assert not any(c['change']=='Delete' for c in changes)
        return
    if mode!='deploy':
        raise ValueError('Expected prepare-secret, validate or deploy')
    request(BASE+'?api-version=2025-04-01',access,'PUT',payload)
    for _ in range(180):
        result=request(BASE+'?api-version=2025-04-01',access,'GET')
        props=result['properties']
        state=props['provisioningState']
        print(json.dumps({'state':state}),flush=True)
        if state in ('Succeeded','Failed','Canceled'):
            report={'state':state,'error':props.get('error'),'outputs':props.get('outputs')}
            Path('.azure/artifacts/postgres-deployment.json').write_text(json.dumps(report,indent=2)+'\n')
            if state!='Succeeded':
                print(json.dumps(report).replace(credential['password'],'[redacted]'))
                sys.exit(1)
            return
        time.sleep(20)
    raise TimeoutError('Deployment still pending; inspect before retry')


if __name__=='__main__':
    try:
        main()
    except SystemExit:
        raise
    except Exception as exc:
        print(json.dumps({'error_type':type(exc).__name__,'message':'Secure PostgreSQL control operation failed; secret values omitted'}))
        sys.exit(1)
