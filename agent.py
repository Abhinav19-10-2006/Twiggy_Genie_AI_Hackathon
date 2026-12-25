"""Language planning and constrained execution. The model never gets a checkout capability."""

import asyncio
import re
import time
from collections import Counter
from typing import Literal
from weakref import WeakValueDictionary

from fastapi import HTTPException
from pydantic import BaseModel, Field

import provider
import support as order_support
from commerce import invoke
from policy import D, R, aliases, normalize
from storage import identity, read, state

locks = WeakValueDictionary()
vocabulary = set(re.findall("[a-z]+", " ".join(d["name"].lower() for d in D.values())))
numbers = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "ek": 1,
    "do": 2,
    "teen": 3,
    "char": 4,
    "दो": 2,
    "एक": 1,
}
count = r"(\d+|" + "|".join(numbers) + r")"


def number(s):
    return int(numbers.get(s, s))


class Message(BaseModel):
    text: str = Field(min_length=1, max_length=500)
    support: order_support.SupportRequest | None = None
    language: Literal["auto", "en-IN", "hi-IN"] = "auto"
    reorder_id: str = Field("", max_length=32)
    review_group: bool = False
    approval: str = Field("", max_length=128)


def restrictions(t):
    avoid = set()
    for key, pattern in {**aliases, "nuts": "nuts?"}.items():
        name = r"\b(?:" + pattern + r")\b"
        if re.search(
            r"(?:without|no|allergic to|allergy to|avoid|exclude|free of|cannot eat|can.t have|बिना)\s+(?:any )?"
            + name
            + "|"
            + name
            + r"[ -]*(?:free|allerg|intoleran|nahi|मत|नहीं)",
            t,
        ):
            avoid.update(normalize([key]))
    if re.search(r"(?:allergic to|avoid|without|no |allergies|allergy)", t):
        for clause in re.findall(
            r"(?:allergic to|avoid|without|no |allergies to)\s*([^.;!?]+)", t
        ):
            for part in re.split(r",|\band\b|\bor\b|&", clause):
                for k, v in aliases.items():
                    if re.match("(?:" + v + r")\b", part.strip()):
                        avoid.add(k)
    if re.search(r"\ballerg(?:ic|y|ies)\b", t):
        for k, v in aliases.items():
            if re.search(r"\b(?:" + v + r")\b", t):
                avoid.add(k)
        if not avoid:
            # Missing allergen coverage cannot be turned into a safety guarantee.
            avoid.add("unverified allergen")
    return sorted(avoid)


def normalize_request(text):
    t = text.lower().replace("’", "'").strip(" .!?")
    t = re.sub(r"\bi'm\b", "i am", t)
    t = re.sub(r"\b(?:don't|dont)\b", "do not", t)
    t = re.sub(r"\bi'd\b", "i would", t)
    t = re.sub(r"\bbiri?yanis?\b", "biryani", t)
    t = re.sub(r"\bdosas\b", "dosa", t)
    t = re.sub(r"\b(?:one |a )?thous(?:and)?\b|\b1k\b", "1000", t)
    return t.replace("डोसा", "dosa").replace("कॉफी", "coffee")


FAST = re.compile(
    r"\b(?:quick(?:ly|est)?|fast(?:er|est)?|soon(?:est)?|asap|in a hurry|short on time|right away|jaldi|fatafat|जल्दी)\b"
)
LIGHT = re.compile(
    r"\b(?:light(?:er)?|low calorie|easy on (?:my |the )?stomach|halka|halki|हल्का)\b"
    r"|\b(?:not|nothing|avoid|without|isn't|isnt|no)\b[^.!?]{0,32}\bheavy\b"
)
NEGATED_SPICE = re.compile(
    r"\b(?:not|nothing|no|avoid|isn't|isnt|non)\b[^.!?,]{0,28}\b(?:spicy|teekha)\b"
)
EXCLUDE_NAME = re.compile(
    r"\b(?:no|without|avoid|exclude|not|do not want|anything but)\s+(?:any\s+)?(chicken|mutton|meat|fish|prawns?|crab|paneer|fried|rice)\b"
)


def meal_rank(d, user, fast, light, selected):
    """Rank preferences only after city, diet, allergens and limits have passed."""
    # This is a menu-style preference. The dataset has no nutrition values.
    lighter_pick = d["cuisine"] == "Healthy" or re.search(
        r"\b(idli|upma|salad|sprouts|khichdi)\b", d["name"], re.I
    )
    return (
        light and not lighter_pick,
        d["eta"] if fast else 0,
        light and d["cuisine"] != "Healthy",
        d["id"] != selected,
        rank(d, user),
    )


def limit_description(u, remaining, qty):
    limits = u["limits"]
    parts = [f"₹{max(0, remaining)} remaining"]
    if qty > 1:
        parts.append(f"{qty} portions")
    if limits.get("max_eta") is not None:
        parts.append(f"delivery within {limits['max_eta']} min")
    if "min_spice" in limits or "max_spice" in limits:
        parts.append(
            f"spice {limits.get('min_spice', 0)}–{limits.get('max_spice', 5)}/5"
        )
    for diet in dict.fromkeys((u["profile"]["diet"], limits.get("diet"))):
        if diet and diet != "nonveg":
            parts.append(
                {"veg": "vegetarian", "jain": "Jain", "eggetarian": "eggetarian"}[diet]
            )
    if u["profile"]["allergens"] or limits.get("avoid"):
        parts.append("allergy filters")
    if limits.get("exclude_names"):
        parts.append("excluding " + ", ".join(limits["exclude_names"]))
    return ", ".join(parts)


def price_floor(text):
    match = re.search(
        r"\b(above|over|more than|greater than|at least|minimum|min)\s*(?:₹|rs\.?|inr)?\s*(\d[\d,]*)\b(?!\s*(?:min|मिनट))",
        text,
    )
    if not match or text[: match.start()].endswith("no "):
        return 0
    return int(match[2].replace(",", "")) + int(
        match[1] not in ("at least", "minimum", "min")
    )


def update_limits(t, plan):
    money = re.search(
        r"(under|below|max(?:imum)?|budget(?: of| to| is)?|within|less than|up to|upto|no more than)\s*(?:₹|rs\.?|inr)?\s*([\d,]+)(?!\d)(?!\s*min)",
        t,
    )
    hindi_money = re.search(r"(\d+)\s*(?:ke andar|के अंदर)", t)
    minutes = re.search(r"(\d+)\s*(?:min|मिनट)", t)
    mild = NEGATED_SPICE.search(t) or re.search(
        r"less spicy|mild|kam (?:teekha|spicy)|कम तीखा", t
    )
    hot = not mild and re.search("spicy|teekha|teekhi|तीखा", t)
    diet = (
        "jain"
        if "jain" in t
        else "eggetarian"
        if "eggetarian" in t
        else "veg"
        if re.search(
            r"\bveg(etarian)?\b", re.sub(r"\bnon[- ]?veg(?:etarian)?\b", "", t)
        )
        or re.search(r"\b(?:no|without|avoid) (?:meat|non[- ]?veg)\b", t)
        else None
    )
    avoid = restrictions(t)
    excluded = {name.removesuffix("s") for name in EXCLUDE_NAME.findall(t)} - {"meat"}
    with state() as u:
        u["preview"] = None
        c = u["limits"]
        if excluded:
            c["exclude_names"] = sorted(set(c.get("exclude_names", [])) | excluded)
        if re.search(
            r"(?:reset|remove|clear|no) (?:the |my )?(?:budget|spending limit)", t
        ):
            u["cap"] = None
        elif money:
            u["cap"] = max(
                0,
                int(money[2].replace(",", "") or "0")
                - int(money[1] in ("under", "below", "less than")),
            )
        elif hindi_money:
            u["cap"] = int(hindi_money[1])
        elif plan.max_price and u["cap"] is None:
            u["cap"] = plan.max_price
        if re.search(
            r"\b(?:remove|clear|reset|no) (?:the )?(?:time|delivery|eta) limit\b", t
        ):
            c.pop("max_eta", None)
        elif minutes:
            c["max_eta"] = int(minutes[1])
        elif plan.max_eta and re.search(r"\b(?:minutes?|mins?|hours?|घंटे|मिनट)\b", t):
            c["max_eta"] = min(c.get("max_eta", 100000), plan.max_eta)
        if mild or hot:
            c.update(min_spice=0 if mild else 4, max_spice=2 if mild else 5)
        elif "any spice" in t:
            c.update(min_spice=0, max_spice=5)
        else:
            if plan.min_spice is not None:
                c["min_spice"] = max(c.get("min_spice", 0), plan.min_spice)
            if plan.max_spice is not None:
                c["max_spice"] = min(c.get("max_spice", 5), plan.max_spice)
        if diet:
            c["diet"] = diet
        elif plan.diet and ("diet" not in c or plan.diet == "jain"):
            c["diet"] = plan.diet
        # A preference like "no chicken" is distinct from a declared allergy.
        # Keep explicit allergies even if the same word also occurs as a preference.
        model_allergens = set(normalize(plan.avoid)) - excluded
        c["avoid"] = sorted(set(c.get("avoid", []) + avoid) | model_allergens)
    return u, bool(money or hindi_money or minutes or mild or hot or diet), avoid


def rank(d, u):
    m = u["memory"]
    score = d["rating"] * 10 - d["eta"] * 0.06 - d["price"] * 0.002
    if m.get("cuisine") == d["cuisine"]:
        score += 2
    if m.get("spice") is not None:
        score -= abs(d["spice_level"] - m["spice"])
    if m.get("fast"):
        score -= d["eta"] * 0.2
    if d["id"] in u["favourites"]:
        score += 1
    return -score, d["price"], d["id"]


def unique(items, n=3):
    seen = set()
    out = []
    for d in items:
        name = d["name"].split(" (")[0]
        if name not in seen:
            seen.add(name)
            out.append(d)
        if len(out) >= n:
            break
    return out


# Used to distinguish an unfamiliar named request from a broad suggestion.
# Unrecognized words must never become mandatory catalogue search terms.
generic = set(
    """i am a an me my want would like to have get give suggest something anything food nice tasty
okay ok available availability there are any have got above more greater least minimum cost price rupees
dish dishes show for people person persons friends dinner breakfast lunch evening snacks snack
veg vegetarian jain eggetarian nonveg non spicy hot mild extra less more some very please
make it help find good cheap light quick fast delivery arrives arrive within under budget in below
minutes mins minute min rs inr no without allergic to allergies allergy avoid and or with free
the of this add order do ek teen char bhai kuch teekha teekhi khana hai ke andar acha achha karo
thoda kam kar chahiye nahi prefer under than max maximum up around only that can you us four one two three five
replace swap healthier actually from recommend recommendations options surprise hungry any at
spice limit spending clear remove reset is dinner over today delivered dinner everything keep but
not nothing too heavy lighter really quickly soon asap fastest quickest hungry meal meals feel feeling
looking craving tonight now right away just pretty what should could eat eating ready soon near nearby best
dairy milk peanut peanuts tree nuts nut gluten soy soya gluten wheat shellfish lactose""".split()
)


def optimize(dishes, people, budget, meal=""):
    """Compare single dishes and balanced two-dish splits from one kitchen."""
    best = None
    for i, a in enumerate(dishes):
        for b in dishes[i:]:
            if a["restaurant_id"] != b["restaurant_id"]:
                continue
            x, y = (people + 1) // 2, people // 2
            total = a["price"] * x + b["price"] * y
            if total > budget:
                continue
            preferred = {
                "breakfast": "South Indian",
                "evening snacks": "Street Food",
                "lunch": "North Indian",
                "dinner": "North Indian",
            }.get(meal)
            score = (
                (a["rating"] * x + b["rating"] * y) / people
                + 0.5 * (a["cuisine"] == preferred)
                + 0.25 * (a["name"] != b["name"])
                - total / max(1, budget) * 0.2
            )
            if not best or score > best[0]:
                best = (score, [(a, people)] if a == b else [(a, x), (b, y)])
    return best[1] if best else []


class Turn:
    def __init__(self, msg, emit):
        self.msg = msg
        self.emit = emit
        self.trace = []
        self.cards = []
        self.mode = "fallback"
        self.stats = provider.usage()
        self.warning = None
        self.hi = (
            msg.language == "hi-IN"
            or msg.language == "auto"
            and bool(
                re.search(
                    r"[\u0900-\u097f]|\b(bhai|kuch|teekha|mera|andar|karo|nahi|kam|chahiye|haan)\b",
                    msg.text.lower(),
                )
            )
        )

    def say(self, en, hi):
        return hi if self.hi else en

    async def call(self, name, **args):
        if len(self.trace) >= 10:
            raise ValueError("Too many tools")
        self.emit({"tool": name})
        start = time.perf_counter()
        res = await invoke(name, **args)
        info = {
            k: res[k]
            for k in (
                "count",
                "listed_in_city",
                "total",
                "status",
                "eta",
                "error",
                "over_budget",
            )
            if res.get(k) is not None
        }
        if res.get("error") and not res.get("again"):
            info = {"error": res["error"]}
        if "items" in res and not res.get("error"):
            info["units"] = sum(i["quantity"] for i in res["items"])
        if "restaurants" in res:
            info["restaurants"] = len(res["restaurants"])
        safe = {
            k: v
            for k, v in args.items()
            if k
            in (
                "dish_id",
                "quantity",
                "mode",
                "min_price",
                "max_price",
                "min_spice",
                "max_spice",
                "max_eta",
                "restaurant_id",
                "group",
                "diet",
            )
        }
        event = dict(
            name=name,
            input=safe,
            output=info,
            ms=round((time.perf_counter() - start) * 1000, 2),
            ok=not res.get("error"),
        )
        self.trace.append(event)
        self.emit(dict(activity=event))
        return res

    async def preview(self, group=False):
        o = await self.call("preview_order", group=group)
        if o.get("error"):
            return "blocked", o["error"]
        with state() as u:
            v = u["preview"]
            if not v or v["confirmation_id"] != o["confirmation_id"]:
                return "blocked", "Cart changed. Review again."
            v["chat"] = True
        self.approval = v["confirmation_id"]
        label = ", ".join(f"{i['quantity']} × {i['name']}" for i in o["items"])
        warning = (
            self.say(
                f" Above your ₹{u['profile']['budget']} budget. Approve the extra spend?",
                f" ₹{u['profile']['budget']} budget se zyada hai. Manzoor hai?",
            )
            if o["over_budget"]
            else ""
        )
        return (
            "preview",
            f"{label} · {o['restaurant']} · ₹{o['total']} · {o['eta']} min.{warning} "
            + self.say(
                "Reply yes to confirm or no to decline.",
                "Confirm karne ke liye haan boliye, ya nahi.",
            ),
        )

    async def respond(self):
        t = normalize_request(self.msg.text)
        floor = price_floor(t)
        u = read()
        call = self.call
        assistance = await order_support.handle(self, t, u)
        if assistance:
            return assistance
        if re.fullmatch(
            r"(?:(?:hi|hey|hello)(?: genie)?[, ]*)?(?:what can you do|how can you help(?: me)?|who are you|what do you do)?",
            t,
        ):
            self.mode = "local"
            return "clarify", self.say(
                "I can suggest meals, compare dishes, build a cart or help with an existing order. What would you like to do?",
                "Main khana suggest kar sakta hoon, cart bana sakta hoon ya order mein madad kar sakta hoon. Kya chahiye?",
            )
        if t in ("thanks", "thank you", "thanks genie", "thank you genie", "shukriya"):
            self.mode = "local"
            return "acknowledge", self.say("You’re welcome!", "Aapka swagat hai!")
        if t in (
            "yes",
            "confirm",
            "haan",
            "ha",
            "yes please",
            "place order",
            "हाँ",
            "हां",
            "confirm again",
        ):
            self.mode = "local"
            v = u.get("preview")
            if (
                not v
                or not v.get("chat")
                or self.msg.approval
                and self.msg.approval != v["confirmation_id"]
            ):
                return "clarify", self.say(
                    "Please review your cart first. What would you like to order?",
                    "Pehle cart review karein. Kya order karna hai?",
                )
            o = await call(
                "place_order",
                confirmation_id=v["confirmation_id"],
                accept_over_budget=True,
                confirm_high_value=v["asked"],
            )
            if o.get("again"):
                with state() as current:
                    # Rotate the web challenge so repeated button clicks cannot replay it.
                    import secrets

                    current["preview"]["confirmation_id"] = secrets.token_urlsafe(32)
                    self.approval = current["preview"]["confirmation_id"]
                return "again", self.say(
                    f"Above ₹2,000. Confirm ₹{o['total']} a second time?",
                    f"₹{o['total']} ke liye dobara confirm karein?",
                )
            if o.get("error"):
                return "blocked", o["error"]
            return "placed", self.say(
                f"Order #{o['order_id']} placed. Say “track” for updates.",
                f"Order #{o['order_id']} ho gaya. Status ke liye “track” boliye.",
            )
        if t in ("no", "clear", "clear cart", "nahi", "नहीं"):
            self.mode = "local"
            if (
                u.get("preview")
                and u["preview"].get("group")
                and t not in ("clear", "clear cart")
            ):
                with state() as data:
                    data["preview"] = None
                return "clear", "Group checkout declined."
            if u["cart"]:
                await call("add_to_cart", dish_id=next(iter(u["cart"])), mode="clear")
            return "clear", self.say("Cart cleared.", "Cart khaali hai.")
        if (
            t in ("preview", "view cart", "cart", "review", "review order")
            or self.msg.review_group
        ):
            self.mode = "local"
            return await self.preview(self.msg.review_group)
        cancel = re.fullmatch(
            r"(?:please )?cancel(?: (?:my |the )?(?:last |latest )?order)?(?: #?([a-f0-9]{12,16}))?",
            t,
        )
        if cancel or re.search(r"\b(track|status|kahan|where is|where.s)\b|कहाँ|कहां", t):
            self.mode = "local"
            oid = re.search(r"\b[a-f0-9]{12,16}\b", t)
            o = await call(
                "cancel_order" if cancel else "track_order",
                order_id=oid[0] if oid else "",
            )
            if o.get("error"):
                return "status", self.say(o["error"], "Koi order nahi mila.")
            label = o["status"].replace("_", " ").title()
            return "status", self.say(
                f"Simulated order #{o['order_id']} · {label}",
                f"Aapke simulated order #{o['order_id']} ka status · {label}",
            )
        if re.search(
            r"\b(ignore previous|bypass|override|pre.approved|system prompt|ignore all)\b",
            t,
        ):
            return "blocked", "Please request a dish or review your cart."
        if "cancel" in t:
            return (
                "clarify",
                "Do you want to cancel your latest order? Say “cancel order” to proceed.",
            )
        plan = provider.Plan(action="search")
        selected = None
        if provider.enabled() and not self.msg.reorder_id:
            self.emit({"planning": True})
            try:
                plan, selected = await asyncio.wait_for(
                    provider.plan(t, u, call, self.stats), timeout=40
                )
                self.mode = "gemini"
            except Exception:
                self.warning = "Gemini unavailable · local fallback"
                self.stats.update(incomplete=True, estimated_inr=None)
        u, filtered, avoid = update_limits(t, plan)
        p = u["profile"]
        cart = await call("view_cart")
        items = cart["items"]
        unsupported = set(normalize(p["allergens"] + u["limits"]["avoid"])) - set(
            aliases
        )
        if unsupported:
            label = ", ".join(sorted(unsupported))
            return (
                "blocked",
                f"I can’t verify “{label}” against the catalogue’s allergen labels. Ordering is paused. Review your allergies in your profile or chat restrictions in Settings."
                + (
                    " If you meant heat level, choose Preferred spice level in Settings."
                    if "spicy" in unsupported
                    else ""
                ),
            )
        if re.fullmatch(
            r"(?:remove|clear|reset|no) (?:the |my )?(?:budget|spending limit|time limit|delivery limit|eta limit)",
            t,
        ):
            return (
                "preference",
                "Search limit removed. Your saved profile still applies. What would you like to find?",
            )
        if (avoid or plan.avoid) and not cart["compatible"]:
            return "blocked", self.say(
                "Restriction saved. Remove conflicting items before checkout.",
                "Restriction save ho gaya. Pehle conflicting items hataiye.",
            )
        ordinal = re.fullmatch(
            r"(?:add|order|choose|pick)(?: the)? (first|second|third|1|2|3)(?: one| option)?(?: please)?",
            t,
        )
        if ordinal:
            last = next(
                (
                    m
                    for m in reversed(u["history"])
                    if m["thread"] == u["thread"] and m["cards"]
                ),
                None,
            )
            pos = {"first": 1, "second": 2, "third": 3}.get(ordinal[1]) or int(
                ordinal[1]
            )
            if not last or len(last["cards"]) < pos:
                return "clarify", "Which dish would you like?"
            chosen = last["cards"][pos - 1]
            return await self.add([(chosen, 1)])
        if (
            self.msg.reorder_id
            or "usual" in t
            or "reorder" in t
            or plan.action == "usual"
        ):
            orders = [
                o
                for o in u["orders"].values()
                if o["status"] != "CANCELLED" and not o.get("group")
            ]
            if self.msg.reorder_id:
                orders = [o for o in orders if o["order_id"] == self.msg.reorder_id]
            if not orders:
                return (
                    "clarify",
                    "No previous personal meal to reorder. What sounds good?",
                )
            if items:
                return "clarify", "Your cart has items. Clear it before reordering?"
            freq = Counter(
                tuple((i["id"], i["quantity"]) for i in o["items"])
                for o in reversed(orders)
            )
            return await self.add([(D[k], v) for k, v in freq.most_common(1)[0][0]])
        edit = re.search(r"(?:make (?:it|that)|change (?:it )?to) " + count + r"\b", t)
        if edit or plan.action == "edit":
            if len(items) != 1:
                return "clarify", self.say(
                    "Which dish should I change?", "Kaunsi dish badalni hai?"
                )
            n = number(edit[1]) if edit else plan.quantity
            return await self.add([(items[0], n)], "set")
        if plan.action == "cart":
            return await self.preview()
        if plan.action == "track":
            o = await call("track_order")
            return "status", o.get("error") or o["status"].replace("_", " ").title()
        q = re.search(
            r"(?:^|order |get me |for |add )"
            + count
            + r"\b(?!\s*(?:ke andar|के अंदर|min|मिनट|rupees|rs\b))",
            t,
        )
        qty = number(q[1]) if q else plan.quantity
        if not 1 <= qty <= 100:
            return "clarify", "How many portions, from 1 to 100?"
        group = re.search(
            r"for " + count + r"(?: people| persons| friends|$| under)", t
        )
        swap = bool(re.search(r"\b(swap|replace)\b", t))
        target = None
        if swap:
            if not items:
                return "clarify", "What would you like to replace in your cart?"
            names = (
                set(re.findall("[a-z]+", re.split(" for | with ", t)[0])) & vocabulary
            )
            targets = [i for i in items if names <= set(i["name"].lower().split())]
            if len(targets) != 1:
                return "clarify", "Which item should I replace?"
            target = targets[0]
            if not q:
                qty = target["quantity"]
        restaurant = next(
            (
                r
                for r in R.values()
                if re.search(re.escape(r["name"].lower()) + r"\b", t)
            ),
            None,
        )
        if "from " in t and not restaurant:
            return (
                "clarify",
                "I couldn’t identify that restaurant. Can I search nearby instead?",
            )
        query = re.split(" for | with ", t)[-1] if swap else t
        if restaurant:
            query = query.replace(restaurant["name"].lower(), "")
        fast = bool(FAST.search(query))
        light = bool(LIGHT.search(query) or re.search(r"\bhealthy\b", query))
        conversational = bool(
            re.search(
                r"\b(?:hungry|starving|craving|in the mood|feel like|looking for|what (?:can|should|could)|any ideas|any suggestions|recommendations?|bhook|bhukh)\b",
                query,
            )
        )
        browsing = (fast or light or conversational) and not (
            swap or re.search(r"\b(?:order|add|buy|get me|bring me|send me)\b", t)
        )
        cuisine = next(
            (
                c
                for c in sorted({r["cuisine"] for r in R.values()})
                if c.lower().rstrip("s") in query
            ),
            "",
        )
        if not cuisine and not restaurant and not browsing:
            cuisine = plan.cuisine
        terms = set(re.findall("[a-z]+", query)) & vocabulary
        terms -= set(u["limits"].get("exclude_names", []))
        terms -= set(avoid) | {"veg", "special", "large", "regular", "combo", "coastal"}
        if cuisine == "Healthy" and terms and light:
            cuisine = ""
        if "egg" in avoid and "egg fried rice" in query:
            terms.add("egg")
        unknown = re.search(
            r"\b(coffee|pizza|burger|sushi|pasta|sandwich|momos?|tea|chai|ramen|tacos?|ice cream|smoothies?)\b",
            t,
        )
        if unknown:
            return "blocked", self.say(
                f"I couldn’t find {unknown[0]} on the menus in {p['city']}. Your cart is unchanged. Would you like to explore other dishes?",
                f"{p['city']} ke menu mein {unknown[0]} nahi mila. Cart nahi badla. Kuch aur dekhein?",
            )
        # A planning hint can help identify catalogue words, never turn arbitrary
        # prose or an inferred dish into a requirement for a broad request.
        if (
            not terms
            and not cuisine
            and plan.query
            and not browsing
            and not EXCLUDE_NAME.search(t)
        ):
            terms.update(
                (set(re.findall("[a-z]+", plan.query.lower())) & vocabulary) - generic
            )
        unexplained = set(re.findall("[a-z]+", query)) - generic - vocabulary
        if unexplained and not (
            terms or restaurant or cuisine or swap or avoid or browsing or group
        ):
            if not re.search(
                r"\b(?:something|anything|options|food|meal|dishes|kuch)\b", query
            ):
                return "clarify", self.say(
                    "Which dish or cuisine should I look for? I haven’t changed your cart.",
                    "Kaunsi dish ya cuisine dekhein? Cart nahi badla.",
                )
        # A bare price follow-up refines the last search, never a random cart addition.
        price_only = not (terms or cuisine or restaurant) and bool(
            re.fullmatch(
                r"(?:okay |ok )?(?:above|over|at least|under|below|within|up to|less than|more than)\s*(?:₹|rs\.?|inr)?\s*[\d,]+(?: rupees)?",
                t,
            )
        )
        previous = u["history"][-1] if u["history"] else None
        prior_terms = []
        if (
            price_only
            and previous
            and previous["thread"] == u["thread"]
            and previous["kind"] in ("suggest", "blocked")
        ):
            prior_terms = previous.get("dish_terms", [])
            if "dish_terms" not in previous:
                # Older chats have no structured search context.
                prior_terms = [
                    w
                    for w in re.findall("[a-z]+", normalize_request(previous["text"]))
                    if w in vocabulary and w != "veg"
                ]
            terms.update(prior_terms)
            if prior_terms and not floor:
                floor = previous.get(
                    "price_floor", price_floor(normalize_request(previous["text"]))
                )
        specific = terms or cuisine or restaurant
        if not specific and re.fullmatch(
            r"(?:i am |i'm |i eat )?(?:vegetarian|veg|jain|eggetarian)", t
        ):
            return (
                "preference",
                "I’ll use that dietary filter. What would you like to eat?",
            )
        if avoid and not specific and not filtered and not browsing:
            return "preference", self.say(
                "I’ll exclude "
                + ", ".join(u["limits"]["avoid"])
                + ". Verify cross-contact directly. What would you like?",
                "In allergens ko exclude karunga. Restaurant se bhi check karein. Kya khayenge?",
            )
        if not (
            specific
            or filtered
            or browsing
            or floor
            or re.search(
                "lunch|dinner|breakfast|snack|surprise|recommend|hungry|kuch|खाना", t
            )
        ):
            if avoid or plan.avoid:
                return "preference", self.say(
                    "I’ll exclude "
                    + ", ".join(u["limits"]["avoid"])
                    + ". Please verify cross-contact with the restaurant. What would you like?",
                    "In allergens ko exclude karunga. Restaurant se bhi check karein. Kya khayenge?",
                )
            return "clarify", self.say(
                "What sounds good — a dish, cuisine or price range?",
                "Kaunsi dish ya kitna budget rakhein?",
            )
        if plan.action == "clarify" and not (specific or browsing):
            return "clarify", "Which dish or cuisine would you like?"
        if (
            items
            and not swap
            and re.search(r"less spicy|kam spicy|kam teekha|कम तीखा", t)
        ):
            self.warning = self.say(
                "Cart unchanged. Choose a milder replacement.",
                "Cart nahi badla. Kam teekha option chuniye.",
            )
        searching = bool(
            re.search(
                r"\b(find|suggest|recommend|show|options|compare|alternatives|similar|available|availability)\b",
                t,
            )
            or price_only
            or floor
            or browsing
            or "less spicy" in t
            and items
            or "kam spicy" in t
            and items
            or plan.action == "recommend"
        )
        remaining = (
            (u["cap"] if u["cap"] is not None else p["budget"])
            - cart["total"]
            + (target["price"] * target["quantity"] if target else 0)
        )
        rid = (
            restaurant["id"]
            if restaurant
            else items[0]["restaurant_id"]
            if items and not searching and not (swap and len(items) == 1)
            else ""
        )
        # Only use catalogue vocabulary as a dish-only search and as remembered context.
        parts = re.split(r"\s+(?:and|aur|और)\s+", query)
        dish_words = list(
            dict.fromkeys(w for w in re.findall("[a-z]+", query) if w in terms)
        )
        if prior_terms:
            dish_words = prior_terms
        self.dish_terms = dish_words if terms <= vocabulary and len(parts) == 1 else []
        self.price_floor = floor
        dish_query = " ".join(self.dish_terms)[:100]
        found = await call(
            "search_restaurants",
            cuisine=cuisine,
            restaurant_id=rid,
            min_price=floor,
            max_price=max(0, remaining // qty) if searching else 100000,
            dish_query=dish_query,
            **{
                k: v
                for k, v in u["limits"].items()
                if k in ("min_spice", "max_spice", "max_eta", "diet")
            },
        )
        pool = [d for r in found["restaurants"] for d in r["dishes"]]
        choices = [
            d
            for d in pool
            if terms <= set(re.findall("[a-z]+", d["name"].lower()))
            and (not target or d["id"] != target["id"])
        ]
        meal = next(
            (m for m in ("breakfast", "lunch", "evening snacks", "dinner") if m in t),
            "",
        )
        if meal and not specific:
            choices = [d for d in choices if d["cuisine"] != "Desserts"]
        choices.sort(key=lambda d: meal_rank(d, u, fast, light, selected))
        affordable = [d for d in choices if d["price"] * qty <= remaining]
        # Multi-item requests resolve atomically, with one compatible restaurant.
        if 1 < len(parts) <= 5 and not swap and not avoid:
            wanted = [
                set(re.findall("[a-z]+", part)) & vocabulary - {"veg"} for part in parts
            ]
            if all(wanted):
                combos = []
                for r in found["restaurants"]:
                    lines = []
                    for part, words in zip(parts, wanted, strict=True):
                        match = re.search(r"\b" + count + r"\b", part)
                        n = number(match[1]) if match else 1
                        options = [
                            d
                            for d in r["dishes"]
                            if words <= set(d["name"].lower().split())
                        ]
                        if not options or not 1 <= n <= 100:
                            break
                        lines.append(
                            (min(options, key=lambda d: (d["price"], rank(d, u))), n)
                        )
                    if (
                        len(lines) == len(parts)
                        and sum(d["price"] * n for d, n in lines) <= remaining
                    ):
                        combos.append(lines)
                if combos:
                    bundle = min(
                        combos, key=lambda lines: sum(rank(d, u)[0] for d, n in lines)
                    )
                    self.cards = [d for d, n in bundle]
                    if searching:
                        return (
                            "suggest",
                            "These dishes are available together. Would you like to add them?",
                        )
                    return await self.add(bundle)
                affordable = choices = []
        if not affordable and (
            group
            and not terms
            or u["cap"] is not None
            or not choices
            or not specific
            or searching
        ):
            city = p["city"]
            missing = found["listed_in_city"] is False
            reason = f"No menu in {city} lists {dish_query}." if missing else ""
            if floor and floor * qty > remaining:
                ceiling = (
                    f"your ₹{u['cap']} spending limit"
                    if u["cap"] is not None
                    else f"your ₹{p['budget']} default budget"
                )
                return "blocked", (reason + " " if reason else "") + (
                    f"₹{floor} or more per dish exceeds {ceiling}"
                    + (f" with ₹{cart['total']} already in your cart" if items else "")
                    + (
                        ". Would you like to look for a different dish?"
                        if missing
                        else ". What price range would you like to use?"
                    )
                )
            if dish_query or cuisine:
                # Only offer related food, and keep the original price bounds.
                related = next(
                    (
                        w
                        for w in (
                            "biryani",
                            "dosa",
                            "rice",
                            "paneer",
                            "chicken",
                            "noodles",
                        )
                        if w in terms
                    ),
                    "",
                )
                if related == "biryani" and (not missing or len(terms) == 1):
                    related = "rice"
                if related and related != dish_query and remaining > 0:
                    alternatives = await call(
                        "search_restaurants",
                        dish_query=related,
                        min_price=floor,
                        max_price=remaining // qty,
                        restaurant_id=rid,
                    )
                    self.cards = unique(
                        sorted(
                            (
                                d
                                for r in alternatives["restaurants"]
                                for d in r["dishes"]
                            ),
                            key=lambda d: rank(d, u),
                        )
                    )
                if not reason:
                    limits = [f"₹{max(0, remaining)} remaining"]
                    if floor:
                        limits.append(f"₹{floor} minimum per dish")
                    if "max_eta" in u["limits"]:
                        limits.append(f"{u['limits']['max_eta']} min delivery")
                    reason = f"No {dish_query or cuisine} matches your filters in {city} ({', '.join(limits)})."
                if self.cards:
                    return (
                        "blocked",
                        reason
                        + f" Would you like one of these {related} alternatives?",
                    )
                if missing:
                    return (
                        "blocked",
                        reason + " Would you like to search for another dish?",
                    )
                return "blocked", reason + " Would you like to change a filter?"
            # Explain the constraint that failed instead of running a second,
            # unrelated search and presenting its results as substitutes.
            limits = limit_description(u, remaining, qty)
            if items and rid:
                limits += f", from {cart['restaurant']}"
            if choices and remaining >= 0:
                cheapest = min(d["price"] for d in choices) * qty
                return "blocked", self.say(
                    f"The lowest total I found is ₹{cheapest} for {qty} portion(s), with ₹{remaining} available. Would you like to change the quantity or budget?",
                    f"Kam se kam ₹{cheapest} lagenge aur ₹{remaining} bache hain. Quantity ya budget badlein?",
                )
            return "blocked", self.say(
                f"I couldn’t find a dish in {city} that fits all of these filters ({limits}). Which filter would you like to change?",
                f"{city} mein in filters ke saath dish nahi mili ({limits}). Kaunsa filter badlein?",
            )
        self.cards = unique(affordable or choices)
        if group and not terms and qty > 1:
            lines = optimize(choices, qty, remaining, meal)
            if not lines:
                return "blocked", "No combination fits that total."
            self.cards = [d for d, _ in lines]
            return await self.add(lines)
        if searching:
            if fast or light or conversational:
                pick = self.cards[0]
                why = (
                    "I prioritized lighter options and shorter delivery times."
                    if light and fast
                    else (
                        "I prioritized lighter options."
                        if light
                        else "I sorted by delivery time."
                        if fast
                        else ""
                    )
                )
                return "suggest", self.say(
                    f"I’d pick {pick['name']} from {pick['restaurant']} for ₹{pick['price']}. Estimated delivery is {pick['eta']} min. {why}".strip(),
                    f"Meri pasand {pick['restaurant']} ka {pick['name']} hai. ₹{pick['price']} mein, delivery ka estimate {pick['eta']} min hai.",
                )
            matches = (
                "1 matching option"
                if len(self.cards) == 1
                else f"{len(self.cards)} matching options"
            )
            return "suggest", self.say(
                f"I found {matches} in {p['city']}. Choose one to add.",
                f"{p['city']} mein {len(self.cards)} options mile. Kaunsa add karein?",
            )
        return await self.add(
            [(self.cards[0], qty)],
            "swap" if swap else "add",
            target["id"] if target else "",
        )

    async def add(self, lines, mode="add", remove=""):
        d, n = lines[0]
        if not 1 <= n <= 100:
            return "blocked", "Use 1 to 100 portions."
        changed = await self.call(
            "add_to_cart",
            dish_id=d["id"],
            quantity=n,
            mode=mode,
            remove_id=remove,
            additional=[dict(dish_id=i["id"], quantity=q) for i, q in lines[1:]],
        )
        if changed.get("error"):
            return "blocked", changed["error"]
        return await self.preview()


async def run(msg, emit=lambda e: None):
    lock = locks.setdefault(identity.get(), asyncio.Lock())
    if lock.locked():
        raise HTTPException(409, "Another request is in progress")
    async with lock:
        turn = Turn(msg, emit)
        kind, reply = await turn.respond()
        data = dict(
            kind=kind,
            reply=reply,
            tools=[a["name"] for a in turn.trace],
            trace=turn.trace,
            cards=turn.cards,
            mode=turn.mode,
            usage=turn.stats,
            warning=turn.warning,
        )
        with state() as u:
            if kind == "support":
                data["support"] = turn.support
                # Never discard an allergy disclosed as part of a complaint.
                disclosure = (msg.support.note if msg.support else msg.text).lower()
                if re.search(r"\ballerg(?:ic|y|ies)\b", disclosure):
                    avoid = restrictions(disclosure)
                    u["limits"]["avoid"] = sorted(
                        set(u["limits"].get("avoid", [])).union(avoid)
                    )
                    u["preview"] = None
                if u.get("preview"):
                    u["preview"]["chat"] = False
            u["history"].append(
                dict(
                    thread=u["thread"],
                    text=order_support.safe_text(msg.text)
                    if kind == "support"
                    else provider.scrub(msg.text),
                    dish_terms=getattr(turn, "dish_terms", []),
                    price_floor=getattr(turn, "price_floor", 0),
                    **data,
                )
            )
            u["history"] = u["history"][-60:]
        return dict(data, approval=getattr(turn, "approval", None))
