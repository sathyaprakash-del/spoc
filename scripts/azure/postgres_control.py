"""Secure named-secret bootstrap + ARM validation/deployment. Never emit parameters."""
import ipaddress
import json
import secrets
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from scripts.azure.store_ai_key import token, request, SUB, VAULT

SECRET='gradient-postgres-admin'
BASE=f'https://management.azure.com/subscriptions/{SUB}/resourceGroups/rg-hack-prism/providers/Microsoft.Resources/deployments/gradient-postgres'


def network_parameters(network):
    vpn=ipaddress.IPv4Address(network['vpn_server_ip'])
    if not vpn.is_global:
        raise ValueError('VPN access requires one public IPv4 address; wildcard/special addresses are forbidden')
    vm=ipaddress.IPv4Network(network['vmPrivateCidr'])
    if vm.prefixlen!=32:
        raise ValueError('Private endpoint access requires a single VM /32')
    return {'vpnIPv4':{'value':str(vpn)},'vmPrivateCidr':{'value':str(vm)}}


def compiled_template():
    target=Path('.azure/artifacts/postgres.json')
    target.parent.mkdir(parents=True,exist_ok=True)
    cli=shutil.which('az') or shutil.which('az.cmd')
    if cli is None:
        raise RuntimeError('Azure CLI is required to compile the current infrastructure')
    subprocess.run([cli,'bicep','build','--file','infra/postgres.bicep','--outfile',str(target)],capture_output=True,text=True,check=True)
    return json.loads(target.read_text())


def wait_for_what_if(result,poll,access):
    for _ in range(60):
        if result.get('status') not in (None,'Running','Accepted'):
            return result
        if not poll:
            raise RuntimeError('Azure did not return a what-if polling URL')
        time.sleep(5)
        req=urllib.request.Request(poll,headers={'Authorization':'Bearer '+access})
        with urllib.request.urlopen(req,timeout=60) as response:
            body=response.read()
            result=json.loads(body) if body else {'status':'Running'}
    raise TimeoutError('What-if still pending; inspect before retry')


def main():
    mode=sys.argv[1]
    if mode not in ('prepare-secret','validate','what-if','deploy'):
        raise ValueError('Expected prepare-secret, validate, what-if or deploy')
    if mode!='prepare-secret':
        parameters=network_parameters(json.loads(Path('.azure/network-access.local.json').read_text()))
        template=compiled_template()
    vault_token=token('https://vault.azure.net')
    url=f'https://{VAULT}.vault.azure.net/secrets/{SECRET}?api-version=7.4'
    if mode=='prepare-secret':
        # First invocation only; do not rotate a live server password.
        value=json.dumps({'host':'gradient-sample-pg-7nh5lh.postgres.database.azure.com','user':'gradientadmin','password':'Gd!9'+secrets.token_urlsafe(36),'dbname':'postgres','sslmode':'verify-full'})
        result=request(url,vault_token,'PUT',{'value':value,'contentType':'application/json','tags':{'purpose':'postgres-admin','application':'Gradient-Media-Studio'}})
        print(json.dumps({'secret_id':result['id'],'enabled':result['attributes']['enabled']}))
        return
    credential=json.loads(request(url,vault_token,'GET')['value'])
    payload={'properties':{'mode':'Incremental','template':template,'parameters':{'adminPassword':{'value':credential['password']},**parameters}}}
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
        result=wait_for_what_if(result,poll,access)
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
