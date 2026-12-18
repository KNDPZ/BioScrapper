import sqlite3
import threading
from fastapi.testclient import TestClient
from app import db,main,jobs,config


def admin_client(monkeypatch):
    monkeypatch.setattr(jobs.worker,'start',lambda:None)
    monkeypatch.setattr(jobs.worker,'close',lambda:None)
    client=TestClient(main.app)
    client.__enter__()
    resp=client.post('/api/login',json={'password':'test-admin-password-1234'})
    assert resp.status_code==200
    headers={'Authorization':'Bearer '+resp.json()['token']}
    return client,headers


def test_manual_priority_lifo_and_promoting_existing_auto(monkeypatch):
    client,headers=admin_client(monkeypatch)
    try:
        with db.db() as conn:
            a=db.upsert_artist(conn,'Automatic A',1)
            b=db.upsert_artist(conn,'Manual B',1)
            c=db.upsert_artist(conn,'Manual C',1)
            d=db.upsert_artist(conn,'Automatic D',1)
            ids={i:db.queue_job(conn,i,db.source_key(db.get_artist(conn,i))) for i in (a,b,c,d)}
        res=client.post('/api/admin/artists/'+b+'/collect',headers=headers)
        assert res.status_code==200
        assert res.json()['job_id']==ids[b]
        res=client.post('/api/admin/artists/'+c+'/collect',headers=headers)
        assert res.json()['job_id']==ids[c]
        q=client.get('/api/admin/queue?limit=10',headers=headers).json()
        assert q['total']==4 and q['manual_count']==2
        assert [x['artist_id'] for x in q['queued']]==[c,b,a,d]
        # A later manual click moves the already queued artist to the front.
        again=client.post('/api/admin/artists/'+b+'/collect',headers=headers)
        assert again.json()['job_id']==ids[b]
        q=client.get('/api/admin/queue',headers=headers).json()
        assert [x['artist_id'] for x in q['queued']]==[b,c,a,d]
        assert q['total']==4
        assert client.get('/api/admin/queue?limit=2&offset=2',headers=headers).json()['queued'][0]['artist_id']==a
        with db.db() as conn:
            # Worker selection must agree with the UI order.
            row=conn.execute("SELECT j.* FROM jobs j WHERE status='queued' ORDER BY "+db.QUEUE_ORDER+' LIMIT 1').fetchone()
            assert row['artist_id']==b
    finally:
        client.__exit__(None,None,None)


def test_running_work_not_interrupted(monkeypatch):
    client,headers=admin_client(monkeypatch)
    try:
        with db.db() as conn:
            a=db.upsert_artist(conn,'Currently Running',1)
            jid=db.queue_job(conn,a,db.source_key(db.get_artist(conn,a)))
            conn.execute("UPDATE jobs SET status='running',started_at=? WHERE id=?",(db.now(),jid))
        result=client.post(f'/api/admin/artists/{a}/collect',headers=headers).json()
        assert result['running'] is True and result['queued'] is False
        assert result['job_id']==jid
        q=client.get('/api/admin/queue',headers=headers).json()
        assert q['total']==0 and q['active']['artist_id']==a
    finally:client.__exit__(None,None,None)


def test_completed_list_with_matching_identity_and_saved_photos(monkeypatch,tmp_path):
    client,headers=admin_client(monkeypatch)
    try:
        with db.db() as conn:
            good=db.upsert_artist(conn,'Saved_photos 100%',10)
            only_done=db.upsert_artist(conn,'Job done',12)
            stale=db.upsert_artist(conn,'Stale images',15)
            current=db.get_artist(conn,good)
            conn.execute('''INSERT INTO images VALUES (?,?,?,?,?,?,?,?,?,?)''',(
                'foo',good,'https://example.com/p','https://example.com/i',db.source_key(current),
                'images/file.jpg','sha','image/jpeg',1,db.now()))
            job=db.queue_job(conn,only_done,db.source_key(db.get_artist(conn,only_done)))
            conn.execute("UPDATE jobs SET status='done',finished_at=? WHERE id=?",(db.now(),job))
            stale_job=db.queue_job(conn,stale,db.source_key(db.get_artist(conn,stale)))
            conn.execute("UPDATE jobs SET status='done',finished_at=? WHERE id=?",(db.now(),stale_job))
            conn.execute("UPDATE artists SET source_name='A newer identity' WHERE id=?",(stale,))
        data=client.get('/api/admin/completed',headers=headers).json()
        assert data['total']==2
        items={r['id']:r for r in data['items']}
        assert items[good]['image_count']==1
        assert items[good]['cover_url'] and '/media/foo?' in items[good]['cover_url']
        assert items[only_done]['cover_url'] is None
        assert items[only_done]['image_count']==0 and items[only_done]['last_collected_at']
        assert stale not in items
        assert client.get('/api/admin/completed').status_code==401
        exact=client.get('/api/admin/completed?query=100%25',headers=headers).json()
        assert exact['total']==1 and exact['items'][0]['id']==good
        underscore=client.get('/api/admin/completed?query=Saved_',headers=headers).json()
        assert underscore['total']==1
    finally:client.__exit__(None,None,None)


def test_database_upgrade_v011_keeps_jobs_and_password(tmp_path):
    creds=db.credentials()
    path=db.database_path()
    with db.db() as conn:
        conn.execute('DROP TABLE jobs')
        conn.execute('''CREATE TABLE jobs(
            id INTEGER PRIMARY KEY AUTOINCREMENT,artist_id TEXT NOT NULL,
            identity_source TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'queued',
            attempts INTEGER NOT NULL DEFAULT 0,error TEXT NOT NULL DEFAULT '',
            created_at INTEGER NOT NULL,started_at INTEGER,finished_at INTEGER)''')
        a=db.upsert_artist(conn,'Legacy artist',1)
        conn.execute('INSERT INTO jobs(artist_id,identity_source,status,created_at) VALUES (?,?,?,?)',
            (a,'legacy artist','queued',db.now()))
    db.init_db()
    with db.db() as conn:
        columns={r['name'] for r in conn.execute('PRAGMA table_info(jobs)')}
        assert 'queue_kind' in columns and 'priority_at' in columns
        job=conn.execute('SELECT * FROM jobs LIMIT 1').fetchone()
        assert job['queue_kind']=='auto' and job['priority_at']==0
        assert job['artist_id']==a
    assert db.credentials()==creds


def test_manual_still_processed_with_automatic_collection_disabled(monkeypatch):
    monkeypatch.setattr(config,'AUTO_DISCOVER',False)
    db.set_setting('auto_collect','0')
    finished=threading.Event()
    def fake_collect(artist):
        finished.set()
        return {'new_images':0}
    monkeypatch.setattr(jobs.provider,'collect_artist',fake_collect)
    monkeypatch.setattr(jobs.time,'sleep',lambda seconds:None)
    with db.db() as conn:
        aid=db.upsert_artist(conn,'Manual with auto disabled',1)
        jid=db.queue_job(conn,aid,db.source_key(db.get_artist(conn,aid)),manual=True)
    worker=jobs.Worker()
    worker.start()
    try:
        assert finished.wait(2), 'manual collection should run when auto_collect is off'
    finally:
        worker.close()
    with db.db() as conn:
        assert conn.execute('SELECT status FROM jobs WHERE id=?',(jid,)).fetchone()['status']=='done'
