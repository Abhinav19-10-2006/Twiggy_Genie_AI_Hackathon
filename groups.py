"""Invitation secrets stay in URL fragments. Membership is checked on every read."""

import json
import secrets
import time

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from policy import D, validate
from storage import db, digest, identity, read, state

router = APIRouter(prefix="/api/groups")


def load(code):
    row = db.execute(
        "SELECT owner,expires,data FROM parties WHERE code=? AND expires>?",
        (code, time.time()),
    ).fetchone()
    if row:
        return row[0], row[1], json.loads(row[2])


def save(code, g):
    g["version"] += 1
    db.execute("UPDATE parties SET data=? WHERE code=?", (json.dumps(g), code))


def info(u):
    code = u["group"]
    row = load(code)
    uid = identity.get()
    if not row or uid not in row[2]["members"]:
        return None
    owner, expires, g = row
    members = []
    for member, cart in g["members"].items():
        members.append(
            dict(
                name=read(member)["profile"].get("name") or "Guest",
                mine=uid == member,
                items=[
                    dict(id=k, name=D[k]["name"], quantity=n, price=D[k]["price"])
                    for k, n in cart.items()
                ],
                subtotal=sum(D[k]["price"] * n for k, n in cart.items()),
            )
        )
    return dict(
        organizer=uid == owner,
        invite=g["invite"] if uid == owner else None,
        expires=expires,
        participants=members,
        total=sum(m["subtotal"] for m in members),
    )


def combined(g):
    cart = {}
    for part in g["members"].values():
        for k, v in part.items():
            cart[k] = cart.get(k, 0) + v
    return cart


def checkout(u):
    row = load(u["group"])
    if not row or row[0] != identity.get():
        return None, "Only the organizer can review an active group"
    g = row[2]
    for uid, part in g["members"].items():
        user = read(uid)
        if (
            user["profile"]["city"] != u["profile"]["city"]
            or part
            and validate(part, user)
        ):
            return None, "A participant must update their selection"
        if (
            uid != identity.get()
            and sum(D[k]["price"] * v for k, v in part.items())
            > user["profile"]["budget"]
        ):
            return None, "Participant budget exceeded"
    return g, None


@router.post("/create")
async def create():
    with state() as u:
        if info(u):
            raise HTTPException(409, "Leave your current group first")
        invite = secrets.token_urlsafe(32)
        uid = identity.get()
        u["group"] = digest(invite)
        db.execute(
            "INSERT INTO parties VALUES(?,?,?,?)",
            (
                u["group"],
                uid,
                time.time() + 3600,
                json.dumps(dict(invite=invite, version=0, members={uid: {}})),
            ),
        )
        return info(u)


class Invitation(BaseModel):
    invite: str = Field(min_length=32, max_length=64)


@router.post("/join")
async def join(p: Invitation):
    with state() as u:
        code = digest(p.invite)
        row = load(code)
        if not row:
            raise HTTPException(404, "Invitation invalid or expired")
        if info(u) and u["group"] != code:
            raise HTTPException(409, "Leave your current group first")
        owner, _, g = row
        if read(owner)["profile"]["city"] != u["profile"]["city"]:
            raise HTTPException(409, "Use the same delivery city as the organizer")
        if len(g["members"]) >= 12:
            raise HTTPException(409, "Group is full")
        g["members"].setdefault(identity.get(), {})
        save(code, g)
        u["group"] = code
        return info(u)


class Change(BaseModel):
    dish_id: str = Field(pattern="^D[0-9]{4}$")
    delta: int = Field(ge=-1, le=1)


@router.post("/items")
async def change(p: Change):
    with state() as u:
        if not info(u) or p.dish_id not in D:
            raise HTTPException(404, "Group or dish unavailable")
        owner, _, g = load(u["group"])
        part = g["members"][identity.get()]
        n = part.get(p.dish_id, 0) + p.delta
        if n > 0:
            part[p.dish_id] = n
        else:
            part.pop(p.dish_id, None)
        if p.delta > 0:
            error = validate(part, u) or validate(combined(g), read(owner))
            if error:
                raise HTTPException(409, error)
            if sum(D[k]["price"] * v for k, v in part.items()) > u["profile"]["budget"]:
                raise HTTPException(409, "Personal budget exceeded")
        save(u["group"], g)
        return info(u)


@router.post("/leave")
async def leave():
    with state() as u:
        if info(u):
            owner, _, g = load(u["group"])
            if owner == identity.get():
                db.execute("DELETE FROM parties WHERE code=?", (u["group"],))
            else:
                del g["members"][identity.get()]
                save(u["group"], g)
        u.update(group=None, preview=None)
    return {"ok": True}
