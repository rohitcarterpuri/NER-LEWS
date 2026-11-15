"""`make seed`: wipe transactional DB and re-seed demo users + DEMO subscribers."""
from . import db
from .seed import seed

if __name__ == "__main__":
    db.reset(); seed()
    print("seeded:", db.q("SELECT username, role FROM users"), "subscribers:", db.q("SELECT COUNT(*) n FROM subscribers", one=True)["n"])
