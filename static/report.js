import { esc, $ } from "./ui.js";
$("unlock").onsubmit = async (e) => {
  e.preventDefault();
  try {
    const res = await fetch("/api/dev/results", {
      headers: {
        Authorization: "Bearer " + sessionStorage.token,
        "X-Dev-Key": $("key").value,
      },
    });
    $("key").value = "";
    if (!res.ok)
      throw Error(
        "Open Twiggy in this tab first and verify the developer key.",
      );
    $("report").innerHTML =
      (await res.json())
        .map(({ provider, utc, summary: s, rows }) => {
          const bars = rows
            .map(
              (r) =>
                `<div style="flex:1;min-width:3px;height:${Math.max(5, (100 * r.ms) / Math.max(...rows.map((x) => x.ms)))}%;background:${r.success ? "#237455" : "#c05419"}" title="Case ${r.id} · ${r.ms} ms"></div>`,
            )
            .join("");
          return `<section class="order stack"><h2>${esc(provider)} · ${s.passed} / ${s.total} passed</h2>
 <small>${esc(utc)} · First-turn modes ${esc(JSON.stringify(s.modes))}</small>
 <progress value="${s.passed}" max="${s.total}" aria-label="Task success"></progress>
 <div class="grid">${[
   ["Task success", s.success_pct + "%"],
   ["Mean calls", s.avg_calls],
   ["Mean latency", s.avg_ms + " ms"],
   ["P95 latency", s.p95_ms + " ms"],
   [
     "Input / output tokens",
     s.input_tokens +
       " / " +
       s.output_tokens +
       (s.incomplete_usage ? " (partial)" : ""),
   ],
   [
     "Estimated cost",
     s.estimated_inr == null ? "Unknown" : "₹" + s.estimated_inr,
   ],
 ]
   .map(
     ([l, v]) => `<div class="notice"><small>${l}</small><h2>${v}</h2></div>`,
   )
   .join("")}</div>
 <h3>Violations</h3><div class="row wrap">${Object.entries(s.violations)
   .map(([k, n]) => `<span>${esc(k)} · ${n}</span>`)
   .join("")}</div>
 <h3>Latency by case</h3><small>Green · passed &nbsp; Orange · failed</small>
 <div class="row" style="gap:3px;align-items:flex-end;height:120px">${bars}</div>
 ${rows.map((r) => `<details><summary>${r.id} · ${r.success ? "Pass" : "Fail"} · ${esc(r.city)} · ${r.ms} ms · ${r.calls} calls</summary><p>${esc(r.intent)}</p><p>${esc(r.reason || r.reply)}</p></details>`).join("")}</section>`;
        })
        .join("") || "No saved runs.";
    $("unlock").hidden = true;
  } catch (err) {
    $("report").textContent = err.message;
  }
};
