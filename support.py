"""Local order support, before meal planning and checkout."""

import math
import re
import secrets
import time
from typing import Literal

from pydantic import BaseModel, Field

from commerce import status
from provider import scrub
from storage import state
from support_topics import GUIDANCE, TOPICS, classify, clean


class SupportRequest(BaseModel):
    order_id: str = Field(pattern=r"^[a-f0-9]{12,16}$")
    issue: Literal[*TOPICS, "help"]
    report: bool = False
    note: str = Field("", max_length=300)


# An allegation about a delivered meal can be recorded immediately. A question,
# menu click or an unexpected lifecycle state needs an explicit save instead.
INCIDENTS = {
    "wrong",
    "items",
    "delivery",
    "quantity",
    "quality",
    "diet",
    "safety",
    "packaging",
    "instructions",
    "courier",
}
CANCELLED_HELP = {"refund", "payment", "receipt", "change", "app", "other", "help"}
SENSITIVE = re.compile(
    r"(?i)\b(?:otp|cvv|pin|password|passcode|card number|bearer|api[ _-]?key|secret|token|upi id)\b|@|(?:\d[ -]*){7,}|https?://"
)


def safe_text(text):
    if SENSITIVE.search(re.sub(r"#[0-9a-fA-F]{12,16}\b", "", text)):
        return "[Private details removed]"
    return scrub(text)


def save_report(oid, issue, note):
    with state() as u:
        order = status(u, oid)
        if order.get("error") or (
            order["status"] == "CANCELLED" and issue not in CANCELLED_HELP
        ):
            return None
        reports = u.setdefault("reports", {})
        key = f"{oid}/{issue}"
        if key not in reports:
            reports[key] = dict(
                reference=secrets.token_hex(6).upper(),
                order_id=oid,
                issue=issue,
                created=time.time(),
                resolved=False,
                note=note,
            )
        elif note and note not in reports[key].get("note", "").splitlines():
            previous = reports[key].get("note", "")
            reports[key]["note"] = ("\n".join([previous, note]).strip())[-1500:]
            reports[key]["resolved"] = False
        return reports[key]


def last_support(u):
    prev = u["history"][-1] if u["history"] else {}
    return prev.get("support") if prev.get("thread") == u["thread"] else None


def selected_order(t, choices):
    if re.fullmatch(r"#?[a-f0-9]{12,16}", t):
        return t.lstrip("#")
    for i, word in enumerate(("first", "second", "third", "fourth")):
        if i < len(choices) and t in (
            word,
            str(i + 1),
            f"the {word} one",
            f"{word} one",
            f"{word} order",
        ):
            return choices[i]
    if t in ("latest", "last order", "latest order"):
        return choices[0]


def followup(t, last, approval):
    if not last:
        return None
    if last.get("choices"):
        oid = selected_order(t, last["choices"])
        if oid:
            return SupportRequest(order_id=oid, issue=last["issue"])
    if not last.get("order_id") or last["issue"] not in TOPICS:
        return None
    explicit = t in (
        "report it",
        "report issue",
        "save report",
        "file a complaint",
        "save it",
        "raise a complaint",
    )
    approved = (
        last.get("offer_report")
        and not approval
        and t in ("yes", "yes please", "haan", "हाँ")
    )
    if explicit or approved:
        return SupportRequest(
            order_id=last["order_id"], issue=last["issue"], report=True
        )


def receipt(o):
    return ", ".join(f"{i['quantity']} × {i['name']}" for i in o["items"])


def lookup_report(turn, t, u):
    match = re.fullmatch(
        r"(?:(?:show|check|track|what is|whats) )?(?:the |my )?(?:status of )?(?:report|complaint|ticket)(?: status)?(?: #?([\w-]+))?",
        t,
    )
    if not match or t in ("report", "complaint", "ticket", "report it", "report issue"):
        return None
    ref = match[1]
    reports = sorted(
        u.get("reports", {}).values(), key=lambda r: r["created"], reverse=True
    )
    if ref:
        reports = [r for r in reports if r["reference"].lower() == ref]
    turn.mode = "local"
    turn.support = {"issue": "help"}
    if not reports:
        return "support", turn.say(
            "I couldn’t find a matching local report on this account. Check My orders.",
            "Is account mein matching report nahi mili. My orders dekhein.",
        )
    r = reports[0]
    turn.support = dict(
        issue=r["issue"], order_id=r["order_id"], reference=r["reference"]
    )
    label = "resolved" if r["resolved"] else "open"
    return "support", turn.say(
        f"Local report #{r['reference']} for order #{r['order_id']} is {label}. You can see all reports in My orders.",
        f"Order #{r['order_id']} ki local report #{r['reference']} {label} hai. Saari reports My orders mein hain.",
    )


async def handle(turn, t, u):
    last = last_support(u)
    say = turn.say
    if not turn.msg.support and (result := lookup_report(turn, t, u)):
        return result
    request = turn.msg.support or followup(t, last, turn.msg.approval)
    issue = request.issue if request else classify(t)
    if not issue:
        if last and t in (
            "yes",
            "yes please",
            "no",
            "haan",
            "nahi",
            "हाँ",
            "नहीं",
            "report it",
            "save report",
        ):
            turn.mode = "local"
            turn.support = {k: v for k, v in last.items() if k != "offer_report"}
            if last.get("offer_report") and t in ("no", "nahi", "नहीं"):
                return "support", say(
                    "I didn’t save a report. Your cart and order are unchanged.",
                    "Report save nahi hui. Cart aur order mein koi badlav nahi hua.",
                )
            return "support", say(
                "Choose an order action below or open My orders. Your cart is unchanged.",
                "My orders mein action chunein. Cart mein koi badlav nahi hua.",
            )
        return None

    turn.mode = "local"
    info = turn.support = {"issue": issue}
    guide = say(*GUIDANCE[issue])
    if issue == "urgent":
        return "support", guide

    # Keep the customer's description separate from verified receipt data.
    if request:
        note = safe_text(request.note.strip())
        if (
            not note
            and last
            and issue == last["issue"]
            and (
                last.get("order_id") == request.order_id
                or request.order_id in last.get("choices", [])
            )
        ):
            note = last.get("note", "")
    else:
        note = (
            safe_text(turn.msg.text)[:300] if issue in INCIDENTS - {"delivery"} else ""
        )
    if note and issue not in ("payment", "app", "address"):
        info["note"] = note

    explicit = re.search(
        r"(?:#\s*|\border id\s*[:=]?\s*)([\w-]+)|\b([a-f0-9]{12,16})\b", t
    )
    oid = request.order_id if request else ""
    if not oid and explicit:
        oid = explicit[1] or explicit[2]
    no_save = not request and bool(
        re.search(
            r"\b(?:what if|suppose|hypothetically|dont report|dont save|do not (?:save|report))\b",
            clean(t),
        )
    )
    if not oid and not re.search(r"\b(latest|last|most recent)\b", t):
        candidates = [
            k
            for k in reversed(u["orders"])
            if issue in CANCELLED_HELP or u["orders"][k]["status"] != "CANCELLED"
        ]
        if len(candidates) > 1:
            info["choices"] = candidates[:4]
            info["incident"] = (
                issue in INCIDENTS
                and not no_save
                and not turn.msg.text.rstrip().endswith("?")
            )
            return "support", guide + " " + say(
                "Which order needs help? Older orders are in My orders.",
                "Kis order mein dikkat hui? Purane orders My orders mein hain.",
            )
        if candidates:
            oid = candidates[0]
    order = await turn.call(
        "track_order", order_id=oid if len(oid) <= 100 else "invalid"
    )
    if order.get("error"):
        return "support", guide + " " + say(
            "I couldn’t find that order on this account. Check My orders or sign in with the account you used.",
            "Is account mein order nahi mila. My orders dekhein ya sahi account se sign in karein.",
        )
    oid = info["order_id"] = order["order_id"]
    stage = order["status"]
    if stage == "CANCELLED" and issue not in CANCELLED_HELP:
        return "support", guide + " " + say(
            f"Order #{oid} was cancelled. Check another order in My orders.",
            f"Order #{oid} cancel hua tha. My orders se doosra order chunein.",
        )
    if issue == "help":
        return "support", guide + " " + say("What went wrong?", "Kya dikkat hui?")
    if issue == "receipt":
        return "support", f"{guide} #{oid} · {receipt(order)} · ₹{order['total']}."
    if issue == "wrong":
        guide += (
            " " + say("Your order lists ", "Order mein hai ") + receipt(order) + "."
        )
    if issue in {"payment", "promo", "refund"}:
        guide += say(
            f" The recorded total is ₹{order['total']}.",
            f" Order ka total ₹{order['total']} hai.",
        )
    if issue in ("change", "address"):
        if stage in ("PLACED", "ACCEPTED", "PREPARING"):
            guide += " " + say(
                "You can still cancel below.", "Abhi cancel kar sakte hain."
            )
        else:
            guide += " " + say(
                "Cancellation is unavailable at this stage.",
                "Ab cancel nahi kar sakte.",
            )
    if no_save:
        return "support", guide + " " + say(
            "No report was saved.", "Report save nahi hui."
        )

    existing = u.get("reports", {}).get(f"{oid}/{issue}")
    auto = (
        issue in INCIDENTS
        and stage == "DELIVERED"
        and (
            not request
            or (
                last
                and last.get("incident")
                and last["issue"] == issue
                and oid in last.get("choices", [])
            )
        )
        and not turn.msg.text.rstrip().endswith("?")
    )
    if not existing and not auto and not (request and request.report):
        label = stage.lower().replace("_", " ")
        if issue == "delivery" and stage != "DELIVERED":
            seconds = max(0, math.ceil(order["created"] + 120 - time.time()))
            return "support", guide + " " + say(
                f"Order #{oid} is {label}. About {seconds} seconds remain in the simulation. Follow it live or save a delivery report.",
                f"Order #{oid} ka status {label} hai. Simulation mein kareeb {seconds} second baaki hain. Live dekhein ya report save karein.",
            )
        info["offer_report"] = True
        return "support", guide + " " + say(
            f"Order #{oid} shows “{label}” in the simulation. Should I save a local report for this order?",
            f"Order #{oid} ka status {label} hai. Kya is order ki report yahan save karoon?",
        )
    report = (
        save_report(oid, issue, info.get("note", ""))
        if auto or (request and request.report)
        else existing
    )
    if not report:
        return "support", say(
            "The order changed. Check My orders before reporting.",
            "Order badal gaya. My orders dekhein.",
        )
    info["reference"] = report["reference"]
    if issue == "delivery" and stage == "DELIVERED":
        guide = say(
            "I’m sorry your food hasn’t arrived, even though the simulation says delivered.",
            "Maaf kijiye, simulation mein delivered hai lekin aapko khana nahi mila.",
        )
    ref = report["reference"]
    label = "resolved" if report["resolved"] else "open"
    return "support", guide + " " + say(
        f"Local report #{ref} is {label} in My orders. No restaurant was contacted or refund issued.",
        f"Order #{oid} ki local report #{ref} My orders mein {label} hai. Restaurant se contact ya refund nahi hua.",
    )
