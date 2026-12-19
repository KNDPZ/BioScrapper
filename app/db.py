from __future__ import annotations
import contextlib
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import time
import uuid
from pathlib import Path
from . import config

SCHEMA = '''
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS artists(
 id TEXT PRIMARY KEY,name TEXT NOT NULL, name_key TEXT NOT NULL UNIQUE,
 source_name TEXT NOT NULL, source_url TEXT NOT NULL DEFAULT '',
 identity_status TEXT NOT NULL DEFAULT 'automatic',
 wasp_count INTEGER NOT NULL DEFAULT 0,
 bio TEXT NOT NULL DEFAULT '', bio_source TEXT NOT NULL DEFAULT '',
 created_at INTEGER NOT NULL, updated_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS images(
 id TEXT PRIMARY KEY,artist_id TEXT NOT NULL,source_page TEXT NOT NULL,
 source_image TEXT NOT NULL,identity_source TEXT NOT NULL,
 relative_path TEXT NOT NULL,sha256 TEXT NOT NULL,mime TEXT NOT NULL,
 size_bytes INTEGER NOT NULL,created_at INTEGER NOT NULL,
 UNIQUE(artist_id,source_page,identity_source));
CREATE INDEX IF NOT EXISTS idx_images_artist ON images(artist_id,identity_source);
CREATE TABLE IF NOT EXISTS jobs(
 id INTEGER PRIMARY KEY AUTOINCREMENT,artist_id TEXT NOT NULL,
 identity_source TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'queued',
 attempts INTEGER NOT NULL DEFAULT 0,error TEXT NOT NULL DEFAULT '',
 created_at INTEGER NOT NULL,started_at INTEGER,finished_at INTEGER,
 queue_kind TEXT NOT NULL DEFAULT 'auto',priority_at INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status,id);
CREATE INDEX IF NOT EXISTS idx_jobs_artist_identity_status ON jobs(artist_id,identity_source,status);
CREATE TABLE IF NOT EXISTS artist_information(
 artist_id TEXT NOT NULL, identity_source TEXT NOT NULL, section TEXT NOT NULL,
 data TEXT NOT NULL, source_url TEXT NOT NULL, fetched_at INTEGER NOT NULL,
 PRIMARY KEY (artist_id,identity_source,section));
-- Multiple real musicians may share one WASP display name. These identities
-- are independent of the legacy name-keyed artists table and its images.
CREATE TABLE IF NOT EXISTS artist_identities(
 id TEXT PRIMARY KEY, artist_id TEXT NOT NULL, label TEXT NOT NULL,
 disambiguation TEXT NOT NULL DEFAULT '', musicbrainz_id TEXT NOT NULL DEFAULT '',
 deezer_artist_id TEXT NOT NULL DEFAULT '', lastfm_name TEXT NOT NULL DEFAULT '',
 source_details TEXT NOT NULL DEFAULT '{}', created_at INTEGER NOT NULL, updated_at INTEGER NOT NULL);
CREATE UNIQUE INDEX IF NOT EXISTS idx_identity_mbid ON artist_identities(musicbrainz_id) WHERE musicbrainz_id<>'';
CREATE UNIQUE INDEX IF NOT EXISTS idx_identity_deezer ON artist_identities(deezer_artist_id) WHERE deezer_artist_id<>'';
CREATE INDEX IF NOT EXISTS idx_identity_parent ON artist_identities(artist_id);
CREATE TABLE IF NOT EXISTS identity_information(
 identity_id TEXT NOT NULL, section TEXT NOT NULL, data TEXT NOT NULL,
 source_url TEXT NOT NULL, fetched_at INTEGER NOT NULL,
 PRIMARY KEY (identity_id,section));
CREATE TABLE IF NOT EXISTS identity_recordings(
 identity_id TEXT NOT NULL, provider TEXT NOT NULL, recording_id TEXT NOT NULL,
 title TEXT NOT NULL, title_key TEXT NOT NULL, isrcs TEXT NOT NULL DEFAULT '[]',
 album TEXT NOT NULL DEFAULT '', barcode TEXT NOT NULL DEFAULT '',
 duration TEXT NOT NULL DEFAULT '', artist_ids TEXT NOT NULL DEFAULT '[]',
 collected_at INTEGER NOT NULL, PRIMARY KEY(identity_id,provider,recording_id));
CREATE INDEX IF NOT EXISTS idx_recording_identity_title ON identity_recordings(identity_id,title_key);
CREATE TABLE IF NOT EXISTS track_identity_matches(
 track_key TEXT PRIMARY KEY, artist_id TEXT NOT NULL,
 identity_id TEXT, status TEXT NOT NULL, evidence TEXT NOT NULL,
 track_metadata TEXT NOT NULL,updated_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS wasp_track_evidence(
 track_key TEXT NOT NULL, name_key TEXT NOT NULL, title TEXT NOT NULL, album TEXT NOT NULL,
 metadata TEXT NOT NULL, revision TEXT NOT NULL, updated_at INTEGER NOT NULL,
 PRIMARY KEY(track_key,name_key));
CREATE INDEX IF NOT EXISTS idx_wasp_evidence_artist ON wasp_track_evidence(name_key,track_key);


'''

def now():return int(time.time())

def database_path():return config.DATA_DIR / 'state' / 'bioscrapper.sqlite3'

@contextlib.contextmanager
def db():
    conn=sqlite3.connect(str(database_path()),timeout=30)
    conn.row_factory=sqlite3.Row
    conn.execute('PRAGMA busy_timeout=30000')
    conn.create_function('artist_source_key',1,lambda value:str(value or '').strip().casefold(),deterministic=True)
    conn.execute('PRAGMA foreign_keys=ON')
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

def init_db():
    (config.DATA_DIR / 'state').mkdir(parents=True,exist_ok=True)
    (config.DATA_DIR / 'images').mkdir(parents=True,exist_ok=True)
    (config.DATA_DIR / 'albums').mkdir(parents=True,exist_ok=True)
    with db() as conn:
        conn.executescript('PRAGMA journal_mode=WAL;'+SCHEMA)
        # Existing v0.1.1 volumes are migrated in place; no database recreation.
        columns={row['name'] for row in conn.execute('PRAGMA table_info(jobs)')}
        if 'queue_kind' not in columns:
            conn.execute("ALTER TABLE jobs ADD COLUMN queue_kind TEXT NOT NULL DEFAULT 'auto'")
        if 'priority_at' not in columns:
            conn.execute('ALTER TABLE jobs ADD COLUMN priority_at INTEGER NOT NULL DEFAULT 0')
        for column,definition in [('job_type', "TEXT NOT NULL DEFAULT 'full'"),
                                  ('force_metadata', 'INTEGER NOT NULL DEFAULT 0'),
                                  ('identity_id', "TEXT NOT NULL DEFAULT ''")]:
            if column not in columns: conn.execute(f'ALTER TABLE jobs ADD COLUMN {column} {definition}')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_jobs_artist_identity_status ON jobs(artist_id,identity_source,status)')
        for key,value in [('server_url',config.WASP_SERVER_URL),('catalogue_revision',''),('last_wasp_sync','0'),('last_wasp_error',''),('collection_error','')]:
            conn.execute('INSERT OR IGNORE INTO settings VALUES (?,?)',(key,value))
    init_auth()

def setting(key, default=''):
    with db() as conn:
        row=conn.execute('SELECT value FROM settings WHERE key=?',(key,)).fetchone()
        return row['value'] if row else default

def set_setting(key,value):
    with db() as conn:
        conn.execute('INSERT INTO settings(key,value) VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(key,str(value)))

def identity_key(value):return value.casefold().strip()

def upsert_artist(conn,name,count):
    name=' '.join(str(name).split())[:200]
    key=identity_key(name)
    if not key:return None
    stamp=now()
    row=conn.execute('SELECT id FROM artists WHERE name_key=?',(key,)).fetchone()
    if row:
        conn.execute('UPDATE artists SET wasp_count=?, updated_at=? WHERE id=?',(count,stamp,row['id']))
        return row['id']
    ident=str(uuid.uuid4())
    conn.execute('''INSERT INTO artists(id,name,name_key,source_name,created_at,updated_at,wasp_count) VALUES (?,?,?,?,?,?,?)''', (ident,name,key,name,stamp,stamp,count))
    return ident

def source_key(row):return (row['source_url'] or row['source_name']).strip().casefold()

def queue_job(conn,artist_id,identity_source,*,manual=False,job_type='full',force_metadata=False,on_demand=False,identity_id=''):
    """Deduplicate requests and keep newer manual work ahead of queued work."""
    if job_type not in ('full', 'information','identity'):raise ValueError('Invalid job type')
    if job_type=='identity' and not identity_id:raise ValueError('Identity job must name an identity')
    rows=conn.execute("SELECT id,status,job_type,force_metadata FROM jobs "
        "WHERE artist_id=? AND identity_source=? AND identity_id=? AND status IN ('queued','running') "
        "ORDER BY CASE WHEN status='queued' THEN 0 ELSE 1 END,id",
        (artist_id,identity_source,identity_id)).fetchall()
    existing=None
    for row in rows:
        if row['status']=='running' and force_metadata:continue
        if row['status']=='running' and job_type=='full' and row['job_type']=='information':continue
        existing=row
        break
    if existing:
        if existing['status']=='queued':
            new_type='identity' if job_type=='identity' else ('full' if job_type=='full' or existing['job_type']=='full' else 'information')
            if manual:
                conn.execute("UPDATE jobs SET queue_kind='manual',priority_at=?,job_type=?,force_metadata=? WHERE id=?",
                    (time.time_ns(),new_type,int(force_metadata or existing['force_metadata']),existing['id']))
            else:
                conn.execute('UPDATE jobs SET job_type=?,force_metadata=? WHERE id=?',
                    (new_type,int(force_metadata or existing['force_metadata']),existing['id']))
        return existing['id']
    kind='manual' if manual else ('on_demand' if on_demand else 'auto')
    conn.execute("INSERT INTO jobs(artist_id,identity_source,status,created_at,queue_kind,priority_at,job_type,force_metadata,identity_id) "
        "VALUES (?,?,?,?,?,?,?,?,?)",(artist_id,identity_source,'queued',now(),kind,
        time.time_ns() if kind!='auto' else 0,job_type,int(force_metadata),identity_id))
    return conn.execute('SELECT last_insert_rowid()').fetchone()[0]

QUEUE_ORDER="CASE WHEN j.queue_kind='manual' THEN 0 WHEN j.queue_kind='on_demand' THEN 1 ELSE 2 END, j.priority_at DESC, j.id ASC"

def has_manual_jobs():
    with db() as conn:
        return bool(conn.execute("SELECT 1 FROM jobs WHERE status='queued' AND queue_kind='manual' LIMIT 1").fetchone())

def has_priority_jobs():
    with db() as conn:
        return bool(conn.execute("SELECT 1 FROM jobs WHERE status='queued' AND queue_kind IN ('manual','on_demand') LIMIT 1").fetchone())

def auth_path():return config.DATA_DIR/'state'/'credentials.json'

def _hash_password(password,salt):return hashlib.pbkdf2_hmac('sha256',password.encode(),bytes.fromhex(salt),220_000).hex()

def init_auth():
    p=auth_path()
    if p.exists():return
    configured_pwd=os.environ.get('BIOSCRAPPER_ADMIN_PASSWORD')
    pwd=configured_pwd or secrets.token_urlsafe(18)
    salt=secrets.token_hex(16)
    data={'username':'admin','salt':salt,'password_hash':_hash_password(pwd,salt),'api_key':secrets.token_urlsafe(32),'signing_secret':secrets.token_hex(32)}
    fd=os.open(str(p),os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    with os.fdopen(fd,'w') as f:json.dump(data,f)
    if configured_pwd:
        print('BIOSCRAPPER FIRST START: Admin password was supplied through environment configuration.',flush=True)
    else:
        print('BIOSCRAPPER FIRST START: WebUI admin password = '+pwd,flush=True)
        print('Save this password now. Rotate it in Settings after first sign-in.',flush=True)

def credentials():return json.loads(auth_path().read_text())

def admin_username():
    # Legacy credentials from v0.1.5a contain no username field.
    return credentials().get('username','admin')

def verify_login(username,pwd):
    # Compare against username and password without providing account-enumeration details.
    c=credentials()
    return (hmac.compare_digest(str(username).strip().casefold(),str(c.get('username','admin')).casefold())
            & hmac.compare_digest(_hash_password(pwd,c['salt']),c['password_hash']))

def _save_credentials(data):
    temp=auth_path().with_suffix('.tmp')
    temp.write_text(json.dumps(data));os.chmod(temp,0o600);temp.replace(auth_path())

def set_username(username):
    username=str(username).strip()
    if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_.-]{2,31}',username):
        raise ValueError('Username must be 3–32 characters; start with a letter and use letters, numbers, _, . or -.')
    c=credentials()
    if username.casefold()==c.get('username','admin').casefold():return False
    c['username']=username
    _save_credentials(c)
    return True

def verify_password(pwd):
    c=credentials()
    return hmac.compare_digest(_hash_password(pwd,c['salt']),c['password_hash'])

def set_password(pwd):
    if len(pwd)<12:raise ValueError('Use at least 12 characters.')
    c=credentials();c['salt']=secrets.token_hex(16);c['password_hash']=_hash_password(pwd,c['salt'])
    _save_credentials(c)

def valid_api_key(value):return hmac.compare_digest(str(value),credentials()['api_key'])

def get_artist(conn,artist_id):
    row=conn.execute('SELECT * FROM artists WHERE id=?',(artist_id,)).fetchone()
    return dict(row) if row else None

def image_counts(conn):
    r=conn.execute('SELECT COUNT(*) AS n FROM images').fetchone()
    used=conn.execute('SELECT COALESCE(SUM(size_bytes),0) FROM (SELECT MAX(size_bytes) AS size_bytes FROM images GROUP BY relative_path)').fetchone()[0]
    return {'n':r['n'],'bytes':used}
