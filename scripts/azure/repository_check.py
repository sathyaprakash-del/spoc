"""Real PostgreSQL regression checks, restricted to the disposable verify database."""
import concurrent.futures
import json
import os
import threading
from pathlib import Path
import psycopg
from demo.media_api.repository import Repository


def main():
    with psycopg.connect(os.environ['MEDIA_DATABASE_URL']) as db:
        assert db.execute('SELECT current_database()').fetchone()[0]=='gradient_verify'
        assert db.execute("SELECT has_schema_privilege(current_user,'public','CREATE')").fetchone()[0] is False
    repo=Repository(Path('/srv/gradient/runs/pg-repository-check'))
    value={'money':'12345678901234567890.123400','large':12345678901234567890,'float':0.123456789,'null':None,'bool':False,'unicode':'தமிழ்'}
    repo.put('probe','value','repository-check','saved',value)
    with repo.db() as db:
        db.execute('BEGIN IMMEDIATE')
        assert repo.get('probe','value')['body']==value
    try:
        with repo.db() as db:
            repo.put('probe','rollback','repository-check','saved',{},db=db)
            raise ValueError('deliberate rollback')
    except ValueError:
        pass
    assert repo.get('probe','rollback') is None
    barrier=threading.Barrier(8)
    def admit(index):
        barrier.wait()
        with repo.db() as db:
            db.execute('BEGIN IMMEDIATE')
            busy=db.execute("SELECT count(*) FROM objects WHERE kind='job' AND state='running'").fetchone()[0]
            if busy:
                return False
            repo.put('job','concurrency-'+str(index),'repository-check','running',{},db=db)
            return True
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        results=list(pool.map(admit,range(8)))
    assert sum(results)==1,results
    with repo.db() as db:
        db.execute("UPDATE objects SET state='complete' WHERE owner='repository-check' AND kind='job'")
    barrier=threading.Barrier(2)
    def edit(index):
        barrier.wait()
        with repo.db() as db:
            db.execute('BEGIN IMMEDIATE')
            current=repo.get('probe','value',db)
            if current['revision']!=1:
                return 'conflict'
            repo.put('probe','value','repository-check','saved',value,revision=2,db=db)
            return 'saved'
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(edit,range(2)))
    assert sorted(results)==['conflict','saved']
    for i in range(3):
        repo.event('probe-cursor',{'i':i})
    events=repo.events('probe-cursor')
    assert len(events)==3 and [e['seq'] for e in events]==sorted({e['seq'] for e in events})
    assert len(repo.events('probe-cursor',events[0]['seq']))==2
    with repo.db() as db:
        assert repo.get('probe','value',db)['body']==value
        db.execute("DELETE FROM objects WHERE owner='repository-check'")
        db.execute("DELETE FROM events WHERE job='probe-cursor'")
    print(json.dumps({'postgresql':True,'nested_transaction':True,'exact_json_semantics':True,'rollback':True,'concurrent_admission':{'contenders':8,'admitted':1},'concurrent_revision_conflict':True,'event_cursor':True,'app_role_no_schema_create':True}))


if __name__=='__main__':
    main()
