"""No-network checks for durable artist metadata, reader API and queue interactions."""
from fastapi.testclient import TestClient
from app import config, db, information, jobs, main

class MockLastfm:
    def __init__(self, fail=None):self.calls=[];self.fail=fail
    def fetch(self, method, artist_name, **kwargs):
        self.calls.append((method, artist_name))
        if self.fail == method:raise information.LastfmError('Temporary provider outage')
        if method == 'artist.getInfo':
            return {'artist':{'name':artist_name,'mbid':'f4fdcb39','url':'https://www.last.fm/music/Miku',
                'bio':{'summary':'<p>Synthetic performer</p>','content':'<p>Synthetic performer</p>'},
                'stats':{'listeners':'500','playcount':'1000'}}}
        if method == 'artist.getTopTracks':
            return {'toptracks':{'track':[{'name':'Track Z','playcount':'12'},
                                          {'name':'Track A','playcount':'8'}]}}
        if method == 'artist.getTopTags':
            return {'toptags':{'tag':[{'name':'Vocaloid','count':'100'}]}}
        if method == 'artist.getSimilar':
            return {'similarartists':{'artist':[{'name':'Kagamine Rin','match':'0.88'}]}}
        raise AssertionError(method)


def test_persisted_sections_idempotent_and_manual_refresh(monkeypatch):
    monkeypatch.setattr(config,'LASTFM_API_KEY','mock-key')
    with db.db() as conn:
        ident=db.upsert_artist(conn,'Hatsune Miku',16)
        artist=db.get_artist(conn,ident)
    provider=MockLastfm()
    r=information.collect_information(artist,client=provider)
    assert r['status']=='collected' and len(r['saved'])==4
    assert len(provider.calls)==4
    assert information.collect_information(artist,client=provider)['status']=='cached'
    assert len(provider.calls)==4
    data=information.information_for(artist)
    assert data['complete'] and data['sections']['popular_tracks']['data'][0]['rank']==1
    assert data['sections']['popular_tracks']['data'][1]['name']=='Track A'
    assert data['sections']['biography']['data']['summary']=='Synthetic performer'
    assert data['sections']['tags']['data'][0]['name']=='Vocaloid'
    assert data['sections']['similar_artists']['data'][0]['name']=='Kagamine Rin'
    # Database re-initialization/upgrades do not clear the bank.
    db.init_db()
    assert information.information_for(artist)['complete']
    with db.db() as conn:
        conn.execute("UPDATE artists SET source_name='Different Miku' WHERE id=?",(ident,))
        different=db.get_artist(conn,ident)
    assert not information.information_for(different)['sections']
    with db.db() as conn:
        conn.execute("UPDATE artists SET source_name='Hatsune Miku' WHERE id=?",(ident,))
    assert information.information_for(artist)['complete']
    provider.fail='artist.getTopTracks'
    result=information.collect_information(artist,force=True,client=provider)
    assert result['status']=='partial' and 'popular_tracks' in result['errors']
    assert information.information_for(artist)['sections']['popular_tracks']['data'][0]['name']=='Track Z'


def test_reader_cache_on_demand_queue_manual_and_delete(monkeypatch):
    monkeypatch.setattr(config,'LASTFM_API_KEY','mock-key')
    monkeypatch.setattr(jobs.worker,'start',lambda:None)
    monkeypatch.setattr(jobs.worker,'close',lambda:None)
    with TestClient(main.app) as c:
        bearer='Bearer '+c.post('/api/login',json={'password':'test-admin-password-1234'}).json()['token']
        admin={'Authorization':bearer}
        reader={'X-API-Key':db.credentials()['api_key']}
        with db.db() as conn:
            auto=db.upsert_artist(conn,'Old automatic',1)
            aid=db.upsert_artist(conn,'Information requested',4)
            manual=db.upsert_artist(conn,'Latest manual',1)
            db.queue_job(conn,auto,db.source_key(db.get_artist(conn,auto)))
        route=f'/api/v1/artists/{aid}/information'
        assert c.get(route).status_code==401
        r=c.get(route,headers=reader).json()
        assert r['queued'] and r['missing']==list(information.SECTIONS)
        r2=c.get(route,headers=reader).json()
        with db.db() as conn:
            assert conn.execute("SELECT COUNT(*) FROM jobs WHERE artist_id=? AND status='queued'",(aid,)).fetchone()[0]==1
        c.post(f'/api/admin/artists/{manual}/collect',headers=admin)
        q=c.get('/api/admin/queue',headers=admin).json()
        assert [x['artist_id'] for x in q['queued']]==[manual,aid,auto]
        assert q['queued'][1]['job_type']=='information'
        assert c.get(route+'?enqueue=false',headers=admin).json()['queued']==False
        refreshed=c.post(f'/api/admin/artists/{aid}/information/refresh',headers=admin)
        assert refreshed.status_code==200
        q=c.get('/api/admin/queue',headers=admin).json()
        assert q['queued'][0]['artist_id']==aid and q['queued'][0]['force_metadata']==1
        with db.db() as conn:
            info=MockLastfm()
            information.collect_information(db.get_artist(conn,aid),client=info)
        assert c.get(route+'?enqueue=false',headers=reader).json()['complete']
        result=c.delete(f'/api/admin/artists/{aid}/information',headers=admin)
        assert result.status_code==200 and result.json()['deleted_sections']==4
        assert c.get(route+'?enqueue=false',headers=admin).json()['sections']=={}
        assert c.get('/health').json()['version']=='0.1.4'
