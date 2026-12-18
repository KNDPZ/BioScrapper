"""Regression tests for the v0.1.3 searchable picture gallery."""
from fastapi.testclient import TestClient
from app import main, db, jobs, config


def test_scraped_gallery_has_search_and_clickable_cover(monkeypatch):
    monkeypatch.setattr(jobs.worker, 'start', lambda: None)
    monkeypatch.setattr(jobs.worker, 'close', lambda: None)
    with TestClient(main.app) as c:
        homepage = c.get('/')
        assert homepage.status_code == 200
        assert 'Scraped Artists' in homepage.text
        assert 'id="completedQuery"' in homepage.text
        assert 'type="search"' in homepage.text
        js = c.get('/static/main.js').text
        assert 'scraped-portrait' in js
        assert 'artist.cover_url' in js
        r = c.post('/api/login', json={'password': 'test-admin-password-1234'})
        headers = {'Authorization': 'Bearer '+r.json()['token']}
        with db.db() as conn:
            a = db.upsert_artist(conn, 'Example Scraped Artist', 10)
            b = db.upsert_artist(conn, 'Uncollected artist', 6)
            row = db.get_artist(conn, a)
            pic = config.DATA_DIR/'images'/a/'01.jpg'
            pic.parent.mkdir(parents=True)
            pic.write_bytes(b'fake thumbnail bytes')
            conn.execute('INSERT INTO images VALUES (?,?,?,?,?,?,?,?,?,?)', (
                'thumb-001', a, 'https://example.com/gallery', 'https://example.com/picture',
                db.source_key(row), str(pic.relative_to(config.DATA_DIR)),
                'sha', 'image/jpeg', pic.stat().st_size, db.now()
            ))
        listing = c.get('/api/admin/completed?query=eXample%20sCRAPED', headers=headers)
        assert listing.status_code == 200
        data = listing.json()
        assert data['total'] == 1
        artist = data['items'][0]
        assert artist['id'] == a and artist['cover_url']
        assert c.get(artist['cover_url']).status_code == 200
        assert c.get('/api/admin/completed?query=Uncollected', headers=headers).json()['total'] == 0
        # Public consumers never receive a list of administrator-only completed artists.
        assert c.get('/api/admin/completed').status_code == 401
