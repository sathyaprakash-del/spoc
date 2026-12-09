"""Write a memory-backed verify-only app environment; never print its value."""
import json
from pathlib import Path
from psycopg.conninfo import conninfo_to_dict, make_conninfo
from postgres_backup import application_url

url=application_url().replace('/gradient_media?','/gradient_verify?')
target=Path('/run/gradient-verify/verify.env')
target.write_text('MEDIA_DATABASE_URL='+json.dumps(url)+'\nMEDIA_DATABASE_PROVIDER=postgresql\nMEDIA_ENABLE_MODEL=0\nMEDIA_ALLOW_LOCAL_STUDIO_SESSION=1\nMEDIA_PROGRAMMING_HEAD_EMAILS=programming.head@example.test\nPYTHONPATH=/opt/gradient/staged-postgres\n')
target.chmod(0o600)
print(json.dumps({'verify_environment_ready':True,'database':'gradient_verify','model_enabled':False}))
