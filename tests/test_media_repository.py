"""Local persistence compatibility; real PostgreSQL concurrency is checked on VM."""
import pytest
from demo.media_api.repository import Repository


def test_sqlite_json_rollback_and_event_cursor(tmp_path, monkeypatch):
    monkeypatch.delenv('MEDIA_DATABASE_URL', raising=False)
    monkeypatch.delenv('MEDIA_DATABASE_PROVIDER', raising=False)
    repo=Repository(tmp_path)
    body={'amount':'12345678901234567890.123400','n':None,'active':False,'text':'தமிழ்'}
    repo.put('spec','draft','author','saved',body)
    assert repo.get('spec','draft')['body']==body
    with pytest.raises(ValueError):
        with repo.db() as db:
            repo.put('spec','rolled-back','author','saved',{},db=db)
            raise ValueError('abort')
    assert repo.get('spec','rolled-back') is None
    repo.event('job',{'step':1})
    repo.event('job',{'step':2})
    first=repo.events('job')[0]
    assert [event['body'] for event in repo.events('job',first['seq'])]==[{'step':2}]


def test_configured_postgres_never_falls_back_to_sqlite(tmp_path, monkeypatch):
    monkeypatch.setenv('MEDIA_DATABASE_PROVIDER','postgresql')
    monkeypatch.delenv('MEDIA_DATABASE_URL', raising=False)
    with pytest.raises(RuntimeError, match='refusing SQLite fallback'):
        Repository(tmp_path)
    assert not (tmp_path/'studio.sqlite3').exists()
