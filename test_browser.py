"""Optional Playwright verification using local Chrome. Run with a disposable test database."""

import os
import secrets
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

base = os.getenv("BASE", "http://127.0.0.1:8000")
folder = Path(".local")
folder.mkdir(exist_ok=True)
errors = []


def ready(t):
    t.set_default_timeout(6000)
    t.on("pageerror", lambda e: errors.append(str(e)[:100]))
    t.on(
        "console", lambda m: errors.append(m.text[:100]) if m.type == "error" else None
    )
    t.on(
        "response",
        lambda r: (
            errors.append((r.status, r.url.split("?")[0].split("/")[-1]))
            if r.status >= 400
            else None
        ),
    )
    t.goto(base)
    t.wait_for_selector(".hero")
    t.wait_for_timeout(300)


def click(t, a, root=""):
    t.locator(root + ' [data-action="' + a + '"]:visible').first.click()


def photo(t, name):
    t.wait_for_timeout(260)
    t.screenshot(path=folder / (name + ".png"))
    assert t.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert not t.evaluate(
        "Array.from(document.images).some(i=>i.complete&&!i.naturalWidth)"
    )


def send(t, s):
    t.locator("#prompt").fill(s)
    t.locator("#prompt").press("Enter")
    t.wait_for_selector("#pending", state="hidden")
    t.wait_for_timeout(250)


def check_idli_photo(browser):
    tab = browser.new_page(
        viewport=dict(width=1360, height=860), reduced_motion="reduce"
    )
    ready(tab)
    click(tab, "account", "#top")
    tab.locator("#account [name=city]").select_option("Chennai")
    tab.locator("#account .primary").click()
    expect(tab.locator("#top .location")).to_contain_text("Chennai")
    send(
        tab,
        "I'm really hungry, but I don't want anything too heavy. Something vegetarian within ₹350 that arrives quickly.",
    )
    expect(tab.locator(".answer").last).to_contain_text("Idli Sambar")
    expect(tab.locator(".message").last.locator(".card")).to_have_count(3)
    expect(tab.locator("#top .count")).to_have_text("0")
    photo(tab, "chennai-quick-veg")
    click(tab, "discover", "#side")
    tab.locator("#search").fill("Idli Sambar")
    card = tab.locator('.card:has([data-value="D2227"])')
    while not card.count() and tab.locator('[data-action="more"]').count():
        click(tab, "more")
    expect(card).to_contain_text("Tiffin Junction 90")
    expect(card.locator("img")).to_have_attribute("src", "/static/idli.jpg")
    card.scroll_into_view_if_needed()
    card.locator("img").evaluate("image => image.decode()")
    card.screenshot(path=folder / "idli-card.png")
    card.locator(".photo").click()
    expect(tab.locator("#modal img")).to_have_attribute("src", "/static/idli.jpg")
    click(tab, "add", "#modal")
    expect(tab.locator("#basket img.thumb")).to_have_attribute(
        "src", "/static/idli.jpg"
    )
    tab.close()


def main():
    with sync_playwright() as pw:
        b = pw.chromium.launch(channel="chrome")
        check_idli_photo(b)
        t = b.new_page(viewport=dict(width=1440, height=900), reduced_motion="reduce")
        ready(t)
        photo(t, "desktop")
        click(t, "account", "#top")
        t.locator("#account [name=diet]").select_option("nonveg")
        t.locator("#account [name=allergens]").fill("peanut")
        t.locator("#account .primary").click()
        expect(t.locator("#top .pill")).to_contain_text("Non-veg")
        send(t, "Suggest food under ₹300")
        send(t, "Find something within 25 minutes")
        send(t, "okay biriyani above 400")
        expect(t.locator(".answer").last).to_contain_text(
            "No menu in Bengaluru lists biryani"
        )
        expect(t.locator(".message").last.locator(".card")).to_have_count(0)
        photo(t, "biryani-search")
        t.get_by_role("button", name="Search rice dishes").click()
        expect(t.locator(".message").last.locator(".card").first).to_contain_text(
            "Jeera Rice"
        )
        t.get_by_role("button", name="Remove ₹299 limit").click()
        expect(t.get_by_role("button", name="Remove 25 min limit")).to_be_visible()
        send(t, "Is Dosa available under thous")
        expect(t.locator(".message").last.locator(".card").first).to_contain_text(
            "Dosa"
        )
        expect(t.locator("#top .count")).to_have_text("0")
        click(t, "new")
        t.wait_for_selector(".hero")
        click(t, "fold")
        click(t, "menu")
        click(t, "login")
        click(t, "signup")
        t.locator("[name=name]").fill("Kitchen Tester")
        t.locator("[name=email]").fill(secrets.token_hex(10) + "@example.org")
        t.locator("[name=password]").fill(secrets.token_urlsafe(20))
        t.locator("#account .primary").click()
        expect(t.locator(".greeting")).to_contain_text("Kitchen")
        click(t, "fav")
        t.wait_for_selector(".liked")
        click(t, "favourites")
        expect(t.locator("#matches .card")).to_have_count(1)
        click(t, "discover")
        t.locator("#search").fill("dosa")
        click(t, "details")
        click(t, "pick")
        t.locator("#search").fill("idli")
        click(t, "details")
        click(t, "pick")
        t.wait_for_selector("table")
        click(t, "close")
        click(t, "new")
        t.wait_for_selector(".hero")
        click(t, "add")
        t.wait_for_selector("#basket .quantity")
        click(t, "up", "#basket")
        expect(t.locator("#basket .quantity b")).to_have_text("2")
        click(t, "down", "#basket")
        expect(t.locator("#basket .quantity b")).to_have_text("1")
        photo(t, "cart")
        click(t, "review")
        t.wait_for_selector("[data-action=confirm]")
        click(t, "confirm")
        t.wait_for_selector("#pending", state="hidden")
        expect(t.locator(".answer").last).to_contain_text("placed")
        click(t, "closeCart")
        click(t, "orders")
        t.wait_for_selector(".timeline")
        click(t, "reorder")
        t.wait_for_selector("[data-action=confirm]")
        click(t, "decline")
        t.wait_for_selector("#pending", state="hidden")
        click(t, "orders")
        t.once("dialog", lambda d: d.accept())
        click(t, "cancel")
        expect(t.locator(".answer").last).to_contain_text("Cancelled")
        click(t, "settings")
        t.locator("#preferences [name=cuisine]").select_option("Chinese")
        t.locator("#preferences .primary").click()
        t.wait_for_selector("#modal", state="hidden")
        click(t, "settings")
        expect(t.locator("#preferences [name=cuisine]")).to_have_value("Chinese")
        click(t, "close")
        click(t, "budget")
        t.locator("#planner .primary").click()
        t.wait_for_selector("[data-action=confirm]")
        click(t, "decline")
        t.wait_for_selector("#pending", state="hidden")
        click(t, "groups")
        click(t, "createGroup")
        t.wait_for_selector("[data-action=invite]")
        t.context.grant_permissions(["clipboard-read", "clipboard-write"], origin=base)
        click(t, "invite")
        link = t.evaluate("navigator.clipboard.readText()")
        assert link.startswith(base + "/#invite=")
        guest = b.new_page(viewport=dict(width=390, height=844))
        ready(guest)
        guest.goto(link)
        click(guest, "join")
        guest.wait_for_selector("[data-action=leave]")
        click(guest, "discover", "#page")
        # The first time-of-day pick can contain peanuts, excluded by the host.
        guest.locator("#search").fill("Pav Bhaji")
        expect(guest.locator("#matches .card").first).to_contain_text("Pav Bhaji")
        click(guest, "shareadd")
        guest.wait_for_selector("[data-action=sharedown]")
        t.wait_for_selector("[data-action=groupReview]", timeout=8000)
        click(t, "groupReview")
        t.wait_for_selector("[data-action=confirm]")
        click(t, "confirm")
        t.wait_for_selector("#pending", state="hidden")
        expect(t.locator(".answer").last).to_contain_text("placed")
        guest.close()
        click(t, "new")
        t.wait_for_selector(".hero")
        send(t, "Something spicy under ₹300")
        t.wait_for_selector("[data-action=confirm]")
        t.locator(".message > details > summary").last.click()
        t.locator(".activity > summary").first.click()
        expect(t.locator(".activity pre").first).to_be_visible()
        photo(t, "activity")
        click(t, "theme")
        photo(t, "dark")
        click(t, "settings")
        click(t, "logout")
        t.wait_for_selector(".hero")
        expect(t.locator(".profile")).to_contain_text("Guest")
        click(t, "theme")
        for width, height in [(768, 1024), (812, 375), (375, 812)]:
            t.set_viewport_size(dict(width=width, height=height))
            photo(t, "width" + str(width))
        click(t, "menu")
        click(t, "theme")
        click(t, "fold")
        photo(t, "dark-mobile")
        click(t, "add")
        t.wait_for_selector("#basket .quantity")
        click(t, "remove")
        t.wait_for_selector("#basket .empty")
        click(t, "closeCart")
        send(t, "masala dosa")
        t.wait_for_selector("[data-action=confirm]")
        photo(t, "mobile-review")
        click(t, "confirm")
        t.wait_for_selector("#pending", state="hidden")
        expect(t.locator(".answer").last).to_contain_text("placed")
        # Exercise actual SSE status propagation without refreshing the page.
        click(t, "menu")
        click(t, "orders", "#side")
        expect(t.locator(".timeline .done").last).to_have_text(
            "accepted", timeout=37000
        )
        photo(t, "tracking")
        print("Observed PLACED to ACCEPTED via the live stream.")
        send(t, "i didnt recieve my food yet")
        expect(t.locator(".answer").last).to_contain_text("waiting")
        expect(t.locator(".message").last.locator(".card")).to_have_count(0)
        expect(t.locator("#support-actions [data-time]")).to_be_visible()
        click(t, "fileReport")
        expect(t.locator("#support-actions .report")).to_contain_text("Open")
        send(t, "food was bad")
        expect(t.locator(".message").last.locator(".card")).to_have_count(0)
        click(t, "fileReport")
        expect(t.locator("#support-actions .report")).to_contain_text("Food quality")
        photo(t, "support-mobile")
        click(t, "resolve")
        expect(t.locator("#support-actions .report")).to_contain_text("Resolved")
        click(t, "reopen")
        expect(t.locator("#support-actions .report")).to_contain_text("Open")
        click(t, "orders", "#support-actions")
        expect(t.locator(".order .report")).to_have_count(2)
        click(t, "help")
        photo(t, "help-mobile")
        t.locator('#modal [data-value^="items/"]').click()
        expect(t.locator("#support-actions")).to_contain_text("Save item report")
        send(t, "i got mutton biriyani instead of chicken biriyani")
        expect(t.locator(".answer").last).to_contain_text("different dish")
        expect(t.locator(".message").last.locator(".card")).to_have_count(0)
        expect(t.locator("#support-actions .receipt-lines")).to_contain_text("Dosa")
        click(t, "fileReport")
        expect(t.locator("#support-actions .report")).to_contain_text("mutton biriyani")
        photo(t, "wrong-dish")
        click(t, "menu")
        click(t, "helpCenter", "#side")
        click(t, "help", "#modal")
        t.locator('#modal [data-value^="other/"]').click()
        t.locator("#customReport textarea").fill("Unusual label on the bag <test>")
        t.locator("#customReport button").click()
        expect(t.locator("#support-actions .report")).to_contain_text(
            "Unusual label on the bag <test>"
        )
        click(t, "help", "#support-actions")
        t.locator('#modal [data-value^="receipt/"]').click()
        expect(t.locator(".answer").last).to_contain_text("order breakdown")
        expect(t.locator("#pending")).to_have_count(0)
        expect(t.locator("#support-actions .receipt-lines")).to_be_visible()
        expect(t.locator("#support-actions [data-action=fileReport]")).to_have_count(0)
        print("Verified mobile order support, reporting, resolution and order help.")
        t.evaluate(
            "window.SpeechRecognition = window.webkitSpeechRecognition = undefined"
        )
        click(t, "mic")
        expect(t.locator("#toast")).to_contain_text("unavailable")
        t.locator("#prompt").fill("Suggest something spicy")
        t.locator("#prompt").press("Enter")
        click(t, "stop")
        expect(t.locator("#pending")).to_have_count(0)
        if os.getenv("DEV_DASHBOARD_KEY"):
            t.goto(base + "/developer")
            t.locator("#key").fill(os.environ["DEV_DASHBOARD_KEY"])
            t.locator("#unlock button").click()
            expect(t.locator("#report section").first.locator("details")).to_have_count(
                40
            )
            t.set_viewport_size(dict(width=1280, height=800))
            photo(t, "dashboard")
            print("Developer report unlocked, 40 case outcomes rendered.")
        assert not errors, errors
        print(
            "Passed desktop, tablet, landscape, mobile, both themes, signup/logout, discovery, favourites, comparison, cart, checkout, reorder, cancellation, settings, planner, live group updates, group checkout and console checks."
        )
        b.close()


if __name__ == "__main__":
    main()
