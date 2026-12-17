import io
from pathlib import Path
import pytest
from PIL import Image
from app import provider,config,db

GALLERY='https://www.last.fm/music/Hatsune+Miku/+images'
PAGE=GALLERY+'/abc123'
IMG='https://lastfm.freetls.fastly.net/i/u/abc123.webp'

def test_gallery_url_and_gallery_parser():
    html='''<h1 class="header-new-title">Hatsune Miku</h1><a class="image-list-item" href="/music/Hatsune+Miku/+images/abc123"><img src="https://lastfm.freetls.fastly.net/i/u/abc.webp"></a><ul class="pagination-list"><li><a href="?page=3">3</a></li></ul>'''
    records,pages=provider.gallery_entries(html,GALLERY)
    assert pages==3 and len(records)==1
    assert records[0]['page']==PAGE
    assert records[0]['thumb'].startswith('https://lastfm.freetls.fastly.net/')
    assert provider.gallery_url('Hatsune Miku')==GALLERY
    assert provider.is_gallery_url(provider.gallery_url('AC/DC'))
    assert provider.is_gallery_url('https://www.last.fm/es/music/Yung+Lean/+images')


def test_photo_parser_and_urls():
    assert provider.photo_url('<img class="js-gallery-image" src="'+IMG+'">')==IMG
    assert provider.photo_url('<meta property="og:image" content="'+IMG+'">')==IMG
    assert not provider.is_gallery_url('http://127.0.0.1/foo')
    assert not provider.image_host_allowed('http://169.254.169.254/latest/meta-data')
    assert not provider.image_host_allowed('https://evil.example/img.jpg')
    assert not provider.is_gallery_url('https://www.last.fm/music/X/+images/../../admin')


def test_first_fifty_enforced():
    p=provider.Provider(client=object(),interval=0)
    # A dozen fake pages, collector stops once 50 items are found.
    seen=[]
    def page(url):
        seen.append(url)
        no=int(url.split('page=')[-1]) if 'page=' in url else 1
        html=''.join(f'<a class="image-list-item" href="/music/X/+images/{no:02d}{i:03d}"><img src="{IMG}"></a>' for i in range(30))
        return html+'<ul class="pagination-list"><a href="?page=5">5</a></ul>'
    p.request_page=page
    vals=p.list_first(provider.gallery_url('X'),50)
    assert len(vals)==50 and len(seen)==2


def test_image_format_validation_and_bytes(tmp_path):
    src=io.BytesIO();Image.new('RGB',(25,25),(35,180,100)).save(src,format='WEBP')
    payload=src.getvalue()
    import httpx
    class Fake:
        def stream(self,*a,**kw):
            import contextlib
            return contextlib.nullcontext(httpx.Response(200,headers={'content-type':'image/webp'},content=payload))
    p=provider.Provider(client=Fake(),interval=0)
    path=tmp_path/'test-file'
    m=p.download(IMG,path,2_000_000)
    assert m['mime']=='image/webp' and m['bytes']==len(payload) and m['extension']=='.webp'


def test_invalid_source_blocked():
    with pytest.raises(provider.ProviderError):
        provider.collect_artist({'id':'x','source_url':'https://evil.example/img','source_name':'Leo'})

def test_image_redirect_only_to_allowed_host(tmp_path):
    import contextlib,httpx
    src=io.BytesIO();Image.new('RGB',(20,20)).save(src,format='JPEG')
    content=src.getvalue()
    class Fake:
        def __init__(self,redirect):self.calls=0;self.redirect=redirect
        def stream(self,*a,**kw):
            self.calls+=1
            if self.calls==1:
                return contextlib.nullcontext(httpx.Response(302,headers={'location':self.redirect}))
            return contextlib.nullcontext(httpx.Response(200,headers={'content-type':'image/jpeg'},content=content))
    valid='https://lastfm-img2.akamaized.net/i/u/full.jpg'
    p=provider.Provider(client=Fake(valid),interval=0)
    assert p.download(IMG,tmp_path/'redirect.jpg',100000)['mime']=='image/jpeg'
    assert p.client.calls==2
    bad=provider.Provider(client=Fake('https://private-host.example/internal'),interval=0)
    with pytest.raises(provider.AccessDenied):bad.download(IMG,tmp_path/'blocked',100000)
    assert bad.client.calls==1


def test_image_size_cap(tmp_path):
    import contextlib,httpx
    src=io.BytesIO();Image.new('RGB',(20,20)).save(src,format='PNG')
    class Fake:
        def stream(self,*a,**kw):return contextlib.nullcontext(httpx.Response(200,headers={'content-type':'image/png'},content=src.getvalue()))
    p=provider.Provider(client=Fake(),interval=0)
    with pytest.raises(provider.ProviderError,match='too large'):p.download(IMG,tmp_path/'large',5)


def test_robots_block_prevents_page_fetch():
    class Fake:
        def __init__(self):self.calls=[]
        def get(self,url,**kw):
            import httpx
            self.calls.append(url)
            if url.endswith('/robots.txt'):
                return httpx.Response(200,text='User-agent: *\nDisallow: /music/\n')
            return httpx.Response(200,text='<html></html>')
    client=Fake();p=provider.Provider(client=client,interval=0)
    with pytest.raises(provider.AccessDenied):p.request_page(GALLERY)
    assert len(client.calls)==1
