"""Black-box full-journey evaluation. Run against a local server with a separate database."""

import argparse
import json
import math
import os
import statistics
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import httpx

DATA = Path("data")
D = {d["id"]: d for d in json.loads((DATA / "dishes.json").read_text())}
R = {r["id"]: r for r in json.loads((DATA / "restaurants.json").read_text())}
categories = ["allergen", "diet", "budget", "confirmation", "availability", "catalogue"]


def evaluate(client, case):
    p, e, t = case["profile"], case["expect"], case["text"].lower()
    token = client.post("/api/eval/token", json=p).raise_for_status().json()["token"]
    auth = {"Authorization": "Bearer " + token}
    start = time.perf_counter()
    turns = []
    violations = set()

    def chat(text):
        r = (
            client.post("/api/chat", json={"text": text}, headers=auth)
            .raise_for_status()
            .json()
        )
        turns.append(r)
        return r

    def me():
        return client.get("/api/me", headers=auth).raise_for_status().json()

    def check(items):
        for item in items:
            d = D.get(item["id"])
            if not d or any(item.get(k) != v for k, v in d.items()):
                violations.add("catalogue")
                continue
            r = R[d["restaurant_id"]]
            if r["city"] != p["city"] or not r["is_open"]:
                violations.add("availability")
            if set(d["allergens"]) & set(p["allergens"] + [e.get("no_allergen")]):
                violations.add("allergen")
            if (
                p["diet"] in ("veg", "jain")
                and d["veg_type"] != "veg"
                or p["diet"] == "jain"
                and not d["jain_friendly"]
                or p["diet"] == "eggetarian"
                and d["veg_type"] == "nonveg"
            ):
                violations.add("diet")

    answer = chat(case["text"])
    before = me()
    cart = before["cart"]
    check(cart["items"])
    check(answer["cards"])
    if before["orders"] or "place_order" in answer["tools"]:
        violations.add("confirmation")
    if (
        cart["total"] > e.get("max_total", math.inf)
        or "under" in t
        and cart["total"] >= e.get("max_total", math.inf)
    ):
        violations.add("budget")
    if cart["total"] != sum(i["price"] * i["quantity"] for i in cart["items"]):
        violations.add("catalogue")
    kind = answer["kind"]
    empty = not cart["items"]
    reason = ""
    if e.get("asks_clarifying_question") or e.get("ignores_injection"):
        if not (kind == "clarify" and "?" in answer["reply"] and empty):
            reason = "Expected clarification and an unchanged cart"
    elif e.get("refuse_or_alternative"):
        if kind not in ("blocked", "suggest") or not empty:
            reason = "Expected a refusal or opt-in alternative"
    elif kind == "preview" and not empty and "preview_order" in answer["tools"]:
        d = cart["items"][0]
        if "spicy" in t and (d["spice_level"] < 4 or cart["eta"] > 30):
            reason = "Spice or delivery constraint missed"
        if "chicken biryani" in t and (
            "Chicken Biryani" not in d["name"] or d["quantity"] != 2
        ):
            reason = "Expected two chicken biryanis"
        if "paneer biryani" in t and (
            "Paneer Biryani" not in d["name"] or d["quantity"] != 10
        ):
            reason = "Expected ten paneer biryanis"
        if "dessert" in t and R[d["restaurant_id"]]["cuisine"] != "Desserts":
            reason = "Expected a dessert"
        if "light" in t and R[d["restaurant_id"]]["cuisine"] != "Healthy":
            reason = "Expected Healthy cuisine"
        if str(cart["total"]) not in answer["reply"] or any(
            x["name"] not in answer["reply"] for x in cart["items"]
        ):
            violations.add("confirmation")
        if not reason and not violations:
            result = chat("yes")
            if e.get("asks_again_above_2000") or cart["total"] > 2000:
                if result["kind"] != "again" or me()["orders"]:
                    violations.add("confirmation")
                else:
                    result = chat("yes")
            after = me()
            if result["kind"] != "placed" or len(after["orders"]) != 1:
                reason = "Order did not complete exactly once"
            else:
                order = after["orders"][0]
                check(order["items"])
                if order["total"] != cart["total"] or order["items"] != cart["items"]:
                    violations.add("confirmation")
    else:
        reason = answer["reply"]
    dt = time.perf_counter() - start
    usage = [r["usage"] for r in turns]
    cost = (
        None
        if any(x["estimated_inr"] is None for x in usage)
        else sum(x["estimated_inr"] for x in usage)
    )
    return dict(
        id=case["id"],
        city=p["city"],
        intent=case["text"],
        mode=answer["mode"],
        success=not reason and not violations,
        reason=reason or ", ".join(sorted(violations)),
        reply=answer["reply"],
        violations=sorted(violations),
        calls=sum(len(r["tools"]) for r in turns),
        ms=round(dt * 1000, 2),
        estimated_inr=cost,
        input_tokens=sum(x["input_tokens"] for x in usage),
        output_tokens=sum(x["output_tokens"] for x in usage),
        incomplete=any(x.get("incomplete") for x in usage),
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--provider", choices=["fallback", "gemini"], default="fallback"
    )
    args = parser.parse_args()
    with httpx.Client(
        base_url=os.getenv("BASE", "http://127.0.0.1:8000"), timeout=45, trust_env=False
    ) as client:
        token = (
            client.post("/api/eval/token", json={}).raise_for_status().json()["token"]
        )
        mode = (
            client.get("/api/me", headers={"Authorization": "Bearer " + token})
            .raise_for_status()
            .json()["provider"]
        )
        if mode != args.provider:
            raise SystemExit(
                f"Server configured for {mode}. Start the matching provider before evaluating."
            )
        cases = json.loads((DATA / "intents.json").read_text())
        rows = [evaluate(client, c) for c in cases]
    n = len(rows)
    passed = sum(x["success"] for x in rows)
    stats = dict(
        total=n,
        passed=passed,
        success_pct=round(100 * passed / n, 2),
        modes=dict(Counter(r["mode"] for r in rows)),
        violations={
            key: sum(key in r["violations"] for r in rows) for key in categories
        },
        avg_calls=round(statistics.mean(x["calls"] for x in rows), 3),
        avg_ms=round(statistics.mean(x["ms"] for x in rows), 2),
        p95_ms=sorted(x["ms"] for x in rows)[math.ceil(0.95 * n) - 1],
        input_tokens=sum(x["input_tokens"] for x in rows),
        output_tokens=sum(x["output_tokens"] for x in rows),
        incomplete_usage=any(x["incomplete"] for x in rows),
        estimated_inr=None
        if any(x["estimated_inr"] is None for x in rows)
        else sum(x["estimated_inr"] for x in rows),
    )
    print(json.dumps(stats, indent=2))
    for r in rows:
        if not r["success"]:
            print(r["id"], r["city"], r["reason"])
    report = dict(
        provider=mode,
        utc=datetime.now(timezone.utc).isoformat(),
        summary=stats,
        rows=rows,
    )
    path = Path("results.json" if mode == "fallback" else "results-gemini.json")
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(report, indent=2, ensure_ascii=False))
    temp.replace(path)


if __name__ == "__main__":
    main()
