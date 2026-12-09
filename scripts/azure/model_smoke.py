#!/usr/bin/env python3
"""One bounded structured call through the actual, unchanged contract adapter."""
import json
import os
import sys
import time
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict
from contract.model import make_model


class Probe(BaseModel):
    model_config=ConfigDict(extra='forbid')
    probe:Literal['gradient-live-smoke']
    territory:Literal['US']
    rights:Literal['not_cleared']
    evidence:Literal['GB only']


def main():
    folder=Path('/srv/gradient/runs/model-integration')
    folder.mkdir(parents=True,exist_ok=True)
    started=time.monotonic()
    model=make_model({**os.environ,'MODEL_BUDGET_USD':'0.05'})
    assert model is not None and model.provider=='azure'
    report={'provider':model.provider,'deployment':model.model_id,'smoke_budget_usd':0.05}
    try:
        result=model.complete([{'role':'user','content':'Synthetic test. A contract grants FAST rights in GB only. No US rights are granted. Return probe gradient-live-smoke, territory US, rights not_cleared, evidence GB only.'}],schema=Probe,max_tokens=1024,purpose='bounded deployment structured smoke')
        report.update({'ok':True,'parsed':result.parsed.model_dump(),'calls':[c.model_dump(mode='json') for c in result.calls],'cost_usd':result.cost_usd,'repaired':result.repaired})
    except Exception as error:
        message=str(error)
        key=os.environ.get('AZURE_OPENAI_API_KEY','')
        if key:
            message=message.replace(key,'[redacted]')
        report.update({'ok':False,'error_type':type(error).__name__,'error':message[:700],'calls':[c.model_dump(mode='json') for c in model.calls]})
    report['runtime_s']=round(time.monotonic()-started,3)
    (folder/'adapter-smoke.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report),flush=True)
    if not report['ok']:
        sys.exit(1)


if __name__=='__main__':
    main()
