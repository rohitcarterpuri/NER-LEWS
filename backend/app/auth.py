"""Minimal auth: PBKDF2 password hashes + HS256 JWT. Roles: citizen, officer, admin."""
import hashlib, hmac, os, time
import jwt
from fastapi import Depends, HTTPException, Header
from . import db

def _secret() -> str:
    """LEWS_SECRET if set; else a random 48-byte key created once in data/.secret (gitignored) and reused,
    so tokens survive restarts and no guessable default ever signs a token."""
    env = os.getenv("LEWS_SECRET")
    if env:
        return env
    import secrets
    f = db.ROOT / "data" / ".secret"
    try:
        s = f.read_text().strip()
        if len(s) >= 32:
            return s
    except FileNotFoundError:
        pass
    s = secrets.token_urlsafe(48)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(s)
    return s


SECRET = _secret()
ROLES = {"citizen": 0, "officer": 1, "admin": 2}


def hash_pw(pw: str, salt: bytes | None = None) -> str:
    salt = salt or os.urandom(16)
    h = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt, 100_000)
    return salt.hex() + "$" + h.hex()


def check_pw(pw: str, stored: str) -> bool:
    salt, h = stored.split("$")
    return hmac.compare_digest(hash_pw(pw, bytes.fromhex(salt)).split("$")[1], h)


def make_token(user: dict) -> str:
    return jwt.encode({"sub": user["username"], "role": user["role"], "exp": int(time.time()) + 12 * 3600}, SECRET, "HS256")


def current_user(authorization: str | None = Header(default=None)) -> dict | None:
    if not authorization or not authorization.lower().startswith("bearer "):
        return None
    try:
        p = jwt.decode(authorization[7:], SECRET, algorithms=["HS256"])
    except jwt.PyJWTError:
        return None
    return db.q("SELECT id, username, role, full_name, district, lang FROM users WHERE username=?", (p["sub"],), one=True)


def require(min_role: str):
    def dep(user=Depends(current_user)):
        if user is None:
            raise HTTPException(401, "login required")
        if ROLES[user["role"]] < ROLES[min_role]:
            raise HTTPException(403, f"requires role {min_role}")
        return user
    return dep
