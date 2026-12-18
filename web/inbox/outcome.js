// The response already contains the comparison, advice and a shareable note.
// Keep quoted bills distinct from measured charges, even when the totals tie.
import { esc } from "/decisions/ui.js";
import { action, n, period, rows } from "./common.js";

const share = value => value == null ? "Unknown" : n(value) + "%";
const facts = entries => rows(Object.fromEntries(entries.filter(Boolean)));
const money = (m, x) => x == null ? "Unknown" : m(x);

// Use an inclusive, compact date on short invoices and the common month
// label on complete statements. The source has an exclusive UTC end.
function dates(start, end) {
  if (start.slice(0, 7) !== end.slice(0, 7)) return period(start, end);
  return new Intl.DateTimeFormat("en-US", {
    day: "numeric", month: "short", year: "numeric", timeZone: "UTC",
  }).formatRange(new Date(start), new Date(new Date(end).getTime() - 86400000));
}

function headline(d) {
  switch (d.verdict) {
    case "rollback": return "Recommend rollback.";
    case "pause": return "Pause expansion.";
    case "hold": return d.percent == null ? "Hold steady." : `Hold at ${share(d.percent)}.`;
    case "expand": return `Expand to ${share(d.future.percent)}.`;
    default:
      if (d.quality.status === "critical") return "Check a critical failure.";
      if (d.implementation === "ended") return "Review the past rollout.";
      return d.implementation === "measured" ? "Review the evidence." : "Rollout unconfirmed.";
  }
}

function reason(d) {
  const q = d.quality;
  const safety = ["critical", "fail"].includes(q.status);
  const summary = q.lost && q.lost === q.gained
    ? q.summary + ` ${n(q.lost)} new ${q.lost === 1 ? "failure was" : "failures were"} hidden by an unchanged pass count.`
    : q.summary;
  const [first, second] = safety ? [summary, d.reason] : [d.reason, summary];
  return `<p class="outcomeReason">${esc(first)}</p>${second && first !== second ? `<p>${esc(second)}</p>` : ""}`;
}

function variance(m, value) {
  if (value == null) return "Comparison withheld";
  if (value === 0) return "Exactly as planned";
  return m(Math.abs(value)) + (value > 0 ? " over plan" : " under plan");
}

function workspace(m, o) {
  const delta = o.workspaceVariance;
  if (o.workspace == null) return "Whole bill unavailable";
  if (delta == null) return `Reconciled workspace bill ${m(o.workspace)}`;
  const balance = delta === 0 ? "on" : m(Math.abs(delta)) + (delta > 0 ? " over" : " under");
  return `Reconciled workspace bill ${m(o.workspace)} · ${balance} the saved ${m(o.originalTarget)} target`;
}

function comparison(c, r, d) {
  const old = c.index.get(r.id), m = c.m;
  const changed = r.requests != null && old.requests != null && r.requests !== old.requests;
  const disputed = r.reasons.includes("Service line differs from recorded charge");
  const different = d.percent != null && d.percent !== d.plannedPercent;
  const issue = r.reasons.find(x => !(changed && x.startsWith("Demand or successful outcomes")));
  const withheld = d.estimated == null;
  const charges = [
    r.credit && `${m(r.credit)} credit`,
    r.adjustment && `${m(r.adjustment)} adjustment`,
  ].filter(Boolean);
  return `<div class="outcomeComparison">
    <p class="outcomeAmount">${r.actual == null ? "Charge unavailable" : `<strong class="${m(r.actual).length > 13 ? "precise" : ""}">${m(r.actual)}</strong> billed`}</p>
    <p class="outcomeGap">${r.variance === 0 ? "" : m(r.planned) + " expected · "}${variance(m, r.variance)}</p>
    ${disputed ? `<p>Disputed service charge. Check the ${m(Math.abs(r.residual))} difference from recorded usage.</p>`
      : issue ? `<p>${esc(issue)}.</p>` : ""}
    ${charges.length ? `<p>Includes ${charges.join(" and ")}.${d.serviceVariance > 0 ? " Service alone ran " + m(d.serviceVariance) + " over plan." : ""}</p>` : ""}
    ${different ? `<p>${share(d.percent)} measured · ${share(d.plannedPercent)} planned</p>` : ""}
    ${changed ? `<p>Requests changed from ${n(old.requests)} to ${n(r.requests)}.${r.volumeAdjusted == null ? "" : " At the old prices, service for this volume would cost " + m(r.volumeAdjusted) + "."}</p>` : ""}
    ${facts([
      ["Expected net saving", money(m, d.expected)],
      ["Estimated net saving", withheld ? "Unavailable" : m(d.estimated)],
    ])}
    ${d.unitBefore != null && d.unitAfter != null && (changed || d.unitBefore !== d.unitAfter)
      ? `<p>Cost per success · ${m(d.unitBefore)} → ${m(d.unitAfter)}</p>` : ""}
  </div>`;
}

function preview(d, lead) {
  return `<details class="outcomeOwner" ${lead ? 'id="ownerPreview"' : ""}>
    <summary>Preview owner note <span aria-hidden="true">↓</span></summary>
    <p class="outcomeNote">${esc(d.note)}</p>
    <div class="inline"><button type="button" data-copy-note>Copy note</button>
      <span role="status">Nothing sent or changed.</span></div>
  </details>`;
}

function future(m, d, o) {
  const f = d.future;
  const target = o.goal === "budget" && f.target != null
    ? m(f.target) + " target" + (o.reserve ? " after reserve" : "")
    : "Largest saving";
  const expand = d.verdict === "expand";
  return `<div class="outcomeForecast">
    <h3>Next period · whole workspace</h3>
    <p><strong>${m(f.current)}</strong> at ${share(d.percent)}${expand ? ` or <strong>${m(f.bill)}</strong> at ${share(f.percent)}` : ""} · ${target}</p>
    ${expand ? `<p>${n(f.extra)} more ${f.extra === 1 ? "call" : "calls"} · ${m(f.benefit)} less than continuing at ${share(d.percent)}.</p>` : ""}
    ${expand && f.target != null && f.slowBill > f.target && o.goal === "budget"
      ? `<p>Slower adoption at ${share(f.slowPercent)} would miss the target at ${m(f.slowBill)}.</p>`
      : o.slow ? "<p>Must also hold up at slower adoption.</p>" : ""}
  </div>`;
}

function goal(o, m) {
  const budget = o.budget == null ? "" : m(o.budget).replace(/[$,]/g, "");
  return `<details id="nextGoal">
    <summary>Change next goal</summary>
    <form id="nextForm">
      <p>Preview only. The invoice and approval stay unchanged.${o.reserve ? " Reserve stays at " + m(o.reserve) + "." : ""}</p>
      <div class="inline">
        <label>Goal<select id="nextObjective">
          <option value="budget">Meet the budget</option>
          <option value="savings" ${o.goal === "savings" ? "selected" : ""}>Maximize savings</option>
        </select></label>
        <label ${o.goal === "savings" ? "hidden" : ""}>Next budget (USD)
          <input id="nextBudget" inputmode="decimal" autocomplete="off" value="${esc(budget)}" aria-describedby="nextProblem"></label>
      </div>
      <label class="outcomeSlow"><input type="checkbox" id="nextSlow" ${o.slow ? "checked" : ""}>
        Allow for slower adoption</label>
      <p id="nextProblem" role="alert"></p>
      <div class="inline"><button class="primary" id="nextApply">Preview goal</button>
        <button type="button" class="link" id="nextCancel">Cancel</button></div>
    </form>
  </details>`;
}

function rollout(c, r, d) {
  const q = d.quality, old = c.index.get(r.id);
  return `<div><h3>What changed?</h3>
    <p>${action[r.action]} · ${esc({
      measured: "Measured rollout", unknown: "No linked rollout", documented: "Reported only", ended: "Rollout ended",
    }[d.implementation])}</p>
    ${facts([
      r.action !== "clean" && old.model && ["Original model", old.model],
      r.action !== "clean" && old.candidate && ["Planned model", old.candidate],
      ["Planned share", share(d.plannedPercent)],
      ["Measured share", share(d.percent)],
      r.action !== "clean" && ["Calls switched", n(d.switched)],
      r.action !== "clean" && ["Sent back to original model", n(d.fallbacks)],
      r.action !== "route" && ["Duplicates skipped", n(d.skipped)],
      ["Eligible", n(d.eligible)],
      ["Protected in plan", n(d.protected)],
    ])}
    <h3>Did quality hold?</h3>
    <p>${esc(q.summary)}</p>
    ${q.count != null ? facts([
      ["Checks", n(q.count)],
      q.base != null && ["Passes before → after", n(q.base) + " → " + n(q.passed)],
      ["New failures", n(q.lost)],
      q.criticalCount != null && ["Critical failures", n(q.criticalCount)],
      q.gained != null && ["New passes", n(q.gained)],
      q.latency != null && ["95th percentile incl. retries (ms)", n(q.before) + " → " + n(q.latency)],
    ]) : ""}
    ${q.upperPct == null ? "" : `<p>The one-sided 95% upper bound on losing a previously passing case is ${n(q.upperPct)}%, assuming independent, representative checks with a common risk.</p>`}
    ${q.status === "pass" ? "<p>A sample can miss rare failures. Retest on fresh, comparable work before any increase.</p>" : ""}
  </div>`;
}

function evidence(c, r, d) {
  const m = c.m, t = d.bridge;
  return `<div><h3>What explains the difference?</h3>
    ${facts([
      ["Planned cost including setup", m(r.planned)],
      ...Object.entries({
        adoption: "Rollout", retries: "Retries", unexplained: "Unexplained",
        setup: "Setup difference", credits: "Credits", adjustments: "Adjustments",
      }).map(([key, label]) => t && t[key] != null && (t[key] || key === "unexplained")
        && [label, (t[key] > 0 ? "+" : "") + m(t[key])]),
      ["Billed cost", money(m, r.actual)],
      ["Billed minus plan", r.variance == null ? "Withheld" : m(r.variance)],
    ])}
    ${r.reasons.length ? `<p>${esc(r.reasons.join(" · "))}</p>` : ""}
    ${facts([
      d.serviceVariance != null && ["Service alone, billed minus plan", m(d.serviceVariance)],
      ["Service billed", money(m, r.service)],
      ["Setup billed", money(m, r.setup)],
      ["Prior cost", m(c.index.get(r.id).amount)],
      ["Prior cost minus bill", money(m, d.observed)],
      ["Old pricing at later demand", money(m, r.volumeAdjusted)],
      ["Expected saving", money(m, d.expected)],
      ["Estimated saving", money(m, d.estimated)],
      d.savingGap != null && ["Expected minus estimated", m(d.savingGap)],
    ])}
    <p>${d.estimated == null ? "The bill alone can’t establish savings from this change." :
      "The estimate holds demand fixed and counts setup once. It excludes unrelated credits and adjustments. It can’t prove what caused the difference."}</p>
  </div>`;
}

function alternatives(m, d, o) {
  const f = d.future;
  if (!f) return "";
  const p = f.previous;
  return `<div><h3>What would another period cost?</h3>
    <p>Same demand and terms across the workspace. Past setup costs don’t recur.</p>
    ${facts([
      f.target != null && ["Target after reserve", m(f.target)],
      ["Continue at " + share(d.percent), m(f.current)],
      p && ["Smaller step at " + share(p.percent), m(p.bill)],
      p && o.slow && ["Smaller step, slower rollout", m(p.slowBill)],
      f.percent !== d.percent && [
        (f.status === "unreachable" ? "Still short at " : "Expand to ") + share(f.percent), m(f.bill)],
      f.percent !== d.percent && ["New setup included", m(f.fee)],
      f.percent !== d.percent && ["Slower rollout at " + share(f.slowPercent), m(f.slowBill)],
    ])}
    ${f.percent === d.percent ? "" : "<p>Slower rollout uses three quarters of the additional share, rounded down to a whole percentage point.</p>"}
    <p>Seek fresh approval before any expansion. Stop if quality slips, protected calls change or costs exceed the estimate.</p>
  </div>`;
}

function decision(c, b, index) {
  const o = b.outcome, r = b.rows[index], d = o.records[index];
  const lead = index === o.lead;
  const subject = {route: "Model switch", clean: "Duplicate removal", both: "Duplicate removal and model switch"};
  const level = d.percent != null && d.percent === d.plannedPercent && d.verdict !== "hold"
    ? " at " + share(d.percent) : "";
  const heading = lead ? `<h2 tabindex="-1">${headline(d)}</h2>` : `<h3>${headline(d)}</h3>`;
  return `<article class="outcomeDecision">
    <div class="outcomeSpread">
      <div class="outcomeVerdict">
        <div class="outcomeScope"><bdi>${esc(r.workflow)}</bdi> · ${subject[r.action]}${level}</div>
        ${heading}${reason(d)}
      </div>
      ${preview(d, lead)}
      ${comparison(c, r, d)}
    </div>
    ${lead && o.records.length === 1 ? `<p class="outcomeWorkspace">${workspace(c.m, o)}</p>` : ""}
    ${d.future ? `<div class="outcomeNext">
      ${future(c.m, d, o)}
      ${lead ? `<div>${goal(o, c.m)}${o.changed ? '<button type="button" id="nextRestore" class="link">Restore original goal</button>' : ""}</div>` : ""}
    </div>` : ""}
    <details class="outcomeMath" ${lead ? 'id="outcomeWhy"' : ""}>
      <summary>Check the math${lead ? "" : " for " + esc(r.workflow)}</summary>
      <div>${evidence(c, r, d)}${rollout(c, r, d)}${alternatives(c.m, d, o)}</div>
    </details>
  </article>`;
}

export function html(c, b) {
  const o = b.outcome;
  if (!o.records.length) return "";
  const source = b.simulated || c.v.simulated || c.v.source === "synthetic-import" ? "Fictional invoice" : "Invoice";
  const reference = o.receipt ? "Approved plan v" + n(o.version) : "Hypothetical plan";
  const invoice = `${source} · ${dates(b.start, b.end)}`;
  const remainder = o.records.map((_, i) => i).filter(i => i !== o.lead);
  return `<div class="outcome">
    <div class="outcomeDates"><span>${invoice}</span><span>${reference} · ${dates(c.v.start, c.v.end)}</span></div>
    ${decision(c, b, o.lead)}
    ${remainder.length ? `<p class="outcomeGroup">All ${n(b.total)} selected workflows · ${variance(c.m, b.variance)}. ${workspace(c.m, o)}.</p>
      ${remainder.map(i => decision(c, b, i)).join("")}` : ""}
  </div>
  <div class="outcomePrint"><strong>${invoice}</strong><p>${reference} · ${dates(c.v.start, c.v.end)}</p>
    ${[o.lead, ...remainder].map(i => `<h3>Workflow ${n(i + 1)}</h3><p>${esc(o.records[i].note)}</p>`).join("")}
  </div>`;
}

async function copy(button, note) {
  const status = button.nextElementSibling;
  try {
    await navigator.clipboard.writeText(note.textContent);
    status.textContent = "Copied. Review before sharing.";
  } catch {
    if (!note.isConnected) return;
    const range = document.createRange();
    range.selectNodeContents(note);
    const selection = window.getSelection();
    selection.removeAllRanges();
    selection.addRange(range);
    status.textContent = "Copy the selected note manually.";
  }
}

export function bind(root, c, b, update) {
  const find = selector => root.querySelector(selector);
  const result = find(".outcome");
  if (!result) return;
  for (const button of result.querySelectorAll("[data-copy-note]"))
    button.onclick = () => copy(button, button.closest("details").querySelector(".outcomeNote"));
  result.onkeydown = event => {
    const open = event.target.closest("details[open]");
    if (event.key === "Escape" && open) {
      event.preventDefault();
      if (open.id === "nextGoal") resetEditor();
      open.open = false;
      open.querySelector("summary").focus();
    }
  };
  const form = find("#nextForm");
  if (!form) return;
  const editor = find("#nextGoal"), amount = find("#nextBudget");
  const objective = find("#nextObjective"), error = find("#nextProblem");
  const sync = () => {
    amount.parentElement.hidden = objective.value !== "budget";
    amount.removeAttribute("aria-invalid");
    error.textContent = "";
  };
  // Native toggle events may be coalesced on an immediate close and reopen.
  // Reset before closing so no abandoned amount leaks into the next edit.
  function resetEditor() {
    form.reset();
    sync();
  }
  editor.querySelector("summary").onclick = () => {
    if (editor.open) resetEditor();
  };
  amount.onfocus = () => amount.select();
  form.oninput = sync;
  find("#nextCancel").onclick = () => {
    resetEditor();
    editor.open = false;
    editor.querySelector("summary").focus();
  };
  if (find("#nextRestore")) find("#nextRestore").onclick = () => update(null);
  form.onsubmit = event => {
    event.preventDefault();
    let budget = null;
    if (objective.value === "budget") {
      const value = amount.value.trim();
      const [whole, fraction = ""] = value.split(".");
      budget = Number(whole + fraction.padEnd(6, "0"));
      if (!/^\d+(\.\d{1,6})?$/.test(value) || !Number.isSafeInteger(budget)) {
        amount.setAttribute("aria-invalid", "true");
        error.textContent = "Enter a nonnegative USD amount with up to six decimal places, without commas.";
        amount.focus();
        return;
      }
    }
    update({ budget, goal: objective.value, slow: find("#nextSlow").checked });
  };
}
