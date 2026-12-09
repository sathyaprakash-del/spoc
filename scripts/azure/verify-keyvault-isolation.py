#!/usr/bin/env python3
"""Verify the application VM identity cannot retrieve administrator credentials."""
import json
import urllib.error
import urllib.request

url='http://169.254.169.254/metadata/identity/oauth2/token?api-version=2018-02-01&resource=https%3A%2F%2Fvault.azure.net'
with urllib.request.urlopen(urllib.request.Request(url,headers={'Metadata':'true'}),timeout=10) as response:
    token=json.load(response)['access_token']
request=urllib.request.Request('https://kvgrad7nh5lhizclxlm.vault.azure.net/secrets/gradient-sample-vm-ssh-private-key?api-version=7.4',headers={'Authorization':'Bearer '+token})
try:
    with urllib.request.urlopen(request,timeout=15) as response:
        # Never read or print a successful response body containing access material.
        status=response.status
        detail='unexpectedly allowed'
except urllib.error.HTTPError as error:
    status=error.code
    body=json.load(error)
    detail=body.get('error',{}).get('innererror',{}).get('code',body.get('error',{}).get('code'))
print(json.dumps({'vm_identity_admin_secret_http_status':status,'reason':detail}))
assert status==403 and detail.lower()=='forbiddenbyrbac', 'Administrator credential isolation is not proven'
