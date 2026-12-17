import json
import pytest
import httpx
from app import wasp,db

def test_stream_split_tokens():
    rows=[{'id':i,'artist':f'Band {i}','title':'test,]\u2728'} for i in range(3000)]
    value=json.dumps(rows,ensure_ascii=False)
    chunks=[value[i:i+19] for i in range(0,len(value),19)]
    assert list(wasp.stream_json_items(chunks))==rows

@pytest.mark.parametrize('payload', ['{invalid}', '[{"artist": "Leo"}', '[] broken','[null]'])
def test_stream_reject_invalid(payload):
    with pytest.raises(wasp.WaspscanError):list(wasp.stream_json_items([payload]))

def test_artist_names():
    assert wasp.artist_names({'artists':['Leo','LEO','Slipknot']})==['Leo','Slipknot']
    assert wasp.artist_names({'artist':'AC/DC'})==['AC/DC']
    assert wasp.artist_names({'artist':'Various Artists'})==[]

class FakeHTTP:
    def __init__(self):self.n=0
    def get(self,url,**kwargs):
        if url.endswith('/api/version'):return httpx.Response(200,json={'version':'18.9.5c'})
        if url.endswith('/api/catalog-version'):return httpx.Response(200,json={'revision':'abc'})
        raise AssertionError('unexpected:'+url)
    def stream(self,method,url,**kwargs):
        self.n+=1
        content=json.dumps([{'id':'a','artists':['Leo','Slipknot']},{'id':'b','artist':'Leo'},{'id':'c','artist':'Hatsune Miku'}]).encode()
        import contextlib
        return contextlib.nullcontext(httpx.Response(200,headers={'content-type':'application/json'},content=content))

def test_revision_skips_second_full_download(monkeypatch):
    fake=FakeHTTP()
    monkeypatch.setattr(wasp,'candidates',lambda:['http://host.docker.internal:8080'])
    result=wasp.scan_wasp(client=fake)
    assert result['tracks']==3 and result['count']==3
    assert fake.n==1
    result=wasp.scan_wasp(client=fake)
    assert result['skipped'] and fake.n==1
    with db.db() as conn:
        found={row['name']:row['wasp_count'] for row in conn.execute('SELECT name,wasp_count FROM artists')}
        assert found=={'Leo':2,'Slipknot':1,'Hatsune Miku':1}
        assert conn.execute("SELECT COUNT(*) FROM jobs WHERE status='queued'").fetchone()[0]==3

def test_validate_server_requires_both_markers():
    class Fake:
        def get(self,url,**kwargs):
            return httpx.Response(200,json={'version':'18.9.5c'})
    assert wasp.validate_wasp(Fake(),'http://host.docker.internal:8080') is None

@pytest.mark.parametrize('url',['http://x:8080/api/tracks','file:///etc/passwd','http://u:p@host:8080','http://example.com:8080/#artists'])
def test_invalid_target(url):
    with pytest.raises((wasp.WaspscanError,ValueError)):wasp.normalize_server_url(url)
