import pytest
import sqlite3
from public_catalogue import fetch_public,TTL

def test_shared_public_cache_projection_and_expiry(tmp_path):
    calls=[]
    def fetch(board):
        calls.append(board)
        return [{'id':'1','title':'Engineer','source':'lever','company':'fixture','score':91,'candidate':'private'}]
    board='lever:fixture'
    rows,first=fetch_public(board,fetch,tmp_path,lambda:1000)
    rows,second=fetch_public(board,fetch,tmp_path,lambda:1001)
    assert len(calls)==1 and second['cached'] and second['fetched_at']==first['fetched_at']
    assert 'candidate' not in rows[0] and 'score' not in rows[0]
    def broken(board):raise RuntimeError('provider unavailable')
    with pytest.raises(RuntimeError):fetch_public(board,broken,tmp_path,lambda:1000+TTL)
    assert fetch_public(board,fetch,tmp_path,lambda:1000+TTL)[1]['cached'] is False

def test_cache_empty_response_and_wrong_database(tmp_path):
    calls=[]
    def fetch(board):calls.append(board);return []
    db=tmp_path/'public-catalogue-v1.sqlite3'
    with sqlite3.connect(db) as c:c.execute('CREATE TABLE settings(k TEXT)')
    assert not fetch_public('lever:fixture',fetch,tmp_path,lambda:1000)[1]['cached']
    assert not fetch_public('lever:fixture',fetch,tmp_path,lambda:1001)[1]['cached']
    with sqlite3.connect(db) as c:
        assert c.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()==[('settings',)]
    db.unlink()
    assert not fetch_public('lever:fixture',fetch,tmp_path,lambda:1002)[1]['cached']
    assert fetch_public('lever:fixture',fetch,tmp_path,lambda:1003)[1]['cached']
    assert len(calls)==3
