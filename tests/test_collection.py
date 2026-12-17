import hashlib
from app import db,provider,config

class SampleProvider:
    def __init__(self):self.count=0
    def list_first(self,url,limit):
        return [{'page':f'https://www.last.fm/music/Leo+Moracchioli/+images/{i:03d}'} for i in range(min(limit,3))]
    def get_photo(self,page):return 'https://lastfm.freetls.fastly.net/i/u/sample.webp'
    def download(self,url,path,maxbytes):
        data=b'RIFFmock-test-image';path.write_bytes(data);self.count+=1
        return {'sha256':hashlib.sha256(data).hexdigest(),'bytes':len(data),'mime':'image/webp','extension':'.webp'}

def test_collector_idempotent_and_identity_aware():
    with db.db() as conn:
        aid=db.upsert_artist(conn,'Leo',200)
        conn.execute("UPDATE artists SET source_name='Leo Moracchioli' WHERE id=?",(aid,))
        artist=db.get_artist(conn,aid)
    p=SampleProvider()
    r=provider.collect_artist(artist,p)
    assert r['new_images']==3
    assert p.count==3
    assert provider.collect_artist(artist,p)['new_images']==0
    assert p.count==3
    with db.db() as conn:
        assert conn.execute('SELECT COUNT(*) FROM images').fetchone()[0]==3
        assert db.image_counts(conn)['bytes']==len(b'RIFFmock-test-image')
        conn.execute("UPDATE artists SET source_name='Leo Korean' WHERE id=?",(aid,))
        new=db.get_artist(conn,aid)
        assert new['name']=='Leo'
        assert store_image_count(conn,aid,db.source_key(new))==0

def store_image_count(conn,aid,key):
    return conn.execute('SELECT COUNT(*) FROM images WHERE artist_id=? AND identity_source=?',(aid,key)).fetchone()[0]
