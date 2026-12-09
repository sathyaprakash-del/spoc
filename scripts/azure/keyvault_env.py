#!/usr/bin/env python3
"""Explicit approved app-secret allowlist via VM identity; offline reads none."""
import json
import os
import tempfile
import urllib.parse
import urllib.request
from pathlib import Path

# Administrator SSH credentials must never be included here.
SECRET_MAP = {'AZURE_OPENAI_API_KEY':'gradient-media-azure-openai-api-key',
              'MEDIA_DATABASE_URL':'gradient-postgres-app'}


def main():
    values = {}
    selected={k:v for k,v in SECRET_MAP.items() if
              (k=='AZURE_OPENAI_API_KEY' and os.environ.get('MEDIA_ENABLE_MODEL')=='1') or
              (k=='MEDIA_DATABASE_URL' and os.environ.get('MEDIA_DATABASE_PROVIDER')=='postgresql')}
    if selected:
        vault = os.environ['GRADIENT_KEY_VAULT']
        url = 'http://169.254.169.254/metadata/identity/oauth2/token?api-version=2018-02-01&resource=https%3A%2F%2Fvault.azure.net'
        with urllib.request.urlopen(urllib.request.Request(url, headers={'Metadata': 'true'}), timeout=10) as response:
            token = json.load(response)['access_token']
        for env_name, secret in selected.items():
            req = urllib.request.Request(f'https://{vault}.vault.azure.net/secrets/{urllib.parse.quote(secret)}?api-version=7.4', headers={'Authorization': f'Bearer {token}'})
            with urllib.request.urlopen(req, timeout=15) as response:
                value = json.load(response)['value']
            if any(c in value for c in '\r\n\x00'):
                raise ValueError('Multiline secrets require a separate encoding contract')
            values[env_name] = value
    target = Path('/run/gradient/provider.env')
    with tempfile.NamedTemporaryFile(mode='w',dir=target.parent,prefix='.provider-',delete=False) as stream:
        staging=Path(stream.name)
        stream.write(''.join(f'{k}={json.dumps(v)}\n' for k,v in values.items()))
    staging.chmod(0o600)
    staging.replace(target)


if __name__ == '__main__':
    main()
