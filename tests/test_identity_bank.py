"""v0.1.8: identity split, catalogue caching, safe fallback and WASP compatibility."""
import json
import httpx
from fastapi.testclient import TestClient
import pytest
from app import db, identity_bank as bank, information, jobs, main

BRITISH='b1cfbd77-bda6-4de8-a344-eb2f26c4f1ef'
FILIPINO='e77c1703-a46d-4a82-8f33-6cbb81a5c766'


def kyla_setup():
    with db.db() as conn:artist_id=db.upsert_artist(conn,'Kyla',281)
    british=bank.create_identity(artist_id,label='Kyla',disambiguation='British UK funky singer',musicbrainz_id=BRITISH,deezer_artist_id='327365')
    filipino=bank.create_identity(artist_id,label='Kyla',disambiguation='Filipino R&B singer',musicbrainz_id=FILIPINO)
    return artist_id,british,filipino


class FakeClient:
    def recordings(self,mbid):
        title='Do You Mind (Remix)' if mbid==BRITISH else 'Because of You'
        isrc='EEHU32600841' if mbid==BRITISH else 'PHABC1234567'
        return [{'id':'a91a7a42-b4aa-46e9-b5f9-26e0bb7ac591' if mbid==BRITISH else 'a1234567-b4aa-46e9-b5f9-26e0bb7ac591',
            'title':title,'isrcs':[isrc],'artist-credit':[{'artist':{'id':mbid,'name':'Kyla'}}]}]
    def deezer_top(self,artist_id,limit=100):
        return {'data':[{'id':3997559611,'title':'Do You Mind (Remix)','artist':{'id':327365},
            'contributors':[{'id':327365}], 'album':{'title':'Do You Mind (Remix)'},'isrc':'EEHU32600841','duration':209}]}
    def musicbrainz_artist(self,mbid):
        return {'id':mbid,'name':'Kyla','country':'GB','disambiguation':'UK funky singer','tags':[{'name':'uk funky','count':5}],
                'relations':[{'url':{'resource':'https://en.wikipedia.org/wiki/Kyla_Reid'}},
                             {'url':{'resource':'https://www.wikidata.org/wiki/Q1234567'}}]}
    def wikipedia_extract(self,title):
        return {'query':{'pages':{'1':{'extract':'Kyla Reid is a British UK funky singer.'}}}}
    def wikidata_entity(self,qid):
        return {'entities':{qid:{'descriptions':{'en':{'value':'British singer and songwriter'}}}}}
    def deezer_related(self,id):
        return {'data':[{'id':7654,'name':'Other UK artist'}]}


def test_separate_same_name_identifiers_and_permanent_catalogue():
    artist_id,uk,ph=kyla_setup()
    assert uk['label']==ph['label']=='Kyla'
    assert len(bank.list_identities(artist_id))==2
    fake=FakeClient()
    result=bank.collect_identity(uk,client=fake)
    assert result['catalogue']['new_or_updated']==2
    assert set(result['information']['saved'])=={'tags','facts','biography','popular_tracks','similar_artists'}
    bank.collect_catalogue(ph,client=fake)
    db.init_db()
    uk_info=bank.information_for(uk['id'])
    ph_info=bank.information_for(ph['id'])
    assert uk_info['recording_count']==2
    assert ph_info['recording_count']==1
    assert uk_info['sections']['biography']['data']['content'].startswith('Kyla Reid')
    with db.db() as conn:
        legacy=db.get_artist(conn,artist_id)
        assert legacy['name']=='Kyla' and legacy['wasp_count']==281


def test_embedded_ids_verification_and_ambiguous_suggestions():
    artist_id,uk,ph=kyla_setup()
    fake=FakeClient()
    bank.collect_catalogue(uk,client=fake)
    bank.collect_catalogue(ph,client=fake)
    sample={'title':'Do You Mind (Remix)','artist':'Kyla','isrc':'EEHU32600841',
        'album':'Do You Mind (Remix)','deezer_track_id':'3997559611'}
    # A matching title + ISRC is strong evidence, but never provider-ID verification on its own.
    match=bank.match_recording(artist_id,{**sample,'deezer_track_id':''})
    assert match['status']=='suggested' and match['identity_id'] is None
    match=bank.match_recording(artist_id,sample)
    assert match['status']=='verified' and match['identity_id']==uk['id']
    match=bank.match_recording(artist_id,{**sample,'deezer_track_id':'','musicbrainz_artist_ids':[BRITISH]})
    assert match['status']=='verified' and match['identity_id']==uk['id']
    match=bank.match_recording(artist_id,{'title':'Because of You','musicbrainz_artist_ids':[FILIPINO]})
    assert match['status']=='verified' and match['identity_id']==ph['id']
    assert bank.match_recording(artist_id,{'artist':'Kyla','genre':'UK funky','similar_artists':['Artist Z']})['status']=='unresolved'


def test_reviewed_assignment_survives_later_wrong_guess():
    aid,uk,ph=kyla_setup()
    first=bank.match_recording(aid,{'title':'Something'})
    bank.save_match(aid,'wasp-track-33',{'title':'Something'},first)
    assert bank.approve_match(aid,'wasp-track-33',uk['id'])['status']=='approved'
    bank.save_match(aid,'wasp-track-33',{'title':'Because of You'},bank.match_recording(aid,{'title':'Because of You'}))
    assert bank.saved_match(aid,'wasp-track-33')['identity_id']==uk['id']
    assert bank.saved_match(aid,'wasp-track-33')['status']=='approved'
    with pytest.raises(ValueError,match='different WASP name group'):
        with db.db() as conn:other=db.upsert_artist(conn,'Leo',1)
        bank.save_match(other,'wasp-track-44',{},first)  # unrelated key is legal
        bank.save_match(other,'wasp-track-33',{},first)


def test_provider_errors_never_destroy_successful_cache():
    aid,uk,ph=kyla_setup()
    bank.collect_identity(uk,client=FakeClient())
    class Down:
        def recordings(self,mbid):raise bank.ProviderUnavailable('Offline')
        def musicbrainz_artist(self,mbid):raise bank.ProviderUnavailable('Offline')
        def deezer_top(self,artist_id,limit=100):raise bank.ProviderUnavailable('Offline')
        def deezer_related(self,artist_id):raise bank.ProviderUnavailable('Offline')
    failed=bank.collect_identity(uk,client=Down())
    assert failed['catalogue']['errors'] and failed['information']['errors']
    info=bank.information_for(uk['id'])
    assert info['recording_count']==2 and info['sections']['tags']['data'][0]['name']=='uk funky'
    # Multiple verified identities -> do NOT attach Wikipedia/Last.fm information from one Kyla to another.
    with db.db() as conn:legacy=db.get_artist(conn,aid)
    assert bank.fallback_for_artist(legacy,['biography'])=={}


def test_api_authorization_and_manual_priority(monkeypatch):
    monkeypatch.setattr(jobs.worker,'start',lambda:None)
    monkeypatch.setattr(jobs.worker,'close',lambda:None)
    with TestClient(main.app) as c:
        aid,uk,ph=kyla_setup()
        assert c.get(f'/api/v1/artists/{aid}/identities').status_code==401
        assert c.post(f'/api/admin/artists/{aid}/identities',json={'label':'Kyla','musicbrainz_id':BRITISH}).status_code==401
        auth='Bearer '+c.post('/api/login',json={'password':'test-admin-password-1234'}).json()['token']
        admin={'Authorization':auth}
        read={'X-API-Key':db.credentials()['api_key']}
        with db.db() as conn:
            other=db.upsert_artist(conn,'Automatic Work',1)
            db.queue_job(conn,other,store_key(conn,other))
        result=c.post('/api/admin/identities/'+uk['id']+'/collect',headers=admin)
        assert result.status_code==200
        queue=c.get('/api/admin/queue',headers=admin).json()
        assert queue['queued'][0]['job_type']=='identity'
        assert queue['queued'][0]['identity_id']==uk['id']
        first=c.get(f'/api/v1/artists/{aid}/identities',headers=read).json()
        assert len(first['items'])==2
        unknown=c.post(f'/api/v1/artists/{aid}/resolve',headers=read,json={'title':'No data'}).json()
        assert unknown['status']=='unresolved'
        saved=c.post(f'/api/admin/artists/{aid}/matches',headers=admin,json={'title':'No data','track_key':'track-1'})
        assert saved.status_code==200
        assert c.post(f'/api/admin/artists/{aid}/matches/approve',headers=admin,json={'track_key':'track-1','identity_id':uk['id']}).json()['status']=='approved'
        readout=c.get(f'/api/v1/artists/{aid}/track-identity',headers=read,params={'track_key':'track-1'}).json()
        assert readout['match']['identity_id']==uk['id']
        assert c.post(f'/api/v1/artists/{aid}/resolve',headers=read,json={'title':'different','track_key':'track-1'}).json()['status']=='approved'


def store_key(conn,artist_id):
    return db.source_key(db.get_artist(conn,artist_id))


def test_safe_endpoint_host_and_lookup_result_shapes():
    seen=[]
    def fake(request):
        seen.append(str(request.url))
        assert request.url.scheme=='https' and request.url.host in ('musicbrainz.org','api.deezer.com','en.wikipedia.org')
        if request.url.path.endswith('/track/3997559611'):
            return httpx.Response(200,json={'id':3997559611,'title':'Do You Mind (Remix)','isrc':'EEHU32600841',
                'artist':{'id':327365,'name':'Kyla'},'contributors':[{'id':213,'name':'DJ Paleface'}]})
        return httpx.Response(200,json={'artists':[]})
    client=bank.CatalogueClient(transport=httpx.MockTransport(fake))
    try:
        assert client.deezer_track('3997559611')['artist']['name']=='Kyla'
        assert client.search_artist('Kyla')['artists']==[]
        for bad in ['https://evil.test/music','../artist/1234','//attacker.test']:
            with pytest.raises(ValueError):client.get_json('deezer',bad)
    finally:client.close()
    assert seen and all('https://' in x for x in seen)


def test_lastfm_primary_for_explicitly_verified_identity_and_fallback(monkeypatch):
    aid,uk,ph=kyla_setup()
    with db.db() as conn:
        conn.execute("UPDATE artist_identities SET lastfm_name='Kyla' WHERE id=?",(uk['id'],))
    uk=bank.get_identity(uk['id'])
    class VerifiedHtml:
        def fetch(self,section,name):
            if section=='biography':return ['<html><main><div class="wiki-content">Kyla Reid is a British singer.</div></main></html>']
            if section=='popular_tracks':return ['<main><div class="chartlist-row"><div class="chartlist-name"><a href="/music/Kyla/_/Do+You+Mind">Do You Mind</a></div></div></main>']
            if section=='tags':return ['<main><a href="/tag/uk-funky">uk-funky</a></main>']
            return ['<main></main>']
    r=bank.identity_metadata(uk,client=FakeClient(),lastfm_client=VerifiedHtml())
    info=bank.information_for(uk['id'])
    assert info['sections']['biography']['source_url'].startswith('https://www.last.fm')
    assert info['sections']['tags']['source_url'].startswith('https://www.last.fm')
    assert info['sections']['similar_artists']['source_url'].startswith('https://www.deezer.com')
    assert info['sections']['popular_tracks']['source_url'].startswith('https://www.last.fm')
    # Later Last.fm outage must NOT let the fallback overwrite a good cached Last.fm biography.
    class Refuse:
        def fetch(self,*args):raise information.LastfmError('Provider offline')
    bank.identity_metadata(uk,client=FakeClient(),lastfm_client=Refuse())
    assert bank.information_for(uk['id'])['sections']['biography']['source_url'].startswith('https://www.last.fm')


def test_identity_search_or_track_lookup_needs_admin_and_is_never_auto_merge(monkeypatch):
    monkeypatch.setattr(jobs.worker,'start',lambda:None)
    monkeypatch.setattr(jobs.worker,'close',lambda:None)
    class SimClient:
        def search_artist(self,name):return {'artists':[{'id':BRITISH,'name':'Kyla','disambiguation':'UK funky singer','score':80}]}
        def deezer_search_artist(self,name):return {'data':[{'id':327365,'name':'Kyla'}]}
        def deezer_track(self,id):return {'id':id,'title':'Do You Mind (Remix)','isrc':'EEHU32600841',
            'artist':{'id':327365,'name':'Kyla'},'contributors':[{'id':123,'name':'DJ Paleface'}]}
        def by_isrc(self,isrc):return {'recordings':[{'id':'5ab1b8ce-f393-46b9-a341-3f17cf14b8d7',
            'title':'Do You Mind (Remix)','artist-credit':[{'artist':{'id':BRITISH,'name':'Kyla'}}]}]}
        def close(self):pass
    monkeypatch.setattr(bank,'CatalogueClient',SimClient)
    with TestClient(main.app) as c:
        assert c.get('/api/admin/identity/search?name=Kyla').status_code==401
        auth={'Authorization':'Bearer '+c.post('/api/login',json={'password':'test-admin-password-1234'}).json()['token']}
        r=c.get('/api/admin/identity/search?name=Kyla',headers=auth).json()
        assert len(r['items'])==2 and not r['automatic_assignment']
        r=c.post('/api/admin/identity/lookup-track',json={'deezer_track_id':'3997559611','isrc':'EEHU32600841'},headers=auth).json()
        assert len(r['recordings'])==2
        assert r['recordings'][0]['artists'][0]['provider_artist_id']=='327365'
        assert r['recordings'][1]['artists'][0]['provider_artist_id']==BRITISH


def test_wasp_scan_streams_and_caches_track_evidence_without_modifying_playback(monkeypatch):
    from app import wasp
    import contextlib
    class FakeWasp:
        def __init__(self):self.revision='r1';self.broken=False;self.scans=0
        def get(self,url,**kwargs):
            if url.endswith('/api/version'):return httpx.Response(200,json={'version':'18.9.5c'})
            if url.endswith('/api/catalog-version'):return httpx.Response(200,json={'revision':self.revision})
            assert False,url
        def stream(self,method,url,**kwargs):
            self.scans+=1
            if self.broken:
                content=b'[invalid'
            elif self.revision=='r1':
                content=json.dumps([{'id':'wasp-10','title':'Do You Mind (Remix)','album':'Do You Mind (Remix)',
                    'artist':'Kyla','artists':['Kyla'],'duration':209},
                    {'id':'wasp-11','title':'Because of You','artist':'Kyla'}]).encode()
            else:
                content=json.dumps([{'id':'wasp-12','title':'Different Song','artist':'Kyla'}]).encode()
            return contextlib.nullcontext(httpx.Response(200,headers={'content-type':'application/json'},content=content))
    fake=FakeWasp()
    monkeypatch.setattr(wasp,'candidates',lambda:['http://host.docker.internal:8080'])
    first=wasp.scan_wasp(client=fake)
    assert first['ok'] and first['saved_track_evidence']==2
    with db.db() as conn:
        entries=conn.execute('SELECT * FROM wasp_track_evidence ORDER BY track_key').fetchall()
        assert len(entries)==2
        assert json.loads(entries[0]['metadata'])['title']=='Do You Mind (Remix)'
    assert wasp.scan_wasp(client=fake)['skipped'] and fake.scans==1
    fake.revision='r2';fake.broken=True
    bad=wasp.scan_wasp(client=fake)
    assert not bad['ok']
    with db.db() as conn:
        assert conn.execute('SELECT COUNT(*) FROM wasp_track_evidence').fetchone()[0]==2
    fake.broken=False
    assert wasp.scan_wasp(client=fake)['saved_track_evidence']==1
    with db.db() as conn:
        assert [x[0] for x in conn.execute('SELECT track_key FROM wasp_track_evidence')]==['wasp-12']
    assert not list((bank.config.DATA_DIR/'state').glob('wasp-evidence-*.sqlite'))


def test_saved_wasp_track_comparison_api(monkeypatch):
    from app import wasp
    monkeypatch.setattr(jobs.worker,'start',lambda:None)
    monkeypatch.setattr(jobs.worker,'close',lambda:None)
    with TestClient(main.app) as c:
        aid,uk,ph=kyla_setup()
        bank.collect_catalogue(uk,client=FakeClient())
        with db.db() as conn:
            conn.execute('INSERT INTO wasp_track_evidence VALUES(?,?,?,?,?,?,?)',
                ('track01','kyla','Do You Mind (Remix)','Do You Mind (Remix)',
                 json.dumps({'track_key':'track01','title':'Do You Mind (Remix)','album':'Do You Mind (Remix)'}),'rev',db.now()))
        assert c.get(f'/api/admin/artists/{aid}/wasp-tracks').status_code==401
        auth={'Authorization':'Bearer '+c.post('/api/login',json={'password':'test-admin-password-1234'}).json()['token']}
        data=c.get(f'/api/admin/artists/{aid}/wasp-tracks',headers=auth).json()
        assert data['total']==1 and data['items'][0]['match']['status']=='suggested'
        assert data['items'][0]['match']['identity_id'] is None
        store=c.post(f'/api/admin/artists/{aid}/matches',headers=auth,json=data['items'][0]['metadata'])
        assert store.status_code==200
        approved=c.post(f'/api/admin/artists/{aid}/matches/approve',headers=auth,json={
            'track_key':'track01','identity_id':uk['id']})
        assert approved.status_code==200
        assert c.get(f'/api/admin/artists/{aid}/wasp-tracks',headers=auth).json()['items'][0]['match']['status']=='approved'
        removed=c.delete(f'/api/admin/artists/{aid}/matches',headers=auth,params={'track_key':'track01'})
        assert removed.json()['deleted']
        assert c.get(f'/api/admin/artists/{aid}/wasp-tracks',headers=auth).json()['items'][0]['match']['status']=='suggested'
