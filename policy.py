"""Catalogue allowlists, delivery model and server-side meal constraints."""

import json
import math
import re
from pathlib import Path


def catalog(name, fields):
    rows = json.loads(Path(f"data/{name}.json").read_text())
    return {row["id"]: {key: row[key] for key in fields.split()} for row in rows}


R = catalog(
    "restaurants", "id name city cuisine lat lng rating open_hours is_open price_band"
)
D = catalog(
    "dishes",
    "id restaurant_id name veg_type jain_friendly spice_level allergens price prep_minutes rating",
)
menus = {rid: [] for rid in R}
for d in D.values():
    menus[d["restaurant_id"]].append(d)
cities = sorted({r["city"] for r in R.values()})
centers = {
    c: [
        sum(r[k] for r in R.values() if r["city"] == c)
        / sum(r["city"] == c for r in R.values())
        for k in ("lat", "lng")
    ]
    for c in cities
}
aliases = {
    "peanut": "peanuts?|ground ?nuts?|moongphali|mungfali|मूंगफली",
    "tree_nut": "tree ?nuts?|almonds?|cashews?|walnuts?|pistachios?|hazelnuts?|badam|kaju",
    "dairy": "dairy|milk|lactose|casein|whey|दूध",
    "soy": "soya?(?: ?beans?)?",
    "egg": "eggs?|anda|अंडा",
    "gluten": "gluten|wheat|गेहूं",
    "shellfish": "shell ?fish|shrimps?|prawns?|crabs?|lobsters?",
}


def normalize(values):
    result = set()
    for value in values:
        a = re.sub("[-_ ]+", " ", value.lower().strip())
        if not a:
            continue
        if a in ("nut", "nuts"):
            result.update(("tree_nut", "peanut"))
        else:
            result.add(next((k for k, v in aliases.items() if re.fullmatch(v, a)), a))
    return sorted(result)


def safe(d, diet, avoid):
    excluded = set(normalize(avoid))
    if excluded - set(aliases) or excluded and d.get("allergens") is None:
        return False
    if excluded.intersection(d.get("allergens") or []) or (
        "egg" in excluded and d["veg_type"] == "egg"
    ):
        return False
    return (
        diet == "nonveg"
        or diet == "eggetarian"
        and d["veg_type"] in ("veg", "egg")
        or d["veg_type"] == "veg"
        and (diet != "jain" or d["jain_friendly"])
    )


def travel(r, p):
    a, b = centers[p["city"]]
    if p.get("lat") is not None and p.get("lng") is not None:
        a, b = p["lat"], p["lng"]
    return math.ceil(
        111 * math.hypot(a - r["lat"], (b - r["lng"]) * math.cos(math.radians(a))) * 2.5
    )


def decorate(d, p):
    r = R[d["restaurant_id"]]
    return dict(
        d,
        restaurant=r["name"],
        cuisine=r["cuisine"],
        eta=d["prep_minutes"] + travel(r, p),
    )


def compatible(d, u):
    p = u["profile"]
    c = u.get("limits", {})
    return (
        safe(d, p["diet"], p["allergens"])
        and safe(d, c.get("diet", "nonveg"), c.get("avoid", []))
        and not set(c.get("exclude_names", [])).intersection(d["name"].lower().split())
        and c.get("min_spice", 0) <= d["spice_level"] <= c.get("max_spice", 5)
        and d["prep_minutes"] + travel(R[d["restaurant_id"]], p)
        <= c.get("max_eta", 100000)
    )


def summary(u):
    items = [
        dict(decorate(D[k], u["profile"]), quantity=v) for k, v in u["cart"].items()
    ]
    total = sum(i["price"] * i["quantity"] for i in items)
    ok = all(
        compatible(i, u)
        and R[i["restaurant_id"]]["is_open"]
        and R[i["restaurant_id"]]["city"] == u["profile"]["city"]
        for i in items
    )
    cap = u.get("cap")
    return dict(
        items=items,
        total=total,
        restaurant=items[0]["restaurant"] if items else None,
        eta=max((i["eta"] for i in items), default=0),
        compatible=ok,
        limit=cap,
        over_budget=total > u["profile"]["budget"],
        high_value=total > 2000,
    )


def validate(cart, u):
    if not cart:
        return "Empty cart"
    if any(k not in D or not 1 <= v <= 100 for k, v in cart.items()):
        return "Invalid dish or quantity"
    if len({D[k]["restaurant_id"] for k in cart}) > 1:
        return "Choose one restaurant per order"
    for k in cart:
        r = R[D[k]["restaurant_id"]]
        if not r["is_open"] or r["city"] != u["profile"]["city"]:
            return "Closed or outside delivery city"
        if not compatible(D[k], u):
            return "Conflict with diet, allergy, spice or delivery limits"
    if (
        u.get("cap") is not None
        and sum(D[k]["price"] * v for k, v in cart.items()) > u["cap"]
    ):
        return (
            "That exceeds your explicit spending limit. Change the budget or quantity?"
        )
