import hashlib,hmac,time
from fastapi.testclient import TestClient
from app import main,db,jobs,config

def test_auth_identity_gallery(monkeypatch,tmp_path):
    # Avoid background network work in an offline unit test.
    monkeypatch.setattr(jobs.worker,'start',lambda:None)
    monkeypatch.setattr(jobs.worker,'close',lambda:None)
    with TestClient(main.app) as c:
        assert c.get('/health').json()['status']=='ok'
        assert c.get('/api/v1/artists').status_code==401
        bad=c.post('/api/login',json={'password':'wrong'})
        assert bad.status_code==401
        r=c.post('/api/login',json={'password':'test-admin-password-1234'})
        assert r.status_code==200
        headers={'Authorization':'Bearer '+r.json()['token']}
        assert c.get('/api/admin/status',headers=headers).status_code==200
        with db.db() as conn:ident=db.upsert_artist(conn,'Leo',485)
        lst=c.get('/api/v1/artists?query=Leo',headers=headers).json()
        assert lst['items'][0]['id']==ident
        c.put('/api/admin/artists/'+ident+'/identity',headers=headers,json={
            'source_name':'Leo Moracchioli','source_url':'https://www.last.fm/music/Leo+Moracchioli/+images',
            'bio':'Cover musician','bio_source':'https://example.com/approved-source'})
        art=c.get('/api/v1/artists/'+ident,headers=headers).json()
        assert art['name']=='Leo' and art['source_name']=='Leo Moracchioli' and art['identity_status']=='pinned'
        assert len(c.get('/api/v1/artists/'+ident+'/gallery',headers=headers).json()['items'])==0
        assert c.get('/api/admin/connection',headers=headers).json()['api_key']==db.credentials()['api_key']
        assert c.get('/api/v1/artists',headers={'X-API-Key':db.credentials()['api_key']}).status_code==200
        image_dir=config.DATA_DIR/'images'/ident;image_dir.mkdir(parents=True)
        (image_dir/'test.jpg').write_bytes(b'test')
        with db.db() as conn:
            conn.execute('''INSERT INTO images VALUES (?,?,?,?,?,?,?,?,?,?)''',
                ('image-id',ident,'https://www.last.fm/music/Leo+Moracchioli/+images/123','https://lastfm.freetls.fastly.net/test','https://www.last.fm/music/leo+moracchioli/+images',str((image_dir/'test.jpg').relative_to(config.DATA_DIR)),'sha','image/jpeg',4,db.now()))
        imgurl=c.get('/api/v1/artists/'+ident+'/gallery',headers=headers).json()['items'][0]['url']
        assert c.get(imgurl).status_code==200
        assert c.get('/media/image-id?expires=1&sig=wrong').status_code==403
        assert c.get('/media/image-id?expires='+str(int(time.time())+86400)+'&sig=wrong').status_code==403
        assert c.put('/api/admin/config',headers=headers,json={'server_url':'http://192.168.1.38:8080','auto_collect':False,'max_images':20}).status_code==200
        assert c.get('/api/admin/status',headers=headers).json()['source_url']=='http://192.168.1.38:8080'
