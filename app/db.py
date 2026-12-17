from __future__ import annotations
import contextlib
import hashlib
import hmac
import json
import os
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
 created_at INTEGER NOT NULL,started_at INTEGER,finished_at INTEGER);
CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status,id);
'''

def now():return int(time.time())

def database_path():return config.DATA_DIR / 'state' / 'bioscrapper.sqlite3'

@contextlib.contextmanager
def db():
    conn=sqlite3.connect(str(database_path()),timeout=30)
    conn.row_factory=sqlite3.Row
    conn.execute('PRAGMA busy_timeout=30000')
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

def queue_job(conn,artist_id,identity_source):
    exists=conn.execute("SELECT id FROM jobs WHERE artist_id=? AND identity_source=? AND status IN ('queued','running')",(artist_id,identity_source)).fetchone()
    if exists:return exists['id']
    conn.execute('INSERT INTO jobs(artist_id,identity_source,status,created_at) VALUES (?,?,?,?)',(artist_id,identity_source,'queued',now()))
    return conn.execute('SELECT last_insert_rowid()').fetchone()[0]

def auth_path():return config.DATA_DIR/'state'/'credentials.json'

def _hash_password(password,salt):return hashlib.pbkdf2_hmac('sha256',password.encode(),bytes.fromhex(salt),220_000).hex()

def init_auth():
    p=auth_path()
    if p.exists():return
    configured_pwd=os.environ.get('BIOSCRAPPER_ADMIN_PASSWORD')
    pwd=configured_pwd or secrets.token_urlsafe(18)
    salt=secrets.token_hex(16)
    data={'salt':salt,'password_hash':_hash_password(pwd,salt),'api_key':secrets.token_urlsafe(32),'signing_secret':secrets.token_hex(32)}
    fd=os.open(str(p),os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    with os.fdopen(fd,'w') as f:json.dump(data,f)
    if configured_pwd:
        print('BIOSCRAPPER FIRST START: Admin password was supplied through environment configuration.',flush=True)
    else:
        print('BIOSCRAPPER FIRST START: WebUI admin password = '+pwd,flush=True)
        print('Save this password now. Rotate it in Settings after first sign-in.',flush=True)

def credentials():return json.loads(auth_path().read_text())

def verify_password(pwd):
    c=credentials()
    return hmac.compare_digest(_hash_password(pwd,c['salt']),c['password_hash'])

def set_password(pwd):
    if len(pwd)<12:raise ValueError('Use at least 12 characters.')
    c=credentials();c['salt']=secrets.token_hex(16);c['password_hash']=_hash_password(pwd,c['salt'])
    temp=auth_path().with_suffix('.tmp');temp.write_text(json.dumps(c));os.chmod(temp,0o600);temp.replace(auth_path())

def valid_api_key(value):return hmac.compare_digest(str(value),credentials()['api_key'])

def get_artist(conn,artist_id):
    row=conn.execute('SELECT * FROM artists WHERE id=?',(artist_id,)).fetchone()
    return dict(row) if row else None

def image_counts(conn):
    r=conn.execute('SELECT COUNT(*) AS n FROM images').fetchone()
    used=conn.execute('SELECT COALESCE(SUM(size_bytes),0) FROM (SELECT MAX(size_bytes) AS size_bytes FROM images GROUP BY relative_path)').fetchone()[0]
    return {'n':r['n'],'bytes':used}
