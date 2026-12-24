import sqlite3
from .config import DB_PATH

def connect():
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    return c

def init_db():
    with connect() as c:
        c.executescript('''
        CREATE TABLE IF NOT EXISTS articles(
          pmid TEXT PRIMARY KEY, title TEXT, authors TEXT, journal TEXT, pubdate TEXT,
          doi TEXT, abstract TEXT, source TEXT, url TEXT, fetched_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS saved(
          pmid TEXT PRIMARY KEY, saved_at TEXT DEFAULT CURRENT_TIMESTAMP,
          notes TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS analyses(
          pmid TEXT PRIMARY KEY, summary TEXT, conclusion TEXT, design TEXT,
          strengths TEXT, limitations TEXT, verdict TEXT, analyzed_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS ideas(
          id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, question TEXT, rationale TEXT,
          method TEXT, gap TEXT, feasibility TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
        ''')
