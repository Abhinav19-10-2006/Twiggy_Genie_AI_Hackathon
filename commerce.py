"""The same registered tools serve Gemini, the local planner, REST and Streamable HTTP."""

import json
import secrets
import time
from typing import Annotated, Literal

from mcp.server.fastmcp import FastMCP
from pydantic import BaseModel, ConfigDict, Field

import groups
from auth import Allergies, Diet
from policy import D, R, compatible, decorate, menus, safe, summary, validate
from storage import db, digest, identity, read, state

mcp = FastMCP(
    "Twiggy",
    host="0.0.0.0",
    stateless_http=True,
    json_response=True,
    log_level="WARNING",
)
remote = mcp.streamable_http_app()


class Dish(BaseModel, extra="allow"):
    id: str
    restaurant_id: str
    name: str
    veg_type: Literal["veg", "egg", "nonveg"]
    jain_friendly: bool
    allergens: list[str] | None
    rating: float
    price: int
    spice_level: int
    prep_minutes: int
    eta: int | None = Field(None, exclude_if=lambda v: v is None)
    restaurant: str | None = Field(None, exclude_if=lambda v: v is None)
    quantity: int | None = Field(None, exclude_if=lambda v: v is None)


class Restaurant(BaseModel, extra="allow"):
    id: str
    name: str
    city: str
    is_open: bool
    rating: float
    cuisine: str


class Match(Restaurant):
    dishes: list[Dish]


class Search(BaseModel):
    restaurants: list[Match]
    count: int
    listed_in_city: bool | None = None


class Result(BaseModel):
    model_config = ConfigDict(extra="forbid")
    error: str | None = Field(None, exclude_if=lambda x: x is None)


class Menu(Result):
    restaurant: Restaurant | None = Field(None, exclude_if=lambda x: x is None)
    dishes: list[Dish] = []


Status = Literal[
    "PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED", "CANCELLED"
]


class Cart(Result):
    items: list[Dish] = []
    total: int = 0
    restaurant: str | None = None
    eta: int = 0
    compatible: bool = False
    limit: int | None = None
    over_budget: bool = False
    high_value: bool = False


class Preview(Cart):
    confirmation_id: str | None = Field(None, exclude_if=lambda v: v is None)
    expires: float | None = None
    asked: bool = False


class Order(Cart):
    order_id: str | None = Field(None, exclude_if=lambda v: v is None)
    created: float | None = None
    status: Status | None = None
    again: bool = False
    group: bool = False


Spice = Annotated[int, Field(ge=0, le=5)]
Filter = Annotated[str, Field(max_length=100)]
DishID = Annotated[str, Field(pattern=r"^D[0-9]{4}$")]
Minutes = Annotated[int, Field(ge=0, le=100000)]


class Line(BaseModel):
    dish_id: DishID
    quantity: int = Field(ge=1, le=100)


@mcp.tool()
async def search_restaurants(
    query: Filter = "",
    cuisine: Filter = "",
    veg: bool = False,
    max_price: Annotated[int, Field(ge=0)] = 100000,
    min_rating: Annotated[float, Field(ge=0, le=5)] = 0,
    max_eta: Minutes = 100000,
    city: Filter = "",
    diet: Diet = "nonveg",
    allergens: Allergies | None = None,
    min_spice: Spice = 0,
    max_spice: Spice = 5,
    max_prep: Minutes = 999,
    restaurant_id: Filter = "",
    min_price: Annotated[int, Field(ge=0)] = 0,
    dish_query: Filter = "",
) -> Search:
    """Find open local restaurants. dish_query matches dish words only. listed_in_city indicates catalogue presence before filters, never eligibility. Dish price bounds are inclusive INR. Allergen data is declared only."""
    u = read()
    p = u["profile"]
    found = []
    words = set(dish_query.lower().replace("biriyani", "biryani").split())
    local_ids = (
        {
            d["id"]
            for d in D.values()
            if R[d["restaurant_id"]]["city"] == p["city"]
            and words <= set(d["name"].lower().split())
        }
        if words
        else None
    )
    for r in R.values():
        if (
            not r["is_open"]
            or r["city"] != p["city"]
            or city
            and city.lower() != r["city"].lower()
        ):
            continue
        if restaurant_id and r["id"] != restaurant_id:
            continue
        if cuisine.lower() not in r["cuisine"].lower() or r["rating"] < min_rating:
            continue
        matches = [
            i
            for d in menus[r["id"]]
            if (local_ids is None or d["id"] in local_ids)
            and compatible(d, u)
            and safe(d, diet, allergens or [])
            and (not veg or d["veg_type"] == "veg")
            and min_price <= d["price"] <= max_price
            and d["prep_minutes"] <= max_prep
            and min_spice <= d["spice_level"] <= max_spice
            and query.lower()
            in (r["name"] + " " + r["cuisine"] + " " + d["name"]).lower()
            and (i := decorate(d, p))["eta"] <= max_eta
        ]
        if matches:
            found.append(dict(r, dishes=matches))
    return dict(
        restaurants=sorted(found, key=lambda r: -r["rating"]),
        count=sum(len(r["dishes"]) for r in found),
        listed_in_city=bool(local_ids) if words else None,
    )


@mcp.tool()
async def get_menu(restaurant_id: Annotated[str, Field(pattern="^R[0-9]{3}$")]) -> Menu:
    """Get local menu, declared allergens, prep and ETA. Check is_open before offering an item."""
    u = read()
    r = R.get(restaurant_id)
    if not r or r["city"] != u["profile"]["city"]:
        return {"error": "Unknown or out-of-city restaurant"}
    return dict(
        restaurant=r,
        dishes=[
            decorate(d, u["profile"]) for d in menus[restaurant_id] if compatible(d, u)
        ],
    )


@mcp.tool()
async def add_to_cart(
    dish_id: DishID,
    quantity: Annotated[int, Field(ge=0, le=100)] = 1,
    mode: Literal["add", "set", "replace", "swap", "clear"] = "add",
    remove_id: Filter = "",
    additional: Annotated[list[Line], Field(max_length=24)] | None = None,
) -> Cart:
    """Add units by default. Set zero to remove, swap remove_id for dish_id. Only replace or clear the entire basket if explicitly requested. Additional lines are atomic. Review over_budget before checkout."""
    with state() as u:
        if dish_id not in D:
            return {"error": "Invalid dish"}
        cart = {} if mode in ("replace", "clear") else u["cart"].copy()
        if mode == "swap":
            if remove_id not in cart:
                return {"error": "Select an existing item to swap"}
            del cart[remove_id]
        if mode != "clear":
            n = quantity + (cart.get(dish_id, 0) if mode in ("add", "swap") else 0)
            if n:
                cart[dish_id] = n
            else:
                cart.pop(dish_id, None)
            for line in additional or []:
                cart[line.dish_id] = cart.get(line.dish_id, 0) + line.quantity
            reducing = (
                mode == "set" and n <= u["cart"].get(dish_id, 0) and not additional
            )
            if cart and not reducing and (error := validate(cart, u)):
                return {"error": error}
        u.update(cart=cart, preview=None)
        return summary(u)


@mcp.tool()
async def view_cart() -> Cart:
    """Read quantities, total INR, profile compatibility, explicit limit and ETA."""
    return summary(read())


def reviewed(u, group):
    g = None
    if group:
        g, error = groups.checkout(u)
        if error:
            return None, error
        u = dict(u, cart=groups.combined(g))
    if error := validate(u["cart"], u):
        return None, error
    order = summary(u)
    stamp = digest(
        json.dumps(
            [
                identity.get(),
                u["profile"],
                order,
                u["limits"],
                u["group"] if group else None,
                g and g["version"],
            ],
            sort_keys=True,
        )
    )
    return order, stamp


@mcp.tool()
async def preview_order(group: bool = False) -> Preview:
    """Show the entire preview including total and budget warning. Obtain explicit user approval. Group checkout is organizer-only. ID expires in five minutes."""
    with state() as u:
        order, stamp = reviewed(u, group)
        u["preview"] = None
        if not order:
            return {"error": stamp}
        data = dict(
            confirmation_id=secrets.token_urlsafe(32),
            expires=time.time() + 300,
            asked=False,
        )
        u["preview"] = dict(data, stamp=stamp, group=group, chat=False)
        return {**order, **data}


@mcp.tool()
async def place_order(
    confirmation_id: Annotated[str, Field(min_length=1, max_length=128)],
    confirm_high_value: bool = False,
    accept_over_budget: bool = False,
) -> Order:
    """After explicit approval only. Over-budget requires specific consent. If again, obtain a separate second confirmation and retry with confirm_high_value=true."""
    with state() as u:
        v = u.get("preview")
        if (
            not v
            or not secrets.compare_digest(
                v["confirmation_id"].encode(), confirmation_id.encode()
            )
            or v["expires"] <= time.time()
        ):
            return {"error": "Preview again. Confirmation invalid or expired."}
        order, stamp = reviewed(u, v.get("group", False))
        if not order or stamp != v.get("stamp"):
            u["preview"] = None
            return {"error": "Cart or restrictions changed. Review again."}
        if order["over_budget"] and not accept_over_budget:
            return {"error": "Budget approval required"}
        if order["high_value"] and not (v["asked"] and confirm_high_value):
            v["asked"] = True
            return dict(
                order, error="Confirm again for orders above ₹2,000", again=True
            )
        oid = secrets.token_hex(8)
        order.update(
            order_id=oid, created=time.time(), status="PLACED", group=v["group"]
        )
        u["orders"][oid] = order
        if v["group"]:
            db.execute("DELETE FROM parties WHERE code=?", (u["group"],))
            u["group"] = None
        else:
            u["cart"] = {}
        u.update(
            preview=None,
            cap=None,
            limits={k: x for k, x in u["limits"].items() if k in ("avoid", "diet")},
        )
        return order


STAGES = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]


def status(u, oid=""):
    o = u["orders"].get(oid or next(reversed(u["orders"]), None))
    if not o:
        return {"error": "No such order"}
    if o["status"] != "CANCELLED":
        o["status"] = STAGES[max(0, min(4, int((time.time() - o["created"]) // 30)))]
    return o


@mcp.tool()
async def track_order(order_id: Filter = "") -> Order:
    """Read simulated status of your order, latest by default. Each stage lasts 30 seconds."""
    return status(read(), order_id)


@mcp.tool()
async def cancel_order(order_id: Filter = "") -> Order:
    """Cancel your order before dispatch only, latest by default. Require a direct cancellation request."""
    with state() as u:
        o = status(u, order_id)
        if o.get("status") in ("OUT_FOR_DELIVERY", "DELIVERED"):
            return {"error": "Already dispatched"}
        if "error" not in o:
            o["status"] = "CANCELLED"
        return o


async def invoke(name, **args):
    return (await mcp.call_tool(name, args))[1]
