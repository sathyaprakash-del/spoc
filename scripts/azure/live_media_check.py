#!/usr/bin/env python3
"""One real canonical Media run using the configured bounded model budget."""
import json
import time
from pathlib import Path
from scripts.azure.acceptance import Client

REPORT=Path('/srv/gradient/runs/model-integration/media-live-check.json')


def main():
    client=Client()
    actor=client.call('/session','POST',{'email':'model.check@example.test'})
    assert actor['role']=='author'
    health=client.call('/health')
    assert health['model']=='configured-adapter'
    dataset=client.call('/datasets','POST',{'path':'data/out'})
    # Canonical settings remain protected; use the application budget to bound inference.
    spec=client.call('/specs','POST',{'title':'GPT-6.1 Sol live integration','client_key':'azure-gpt61-live-check-v1'})
    valid=client.call('/specs/'+spec['id']+'/validate','POST',{})
    assert valid['valid']
    job=client.call('/specs/'+spec['id']+'/runs','POST',{'revision':spec['revision'],'dataset_id':dataset['id'],'request_key':'azure-gpt61-live-provider-v1'},status=202)
    started=time.monotonic()
    report={'run_id':job['id'],'spec_id':spec['id'],'dataset_id':dataset['id'],'canonical_settings':True,'health':health,'application_budget_usd':0.50}
    REPORT.parent.mkdir(parents=True,exist_ok=True)
    REPORT.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({'run_started':job['id']}),flush=True)
    last_print=0
    while job['state'] in ('queued','running','cancel_requested') and time.monotonic()-started<1800:
        time.sleep(3)
        job=client.call('/runs/'+job['id'])
        if time.monotonic()-last_print>30:
            print(json.dumps({'state':job['state'],'elapsed_s':round(time.monotonic()-started)}),flush=True)
            last_print=time.monotonic()
    report.update({'state':job['state'],'model_calls':job['body'].get('model_calls',0),'cost_usd':job['body'].get('cost_usd'),'counts':job['body'].get('counts'),'error':job['body'].get('error'),'runtime_s':round(time.monotonic()-started,3)})
    if job['state']=='complete':
        report['summary']=client.call('/runs/'+job['id']+'/summary')
    folder=Path('/srv/gradient/runs/media-studio/jobs')/job['id']
    if (folder/'record.json').is_file():
        record=json.loads((folder/'record.json').read_text())
        report['record']=record
    REPORT.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({k:v for k,v in report.items() if k!='record'}),flush=True)
    client.call('/session','DELETE')
    assert report['state']=='complete',report['error']
    assert report['model_calls']>0,'Run used only fallback; actual pipeline inference is not proven'


if __name__=='__main__':
    main()
