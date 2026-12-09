#!/usr/bin/env python3
"""Exercise the deployed loopback proxy with real persisted sessions and subprocess jobs."""
import http.cookiejar
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

BASE=os.environ.get('MEDIA_CHECK_BASE','http://127.0.0.1:5173/api/media')
REPORT=Path(os.environ.get('MEDIA_CHECK_REPORT','/srv/gradient/runs/hosting-acceptance.json'))
PREFIX=os.environ.get('MEDIA_CHECK_PREFIX','azure-hosting')
AUTHOR=os.environ.get('MEDIA_CHECK_AUTHOR','hosting.author@example.test')
OUTBOX=Path(os.environ.get('MEDIA_CHECK_OUTBOX','/srv/gradient/outbox/media'))


class Client:
    def __init__(self):
        self.cookies=http.cookiejar.CookieJar()
        self.http=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.cookies))

    def call(self,path,method='GET',body=None,status=200,origin='http://127.0.0.1:5173'):
        req=urllib.request.Request(BASE+path,method=method,headers={'Origin':origin,'Content-Type':'application/json'},data=None if body is None else json.dumps(body).encode())
        try:
            response=self.http.open(req,timeout=120)
        except urllib.error.HTTPError as error:
            response=error
        data=json.load(response)
        assert response.code==status,(path,response.code,data)
        return data


def main():
    report={'started':time.time(),'checks':{}}
    def check(name,value=True):
        report['checks'][name]=value
        REPORT.write_text(json.dumps(report,indent=2)+'\n')
        print(json.dumps({'check':name,'result':value}),flush=True)
    author=Client()
    head=Client()
    check('health',author.call('/health'))
    author.call('/session','POST',{'email':AUTHOR},status=403,origin='https://untrusted.example')
    check('untrusted_origin_rejected')
    actor=author.call('/session','POST',{'email':AUTHOR})
    assert actor['role']=='author'
    leader=head.call('/session','POST',{'email':'programming.head@example.test'})
    assert leader['role']=='programming_head'
    check('author_and_distinct_approver_sessions')
    dataset=author.call('/datasets','POST',{'path':'data/out'})
    check('public_dataset_registered',dataset['body']['inventory'])
    spec=author.call('/specs','POST',{'title':'Media hosting acceptance','client_key':PREFIX+'-acceptance-v1'})
    valid=author.call('/specs/'+spec['id']+'/validate','POST',{})
    assert valid['valid']
    check('workflow_validated',valid)
    payload={'revision':spec['revision'],'dataset_id':dataset['id'],'request_key':PREFIX+'-full-run-v1'}
    job=author.call('/specs/'+spec['id']+'/runs','POST',payload,status=202)
    report.update({'spec_id':spec['id'],'dataset_id':dataset['id'],'run_id':job['id']})
    same=author.call('/specs/'+spec['id']+'/runs','POST',payload,status=202)
    assert same['id']==job['id']
    check('run_request_idempotence')
    if job['state'] in ('queued','running'):
        author.call('/specs/'+spec['id']+'/runs','POST',{**payload,'request_key':PREFIX+'-busy-probe-v1'},status=409)
        check('single_worker_busy_rejected')
    deadline=time.monotonic()+1800
    while job['state'] in ('queued','running','cancel_requested') and time.monotonic()<deadline:
        time.sleep(2)
        job=author.call('/runs/'+job['id'])
    check('run_state',{'state':job['state'],'counts':job['body'].get('counts'),'error':job['body'].get('error'),'model_calls':job['body'].get('model_calls'),'cost_usd':job['body'].get('cost_usd')})
    assert job['state']=='complete',job['body'].get('error')
    assert job['body']['model_calls']==0
    check('summary',author.call('/runs/'+job['id']+'/summary'))
    # A sample publication is a local outbox artifact only, never an external delivery.
    proposal=author.call('/runs/'+job['id']+'/proposals','POST',{'revision':spec['revision']})
    author.call('/proposals/'+proposal['id']+'/decision','POST',{'digest':proposal['body']['digest'],'approve':True},status=403)
    check('author_cannot_approve')
    approved=head.call('/proposals/'+proposal['id']+'/decision','POST',{'digest':proposal['body']['digest'],'approve':True,'reason':'Restricted Azure hosting acceptance'})
    assert approved['state']=='approved'
    receipt=author.call('/proposals/'+proposal['id']+'/emit','POST',{})
    repeated=author.call('/proposals/'+proposal['id']+'/emit','POST',{})
    assert receipt==repeated and receipt['state']=='published'
    report['proposal_id']=proposal['id']
    check('approved_local_publication_idempotent',receipt['body'])
    # Second proposal uses one GO channel so it has a distinct digest.
    channels=proposal['body']['snapshot']['channels']
    if len(channels)>1:
        rejected=author.call('/runs/'+job['id']+'/proposals','POST',{'revision':spec['revision'],'channel_ids':[channels[0]['channel_id']]})
        head.call('/proposals/'+rejected['id']+'/decision','POST',{'digest':rejected['body']['digest'],'approve':False,'reason':'Rejection guard acceptance'})
        author.call('/proposals/'+rejected['id']+'/emit','POST',{},status=409)
        assert not (OUTBOX/rejected['id']).exists()
        check('rejected_proposal_writes_no_package')
    author.call('/session','DELETE')
    author.call('/session',status=401)
    check('logout_revokes_session')
    report['finished']=time.time()
    REPORT.write_text(json.dumps(report,indent=2)+'\n')


if __name__=='__main__':
    main()
