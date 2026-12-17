import { esc, save } from "/decisions/ui.js";
import { date, action, rows, n, when } from "./common.js";

const scenarios = {
  matched: "Same demand",
  demand: "Lower demand",
  owner: "Owner changed",
  disputed: "Disputed line",
  stale: "Stale evidence",
  upload: "Local file",
};

const variance = (x, m) =>
  x == null
    ? "Comparison withheld"
    : x === 0
      ? "On plan"
      : m(Math.abs(x)) + (x > 0 ? " over plan" : " under plan");

function workflow(c, r) {
  const old = c.index.get(r.id),
    m = c.m;
  return `<section class="panel">
    <div class="row"><strong>${esc(r.workflow)}</strong><span>${variance(r.variance, m)}</span></div>
    <p>${action[r.action]} · ${esc(r.owner)}</p>
    <p>${m(r.planned)} planned including ${m(r.plannedFee)} setup · ${r.actual == null ? "No comparable bill" : m(r.actual) + " billed"}</p>
    ${r.reasons.length ? `<p><strong>${esc(r.reasons.join(" · "))}</strong></p>` : ""}
    ${r.volumeAdjusted != null && r.requests !== old.requests ? `<p>At ${n(r.requests)} requests, the original terms alone imply ${m(r.volumeAdjusted)} in service charges.</p>` : ""}
    <details><summary>Evidence for ${esc(r.workflow)}</summary>
    ${rows({
      "Requests, prior → later": n(old.requests) + " → " + n(r.requests),
      "Successes, prior → later": n(old.outcomes) + " → " + n(r.outcomes),
      "Service at prior terms and later volume": m(r.volumeAdjusted),
      "Invoiced service": m(r.service),
      Setup: m(r.setup),
      Credits: m(r.credit),
      Adjustments: m(r.adjustment),
      "Billed service less recorded service": m(r.residual),
    })}
    <p class="muted">${r.implementation === "documented" ? "Operator reported this action. Execution is unverified." : "No matching implementation evidence."}</p></details>
    ${c.archive ? "" : `<a href="#owners?row=${esc(c.ref(old))}&amp;scope=selected">Review ${esc(r.owner)} →</a>`}
  </section>`;
}

function report(c, b) {
  const m = c.m;
  const warning =
    b.scenario === "demand"
      ? "Less work can lower the bill without any intervention. Check the cost at prior rates and later volume."
      : "A billing difference alone cannot prove a saving. A shadow plan changes no real traffic.";
  const metrics = [
    ["Planned subset", m(b.planned), "Including setup"],
    ["Later bill", m(b.actual), "Selected workflows"],
    ["Comparable", b.matched + " / " + b.total, "Workflow records"],
    ["Service residual", m(b.residual), "Billed less recorded"],
  ];
  return `<div class="summary">${metrics.map(([label, value, detail]) => `<div><span>${label}</span><b>${value}</b><small>${detail}</small></div>`).join("")}</div>
    <div class="split">
      <div>
        <div class="kicker">${b.simulated ? "Fictional" : "Local"} · ${scenarios[b.scenario]} · ${esc(b.currency)}</div>
        <h2 aria-live="polite">${variance(b.variance, m)}</h2>
        <p>${esc(b.start)} to ${esc(b.end)} (exclusive) · UTC</p>
        <p class="lede">${esc(b.reasons.join(" · "))}</p>
        <p>${warning}</p>
        <details><summary>Invoice totals and coverage</summary>
        ${rows({ Service: m(b.service), Setup: m(b.setup), Credits: m(b.credit), Adjustments: m(b.adjustment), "Other records excluded": n(b.excluded), "Duplicate lines ignored": n(b.duplicates) })}
        <p class="muted">Recorded ${esc(b.recorded)} · revision ${n(b.revision)} · compared as of ${esc(b.asOf)}. A dash marks unavailable evidence. Only comparable records can show drift.</p></details>
        <button id="billExport">Save comparison JSON</button>
      </div>
      <div>${b.rows.map((r) => workflow(c, r)).join("")}</div>
    </div>`;
}

export function bill(c, root) {
  const { v, plan, strategy, settings } = c;
  root.innerHTML = `<div class="kicker">${when(v)}</div>
    <h1>Check the next bill</h1>
    ${c.archive ? `<p><strong>Read-only · approval v${c.archive.version} · ${date(c.archive.at)}</strong><br>Original shadow estimate, even if expired or rolled back. This does not establish implementation.</p>` : ""}
    <p class="lede">${plan?.items.length ? "Comparing " + n(plan.items.length) + (plan.items.length === 1 ? " changed workflow" : " changed workflows") + " from the " + c.m(plan.bill) + " workspace plan." : "Compare only the workflows in your selected plan."} <a href="#opportunities">Return to plan →</a></p>`;
  if (!plan?.items.length) {
    root.insertAdjacentHTML(
      "beforeend",
      "<p>Choose a plan that changes at least one workflow first.</p>",
    );
    return;
  }
  root.insertAdjacentHTML(
    "beforeend",
    `
    <div class="row">
      ${
        v.simulated
          ? `<label>Replay <select id="billScenario">
        <option value="" disabled>Choose a scenario</option>
        ${Object.entries(scenarios)
          .filter(([k]) => k !== "upload")
          .map(([k, name]) => `<option value="${k}">${name}</option>`)
          .join("")}</select></label>`
          : ""
      }
      <button id="billReset">Reset comparison</button>
    </div>
    <details id="billUpload" ${v.simulated ? "" : "open"}>
      <summary>Compare a local invoice file</summary>
      <p>Use a de-identified follow-1 JSON file for the adjacent period. ${v.simulated ? "Use fictional evidence only." : ""} Keep names, secrets and conversation text out. Validation runs locally.</p>
      <label>Follow-up file <input type="file" id="billFile" accept=".json,application/json"></label>
      <div id="billPreview"></div>
    </details>
    <p id="billError" role="alert"></p>
    <div id="billProgress" role="status"></div>
    <div id="billResult"></div>`,
  );
  const el = (id) => root.querySelector("#bill" + id);
  const result = el("Result"),
    select = el("Scenario"),
    preview = el("Preview"),
    error = el("Error"),
    progress = el("Progress");
  let generation = 0;
  const valid = (id) =>
    id === generation &&
    result.isConnected &&
    plan === c.plan &&
    strategy === c.strategy &&
    settings === c.settings;
  function sync() {
    if (select)
      select.value =
        c.follow?.scenario === "upload" ? "" : c.follow?.scenario || "";
  }
  function render(b) {
    preview.replaceChildren();
    error.textContent = "";
    c.follow = b;
    sync();
    result.innerHTML = b
      ? report(c, b)
      : "<p>Select a scenario or supply a follow-up file to compare charges.</p>";
    progress.textContent = "";
    if (b)
      el("Export").onclick = () => {
        if (!valid(generation) || c.follow !== b) return;
        save(
          "bill-comparison.json",
          JSON.stringify(
            {
              schema: "comparison-1",
              scale: 1_000_000,
              source: v.source,
              workspace: v.workspace,
              revision: v.revision,
              start: v.start,
              end: v.end,
              recorded: v.recorded,
              approval: c.archive?.digest,
              strategy,
              settings,
              plan,
              comparison: b,
            },
            null,
            2,
          ),
        );
      };
  }

  async function load(scenario, file) {
    const id = ++generation;
    preview.replaceChildren();
    progress.textContent = "Checking the next window…";
    error.textContent = "";
    try {
      const payload = { scenario };
      if (file) {
        if (!file.size || file.size > 16_000_000) throw Error();
        payload.raw = new TextDecoder("utf-8", { fatal: true }).decode(
          await file.arrayBuffer(),
        );
        if (!valid(id)) return;
      }
      const b = await c.request("follow", payload);
      if (!valid(id)) return;
      if (!file) {
        render(b);
        return;
      }
      sync();
      progress.textContent = "File checked. Preview ready.";
      preview.innerHTML = `<div class="panel"><h2>Invoice preview</h2>
        <p>${b.simulated ? "Fictional · " : ""}${esc(b.start)} to ${esc(b.end)} exclusive · ${b.matched} of ${b.total} comparable · ${c.m(b.actual)} billed</p>
        <p>${esc(b.reasons.join(" · "))}</p>
        <p>Use this comparison in reports until you reset or change plans.</p>
        <div class="inline"><button class="primary" id="billApply">Use comparison</button>
        <button id="billDismiss">Discard</button></div></div>`;
      el("Apply").onclick = () => {
        if (valid(id)) {
          render(b);
          el("Upload").open = false;
          el("Upload").querySelector("summary").focus();
        }
      };
      el("Dismiss").onclick = () => {
        preview.replaceChildren();
        progress.textContent = "Preview discarded.";
        el("File").focus();
      };
    } catch {
      if (!valid(id)) return;
      sync();
      progress.textContent = "";
      error.textContent =
        "Comparison unchanged. Check the file format, source, currency, service dates and revision. Reload if the plan has expired.";
    }
  }
  el("Reset").onclick = () => {
    generation++;
    render(null);
  };
  el("File").onchange = (e) => {
    const file = e.target.files[0];
    e.target.value = "";
    if (file) load("upload", file);
  };
  if (select) select.onchange = () => load(select.value);
  if (v.simulated && !c.follow) return load("matched");
  render(c.follow);
}
