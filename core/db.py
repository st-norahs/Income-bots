import sqlite3, threading, time, os, json
import config

_lock = threading.RLock()
_conn = None

SCHEMA = """
CREATE TABLE IF NOT EXISTS orders(
  id TEXT PRIMARY KEY, product TEXT NOT NULL, email TEXT NOT NULL, amount_kobo INTEGER NOT NULL,
  currency TEXT NOT NULL, status TEXT NOT NULL, provider TEXT, provider_ref TEXT, intake TEXT,
  result TEXT, token TEXT NOT NULL, created REAL, paid_at REAL, delivered_at REAL, error TEXT);
CREATE TABLE IF NOT EXISTS drafts(
  id INTEGER PRIMARY KEY AUTOINCREMENT, bot TEXT, kind TEXT, payload TEXT, status TEXT DEFAULT 'pending',
  created REAL, decided REAL, note TEXT);
CREATE TABLE IF NOT EXISTS leads(
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, email TEXT UNIQUE, company TEXT, source TEXT,
  status TEXT DEFAULT 'new', created REAL);
CREATE TABLE IF NOT EXISTS trades(
  id INTEGER PRIMARY KEY AUTOINCREMENT, symbol TEXT, entry_ts INTEGER, entry REAL, exit_ts INTEGER,
  exit REAL, pnl_pct REAL, status TEXT);
CREATE TABLE IF NOT EXISTS events(
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, bot TEXT, level TEXT, msg TEXT);
CREATE TABLE IF NOT EXISTS bot_state(
  bot TEXT PRIMARY KEY, last_run REAL, status TEXT, detail TEXT);
CREATE TABLE IF NOT EXISTS seen(key TEXT PRIMARY KEY, ts REAL);
"""

def conn():
    global _conn
    with _lock:
        if _conn is None:
            d = os.path.dirname(config.DB_PATH)
            if d: os.makedirs(d, exist_ok=True)
            _conn = sqlite3.connect(config.DB_PATH, check_same_thread=False)
            _conn.row_factory = sqlite3.Row
            _conn.executescript(SCHEMA)
            _conn.commit()
        return _conn

def reset_for_tests(path):
    global _conn
    config.DB_PATH = path
    _conn = None

def q(sql, args=()):
    with _lock:
        return [dict(r) for r in conn().execute(sql, args).fetchall()]

def x(sql, args=()):
    with _lock:
        c = conn().execute(sql, args)
        conn().commit()
        return c

def log(bot, level, msg):
    x("INSERT INTO events(ts,bot,level,msg) VALUES(?,?,?,?)", (time.time(), bot, level, msg))

def set_state(bot, status, detail=""):
    x("INSERT INTO bot_state(bot,last_run,status,detail) VALUES(?,?,?,?) "
      "ON CONFLICT(bot) DO UPDATE SET last_run=excluded.last_run,status=excluded.status,detail=excluded.detail",
      (bot, time.time(), status, detail))

def seen(key):
    return bool(q("SELECT 1 FROM seen WHERE key=?", (key,)))

def mark_seen(key):
    x("INSERT OR IGNORE INTO seen(key,ts) VALUES(?,?)", (key, time.time()))

def add_draft(bot, kind, payload):
    x("INSERT INTO drafts(bot,kind,payload,created) VALUES(?,?,?,?)", (bot, kind, json.dumps(payload), time.time()))
