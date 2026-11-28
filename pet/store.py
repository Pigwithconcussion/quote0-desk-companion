import sqlite3
from .core import ROOT


def connect(path=ROOT / 'runtime' / 'pet.sqlite3'):
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=30)
    db.row_factory = sqlite3.Row
    db.executescript('''
        CREATE TABLE IF NOT EXISTS messages (
          id INTEGER PRIMARY KEY, text TEXT NOT NULL, scene TEXT NOT NULL,
          signature TEXT NOT NULL, starts REAL NOT NULL, ends REAL NOT NULL,
          state TEXT NOT NULL DEFAULT 'pending');
        CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
    ''')
    return db


def get(db, key, default=''):
    row = db.execute('SELECT value FROM meta WHERE key=?', (key,)).fetchone()
    return row[0] if row else default


def put(db, key, value):
    db.execute('INSERT OR REPLACE INTO meta VALUES (?,?)', (key, str(value)))


def enqueue(db, text, scene, signature, starts, ends):
    if ends <= starts:
        raise ValueError('结束时间必须晚于开始时间')
    with db:
        cursor = db.execute('INSERT INTO messages(text,scene,signature,starts,ends) VALUES (?,?,?,?,?)',
            (text, scene, signature, starts.timestamp(), ends.timestamp()))
    return cursor.lastrowid
