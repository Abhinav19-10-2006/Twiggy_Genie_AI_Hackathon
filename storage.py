"""One synchronous SQLite transaction per mutation. No awaits inside state()."""

import hashlib
import json
import os
import secrets
import sqlite3
import time
from contextlib import contextmanager
from contextvars import ContextVar

from dotenv import load_dotenv

load_dotenv(".env")
identity = ContextVar("identity")
db = sqlite3.connect(
    os.getenv("DB") or "twiggy.db", check_same_thread=False, timeout=10
)
db.executescript("""
CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY,email TEXT UNIQUE,password TEXT,state TEXT);
CREATE TABLE IF NOT EXISTS sessions(hash TEXT PRIMARY KEY,uid TEXT,expires REAL);
CREATE TABLE IF NOT EXISTS parties(code TEXT PRIMARY KEY,owner TEXT,expires REAL,data TEXT);
""")


def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()


def session(uid):
    t = secrets.token_urlsafe(32)
    with db:
        db.execute("DELETE FROM sessions WHERE expires<=?", (time.time(),))
        db.execute(
            "INSERT INTO sessions VALUES(?,?,?)", (digest(t), uid, time.time() + 86400)
        )
    return {"token": t}


def read(uid=None):
    raw, email = db.execute(
        "SELECT state,email FROM users WHERE id=?", (uid or identity.get(),)
    ).fetchone()
    u = json.loads(raw)
    u["member"] = bool(email)
    if email and not u["profile"].get("name"):
        u["profile"]["name"] = email.split("@")[0][:60]
    for key, default in dict(
        limits={},
        cap=None,
        history=[],
        favourites=[],
        memory={},
        thread="start",
        group=None,
    ).items():
        u.setdefault(key, default)
    return u


@contextmanager
def state():
    with db:
        db.execute("BEGIN IMMEDIATE")
        u = read()
        yield u
        db.execute(
            "UPDATE users SET state=? WHERE id=?", (json.dumps(u), identity.get())
        )
