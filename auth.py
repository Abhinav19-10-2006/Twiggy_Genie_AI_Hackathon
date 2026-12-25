import asyncio
import hashlib
import json
import secrets
import sqlite3
import time
from collections import defaultdict, deque
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator

from policy import cities, normalize, validate
from storage import db, digest, identity, session, state

router = APIRouter(prefix="/api")
Diet = Literal["veg", "jain", "eggetarian", "nonveg"]
Allergies = Annotated[list[Annotated[str, Field(max_length=40)]], Field(max_length=20)]


class Profile(BaseModel):
    name: str = Field("", max_length=60)
    diet: Diet = "veg"
    city: str = "Bengaluru"
    allergens: Allergies = []
    budget: int = Field(500, gt=0, le=1000000)
    address: str = Field("", max_length=200)
    lat: float | None = Field(None, ge=-90, le=90)
    lng: float | None = Field(None, ge=-180, le=180)

    @field_validator("city")
    @classmethod
    def check(cls, v):
        if v not in cities:
            raise ValueError("Unknown city")
        return v

    @field_validator("allergens")
    @classmethod
    def clean(cls, v):
        return normalize(v)


class Login(BaseModel):
    email: str = Field(max_length=200, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
    password: str = Field(min_length=8, max_length=256)


class Signup(Login, Profile):
    pass


def password(s, salt):
    return hashlib.pbkdf2_hmac("sha256", s.encode(), salt.encode(), 600000).hex()


async def create(p, email=None, pw=None):
    uid = secrets.token_hex(16)
    profile = Profile(**p.model_dump()).model_dump()
    if email and not profile["name"]:
        profile["name"] = email.split("@")[0][:60]
    data = dict(profile=profile, cart={}, orders={}, preview=None, member=bool(email))
    hashed = await asyncio.to_thread(password, pw, uid) if pw else None
    try:
        with db:
            db.execute(
                "INSERT INTO users VALUES(?,?,?,?)",
                (uid, email, hashed, json.dumps(data)),
            )
    except sqlite3.IntegrityError:
        raise HTTPException(409, "Email already registered") from None
    return session(uid)


@router.post("/signup")
async def signup(p: Signup):
    return await create(p, p.email.lower(), p.password)


@router.post("/eval/token")
async def token(p: Profile):
    return await create(p)


@router.post("/login")
async def login(p: Login):
    row = db.execute(
        "SELECT id,password FROM users WHERE email=?", (p.email.lower(),)
    ).fetchone()
    check = await asyncio.to_thread(password, p.password, row[0] if row else "0" * 32)
    if not row or not secrets.compare_digest(row[1], check):
        raise HTTPException(401, "Check your email and password")
    return session(row[0])


@router.post("/logout")
async def logout(request: Request):
    with db:
        db.execute(
            "DELETE FROM sessions WHERE hash=?",
            (digest(request.headers["authorization"][7:]),),
        )
    return {"ok": True}


@router.post("/profile")
async def update(p: Profile):
    with state() as u:
        next_state = dict(u, profile=p.model_dump())
        if u["cart"] and (error := validate(u["cart"], next_state)):
            raise HTTPException(409, error + ". Clear your cart first.")
        u.update(profile=p.model_dump(), preview=None)
    return p


hits = defaultdict(deque)


def limited(key, limit):
    now = time.monotonic()
    q = hits[key]
    while q and q[0] < now - 60:
        q.popleft()
    if len(q) >= limit:
        return True
    q.append(now)
    if len(hits) > 3000:
        for k in list(hits):
            if not hits[k] or hits[k][-1] < now - 60:
                hits.pop(k)
    return False


async def auth(request: Request, next_handler):
    path = request.url.path
    ip = request.client.host if request.client else "unknown"
    public = path in (
        "/",
        "/developer",
        "/health",
        "/api/signup",
        "/api/login",
        "/api/eval/token",
    ) or path.startswith("/static/")
    key = None
    if path.startswith("/api/") or path.startswith("/mcp"):
        if (
            not request.headers.get("content-length", "0").isdigit()
            or int(request.headers.get("content-length", "0")) > 65536
        ):
            return JSONResponse({"detail": "Request too large"}, 413)
        login = path in ("/api/signup", "/api/login")
        if limited((ip, "login" if login else "all"), 20 if login else 900):
            return JSONResponse(
                {"detail": "Too many requests. Try again in a minute."}, 429
            )
    if not public:
        t = request.headers.get("authorization", "")
        row = db.execute(
            "SELECT uid FROM sessions WHERE hash=? AND expires>?",
            (digest(t[7:]), time.time()),
        ).fetchone()
        if not row or t[:7].lower() != "bearer ":
            return JSONResponse(
                {"detail": "Sign in again"}, 401, headers={"WWW-Authenticate": "Bearer"}
            )
        if path in ("/api/chat", "/api/stream") and (
            limited((row[0], "agent"), 40) or limited((ip, "agent"), 180)
        ):
            return JSONResponse({"detail": "Slow down and retry shortly."}, 429)
        key = identity.set(row[0])
    try:
        res = await next_handler(request)
        res.headers["X-Content-Type-Options"] = "nosniff"
        res.headers["Referrer-Policy"] = "no-referrer"
        res.headers["Content-Security-Policy"] = (
            "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; style-src 'self' 'unsafe-inline'"
        )
        if not path.startswith("/static/"):
            res.headers["Cache-Control"] = "no-store"
        return res
    finally:
        if key:
            identity.reset(key)
