import { $, button, options, modal, close, stamp } from "./ui.js";
import { overview } from "./overview.js";
import { usage } from "./usage.js";
import { owners } from "./owners.js";
import { plans } from "./plans.js";
import { invoices, imports } from "./closing.js";
const pages = { overview, usage, owners, plans, invoices };
const phases = [
  "Jun 20 · Decide",
  "Jun 27 · Review",
  "Jun 30 · Close",
  "Invoice received",
];
let data,
  variant = "Standard",
  pending = false;
function fail(e) {
  const dlg = document.querySelector("dialog").open;
  const field = $(dlg ? "problem" : "error");
  field.hidden = false;
  field.textContent = e.message || "Unable to load this replay.";
  if (!dlg) field.scrollIntoView({ block: "center" });
}
window.addEventListener("unhandledrejection", (e) => fail(e.reason));
function expire() {
  close();
  data = null;
  $("toolbar").replaceChildren();
  $("main").innerHTML =
    `<h1>Refresh this replay.</h1><p>Current data could not be confirmed. Reload to see the latest saved decisions.</p><hr>${button("reload", "Reload case", "black")}`;
  $("reload").onclick = () => location.reload();
}
async function checkVersion() {
  const old = data;
  if (!old || pending || document.hidden) return;
  let current = false;
  try {
    current = (await send({ op: "status" })).current;
  } catch {}
  if (!current && old === data && !pending) expire();
}
window.addEventListener("focus", checkVersion);
setInterval(checkVersion, 30000);
async function send(payload) {
  const res = await fetch("/replay", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      case: data?.case,
      stage: data?.stage,
      version: data?.version,
      variant,
      ...payload,
    }),
  });
  const result = await res.json();
  if (result.error?.includes("case changed")) expire();
  if (!res.ok)
    throw Error(result.error || "Start the local demo to open this scenario.");
  return result;
}
const route = () =>
  Object.hasOwn(pages, location.hash.slice(1))
    ? location.hash.slice(1)
    : "overview";
function draw() {
  if (!data) return;
  const d = data,
    m = d.metrics,
    page = route();
  $("error").hidden = true;
  $("stamp").textContent = stamp(data);
  const cases = [...d.cases, ...(d.case === "Imported" ? ["Imported"] : [])];
  $("toolbar").innerHTML =
    `<div class="row"><span class="mono">Northstar · ${d.case === "Imported" ? "Imported simulation" : "Simulation"} · USD / Through Jun ${m.through}, 2025 UTC · ${m.coverage.join("/")} rows</span>
 <div class="inline"><select aria-label="Demo case" id="case">${options(cases, d.case)}</select>
 <select aria-label="Replay stage" id="stage" ${d.case === "Imported" ? "disabled" : ""}>${options(phases, phases[d.stage])}</select>
 ${button("more", "Demo settings", "link")}</div></div>
 ${!m.valid ? `<div class="notice">${d.case === "Stale" ? "Stale snapshot." : "Missing Gemini service records on June 20."} Decisions paused. ${button("recover", "Restore June data", "link")}</div>` : m.rewind ? '<div class="notice">Earlier stage · Read only. Return to the latest stage or restart in Demo settings.</div>' : ""}
 ${d.case === "Corrected" ? "<p>June 18 revised · 100 additional unassigned calls. Review updated evidence.</p>" : ""}`;
  $("case").onchange = (e) =>
    write({ op: "read", case: e.target.value, stage: 0 }, "overview");
  $("stage").onchange = (e) => {
    const stage = e.target.selectedIndex;
    write(
      { op: "read", stage },
      stage === 3 ? "invoices" : stage && d.plans.length ? "plans" : "overview",
    );
  };
  if ($("recover"))
    $("recover").onclick = () =>
      write({ op: "read", case: "June", stage: 0 }, "overview");
  $("more").onclick = () => {
    modal(
      "Demo settings",
      `<p>${stamp(d)} · Run ${d.run}</p><p>This June replay uses its own spending records, separate from April credits and the workflow inbox. The screen shows dollars. JSON amounts are in cents.</p><p>Advancing reveals fixed observations. Earlier stages are read-only after advancing. Restart archives this run locally and opens a clean copy.</p><hr><div class="inline">${button("restart", "Restart replay")}${button("import", "Import scenario")}</div>`,
    );
    $("restart").onclick = () => write({ op: "restart" }, "overview");
    $("import").onclick = () => imports(api);
  };
  document.querySelectorAll("nav a").forEach((a) => {
    if (a.hash === "#" + page) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  });
  pages[page](d, api);
}
async function write(payload, page = route()) {
  if (pending) return;
  pending = true;
  try {
    const v = payload.variant || "Standard";
    let result = await send({ ...payload, variant: v });
    if (result.restarted) result = await send({ op: "read", stage: 0 });
    variant = v;
    data = result;
    close();
    sessionStorage.setItem(
      "northstar",
      JSON.stringify({ case: data.case, stage: data.stage }),
    );
    if (page !== route()) location.hash = page;
    else draw();
    window.scrollTo(0, 0);
  } finally {
    pending = false;
  }
}
const api = {
  send,
  write,
  fail,
  current: () => data,
  variant: () => variant,
  statement: (variant) => write({ op: "read", variant }),
};
$("close").onclick = close;
window.onhashchange = () => {
  close();
  draw();
  $("main").focus();
  window.scrollTo(0, 0);
};
let saved;
try {
  saved = JSON.parse(sessionStorage.getItem("northstar"));
} catch {}
write({ op: "read", case: saved?.case, stage: saved?.stage }).catch(() =>
  write({ op: "read", case: "June", stage: 0 }),
);
