"""Seed demo users and DEMO alert subscribers (fake phone numbers)."""
from . import db
from .auth import hash_pw

USERS = [  # username, password, role, full name, district, language
    ("admin", "admin123", "admin", "District Admin (demo)", "Gangtok", "en"),
    ("officer", "officer123", "officer", "Field Officer (demo)", "Mangan", "ne"),
    ("citizen", "citizen123", "citizen", "Citizen (demo)", "Gangtok", "hi"),
]
SUB_DISTRICTS = ["Gangtok", "Mangan", "Namchi", "Gyalshing", "Pakyong", "Soreng", "Darjeeling-Kalimpong hills (WB)",
                 "East Khasi Hills", "Aizawl", "Kohima", "Imphal West", "Papum Pare", "Dima Hasao"]
SUB_LANGS = ["en", "hi", "ne", "bn", "as", "lus"]


def seed():
    db.conn()
    for u, p, r, n, d, l in USERS:
        db.x("INSERT OR IGNORE INTO users(username, pw_hash, role, full_name, district, lang) VALUES(?,?,?,?,?,?)",
             (u, hash_pw(p), r, n, d, l))
    if not db.q("SELECT 1 FROM subscribers LIMIT 1"):
        k = 0
        for d in SUB_DISTRICTS:
            for l in SUB_LANGS[:3] if d in SUB_DISTRICTS[:8] else ["en", SUB_LANGS[3 + (k % 3)]]:
                k += 1
                db.x("INSERT INTO subscribers(name, phone, district, lang, demo) VALUES(?,?,?,?,1)",
                     (f"Demo subscriber {k}", f"+91-90000-{k:05d}", d, l))
    db.set_setting("alert_settings", {"min_level": 2, "cooldown_min": 360})
