export const $ = (id) => document.getElementById(id);
export const esc = (v) =>
  String(v ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
export const icon = (n) =>
  n
    ? '<svg aria-hidden="true"><use href="/static/icons.svg#' +
      n +
      '"></use></svg>'
    : "";
export const button = (a, label, i = "", cls = "", value = "") =>
  `<button type="button" class="${cls}" data-action="${a}" data-value="${esc(value)}">${icon(i)}${esc(label)}</button>`;
export const ib = (a, label, i, value = "", cls = "") =>
  `<button type="button" aria-label="${esc(label)}" title="${esc(label)}" class="icon ${cls}" data-action="${a}" data-value="${esc(value)}">${icon(i)}</button>`;
export const options = (list, current) =>
  list
    .map(
      (x) =>
        `<option ${String(current) === String(x) ? "selected" : ""}>${esc(x)}</option>`,
    )
    .join("");
export const diet = {
  veg: "Vegetarian",
  nonveg: "Non-veg",
  egg: "Egg",
  eggetarian: "Eggetarian",
  jain: "Jain",
};
export const cuisines = [
  "South Indian",
  "North Indian",
  "Biryani",
  "Desserts",
  "Chinese",
  "Street Food",
  "Healthy",
  "Seafood",
];
export const logo = '<img src="/static/genie.svg" alt="">';
export function photo(d) {
  const name = d.name.toLowerCase();
  const key =
    [
      ["idli", "idli"],
      ["medu vada", "medu-vada"],
      ["upma", "upma"],
      ["dosa", "dosa"],
      ["biryani", "biryani"],
      ["noodle|manchurian", "noodles"],
      ["salad|khichdi|sprouts|bowl", "salad"],
      ["chikki|jamun|rasmalai|custard", "dessert"],
      ["brownie", "brownie"],
      ["bhel|pani", "chaat"],
      ["dabeli|pav|roll", "street"],
      ["paneer", "paneer"],
      ["prawn|crab|fish", "seafood"],
      ["rice", "rice"],
      ["chicken", "chicken"],
      ["thali|bhature|paratha", "thali"],
    ].find(([re]) => new RegExp(re).test(name))?.[1] || "curry";
  return "/static/" + key + ".jpg";
}
export const thumb = (d) =>
  `<img src="${photo(d)}" class="thumb" loading="lazy" alt="Illustrative food photo">`;
export const declared = (d) =>
  d.allergens?.join(", ").replaceAll("_", " ") || "None declared";
export const compatibility = (d) =>
  `<div class="sub">${diet[d.veg_type]} · Spice ${d.spice_level}/5 · ${d.jain_friendly ? "Jain-friendly" : "Not Jain"}<br>Allergens · ${esc(declared(d))}<br>Prep ${d.prep_minutes} min · ETA ${d.eta} min</div>`;
export function card(d, fav, full = false, group = false) {
  const id = d.id;
  return `<article class="card">
 <button class="photo" type="button" data-action="details" data-value="${id}" aria-label="View ${esc(d.name)}"><img src="${photo(d)}" alt="Illustrative category photo" loading="lazy"></button>
 ${ib("fav", fav ? "Remove favourite" : "Save favourite", "heart", id, fav ? "liked" : "")}
 <div class="info">
 <h3><span class="mark ${d.veg_type}" title="${diet[d.veg_type]}" aria-label="${diet[d.veg_type]}"></span>${button("details", d.name, "", "", id)}</h3>
 <div class="sub">${esc(d.restaurant)}</div>
 <div class="stats"><span class="rating">${icon("star")}${d.rating.toFixed(1)}</span> &nbsp;·&nbsp; ${icon("clock-3")} ${d.eta} min</div>
 ${full ? compatibility(d) + `<div class="row wrap">${button("details", "Details", "", "link", id)}${button("similar", "Find similar", "", "link", id)}</div>` : ""}
 <div class="price">₹${d.price}${button("add", "Add", "plus", "", id)}</div>
 ${group ? button("shareadd", "Add to group", "users", "ghost", id) : ""}
 </div></article>`;
}
export function quantity(d, group = false) {
  return `<div class="quantity">${ib(group ? "sharedown" : "down", "Decrease " + d.name, "minus", d.id, "soft")}<b>${d.quantity}</b>${ib(group ? "shareadd" : "up", "Increase " + d.name, "plus", d.id, "soft")}${group ? "" : ib("remove", "Remove " + d.name, "trash-2", d.id)}</div>`;
}
export function basket(u) {
  const c = u.cart,
    p = u.profile,
    limit = c.limit ?? p.budget;
  return `<div class="bar"><h2>Your cart</h2>${ib("closeCart", "Close cart", "x")}</div>
 ${
   !c.items.length
     ? `<div class="empty">${logo}<p>Your next meal starts here.</p>${button("discover", "Discover food", "compass", "primary")}</div>`
     : `<h3>${esc(c.restaurant)}</h3><small>${c.eta} min delivery estimate</small><hr>
 ${c.items.map((d) => `<div class="line">${thumb(d)}<div><b>${esc(d.name)}</b>${quantity(d)}</div>₹${d.quantity * d.price}</div>${compatibility(d)}`).join("")}
 <hr><div class="bar">Subtotal <b>₹${c.total}</b></div>
 <div class="bar"><h2>Total</h2><h2>₹${c.total}</h2></div>
 <progress max="${Math.max(1, limit)}" value="${Math.min(c.total, limit)}" aria-label="Budget used"></progress>
 <p class="sub">₹${c.total} of ₹${limit} ${c.limit === null ? "default budget" : "spending limit"}</p>
 <div class="notice ${!c.compatible || c.over_budget || c.total > limit ? "danger" : ""}">${c.total > limit && c.limit !== null ? "Above your spending limit. Reduce the total before checkout." : c.compatible ? "Matches saved filters" : "Check dietary or delivery limits"}${c.over_budget ? " · Above default budget. Approval required." : ""}</div>
 <div class="stack">${button("review", "Review order", "shopping-bag", "primary")}${button("clear", "Clear cart", "trash-2")}</div>`
 }
 <hr><p class="sub">Declared allergens only. Check cross-contact with the restaurant. Photos illustrate food categories.</p>`;
}
export function trace(m) {
  return m.trace?.length
    ? `<details><summary>Genie activity · ${m.trace.length} MCP call${m.trace.length === 1 ? "" : "s"} · ${esc(m.mode)}</summary>${m.trace.map((x) => `<details class="activity"><summary>${icon(x.ok ? "check" : "x")}<span>${esc(x.name.replaceAll("_", " "))}${x.output.count != null ? " · " + x.output.count + " dishes from " + x.output.restaurants + " restaurants" : x.output.total != null ? " · ₹" + x.output.total : ""}</span><small>${x.ok ? "Completed" : "Blocked"} · ${x.ms} ms</small></summary><pre>${esc(JSON.stringify({ input: x.input, result: x.output }, null, 2))}</pre></details>`).join("")}</details>`
    : "";
}
export function helpOptions(oid, u) {
  const o = u.orders.find((x) => x.order_id === oid);
  if (!o) return "";
  const groups = new Map();
  for (const [issue, [group, label]] of Object.entries(u.support_topics)) {
    if (o.status === "CANCELLED" && !u.cancelled_topics.includes(issue))
      continue;
    if (!groups.has(group)) groups.set(group, []);
    groups
      .get(group)
      .push(button("issue", label, "", "outline", issue + "/" + oid));
  }
  return `<div class="help-options">
    <b>${esc(o.restaurant)} · ₹${o.total}</b><br>
    <small>Order #${esc(oid)} · Local simulation</small>
    ${Array.from(groups, ([group, buttons]) => `<section><h3>${esc(group)}</h3><div>${buttons.join("")}</div></section>`).join("")}
    <small>Reports stay in My orders. No live agent, payments or replacements.</small>
  </div>`;
}
function reportRow(r, u) {
  return `<div class="notice stack report">
    <div><b>${esc(u.support_topics[r.issue]?.[1] || "Order issue")} · ${r.resolved ? "Resolved" : "Open"}</b>
    <br><small>Local report #${esc(r.reference)}</small>
    ${r.note ? `<p class="sub">Your note · ${esc(r.note)}</p>` : ""}</div>
    ${r.resolved ? button("reopen", "Reopen", "rotate-ccw", "outline", r.reference) : button("resolve", "Mark resolved", "check", "outline", r.reference)}
  </div>`;
}
export function supportActions(info, u) {
  if (info.issue === "urgent") return "";
  const ordersButton = button("orders", "My orders", "shopping-bag", "outline");
  if (info.choices) {
    return `<div class="stack">${info.choices
      .map((id) => {
        const o = u.orders.find((x) => x.order_id === id);
        if (!o) return "";
        return button(
          "issue",
          `${o.restaurant} · ${o.items.map((d) => d.name).join(", ")} · ₹${o.total} · #${id}`,
          "",
          "outline",
          info.issue + "/" + id,
        );
      })
      .join("")}${ordersButton}</div>`;
  }
  const o = u.orders.find((x) => x.order_id === info.order_id);
  if (!o)
    return `<div class="row wrap">${ordersButton}${button(u.member ? "settings" : "login", u.member ? "Settings" : "Sign in", "user-round", "soft")}</div>`;
  if (info.issue === "help") return helpOptions(o.order_id, u);
  const report = u.reports.find(
    (r) => r.order_id === o.order_id && r.issue === info.issue,
  );
  const reportable =
    info.issue !== "receipt" &&
    (o.status !== "CANCELLED" || u.cancelled_topics.includes(info.issue));
  const saveLabel =
    {
      items: "Save item report",
      delivery: "Save delivery report",
      quality: "Save quality report",
    }[info.issue] || "Save local report";
  return `<section class="order">
    <div class="bar wrap"><b>${esc(o.restaurant)}</b><small>₹${o.total}</small></div>
    <p class="sub">Simulated delivery · ${esc(o.status.replaceAll("_", " ").toLowerCase())}
    ${!["DELIVERED", "CANCELLED"].includes(o.status) ? ` · <span data-time="${o.created + 120}"></span>` : ""}</p>
    <div class="receipt-lines">${o.items.map((d) => `<div class="bar"><span>${d.quantity} × ${esc(d.name)}</span><b>₹${d.price * d.quantity}</b></div>`).join("")}</div>
    ${report ? reportRow(report, u) : ""}
    <div class="row wrap">
      ${report || !reportable ? "" : button("fileReport", saveLabel, "", "primary", info.issue + "/" + o.order_id)}
      ${info.issue === "address" ? button("account", "Edit profile", "map-pin", "outline") : ""}
      ${info.issue === "app" ? button("settings", "Settings", "settings", "outline") : ""}
      ${button("help", "Another issue", "", "soft", o.order_id)}
      ${ordersButton}
      ${["PLACED", "ACCEPTED", "PREPARING"].includes(o.status) ? button("cancel", "Cancel order", "", "ghost", o.order_id) : ""}
    </div>
  </section>`;
}
export function orders(list, u) {
  return list
    .map(
      (
        o,
      ) => `<article class="order"><div class="bar"><h3>${esc(o.restaurant)} · ₹${o.total}</h3><small>#${o.order_id}</small></div>
 <small>Simulated delivery · ${new Date(o.created * 1000).toLocaleString()}</small>
 ${o.items.map((d) => `<div class="line">${thumb(d)}${d.quantity} × ${esc(d.name)}</div>`).join("")}
 ${
   o.status === "CANCELLED"
     ? '<p class="notice">Cancelled</p>'
     : `<div class="timeline">${["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"].map((s, i, arr) => `<span class="${i <= arr.indexOf(o.status) ? "done" : ""}">${s.toLowerCase().replaceAll("_", " ")}</span>`).join("")}</div>
 ${o.status !== "DELIVERED" ? `<p class="sub">Simulation countdown · <span data-time="${o.created + 120}"></span></p>` : ""}`
 }
 ${u.reports
   .filter((r) => r.order_id === o.order_id)
   .map((r) => reportRow(r, u))
   .join("")}
 <div class="row wrap">${o.group ? "Group meal" : button("reorder", "Reorder", "rotate-ccw", "soft", o.order_id)}${button("help", "Get help", "", "outline", o.order_id)}${["PLACED", "ACCEPTED", "PREPARING"].includes(o.status) ? button("cancel", "Cancel order", "", "ghost", o.order_id) : ""}</div></article>`,
    )
    .join("");
}
export function groupView(g) {
  if (!g)
    return `<div class="empty">${logo}<h2>Bring everyone to the table</h2><p>Share a private link and build one order from the same restaurant. Only the organizer can check out.</p>${button("createGroup", "Create group order", "users", "primary")}</div>`;
  return `<p class="notice">Invitation expires at ${new Date(g.expires * 1000).toLocaleTimeString()}. Everyone orders from one restaurant. ${g.organizer ? "You organize this order." : "The organizer handles checkout."}</p>
 <div class="row wrap">${g.organizer ? button("invite", "Copy invitation", "link", "outline") : ""}${button("discover", "Choose dishes", "plus", "soft")}</div>
 ${g.participants.map((p) => `<div class="order"><div class="bar"><h3>${esc(p.name)}${p.mine ? " (you)" : ""}</h3><b>₹${p.subtotal}</b></div>${p.items.map((d) => `<div class="line">${d.quantity} × ${esc(d.name)}${p.mine ? quantity(d, true) : ""}</div>`).join("")}</div>`).join("")}
 <hr><div class="bar"><h2>Total · ₹${g.total}</h2>${g.organizer && g.total ? button("groupReview", "Review group order", "", "primary") : ""}</div>
 ${button("leave", g.organizer ? "End group" : "Leave group", "", "ghost")}`;
}
export function preferences(u) {
  const m = u.memory;
  const freq = {};
  for (const o of u.orders.filter((o) => o.status !== "CANCELLED" && !o.group))
    for (const d of o.items) freq[d.name] = (freq[d.name] || 0) + d.quantity;
  return `<form id="preferences" class="stack"><label>Favourite cuisine<select name="cuisine">${options(["", ...cuisines], m.cuisine)}</select></label>
 <label>Preferred spice level<select name="spice">${options(["", 0, 1, 2, 3, 4, 5], m.spice)}</select></label>
 <label class="row"><input type="checkbox" name="fast" ${m.fast ? "checked" : ""}>Prefer faster delivery</label>
 <label>Voice & language<select id="language"><option value="auto">Automatic · English voice</option><option value="en-IN">English (India)</option><option value="hi-IN">Hindi / Hinglish</option></select></label>
 <p class="sub">Frequently ordered · ${esc(
   Object.entries(freq)
     .sort((a, b) => b[1] - a[1])
     .slice(0, 3)
     .map(([n, q]) => n + " × " + q)
     .join(", ") || "No orders yet",
 )}</p>
 <p>Chat limits · ${esc(
   [
     ...Object.entries(u.limits)
       .filter(([, x]) => String(x))
       .map(([k, x]) => k.replace("_", " ") + " " + x),
     ...(u.cart.limit === null ? [] : ["₹" + u.cart.limit]),
   ].join(" · ") || "None",
 )}</p>
 <button class="primary">Save preferences</button>${button("account", "Edit diet, allergies & budget", "user-round", "outline")}
 ${button("reset", "Clear chats, favourites & preferences", "", "ghost")}${button("logout", u.member ? "Sign out" : "End guest session", "log-out", "ghost")}</form>`;
}
export function account(u, mode) {
  const p = u.profile;
  return `<form id="account" data-mode="${mode}" class="stack">
 ${
   mode !== "login"
     ? `<label>Display name<input name="name" maxlength="60" value="${esc(p.name)}" placeholder="Your name" ${mode === "signup" ? "required" : ""}></label>
 <div class="row"><label>City<select name="city">${options(u.cities, p.city)}</select></label>
 <label>Diet<select name="diet">${["veg", "nonveg", "eggetarian", "jain"].map((k) => `<option value="${k}" ${p.diet === k ? "selected" : ""}>${diet[k]}</option>`).join("")}</select></label></div>
 <label>Delivery address<input name="address" maxlength="200" value="${esc(p.address)}"></label>
 <label>Default budget (₹)<input name="budget" type="number" required min="1" max="1000000" value="${p.budget}"></label>
 <label>Allergies, comma separated<input name="allergens" value="${esc(p.allergens.join(", "))}" placeholder="Peanut, dairy, egg…"></label>
 <small>Only declared allergens are available. Unknown allergies block ordering. Check cross-contact directly.</small>`
     : ""
 }
 ${mode !== "profile" ? `<label>Email<input name="email" type="email" autocomplete="email" required></label><label>Password<input name="password" type="password" autocomplete="${mode === "login" ? "current-password" : "new-password"}" minlength="8" maxlength="256" required></label>` : ""}
 <button class="primary">${mode === "profile" ? "Save profile" : mode === "signup" ? "Create account" : "Sign in"}</button>
 ${!u.member ? button(mode === "login" ? "signup" : "login", mode === "login" ? "Create account" : "Sign in", "", "outline") : button("logout", "Sign out", "log-out")}
 ${mode !== "profile" ? button("account", "Continue as guest", "", "ghost") : ""}</form>`;
}
