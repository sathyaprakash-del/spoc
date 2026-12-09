"""Read the explicitly approved AI account key into memory and send directly to KV.

No secret values are printed, put in command arguments, or written to local files.
"""
import json
import subprocess
import sys
import urllib.error
import urllib.request

SUB='dcc2aac6-e6ba-4f21-92aa-16ce37e462d8'
ACCOUNT='/subscriptions/'+SUB+'/resourceGroups/rg-hack-prism/providers/Microsoft.CognitiveServices/accounts/llmmodelsathya'
VAULT='kvgrad7nh5lhizclxlm'
SECRET='gradient-media-azure-openai-api-key'


def token(resource):
    result=subprocess.run(['az.cmd','account','get-access-token','--subscription',SUB,'--resource',resource,'--output','json'],capture_output=True,text=True,check=False)
    if result.returncode:
        raise RuntimeError('Token acquisition failed; no credential values logged')
    return json.loads(result.stdout)['accessToken']


def request(url,access,method,data=None):
    req=urllib.request.Request(url,method=method,headers={'Authorization':'Bearer '+access,'Content-Type':'application/json'},data=None if data is None else json.dumps(data).encode())
    try:
        with urllib.request.urlopen(req,timeout=30) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        try:
            code=json.load(error).get('error',{}).get('code','unknown')
        except Exception:
            code='unknown'
        print(json.dumps({'http_status':error.code,'error_code':code,'stage':'approved-key-storage'}))
        raise SystemExit(1) from None


def main():
    keys=request('https://management.azure.com'+ACCOUNT+'/listKeys?api-version=2025-06-01',token('https://management.azure.com/'),'POST',{})
    key=keys.get('key1')
    if not isinstance(key,str) or not key:
        raise RuntimeError('Target account did not return key1')
    result=request(f'https://{VAULT}.vault.azure.net/secrets/{SECRET}?api-version=7.4',token('https://vault.azure.net'),'PUT',{
        'value':key,
        'contentType':'application/x-azure-openai-api-key',
        'tags':{'account':'llmmodelsathya','application':'Gradient-Media-Studio','deployment':'gradient-gpt-6-1-sol','purpose':'approved-provider-api-key'},
        'attributes':{'enabled':True},
    })
    # Deliberately select metadata only; the returned value is never emitted.
    metadata={'secret_id':result['id'],'enabled':result['attributes']['enabled'],'contentType':result.get('contentType')}
    print(json.dumps(metadata))
    keys.clear()
    key=None
    result.clear()


if __name__=='__main__':
    try:
        main()
    except SystemExit:
        raise
    except Exception as error:
        print(json.dumps({'error_type':type(error).__name__,'stage':'approved-key-storage','message':'Credential operation failed; no values logged'}))
        sys.exit(1)
