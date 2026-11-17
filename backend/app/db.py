"""SQLite storage for transactional data (users, alerts, outbox, field reports, sensor readings, settings,
officer road reports)."""
import json, sqlite3, threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = ROOT / "data" / "app.db"
_lock = threading.RLock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, username TEXT UNIQUE, pw_hash TEXT, role TEXT,
    full_name TEXT, district TEXT, lang TEXT DEFAULT 'en');
CREATE TABLE IF NOT EXISTS alerts (id INTEGER PRIMARY KEY, created_at TEXT, district TEXT, state TEXT,
    level INTEGER, prev_level INTEGER, kind TEXT, messages TEXT, simulated INTEGER, scenario TEXT,
    acknowledged_by TEXT, acknowledged_at TEXT);
CREATE TABLE IF NOT EXISTS outbox (id INTEGER PRIMARY KEY, alert_id INTEGER, created_at TEXT, channel TEXT,
    recipient TEXT, lang TEXT, body TEXT, status TEXT);
CREATE TABLE IF NOT EXISTS subscribers (id INTEGER PRIMARY KEY, name TEXT, phone TEXT, district TEXT, lang TEXT,
    demo INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS reports (id INTEGER PRIMARY KEY, client_uuid TEXT UNIQUE, username TEXT, role TEXT,
    lon REAL, lat REAL, accuracy_m REAL, rtype TEXT, severity TEXT, note TEXT, photo TEXT, created_at TEXT,
    received_at TEXT, status TEXT, reviewed_by TEXT, reviewed_at TEXT);
CREATE TABLE IF NOT EXISTS readings (id INTEGER PRIMARY KEY, sensor_id TEXT, sensor_type TEXT, lon REAL, lat REAL,
    value REAL, unit TEXT, ts TEXT, received_at TEXT, simulated INTEGER);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS risk_snapshots (id INTEGER PRIMARY KEY, ts TEXT, district TEXT, state TEXT, level INTEGER,
    max_score REAL, n_high INTEGER, source TEXT);
CREATE INDEX IF NOT EXISTS ix_snap_district_ts ON risk_snapshots(district, ts);
CREATE INDEX IF NOT EXISTS ix_alerts_district ON alerts(district, id);
CREATE TABLE IF NOT EXISTS sensors (sensor_id TEXT PRIMARY KEY, name TEXT, sensor_type TEXT, lon REAL, lat REAL,
    key_hash TEXT UNIQUE, simulated INTEGER, created_by TEXT, created_at TEXT, last_seen TEXT, last_value REAL);
CREATE INDEX IF NOT EXISTS ix_readings_received ON readings(received_at);
CREATE TABLE IF NOT EXISTS road_overrides (eid INTEGER PRIMARY KEY, status TEXT, reason TEXT, created_by TEXT,
    created_at TEXT, expires_at TEXT, simulated INTEGER);
"""

_conn = None


def conn():
    global _conn
    if _conn is None:
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        _conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        _conn.row_factory = sqlite3.Row
        _conn.executescript(SCHEMA)
        _migrate(_conn)
    return _conn


def _migrate(c):
    """Additive column migrations for databases created by older versions."""
    cols = {r[1] for r in c.execute("PRAGMA table_info(alerts)")}
    for col in ("resolved_by", "resolved_at"):
        if col not in cols:
            c.execute(f"ALTER TABLE alerts ADD COLUMN {col} TEXT")
    c.commit()


def q(sql, args=(), one=False):
    with _lock:
        cur = conn().execute(sql, args)
        rows = [dict(r) for r in cur.fetchall()]
    return (rows[0] if rows else None) if one else rows


def x(sql, args=()):
    with _lock:
        c = conn(); cur = c.execute(sql, args); c.commit()
        return cur.lastrowid


def get_setting(key, default=None):
    r = q("SELECT value FROM settings WHERE key=?", (key,), one=True)
    return json.loads(r["value"]) if r else default


def set_setting(key, value):
    x("INSERT INTO settings(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
      (key, json.dumps(value)))


def reset(close=True):
    """Drop all transactional data (used by demo reset / seed).
    Drops the tables inside the file rather than deleting it: on Windows a file another process has open
    (a second server, a DB browser) cannot be deleted, which made demo reset fail with WinError 32."""
    with _lock:
        c = conn()
        tables = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
        for t in tables:
            c.execute(f'DROP TABLE IF EXISTS "{t}"')
        c.commit()
        c.executescript(SCHEMA); _migrate(c)
