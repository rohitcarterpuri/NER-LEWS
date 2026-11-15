"""Alert engine: district level threshold crossing -> multilingual alert, with de-duplication and cooldown.

Rules
  * An alert is raised for a district when its level >= min_level (default High).
  * De-dup: if the latest alert for the district has the same or higher level and is younger than
    `cooldown_min`, nothing is sent.
  * Escalation (e.g. High -> Severe) always sends immediately, ignoring cooldown.
  * When a district drops below min_level after an alert, one 'all-clear' (de-escalation) notice is logged in-app.
Delivery: in-app feed + mock SMS outbox (console). Twilio is used only if TWILIO_* env vars are set.
"""
import os, json, logging
from datetime import datetime, timedelta
from . import db
from .i18n import render_all

log = logging.getLogger("alerts")
DEFAULTS = {"min_level": 2, "cooldown_min": 360}


def settings():
    return {**DEFAULTS, **(db.get_setting("alert_settings", {}) or {})}


def decide(prev: dict | None, level: int, now: datetime, min_level: int, cooldown_min: int) -> str | None:
    """Pure decision function (unit-tested). Returns 'alert', 'escalate', 'clear' or None."""
    if level >= min_level:
        if prev is None or prev["kind"] == "clear":
            return "alert"
        if level > prev["level"]:
            return "escalate"
        age = now - datetime.fromisoformat(prev["created_at"])
        if age >= timedelta(minutes=cooldown_min):
            return "alert"           # still dangerous after cooldown -> reminder
        return None                   # duplicate within cooldown -> suppressed
    if prev is not None and prev["kind"] != "clear" and level < min_level:
        return "clear"
    return None


def send_sms(to, body):
    sid, tok, frm = (os.getenv(k) for k in ("TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_FROM"))
    if sid and tok and frm:
        try:
            import requests
            r = requests.post(f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json",
                              data={"To": to, "From": frm, "Body": body}, auth=(sid, tok), timeout=10)
            return "sent-twilio" if r.ok else f"twilio-error {r.status_code}"
        except Exception as e:
            return f"twilio-error {e}"
    log.warning("[MOCK SMS] to %s: %s", to, body)
    return "mock-sent"


def evaluate(districts: dict, scenario: dict, simulated: bool, now: datetime | None = None) -> list[dict]:
    now = now or datetime.now()
    s = settings(); created = []
    for d in districts.values():
        prev = db.q("SELECT * FROM alerts WHERE district=? ORDER BY id DESC LIMIT 1", (d["district"],), one=True)
        kind = decide(prev, d["level"], now, s["min_level"], s["cooldown_min"])
        if kind is None:
            continue
        ts = now.strftime("%d-%m %H:%M")
        msgs = render_all(d["district"], d["level"] if kind != "clear" else 1, ts)
        if kind == "clear":
            msgs = {k: f"[ALL-CLEAR] {d['district']}: risk now {d['level_name']}." for k in msgs}
        aid = db.x("INSERT INTO alerts(created_at, district, state, level, prev_level, kind, messages, simulated, scenario)"
                   " VALUES(?,?,?,?,?,?,?,?,?)",
                   (now.isoformat(timespec="seconds"), d["district"], d["state"], d["level"],
                    prev["level"] if prev else None, kind, json.dumps(msgs, ensure_ascii=False), int(simulated),
                    json.dumps(scenario)))
        if kind != "clear":
            for sub in db.q("SELECT * FROM subscribers WHERE district=?", (d["district"],)):
                body = ("[SIMULATED] " if simulated else "") + msgs.get(sub["lang"], msgs["en"])
                st = send_sms(sub["phone"], body)
                db.x("INSERT INTO outbox(alert_id, created_at, channel, recipient, lang, body, status) VALUES(?,?,?,?,?,?,?)",
                     (aid, now.isoformat(timespec="seconds"), "sms", sub["phone"], sub["lang"], body, st))
        created.append({"id": aid, "district": d["district"], "level": d["level"], "kind": kind})
    return created
