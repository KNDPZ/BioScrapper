"""Persistent, identity-scoped Last.fm artist information bank.

Records never expire automatically. A failed section fetch never destroys older data.
The WASP reader API can queue missing data for background collection.
"""
from __future__ import annotations
import html
import json
import logging
import time
from urllib.parse import quote_plus
import httpx
from bs4 import BeautifulSoup
from . import config, db as store

LOG = logging.getLogger('bioscrapper.information')
SECTIONS = ('biography', 'popular_tracks', 'tags', 'similar_artists')
API_URL = 'https://ws.audioscrobbler.com/2.0/'

class LastfmError(Exception):
    pass

class RateLimited(LastfmError):
    pass


def configured():
    return bool(config.LASTFM_API_KEY.strip())


def artist_page(name):
    return 'https://www.last.fm/music/' + quote_plus(name, safe='')


def information_for(artist):
    """Return only information matching the artist's CURRENT verified identity."""
    key = store.source_key(artist)
    with store.db() as conn:
        rows = conn.execute("""SELECT section, data, source_url, fetched_at FROM artist_information
            WHERE artist_id=? AND identity_source=?""", (artist['id'], key)).fetchall()
    entries = {r['section']: {'data': json.loads(r['data']), 'source_url': r['source_url'],
                               'fetched_at': r['fetched_at']} for r in rows}
    return {
        'artist_id': artist['id'], 'artist_name': artist['name'],
        'verified_provider_name': artist['source_name'], 'identity_status': artist['identity_status'],
        'configured': configured(), 'sections': entries,
        'missing': [section for section in SECTIONS if section not in entries],
        'complete': all(section in entries for section in SECTIONS),
        'manual_biography': artist['bio'], 'manual_biography_source': artist['bio_source'],
        'source': 'Last.fm', 'permanent_storage': True,
    }


def _clean_bio(value):
    text = BeautifulSoup(html.unescape(str(value or '')), 'html.parser').get_text(' ', strip=True)
    # Remove the Last.fm boilerplate and preserve source URL separately.
    if text.endswith('Read more on Last.fm'):
        text = text[:-len('Read more on Last.fm')].strip()
    return text[:16000]


def _num(value):
    try: return int(value)
    except (TypeError, ValueError): return 0


def _items(value):
    if isinstance(value, list): return value
    if isinstance(value, dict): return [value]
    return []


class LastfmClient:
    def __init__(self, client=None, interval=None):
        self.client = client or httpx.Client(timeout=config.SOURCE_TIMEOUT, follow_redirects=False)
        self.owned = client is None
        self.interval = config.SOURCE_REQUEST_INTERVAL if interval is None else interval
        self.last_request = 0.0

    def close(self):
        if self.owned: self.client.close()

    def fetch(self, method, artist_name, **params):
        if not configured(): raise LastfmError('LASTFM_API_KEY is not configured')
        interval_left = self.interval - (time.monotonic() - self.last_request)
        if interval_left > 0: time.sleep(interval_left)
        self.last_request = time.monotonic()
        query = {'method': method, 'artist': artist_name, 'api_key': config.LASTFM_API_KEY,
                 'format': 'json', 'autocorrect': '0', **params}
        try:
            response = self.client.get(API_URL, params=query,
                headers={'Accept': 'application/json', 'User-Agent': 'BioScrapper/0.1.4 (artist information bank)'},
                follow_redirects=False)
        except httpx.HTTPError as exc:
            raise LastfmError('Last.fm connection failed') from exc
        if response.status_code in (429, 503): raise RateLimited('Last.fm temporarily rate limited or unavailable')
        if response.status_code != 200: raise LastfmError('Last.fm returned HTTP ' + str(response.status_code))
        if len(response.content) > 2_000_000: raise LastfmError('Last.fm response exceeds size limit')
        try: data = response.json()
        except ValueError as exc: raise LastfmError('Last.fm returned invalid JSON') from exc
        if not isinstance(data, dict): raise LastfmError('Last.fm response is not an object')
        if 'error' in data:
            error = str(data.get('error'))
            detail = 'Last.fm error ' + error + ': ' + str(data.get('message', 'Unknown error'))[:150]
            if error == '29': raise RateLimited(detail)
            raise LastfmError(detail)
        return data


def parse_section(section, payload, name):
    base = artist_page(name)
    if section == 'biography':
        row = payload.get('artist', {})
        if not isinstance(row, dict): raise LastfmError('Missing artist information')
        biography = row.get('bio', {}) or {}
        stats = row.get('stats', {}) or {}
        return {'summary': _clean_bio(biography.get('summary', '')),
                'content': _clean_bio(biography.get('content', '')),
                'name': str(row.get('name', name))[:200],
                'mbid': str(row.get('mbid', ''))[:60],
                'listeners': _num(stats.get('listeners')), 'playcount': _num(stats.get('playcount')),
                'url': str(row.get('url') or base)[:900]}
    if section == 'popular_tracks':
        raw = payload.get('toptracks', {}).get('track', [])
        return [{'rank': i + 1, 'name': str(x.get('name', ''))[:300],
                 'playcount': _num(x.get('playcount')), 'listeners': _num(x.get('listeners')),
                 'url': str(x.get('url', ''))[:900]}
                for i, x in enumerate(_items(raw)[:100]) if isinstance(x, dict) and x.get('name')]
    if section == 'tags':
        raw = payload.get('toptags', {}).get('tag', [])
        return [{'name': str(x.get('name', ''))[:120], 'count': _num(x.get('count')),
                 'url': str(x.get('url', ''))[:900]}
                for x in _items(raw)[:75] if isinstance(x, dict) and x.get('name')]
    if section == 'similar_artists':
        raw = payload.get('similarartists', {}).get('artist', [])
        return [{'name': str(x.get('name', ''))[:200], 'mbid': str(x.get('mbid', ''))[:60],
                 'match': float(x.get('match') or 0), 'url': str(x.get('url', ''))[:900]}
                for x in _items(raw)[:40] if isinstance(x, dict) and x.get('name')]
    raise ValueError('Unknown artist information section')


METHODS = {'biography': 'artist.getInfo', 'popular_tracks': 'artist.getTopTracks',
           'tags': 'artist.getTopTags', 'similar_artists': 'artist.getSimilar'}


def collect_information(artist, *, force=False, client=None):
    """Fetch missing sections only (unless force), commit one section at a time.

    A metadata error does not remove any earlier data. Can run independently of images.
    """
    if not configured(): return {'status': 'not_configured', 'saved': [], 'errors': {}}
    identity = store.source_key(artist)
    existing = information_for(artist)['sections']
    missing = [key for key in SECTIONS if force or key not in existing]
    if not missing: return {'status': 'cached', 'saved': [], 'errors': {}}
    own = client is None
    client = client or LastfmClient()
    saved = []
    errors = {}
    retry_after = 0
    try:
        for section in missing:
            with store.db() as conn:
                current = store.get_artist(conn, artist['id'])
                if not current or store.source_key(current) != identity:
                    raise LastfmError('Artist identity changed while collecting metadata')
            try:
                params = {'limit': 100} if section == 'popular_tracks' else ({'limit': 40} if section == 'similar_artists' else {})
                response = client.fetch(METHODS[section], artist['source_name'], **params)
                parsed = parse_section(section, response, artist['source_name'])
                source_url = artist_page(artist['source_name']) + {
                    'biography': '', 'popular_tracks': '/+tracks', 'tags': '/+tags',
                    'similar_artists': '/+similar'}[section]
                with store.db() as conn:
                    current = store.get_artist(conn, artist['id'])
                    if not current or store.source_key(current) != identity:
                        raise LastfmError('Artist identity changed while collecting metadata')
                    conn.execute("""INSERT INTO artist_information (artist_id, identity_source, section, data, source_url, fetched_at)
                        VALUES (?,?,?,?,?,?) ON CONFLICT(artist_id,identity_source,section)
                        DO UPDATE SET data=excluded.data,source_url=excluded.source_url,fetched_at=excluded.fetched_at""",
                        (artist['id'], identity, section, json.dumps(parsed, ensure_ascii=False), source_url, store.now()))
                saved.append(section)
            except RateLimited as exc:
                errors[section] = str(exc)[:250]
                retry_after = 1800
                LOG.warning('Last.fm paused for rate limit while collecting %s', artist['name'])
                break
            except (LastfmError, httpx.HTTPError, ValueError, TypeError, AttributeError) as exc:
                # Do not drop any saved content if Last.fm is temporarily unavailable.
                errors[section] = str(exc)[:250]
                LOG.warning('Last.fm %s for %s: %s', section, artist['name'], str(exc)[:200])
        return {'status': 'partial' if errors else 'collected', 'saved': saved, 'errors': errors, 'retry_after': retry_after}
    finally:
        if own: client.close()
