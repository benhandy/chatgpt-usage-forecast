import { $, esc, close } from "/decisions/ui.js";
import { api, when, n, label, currency } from "./common.js";
import { detail } from "./policy.js";
import { owners, usage, finance, summary } from "./views.js";
import { study } from "./risk.js";
function fail() {
  const el = document.querySelector("dialog[open]") ? $("problem") : $("error");
  el.hidden = false;
  el.innerHTML =
    'Evidence unavailable or decision expired. Check your input and <a href="/inbox">reload the inbox</a>.';
  el.scrollIntoView({ block: "center" });
}
async function inbox(v, root, r) {
  const m = currency(v.currency),
    eligible = v.rows.filter((w) => w.pick),
    top = eligible[0],
    offset = Math.floor(v.rows.indexOf(r) / 15) * 15;
  const gap = v.budget == null ? null : v.amount - v.budget;
  root.innerHTML = `<div class="row"><div class="kicker">${when(v)}</div><small>Recorded ${v.recorded.slice(0, 10)} · v${v.revision}</small></div>
 <h1>${top ? m(v.benefit) + " in potential savings." : "No supported savings yet."}</h1>
 <p class="lede">${top ? `Start with ${label(top)}. ${m(top.pick.net)} after fees${gap > 0 ? " covers " + n(Math.round((100 * top.pick.net) / gap)) + "% of the " + m(gap) + " budget gap" : ""}.` : "Review the evidence before changing a workflow."}</p>
 ${summary(v)}
 <div class="split"><div><div class="row caption"><h2>Opportunities</h2><span>${eligible.length} of ${n(v.rows.length)} supported</span></div>
 ${v.rows
   .slice(offset, offset + 15)
   .map(
     (w) =>
       `<button class="choice" data-row="${esc(w.id)}" aria-pressed="${w === r}"><span>${label(w)}<small>${esc(w.team || "Unassigned")} · ${m(w.amount)} spent</small></span><b>${w.pick ? m(w.pick.net) : "<small>Review</small>"}${w.pick ? "<small>net benefit</small>" : ""}</b><i aria-hidden="true">→</i></button>`,
   )
   .join("")}
 <p class="inline">${offset ? `<a href="#opportunities?row=${encodeURIComponent(v.rows[offset - 15].id)}">Previous</a>` : ""}${v.rows.length > offset + 15 ? `<a href="#opportunities?row=${encodeURIComponent(v.rows[offset + 15].id)}">Next</a>` : ""}</p>
 <p class="muted">${v.currency} ${v.totals.unallocated} unallocated · ${v.totals.statement_delta === "0" ? "Statement matched" : "Review missing or disputed statement"} · estimates only</p></div>
 <article class="panel" id="detail" tabindex="-1" aria-label="Selected workflow">Checking local rules…</article></div>`;
  for (const b of root.querySelectorAll("[data-row]"))
    b.onclick = () => {
      if (b.dataset.row !== r.id)
        location.hash =
          "opportunities?row=" + encodeURIComponent(b.dataset.row);
      else $("detail").focus();
    };
  await detail(v, r, $("detail"));
  if (root.isConnected && location.hash.includes("?row=")) {
    if (matchMedia("(max-width:740px)").matches) $("detail").scrollIntoView();
    $("detail").focus({ preventScroll: true });
  }
}
let view;
async function navigate() {
  const [page, params] = location.hash.slice(1).split("?"),
    key = page || "opportunities";
  if (key === "main" && $("main").firstElementChild) {
    $("main").focus();
    return;
  }
  close();
  $("error").hidden = true;
  const root = document.createElement("div");
  $("main").replaceChildren(root);
  for (const a of document.querySelectorAll("nav a")) {
    a.removeAttribute("aria-current");
    if (a.hash === "#" + key) a.setAttribute("aria-current", "page");
  }
  if (key === "study") return study(root, api);
  if (!view) throw Error();
  const id = new URLSearchParams(params).get("row");
  const r = view.rows.find((w) => w.id === id) || view.rows[0];
  if (key === "usage") return usage(view, root);
  if (key === "owners") return owners(view, root, r);
  return inbox(view, root, r);
}
window.addEventListener("unhandledrejection", (e) => {
  e.preventDefault();
  fail();
});
$("close").onclick = close;
$("brief").disabled = true;
document.querySelector(".skip").onclick = (e) => {
  e.preventDefault();
  $("main").focus();
};
window.addEventListener("hashchange", navigate);
try {
  view = await api({ op: "list" });
  $("brief").disabled = false;
  $("brief").onclick = () => finance(view);
  await navigate();
} catch {
  $("main").innerHTML =
    "<h1>Cannot load the local opportunity file.</h1><p>Use the demo or validate a metadata file with python3 -m opportunities --file before loading it.</p>";
  fail();
}
