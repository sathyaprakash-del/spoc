"""Start the isolated local Media API; never use the VM production database."""
import os
import sys
from pathlib import Path
from urllib.parse import urlparse
from dotenv import load_dotenv
import uvicorn

ROOT=Path(__file__).resolve().parents[2]
requested_port=os.environ.get('MEDIA_LOCAL_API_PORT')
load_dotenv(ROOT/'.env',override=True)
url=urlparse(os.environ.get('MEDIA_DATABASE_URL',''))
assert url.path=='/gradient_media' and url.username=='gradient_clone_app' and url.hostname in ('localhost','127.0.0.1'),'Local API must use the native local clone'
app_root=ROOT/'.local-tests/native-clone/app'
assert (app_root/'demo/media_api/app.py').is_file(),'Restore and stage the native clone first'
sys.path.insert(0,str(app_root))
from demo.media_api.app import create_app

if __name__=='__main__':
    uvicorn.run(create_app(app_root/'runs/media-studio'),host='127.0.0.1',port=int(requested_port or os.environ.get('MEDIA_LOCAL_API_PORT','18001')),access_log=False)
