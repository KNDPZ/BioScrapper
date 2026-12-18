"""Public artist archive and administrator username upgrade checks."""
import json
from fastapi.testclient import TestClient
from app import main, db, jobs


def client_no_worker(monkeypatch):
    monkeypatch.setattr(jobs.worker, 'start', lambda: None)
    monkeypatch.setattr(jobs.worker, 'close', lambda: None)
    main._sessions.clear()
    main._login_attempts.clear()
    return TestClient(main.app)


def test_public_archive_lists_only_artist_with_images(monkeypatch):
    with client_no_worker(monkeypatch) as c:
        html=c.get('/').text
        assert 'id="publicSite"' in html
        assert 'id="publicDocs"' in html
        assert 'id="openLogin"' in html
        assert 'id="username"' in html
        assert 'id="changePasswordForm" class="security-form hidden"' in html
        assert 'id="changeUsernameForm" class="security-form hidden"' in html
        with db.db() as conn:
            scraped=db.upsert_artist(conn,'Already scraped',8)
            unused=db.upsert_artist(conn,'WASP-only artist',100)
            changed=db.upsert_artist(conn,'Identity changed',9)
            artist=db.get_artist(conn,scraped)
            old=db.get_artist(conn,changed)
            conn.execute('INSERT INTO images VALUES (?,?,?,?,?,?,?,?,?,?)',
               ('image-scraped',scraped,'https://www.last.fm/music/Already+scraped/+images/1','https://example.test/image.jpg',db.source_key(artist),'images/scraped.jpg','sha','image/jpeg',4,db.now()))
            conn.execute('INSERT INTO images VALUES (?,?,?,?,?,?,?,?,?,?)',
               ('image-old',changed,'https://www.last.fm/music/Identity+changed/+images/1','https://example.test/image.jpg',db.source_key(old),'images/old.jpg','sha','image/jpeg',4,db.now()))
            conn.execute("UPDATE artists SET source_name='A new artist' WHERE id=?",(changed,))
        r=c.get('/api/public/artists').json()
        assert r['total']==1
        assert r['items'][0]['name']=='Already scraped'
        assert r['items'][0]['image_count']==1
        assert '/media/image-scraped?' in r['items'][0]['cover_url']
        assert c.get('/api/public/artists?query=WASP-only').json()['total']==0
        assert c.get('/api/public/artists?query=sCrApEd').json()['total']==1
        assert c.get('/api/public/artists?query=%25').json()['total']==0
        assert c.get('/api/public/artists/'+unused).status_code==404
        assert c.get('/api/public/artists/'+changed).status_code==404
        gallery=c.get('/api/public/artists/'+scraped)
        assert gallery.status_code==200 and gallery.json()['count']==1
        for path in ('/api/v1/artists','/api/admin/status','/api/admin/connection','/api/admin/account'):
            assert c.get(path).status_code==401
        assert c.put('/api/admin/username',json={'current_password':'test-admin-password-1234','new_username':'new-admin'}).status_code==401


def test_username_change_requires_password_and_invalidates_sessions(monkeypatch):
    with client_no_worker(monkeypatch) as c:
        api_key=db.credentials()['api_key']
        before=db.credentials()['password_hash']
        assert db.admin_username()=='admin'
        assert c.post('/api/login',json={'username':'badname','password':'test-admin-password-1234'}).status_code==401
        login1=c.post('/api/login',json={'username':'admin','password':'test-admin-password-1234'})
        assert login1.status_code==200
        login2=c.post('/api/login',json={'username':'admin','password':'test-admin-password-1234'})
        headers1={'Authorization':'Bearer '+login1.json()['token']}
        headers2={'Authorization':'Bearer '+login2.json()['token']}
        assert c.get('/api/admin/account',headers=headers1).json()['username']=='admin'
        url='/api/admin/username'
        assert c.put(url,headers=headers1,json={'current_password':'wrong','new_username':'NewAdmin'}).status_code==403
        assert c.put(url,headers=headers1,json={'current_password':'test-admin-password-1234','new_username':'?'}).status_code==422
        assert c.put(url,headers=headers1,json={'current_password':'test-admin-password-1234','new_username':'admin'}).status_code==422
        result=c.put(url,headers=headers1,json={'current_password':'test-admin-password-1234','new_username':'NewAdmin'})
        assert result.status_code==200
        assert c.get('/api/admin/status',headers=headers1).status_code==401
        assert c.get('/api/admin/status',headers=headers2).status_code==401
        assert c.post('/api/login',json={'username':'admin','password':'test-admin-password-1234'}).status_code==401
        assert c.post('/api/login',json={'username':'NewAdmin','password':'test-admin-password-1234'}).status_code==200
        assert db.credentials()['api_key']==api_key
        assert db.credentials()['password_hash']==before
        db.init_auth()
        assert db.admin_username()=='NewAdmin'


def test_legacy_credentials_without_username(monkeypatch):
    with client_no_worker(monkeypatch) as c:
        credential=db.credentials()
        credential.pop('username',None)
        db.auth_path().write_text(json.dumps(credential))
        assert db.admin_username()=='admin'
        assert c.post('/api/login',json={'username':'admin','password':'test-admin-password-1234'}).status_code==200
