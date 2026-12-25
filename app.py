import asyncio
import json
import os
import secrets
import time
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Literal
from zoneinfo import ZoneInfo

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from mcp.server.fastmcp.exceptions import ToolError
from pydantic import BaseModel, Field

import agent
import auth
import groups
import provider
from commerce import invoke, mcp, remote, status
from policy import D, R, centers, cities, compatible, decorate, summary
from storage import db, digest, identity, read, state
from support import CANCELLED_HELP
from support_topics import TOPICS


@asynccontextmanager
async def lifespan(app):
    async with mcp.session_manager.run():
        yield


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None)
app.middleware("http")(auth.auth)
app.include_router(auth.router)
app.include_router(groups.router)
app.mount("/static", StaticFiles(directory="static"))


@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    return JSONResponse(
        {"detail": "Check " + ", ".join(str(e["loc"][-1]) for e in exc.errors())}, 422
    )


@app.get("/")
async def home():
    return FileResponse("index.html")


@app.get("/health")
async def health():
    return dict(ok=True, dishes=len(D), restaurants=len(R))


@app.get("/api/me")
async def me():
    u = read()
    return dict(
        profile=u["profile"],
        cart=summary(u),
        order=status(u),
        orders=[status(u, k) for k in reversed(u["orders"])],
        reports=list(u.get("reports", {}).values()),
        support_topics=TOPICS,
        cancelled_topics=sorted(CANCELLED_HELP),
        cities=cities,
        provider="gemini" if provider.enabled() else "fallback",
        member=u.get("member", False),
        history=u["history"],
        thread=u["thread"],
        limits=u["limits"],
        memory=u["memory"],
        group=groups.info(u),
        favourites=u["favourites"],
    )


@app.post("/api/reports/{reference}/{action}")
async def update_report(reference: str, action: Literal["resolve", "reopen"]):
    with state() as u:
        for report in u.get("reports", {}).values():
            if report["reference"] == reference:
                report["resolved"] = action == "resolve"
                return report
    raise HTTPException(404, "Report not found")


@app.post("/api/tools/{name}")
async def commerce(name: str, args: dict):
    try:
        return await invoke(name, **args)
    except (ToolError, TypeError, ValueError):
        raise HTTPException(422, "Invalid tool or arguments") from None


@app.post("/api/chat")
async def chat(message: agent.Message):
    return await agent.run(message)


@app.post("/api/stream")
async def stream(message: agent.Message):
    async def events():
        queue = asyncio.Queue()

        async def send():
            try:
                data = await agent.run(message, queue.put_nowait)
                for word in data["reply"].split():
                    queue.put_nowait(dict(word=word + " "))
                    await asyncio.sleep(0.018)
                queue.put_nowait(data)
            except Exception:
                queue.put_nowait(
                    dict(
                        kind="error",
                        reply="Unable to complete this request. Review the cart and try again.",
                    )
                )
            finally:
                queue.put_nowait(None)

        task = asyncio.create_task(send())
        try:
            while (event := await queue.get()) is not None:
                yield json.dumps(event) + "\n"
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    return StreamingResponse(
        events(), media_type="application/x-ndjson", headers={"X-Accel-Buffering": "no"}
    )


class Memory(BaseModel):
    cuisine: str = Field("", max_length=40)
    spice: int | None = Field(None, ge=0, le=5)
    fast: bool = False


@app.post("/api/preferences")
async def preferences(p: Memory):
    with state() as u:
        u["memory"] = p.model_dump(exclude_defaults=True)
        return u["memory"]


@app.post("/api/favourite/{dish_id}")
async def fav(dish_id: str):
    if dish_id not in D:
        raise HTTPException(404, "Unknown dish")
    with state() as u:
        f = u["favourites"]
        if dish_id in f:
            f.remove(dish_id)
        else:
            f.append(dish_id)
        return f


@app.post("/api/new")
async def new():
    with state() as u:
        u.update(thread=secrets.token_hex(8), preview=None)
        if not u["cart"]:
            u.update(
                cap=None,
                limits={k: x for k, x in u["limits"].items() if k in ("avoid", "diet")},
            )
        return {"thread": u["thread"]}


@app.post("/api/reset")
async def reset():
    with state() as u:
        u.update(
            limits={},
            cap=None,
            preview=None,
            memory={},
            favourites=[],
            history=[],
            thread=secrets.token_hex(8),
        )
        return {"ok": True}


@app.get("/api/discover")
async def discover():
    u = read()
    p = u["profile"]
    result = await invoke(
        "search_restaurants",
        max_price=u["cap"] if u["cap"] is not None else p["budget"],
    )
    dishes = [d for r in result["restaurants"] for d in r["dishes"]]
    hour = datetime.now(ZoneInfo("Asia/Kolkata")).hour
    meal = (
        "Breakfast"
        if 5 <= hour < 11
        else "Lunch"
        if 11 <= hour < 16
        else "Evening snacks"
        if 16 <= hour < 19
        else "Dinner"
    )
    focus = {
        "Breakfast": "South Indian",
        "Lunch": "North Indian",
        "Evening snacks": "Street Food",
        "Dinner": "Biryani",
    }[meal]
    dishes.sort(
        key=lambda d: (agent.rank(d, u)[0] - 2 * (d["cuisine"] == focus), d["id"])
    )
    featured = []
    for d in dishes:
        if d["cuisine"] not in {x["cuisine"] for x in featured}:
            featured.append(d)
    return dict(
        dishes=dishes,
        meal=meal,
        featured=featured,
        restaurants=[
            {k: v for k, v in r.items() if k != "dishes"} for r in result["restaurants"]
        ],
        favourites=[
            decorate(D[k], p)
            for k in u["favourites"]
            if k in D
            and R[D[k]["restaurant_id"]]["city"] == p["city"]
            and compatible(D[k], u)
            and R[D[k]["restaurant_id"]]["is_open"]
        ],
    )


@app.get("/api/weather")
async def weather():
    if os.getenv("WEATHER_ENABLED") != "true":
        return {}
    lat, lng = centers[read()["profile"]["city"]]
    try:
        async with httpx.AsyncClient(timeout=3, trust_env=False) as client:
            res = await client.get(
                "https://api.open-meteo.com/v1/forecast",
                params=dict(
                    latitude=lat, longitude=lng, current="temperature_2m,precipitation"
                ),
            )
            now = res.raise_for_status().json()["current"]
            if now["precipitation"] > 0:
                return dict(label="Rainy day", query="South Indian")
            if now["temperature_2m"] >= 32:
                return dict(label="Hot weather", query="Healthy")
    except (httpx.HTTPError, KeyError, TypeError, ValueError):
        pass
    return {}


@app.get("/api/live")
async def live(request: Request):
    uid = identity.get()
    token_hash = digest(request.headers["authorization"][7:])

    async def events():
        last = None
        for i in range(150):
            if not db.execute(
                "SELECT 1 FROM sessions WHERE hash=? AND expires>?",
                (token_hash, time.time()),
            ).fetchone():
                break
            u = read(uid)
            body = json.dumps(
                dict(
                    orders=[status(u, k) for k in reversed(u["orders"])][:20],
                    reports=list(u.get("reports", {}).values()),
                    group=groups.info(u),
                )
            )
            if body != last:
                yield "data: " + body + "\n\n"
                last = body
            elif i % 10 == 0:
                yield ": connected\n\n"
            await asyncio.sleep(2)

    return StreamingResponse(
        events(), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"}
    )


@app.get("/developer")
async def dashboard():
    if not os.getenv("DEV_DASHBOARD_KEY"):
        raise HTTPException(404)
    return FileResponse("developer.html")


@app.get("/api/dev/results")
async def results(request: Request):
    from pathlib import Path

    key = os.getenv("DEV_DASHBOARD_KEY")
    if not key or not secrets.compare_digest(
        request.headers.get("x-dev-key", "").encode(), key.encode()
    ):
        raise HTTPException(403, "Developer key required")
    return [
        json.loads(p.read_text())
        for p in (Path("results.json"), Path("results-gemini.json"))
        if p.exists()
    ]


app.mount("/", remote)
