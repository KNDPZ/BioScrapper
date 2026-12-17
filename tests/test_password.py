"""Password rotation uses the existing durable credential store."""
from pathlib import Path
from fastapi.testclient import TestClient
from app import main,db,jobs,config

def test_password_change_and_persistence(monkeypatch):
    monkeypatch.setattr(jobs.worker,'start',lambda:None)
    monkeypatch.setattr(jobs.worker,'close',lambda:None)
    main._sessions.clear()
    main._login_attempts.clear()
    existing_key=db.credentials()['api_key']
    db.set_setting('server_url','http://127.0.0.1:8080')
    with TestClient(main.app) as client:
        url='/api/admin/password'
        old_password='test-admin-password-1234'
        new_password='a-new-long-password-2026'
        other_password='another-very-long-password'
        first=client.post('/api/login',json={'password':old_password})
        assert first.status_code==200
        first_headers={'Authorization':'Bearer '+first.json()['token']}
        second=client.post('/api/login',json={'password':old_password})
        second_headers={'Authorization':'Bearer '+second.json()['token']}
        assert client.put(url,json={'old_password':old_password,'new_password':new_password}).status_code==401
        wrong=client.put(url,headers=first_headers,json={'old_password':'incorrect','new_password':new_password})
        assert wrong.status_code==403
        assert client.put(url,headers=first_headers,json={'old_password':old_password,'new_password':'short'}).status_code==422
        assert client.put(url,headers=first_headers,json={'old_password':old_password,'new_password':old_password}).status_code==422
        assert client.post('/api/login',json={'password':old_password}).status_code==200
        done=client.put(url,headers=first_headers,json={'old_password':old_password,'new_password':new_password})
        assert done.status_code==200
        assert client.get('/api/admin/status',headers=first_headers).status_code==401
        assert client.get('/api/admin/status',headers=second_headers).status_code==401
        assert client.post('/api/login',json={'password':old_password}).status_code==401
        assert client.post('/api/login',json={'password':new_password}).status_code==200
        assert db.credentials()['api_key']==existing_key
        assert db.setting('server_url')=='http://127.0.0.1:8080'
        db.init_auth()
        assert db.verify_password(new_password)
        assert not db.verify_password(old_password)

def test_password_form_is_present():
    root=Path(__file__).resolve().parents[1]/'app'/'static'
    html=(root/'index.html').read_text()
    js=(root/'main.js').read_text()
    for identifier in ('changePasswordForm','currentAdminPassword','newAdminPassword','confirmAdminPassword','changePasswordButton','passwordMessage'):
        assert f'id="{identifier}"' in html
        assert f"$('{identifier}')" in js or identifier=='changePasswordButton'
    assert "'/api/admin/password'" in js
