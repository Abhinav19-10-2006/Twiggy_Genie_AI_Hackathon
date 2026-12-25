import {
  $,
  esc,
  icon,
  button as btn,
  ib,
  diet,
  card,
  logo,
  thumb,
  photo,
  compatibility,
  basket,
  trace,
  orders,
  helpOptions,
  supportActions,
  groupView,
  preferences,
  account,
  declared,
  options,
  cuisines,
} from "./ui.js";

let token = sessionStorage.token || "",
  u,
  food,
  weather = {},
  page = "home",
  thread,
  filter = "",
  restaurant = "",
  show = 12,
  compare = [],
  byId = {},
  busy = false,
  controller,
  liveController,
  approval = "",
  speech,
  toastTimer;
const modal = $("modal"),
  input = $("prompt"),
  mobile = () => innerWidth <= 960;
const theme = () =>
  document.documentElement.classList.toggle(
    "dark",
    localStorage.theme === "dark",
  );
theme();
function toast(message) {
  const box = modal.open ? $("error") : $("toast");
  box.hidden = false;
  box.textContent = message;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (box.hidden = true), 4700);
}
function dialog(title, html) {
  modal.innerHTML = `<div class="bar"><h2 id="modalTitle">${esc(title)}</h2>${ib("close", "Close", "x")}</div>${html}<p id="error" class="notice danger" role="alert" hidden></p>`;
  modal.showModal();
}
async function request(path, body, signal) {
  const headers = { "Content-Type": "application/json" };
  if (token) headers.Authorization = "Bearer " + token;
  const res = await fetch("/api/" + path, {
    method: body ? "POST" : "GET",
    headers,
    body: body ? JSON.stringify(body) : undefined,
    signal,
  });
  if (!res.ok) {
    if (res.status === 401 && path !== "login") {
      sessionStorage.removeItem("token");
      location.reload();
    }
    throw Error((await res.json()).detail || "Please retry");
  }
  return res;
}
async function api(path, body) {
  const res = await (await request(path, body)).json();
  if (res.error) throw Error(res.error);
  return res;
}
const tool = (name, args = {}) => api("tools/" + name, args);
const group = () => !!u.group;
function cards(list, full = false) {
  for (const d of list) byId[d.id] = d;
  return list
    .map((d) => card(d, u.favourites.includes(d.id), full, group()))
    .join("");
}
const chip = (label, i, value = label) => btn("ask", label, i, "chip", value);
const empty = (title, body) =>
  `<div class="empty">${logo}<h2>${title}</h2><p>${body}</p>${btn("discover", "Explore food", "compass", "primary")}</div>`;
function closeSide() {
  document.body.classList.remove("open");
  $("shade").hidden = !mobile() || $("basket").hidden;
}
function closeCart() {
  $("basket").hidden = true;
  $("shade").hidden = !document.body.classList.contains("open");
}
function openCart() {
  closeSide();
  $("basket").hidden = false;
  $("shade").hidden = !mobile();
}
function navigate(next) {
  $("toast").hidden = true;
  closeSide();
  modal.close();
  if (mobile()) closeCart();
  page = next;
  filter = "";
  restaurant = "";
  show = 12;
  render();
  $("scroll").scrollTop = 0;
  if (next === "chat") bottom();
}
function shell() {
  const p = u.profile;
  const recent = new Map();
  for (const m of u.history)
    if (!recent.has(m.thread)) recent.set(m.thread, m.text);
  const nav = (a, t, i) => btn(a, t, i, page === a ? "active" : "");
  $("side").innerHTML =
    `<div class="brand">${logo}<span>Twiggy <b>Genie</b></span>${ib("fold", "Collapse navigation", "panel-left")}</div>
 <nav>${btn("new", "New conversation", "plus", "primary")}${nav("discover", "Discover food", "compass")}${nav("orders", "My orders", "shopping-bag")}${nav("favourites", "Favourites", "heart")}${nav("groups", "Group orders", "users")}${nav("budget", "Meal planner", "calculator")}</nav>
 <hr><div class="label">Recent chats</div><div id="recent">${
   Array.from(recent)
     .reverse()
     .slice(0, 10)
     .map(
       ([id, text]) =>
         `<button class="${page === "chat" && id === thread ? "active" : ""}" data-action="thread" data-value="${esc(id)}">${icon("message-circle")}<span>${esc(text)}</span></button>`,
     )
     .join("") || "<p>Your conversations will appear here.</p>"
 }</div>
 <nav>${btn("helpCenter", "Help & support", "message-circle")}${btn("settings", "Settings", "settings")}${btn("theme", localStorage.theme === "dark" ? "Light mode" : "Dark mode", localStorage.theme === "dark" ? "sun" : "moon")}</nav>
 <button class="profile" data-action="${u.member ? "account" : "login"}"><span class="avatar">${p.name ? esc(p.name[0].toUpperCase()) : icon("user-round")}</span><span class="truncate">${esc(p.name || "Guest")}<small>${u.member ? "View profile" : "Sign in or sign up"}</small></span>${icon("chevron-right")}</button>`;
  $("top").innerHTML =
    `<div class="row">${ib("menu", "Open navigation", "panel-left")}${btn("account", p.city, "map-pin", "location").replace("</button>", icon("chevron-down") + "</button>")}</div>
 <div class="row">${btn("account", diet[p.diet] + " · ₹" + p.budget, "leaf", "pill")}${ib("voice", "Toggle spoken replies", localStorage.speak === "on" ? "volume-2" : "volume-x")}${btn("cart", "Cart", "shopping-bag", "primary").replace("</button>", '<span class="count">' + u.cart.items.reduce((n, d) => n + d.quantity, 0) + "</span></button>")}</div>`;
  $("basket").innerHTML = basket(u);
  $("spark").innerHTML = icon("sparkles");
  input.placeholder =
    innerWidth <= 520 ? "Ask Genie…" : "Ask Genie for anything you’re craving…";
  $("note").textContent =
    (u.provider === "gemini" && u.history.at(-1)?.mode !== "fallback"
      ? "Gemini enabled"
      : "Local fallback") + " · Simulated orders · Illustrative photos";
  const filters = [];
  if (u.cart.limit != null)
    filters.push(
      chip("Remove ₹" + u.cart.limit + " limit", "x", "Remove budget"),
    );
  if (u.limits.max_eta != null)
    filters.push(
      chip(
        "Remove " + u.limits.max_eta + " min limit",
        "x",
        "Remove time limit",
      ),
    );
  const latest = u.history.at(-1);
  if (
    latest?.kind === "blocked" &&
    latest.thread === thread &&
    latest.dish_terms?.includes("biryani") &&
    latest.trace.some((x) => x.output.listed_in_city === false)
  ) {
    filters.unshift(chip("Search rice dishes", "search", "Find rice"));
  }
  $("quick").innerHTML =
    page === "chat" && !busy && !(latest?.support && latest.thread === thread)
      ? u.cart.items.length
        ? chip("Review cart", "shopping-bag", "preview") +
          chip("Make it two", "plus") +
          chip("Less spicy", "flame", "Something less spicy")
        : u.order.status
          ? chip("Track order", "bike", "track") +
            chip("Order my usual", "rotate-ccw")
          : filters.length
            ? filters.join("")
            : chip("Under ₹300", "indian-rupee", "Suggest food under ₹300") +
              chip(
                "Quick delivery",
                "clock-3",
                "Find something within 25 minutes",
              )
      : "";
  controls();
}
function controls() {
  $("controls").innerHTML =
    ib(
      "mic",
      speech ? "Stop listening" : "Start voice input",
      speech ? "audio-lines" : "mic",
      "",
      speech ? "listening" : "",
    ) +
    (busy
      ? ib("stop", "Stop generating", "square", "", "send")
      : '<button class="icon send" aria-label="Send message" title="Send · Enter">' +
        icon("arrow-up") +
        "</button>");
}
function home() {
  const p = u.profile;
  const h = new Date().getHours();
  const greeting = h < 12 ? "morning" : h < 17 ? "afternoon" : "evening";
  const title = p.name ? ", " + esc(p.name.split(" ")[0]) : "";
  const season = weather.label
    ? chip(weather.label, "cloud-sun", "Suggest " + weather.query)
    : chip("Sweet treat", "cake-slice", "Suggest a dessert");
  return `<div class="hero">${logo}<p class="greeting">Good ${greeting}${title}.</p>
 <h1>What are we <em>craving</em> today?</h1>
 <div class="chips">${chip("Something spicy", "flame", "Find something spicy")}${chip("Under ₹300", "indian-rupee", "Suggest food under ₹300")}${chip("In 30 minutes", "timer", "Find food within 30 minutes")}${season}</div></div>
 ${u.orders.length ? `<div class="section"><div class="bar"><h2>Recent order</h2>${btn("orders", "My orders", "arrow-right", "link")}</div>${orders(u.orders.slice(0, 1), u)}</div>` : ""}
 <div class="section"><div class="bar"><h2 class="row">${icon("sparkles")}Genie’s picks</h2>${btn("discover", "View all", "arrow-right", "link")}</div>
 ${food.featured.length ? `<div class="grid">${cards(food.featured.slice(0, 3))}</div>` : "<p>No matches with your current filters. Adjust them in Settings.</p>"}</div>
 <div class="section"><div class="bar"><h2>Recommended restaurants</h2>${btn("discover", "Explore", "arrow-right", "link")}</div>
 <div class="grid">${food.restaurants
   .slice(0, 6)
   .map((r) => {
     const d = food.dishes.find((d) => d.restaurant_id === r.id);
     return `<button class="restaurant" data-action="restaurant" data-value="${r.id}">${thumb(d)}<span><b>${esc(r.name)}</b><small>${esc(r.cuisine)} · ${r.rating.toFixed(1)} stars</small></span></button>`;
   })
   .join("")}</div></div>`;
}
function message(m, latest) {
  return `<article class="message"><p class="mine">${esc(m.text)}</p><div class="row">${icon("sparkles")}<b>Genie</b><small>${esc(m.mode)}</small>${ib("read", "Read aloud", "volume-2")}</div>
 ${trace(m)}${m.warning ? `<small>${esc(m.warning)}</small>` : ""}<p class="answer">${esc(m.reply)}</p>
 ${latest && m.support ? `<div id="support-actions">${supportActions(m.support, u)}</div>` : ""}
 ${latest && approval && ["preview", "again"].includes(m.kind) ? `<div class="row wrap">${btn("confirm", m.kind === "again" ? "Confirm again" : "Confirm order", "check", "primary")}${btn("decline", "Decline", "x", "outline")}</div>` : ""}
 ${m.cards?.length ? `<div class="grid">${cards(m.cards, true)}</div>` : ""}</article>`;
}
function grid() {
  const list = (page === "favourites" ? food.favourites : food.dishes).filter(
    (d) =>
      (!restaurant || d.restaurant_id === restaurant) &&
      [d.name, d.cuisine, d.restaurant]
        .join(" ")
        .toLowerCase()
        .includes(filter.toLowerCase()),
  );
  $("matches").innerHTML = list.length
    ? `<p class="sub">${list.length} dishes · ${food.meal} picks and more · Illustrative photos</p><br><div class="grid">${cards(list.slice(0, show))}</div>${list.length > show ? btn("more", "Load more", "chevron-down", "wide") : ""}`
    : page === "favourites"
      ? empty(
          "No matching favourites",
          "Save a dish using the heart. Unavailable items are hidden.",
        )
      : '<p class="notice">No matching dish in your city within your filters and budget. Try another search or edit your preferences.</p>';
}
function render() {
  shell();
  let html = "";
  if (page === "home") html = home();
  if (page === "chat")
    html =
      u.history
        .filter((m) => m.thread === thread)
        .map((m, i, arr) =>
          message(m, !busy && i === arr.length - 1 && thread === u.thread),
        )
        .join("") +
      (thread !== u.thread
        ? '<p class="notice">Past conversation · Sending a message continues your current chat.</p>'
        : "");
  if (page === "discover" || page === "favourites") {
    html = `<div class="stack"><div class="bar"><h1>${page === "discover" ? "Discover food" : "Favourites"}</h1>${compare.length ? btn("compare", "Compare (" + compare.length + ")", "columns-2", "soft") : ""}</div>
 <input type="search" id="search" aria-label="Search dishes, restaurants or cuisines" placeholder="Search dishes, restaurants or cuisines" value="${esc(filter)}">
 <div class="row wrap">${restaurant ? btn("discover", "All restaurants", "arrow-left", "chip") : ["All", ...new Set(food.dishes.map((d) => d.cuisine))].map((c) => btn("filter", c, "", filter === c ? "soft" : "chip", c)).join("")}</div><div id="matches"></div></div>`;
  }
  if (page === "orders")
    html =
      "<h1>My orders</h1>" +
      (u.orders.length
        ? orders(u.orders, u)
        : empty(
            "No orders yet",
            "Review a meal and confirm to start tracking it.",
          ));
  if (page === "groups") html = "<h1>Group orders</h1>" + groupView(u.group);
  if (page === "budget")
    html = `<h1>Meal planner</h1><p class="notice">Choose a total and group size. Genie compares individual dishes and balanced two-dish combinations from one restaurant. Your dietary and allergy filters apply.</p>
 <form class="stack" id="planner"><div class="row"><label>Budget (₹)<input name="total" type="number" min="1" max="100000" value="${u.cart.limit ?? u.profile.budget}" required></label><label>People<input type="number" name="people" value="4" min="1" max="100" required></label></div>
 <label>Preferred cuisine<select name="cuisine">${options(["Any", ...cuisines])}</select></label>
 <label>Meal<select name="meal">${options(["Dinner", "Lunch", "Breakfast", "Evening snacks"])}</select></label>
 ${btn("account", diet[u.profile.diet] + " · Edit restrictions", "leaf", "outline")}
 <button class="primary">Build my meal</button></form>`;
  $("page").innerHTML = html;
  if ($("matches")) grid();
  tick();
}
async function refresh(current = false, reloadMenu = true) {
  u = await api("me");
  if (reloadMenu || !food) food = await api("discover");
  thread = current ? u.thread : thread || u.thread;
  for (const d of [...food.dishes, ...u.cart.items, ...food.favourites])
    byId[d.id] = d;
  render();
}
function tick() {
  for (const x of document.querySelectorAll("[data-time]"))
    x.textContent =
      Math.max(0, Math.ceil(Number(x.dataset.time) - Date.now() / 1000)) + "s";
}
function bottom() {
  $("scroll").scrollTop = $("scroll").scrollHeight;
}
function speak(text) {
  if (!window.speechSynthesis)
    return toast("Speech playback is unavailable in this browser.");
  speechSynthesis.cancel();
  const voice = new SpeechSynthesisUtterance(text);
  voice.lang = localStorage.language === "hi-IN" ? "hi-IN" : "en-IN";
  speechSynthesis.speak(voice);
}
function listen() {
  if (speech) {
    speech.stop();
    return;
  }
  const Recognition =
    window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!Recognition)
    return toast("Voice input is unavailable here. Type your message instead.");
  speech = new Recognition();
  speech.lang = localStorage.language === "hi-IN" ? "hi-IN" : "en-IN";
  speech.interimResults = true;
  speech.onresult = (e) => {
    input.value = Array.from(e.results)
      .map((r) => r[0].transcript)
      .join(" ");
    resize();
  };
  speech.onerror = () =>
    toast("Could not hear you. Check microphone access or type instead.");
  speech.onend = () => {
    speech = null;
    controls();
    input.focus();
  };
  try {
    speech.start();
  } catch {
    speech = null;
    toast("Microphone unavailable. Type your message instead.");
  }
  controls();
}
function resize() {
  input.style.height = "auto";
  input.style.height = input.scrollHeight + "px";
}
async function send(text, extra = {}) {
  if (busy || !text.trim()) return;
  busy = true;
  approval = "";
  thread = u.thread;
  navigate("chat");
  input.value = "";
  resize();
  controller = new AbortController();
  $("page").insertAdjacentHTML(
    "beforeend",
    `<article class="message" id="pending"><p class="mine">${esc(text)}</p><div class="row loader">${icon("sparkles")}<b id="activity">Checking your request…</b></div><p id="response" class="answer" aria-live="polite"></p></article>`,
  );
  bottom();
  let result;
  try {
    const res = await request(
      "stream",
      { text, language: localStorage.language || "auto", ...extra },
      controller.signal,
    );
    const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
    let buf = "";
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      const parts = (buf + value).split("\n");
      buf = parts.pop();
      for (const line of parts) {
        if (!line) continue;
        const event = JSON.parse(line);
        if (event.tool && $("activity"))
          $("activity").textContent = event.tool.replaceAll("_", " ") + "…";
        if (event.activity && $("activity"))
          $("activity").textContent =
            event.activity.output.count != null
              ? event.activity.output.count + " matching dishes"
              : "Checked " + event.activity.name.replaceAll("_", " ");
        if (event.word && $("response")) {
          $("response").textContent += event.word;
          bottom();
        }
        if (event.kind) result = event;
      }
    }
    if (!result || result.kind === "error")
      throw Error(result?.reply || "Interrupted. Review your cart.");
    approval = result.approval || "";
    if (localStorage.speak === "on") speak(result.reply);
  } catch (e) {
    toast(
      e.name === "AbortError"
        ? "Stopped. Check your cart for completed changes."
        : e.message,
    );
  } finally {
    busy = false;
    controller = null;
    await refresh(
      true,
      result?.kind !== "support" || result?.support?.issue === "diet",
    );
    if (page === "chat") {
      document
        .querySelector(".message:last-child")
        ?.scrollIntoView({ block: "start" });
      if (!mobile()) input.focus();
    }
  }
}
function details(d) {
  dialog(
    d.name,
    `<div class="stack"><div class="photo"><img src="${photo(d)}" alt="Illustrative food photo"></div>
 <small>Illustrative category photo · ${esc(d.restaurant)}</small>
 <div class="bar"><h2>₹${d.price}</h2><span class="rating">${icon("star")}${d.rating.toFixed(1)} dish rating</span></div>
 ${compatibility(d)}<p>Cart with this item · ₹${u.cart.total + d.price} / ₹${u.cart.limit ?? u.profile.budget}</p>
 <small>Check declared allergens and cross-contact. Your filters are rechecked when adding.</small>
 ${btn("add", "Add to cart", "plus", "primary", d.id)}
 ${group() ? btn("shareadd", "Add to group", "users", "soft", d.id) : ""}
 ${u.cart.items.length === 1 ? btn("swap", "Replace " + u.cart.items[0].name, "repeat", "outline", d.id) : ""}
 <div class="row wrap">${btn("similar", "Find similar", "search", "outline", d.id)}${btn("pick", compare.includes(d.id) ? "Remove comparison" : "Compare", "columns-2", "outline", d.id)}</div></div>`,
  );
}
function compareView() {
  const list = compare.map((id) => byId[id]);
  dialog(
    "Compare dishes",
    `<div class="compare"><table>${[
      ["Dish", (d) => d.name],
      ["Restaurant", (d) => d.restaurant],
      ["Price", (d) => "₹" + d.price],
      ["Rating", (d) => d.rating],
      ["Delivery", (d) => d.eta + " min"],
      ["Spice", (d) => d.spice_level + "/5"],
      ["Diet", (d) => diet[d.veg_type] + (d.jain_friendly ? " · Jain" : "")],
      ["Allergens", declared],
    ]
      .map(
        ([title, fn]) =>
          "<tr><th>" +
          title +
          "</th>" +
          list.map((d) => "<td>" + esc(fn(d)) + "</td>").join("") +
          "</tr>",
      )
      .join(
        "",
      )}<tr><th></th>${list.map((d) => "<td>" + btn("pick", "Remove", "", "link", d.id) + "</td>").join("")}</tr></table></div>${btn("discover", "Choose another dish", "plus", "wide")}`,
  );
}

async function action(a, v, el) {
  if (a === "stop") {
    controller?.abort();
    return;
  }
  if (busy) return toast("Stop the current request first.");
  if (
    ["orders", "discover", "favourites", "groups", "budget", "home"].includes(a)
  )
    return navigate(a);
  if (a === "close") {
    modal.close();
    return;
  }
  if (a === "cart") return $("basket").hidden ? openCart() : closeCart();
  if (a === "closeCart") return closeCart();
  if (a === "fold") {
    document.body.classList.add("fold");
    closeSide();
    return;
  }
  if (a === "menu") {
    if (innerWidth > 1250 || (!mobile() && $("basket").hidden))
      document.body.classList.remove("fold");
    else {
      closeCart();
      document.body.classList.remove("fold");
      document.body.classList.add("open");
      $("shade").hidden = false;
    }
    return;
  }
  if (a === "theme") {
    localStorage.theme = localStorage.theme === "dark" ? "light" : "dark";
    theme();
    shell();
    return;
  }
  if (a === "settings") {
    dialog("Settings", preferences(u));
    $("language").value = localStorage.language || "auto";
    return;
  }
  if (["account", "login", "signup"].includes(a)) {
    dialog(
      a === "account"
        ? "My profile"
        : a === "login"
          ? "Sign in"
          : "Create account",
      account(u, a === "account" ? "profile" : a),
    );
    return;
  }
  if (a === "logout") {
    await api("logout", {});
    sessionStorage.removeItem("token");
    location.reload();
    return;
  }
  if (a === "reset") {
    if (
      !confirm(
        "Clear remembered preferences, chat limits, conversations and favourites? Profile restrictions and orders remain.",
      )
    )
      return;
    await api("reset", {});
    thread = null;
    approval = "";
    compare = [];
    navigate("home");
    await refresh();
    return;
  }
  if (a === "new") {
    closeCart();
    thread = (await api("new", {})).thread;
    u.thread = thread;
    approval = "";
    navigate("home");
    await refresh();
    if (!busy) input.focus();
    return;
  }
  if (a === "thread") {
    thread = v;
    navigate("chat");
    bottom();
    return;
  }
  if (a === "ask") return send(v);
  if (a === "helpCenter") {
    closeSide();
    return dialog(
      "Help & support",
      `<div class="stack">
      ${
        u.orders.length
          ? `<b>Choose an order</b>${u.orders
              .slice(0, 3)
              .map((o) =>
                btn(
                  "help",
                  o.restaurant + " · ₹" + o.total + " · #" + o.order_id,
                  "",
                  "outline",
                  o.order_id,
                ),
              )
              .join(
                "",
              )}${btn("orders", "See all orders", "shopping-bag", "soft")}`
          : `<p>No orders on this account yet. If you used another account, sign in there to find your order.</p>${btn(u.member ? "settings" : "login", u.member ? "Account settings" : "Sign in", "user-round", "soft")}`
      }
      <b>Common questions</b>
      ${btn("ask", "Payment or extra charges", "", "outline", "How can I check a payment issue?")}
      ${btn("ask", "Refunds and replacements", "", "outline", "How do refunds and replacements work?")}
      ${btn("ask", "Account or app help", "", "outline", "I need help with a technical issue")}
      <small>Simulated orders only. Never share a password, OTP or payment details.</small>
    </div>`,
    );
  }
  if (a === "help") return dialog("What went wrong?", helpOptions(v, u));
  if (a === "issue" || a === "fileReport") {
    const [issue, order_id] = v.split("/");
    const report = a === "fileReport";
    if (issue === "other")
      return dialog(
        "Describe the issue",
        `<form class="stack" id="customReport" data-order="${esc(order_id)}">
      <label>What happened?<textarea required rows="4" maxlength="300" name="note" placeholder="Tell us what went wrong"></textarea></label>
      <small>Saved locally with order #${esc(order_id)}. Leave out personal details, passwords and payment information.</small>
      <button class="primary">Save local report</button></form>`,
      );
    const label = u.support_topics[issue]?.[1] || "Get help";
    return send((report ? "Save report · " : "") + label + " · #" + order_id, {
      support: { order_id, issue, report },
    });
  }
  if (a === "resolve" || a === "reopen") {
    await api("reports/" + encodeURIComponent(v) + "/" + a, {});
    await refresh(false, false);
    toast(
      a === "resolve"
        ? "Local report marked resolved."
        : "Local report reopened.",
    );
    return;
  }
  if (a === "review") return send("preview");
  if (a === "confirm") return send("yes", { approval });
  if (a === "decline") return send("no");
  if (a === "clear") return send("clear cart");
  if (a === "groupReview")
    return send("Review group order", { review_group: true });
  if (a === "reorder") return send("Reorder #" + v, { reorder_id: v });
  if (a === "cancel" && confirm("Cancel this simulated order?"))
    return send("Cancel order #" + v);
  if (a === "voice") {
    if (!window.speechSynthesis)
      return toast("Speech playback is unavailable in this browser.");
    localStorage.speak = localStorage.speak === "on" ? "off" : "on";
    speechSynthesis.cancel();
    shell();
    toast("Spoken replies " + localStorage.speak);
    return;
  }
  if (a === "read")
    return speak(el.closest("article").querySelector(".answer").textContent);
  if (a === "mic") return listen();
  if (a === "fav") {
    u.favourites = await api("favourite/" + v, {});
    await refresh();
    return;
  }
  if (a === "details") return details(byId[v]);
  if (a === "similar") {
    navigate("discover");
    filter = byId[v].cuisine;
    render();
    return;
  }
  if (a === "restaurant") {
    navigate("discover");
    restaurant = v;
    render();
    return;
  }
  if (a === "filter") {
    filter = v === "All" ? "" : v;
    show = 12;
    render();
    return;
  }
  if (a === "more") {
    show += 12;
    grid();
    return;
  }
  if (a === "compare") return compareView();
  if (a === "pick") {
    if (compare.includes(v)) compare = compare.filter((id) => id !== v);
    else if (compare.length < 3) compare.push(v);
    else return toast("Choose up to three dishes.");
    modal.close();
    if (compare.length > 1) return compareView();
    navigate("discover");
    if (compare.length) toast("Open another dish and choose Compare.");
    return;
  }
  if (["add", "up", "down", "remove", "swap"].includes(a)) {
    const change = { dish_id: v };
    if (a === "swap") {
      change.mode = "swap";
      change.remove_id = u.cart.items[0].id;
    } else if (a !== "add") {
      change.mode = "set";
      change.quantity =
        a === "remove"
          ? 0
          : u.cart.items.find((d) => d.id === v).quantity +
            (a === "up" ? 1 : -1);
    }
    await tool("add_to_cart", change);
    approval = "";
    modal.close();
    await refresh();
    openCart();
    return;
  }
  if (a === "createGroup") {
    u.group = await api("groups/create", {});
    render();
    return;
  }
  if (a === "invite") {
    const link = location.origin + "/#invite=" + u.group.invite;
    try {
      await navigator.clipboard.writeText(link);
      toast("Private invitation copied");
    } catch {
      dialog(
        "Private invitation",
        '<input readonly value="' +
          esc(link) +
          '" aria-label="Invitation link">',
      );
    }
    return;
  }
  if (
    a === "leave" &&
    confirm("Leave this group? If you organize it, this will end the group.")
  ) {
    await api("groups/leave", {});
    await refresh();
    return;
  }
  if (a === "shareadd" || a === "sharedown") {
    u.group = await api("groups/items", {
      dish_id: v,
      delta: a === "shareadd" ? 1 : -1,
    });
    modal.close();
    navigate("groups");
    return;
  }
  if (a === "join") {
    await api("groups/join", { invite: v });
    history.replaceState(null, "", "/");
    sessionStorage.removeItem("invite");
    await refresh();
    navigate("groups");
  }
}
document.addEventListener("click", async (e) => {
  const el = e.target.closest("[data-action]");
  if (!el || el.disabled) return;
  el.disabled = true;
  try {
    await action(el.dataset.action, el.dataset.value, el);
  } catch (error) {
    toast(error.message);
  } finally {
    el.disabled = false;
  }
});
document.addEventListener("submit", async (e) => {
  e.preventDefault();
  const form = e.target;
  if (form.id === "composer")
    return send(input.value).catch((err) => toast(err.message));
  const data = Object.fromEntries(new FormData(form));
  const submit = e.submitter;
  if (submit) submit.disabled = true;
  try {
    if (form.id === "customReport") {
      const note = data.note.trim();
      if (!note) return toast("Describe the issue first.");
      const order_id = form.dataset.order;
      return await send("Report another issue · #" + order_id, {
        support: { order_id, issue: "other", note, report: true },
      });
    }
    if (form.id === "account") {
      const mode = form.dataset.mode;
      if (mode !== "login")
        data.allergens = data.allergens
          .split(",")
          .map((x) => x.trim())
          .filter(Boolean);
      if (mode === "profile") {
        if (data.city === u.profile.city)
          Object.assign(data, { lat: u.profile.lat, lng: u.profile.lng });
        await api("profile", data);
        approval = "";
        compare = [];
        modal.close();
        await refresh();
        loadWeather();
        invitationPrompt();
      } else {
        const account = await api(mode, data);
        sessionStorage.token = account.token;
        location.reload();
      }
    }
    if (form.id === "preferences") {
      localStorage.language = $("language").value;
      await api("preferences", {
        ...data,
        spice: data.spice === "" ? null : Number(data.spice),
        fast: !!data.fast,
      });
      modal.close();
      await refresh();
    }
    if (form.id === "planner")
      await send(
        (data.cuisine === "Any" ? "" : data.cuisine + " ") +
          data.meal +
          " for " +
          data.people +
          " people within ₹" +
          data.total,
      );
  } catch (err) {
    toast(err.message);
  } finally {
    if (submit) submit.disabled = false;
  }
});
input.oninput = resize;
document.addEventListener("input", (e) => {
  if (e.target.id === "search") {
    filter = e.target.value;
    show = 12;
    grid();
  }
});
document.addEventListener("keydown", (e) => {
  if (modal.open) return;
  if (e.key === "Escape") {
    if (busy) controller.abort();
    speech?.stop();
    window.speechSynthesis?.cancel();
    closeCart();
    closeSide();
  }
  if ((e.metaKey || e.ctrlKey) && e.key === "k") {
    e.preventDefault();
    input.focus();
  }
  if (
    e.target === input &&
    e.key === "Enter" &&
    !e.shiftKey &&
    !e.isComposing
  ) {
    e.preventDefault();
    $("composer").requestSubmit();
  }
});
$("shade").onclick = () => {
  closeCart();
  closeSide();
};
window.addEventListener("resize", () => {
  closeSide();
  if (!mobile()) $("shade").hidden = true;
});
async function live() {
  liveController = new AbortController();
  while (!liveController.signal.aborted) {
    try {
      const res = await request("live", undefined, liveController.signal);
      const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
      let buf = "";
      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        const lines = (buf + value).split("\n\n");
        buf = lines.pop();
        for (const line of lines) {
          if (!line.startsWith("data: ")) continue;
          const data = JSON.parse(line.slice(6));
          for (const o of data.orders) {
            const was = u.orders.find((x) => x.order_id === o.order_id);
            if (was && was.status !== o.status) {
              const text =
                "Simulated order #" +
                o.order_id +
                " · " +
                o.status.toLowerCase().replaceAll("_", " ");
              toast(text);
              if (page === "chat")
                $("page").insertAdjacentHTML(
                  "beforeend",
                  '<p class="notice">' + esc(text) + "</p>",
                );
            }
          }
          const changed =
            JSON.stringify(u.group) !== JSON.stringify(data.group);
          u.group = data.group;
          u.reports = data.reports;
          u.orders = [...data.orders, ...u.orders.slice(20)];
          if (!busy && $("support-actions")) {
            $("support-actions").innerHTML = supportActions(
              u.history.at(-1).support,
              u,
            );
            tick();
          }
          if (
            !busy &&
            (page === "orders" ||
              page === "groups" ||
              page === "home" ||
              (changed && page === "discover"))
          )
            render();
        }
      }
    } catch {}
    await new Promise((resolve) => setTimeout(resolve, 3000));
  }
}
async function loadWeather() {
  try {
    weather = await api("weather");
    if (weather.label && page === "home") render();
  } catch {}
}
async function start() {
  if (!token)
    token = sessionStorage.token = (await api("eval/token", {})).token;
  await refresh();
  if (u.cart.items.length && !mobile()) openCart();
  setInterval(tick, 1000);
  live();
  loadWeather();
  invitationPrompt();
}
function invitationPrompt() {
  const invitation =
    new URLSearchParams(location.hash.slice(1)).get("invite") ||
    sessionStorage.invite;
  if (!group() && invitation && /^[\w-]{32,64}$/.test(invitation)) {
    sessionStorage.invite = invitation;
    dialog(
      "Join group order",
      `<p>Your display name and selections will be visible to participants. You are joining from ${esc(u.profile.city)}.</p>${btn("join", "Join group", "users", "primary", invitation)}${btn("account", "Edit profile")}`,
    );
  }
}
window.addEventListener("hashchange", () => {
  if (u && location.hash) invitationPrompt();
});
start().catch((e) => toast(e.message));
