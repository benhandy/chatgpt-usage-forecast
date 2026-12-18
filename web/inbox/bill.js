import { html, bind } from "./outcome.js";
import { strategyLabel } from "./compare.js";
import { esc, save } from "/decisions/ui.js";
import { date, action, rows, n, period } from "./common.js";

const scenarios = {
  matched: "Same demand",
  demand: "Lower demand",
  owner: "Owner changed",
  disputed: "Disputed line",
  stale: "Stale evidence",
  upload: "Local file",
};

export const variance = (x, m) =>
  x == null
    ? "Comparison withheld"
    : x === 0
      ? "On plan"
      : m(Math.abs(x)) + (x > 0 ? " over plan" : " under plan");

// The server withholds the difference for the whole selection if any line
// fails a check. Never infer it from the two displayed totals.
const recovery = {
  "Different or missing approval receipt":"Use the invoice linked to this saved decision.",
  "Different service window lengths":"Compare complete periods of equal duration or two full billing months.",
  "Setup line missing":"Supply the setup amount, including an explicit zero if none was paid.",
  "Stale follow-up evidence":
    "The invoice period ended more than seven days before this check. Use a more recent pair of periods.",
  "Owner changed":
    "The owner changed. Confirm who owns the work and compare periods with the same owner.",
  "Service line differs from recorded charge":
    "Resolve the disputed line before comparing totals.",
  "Later statement is missing or disputed":
    "Match the later charges to a complete statement, then reload the invoice.",
  "Original statement is missing or disputed":
    "Match the original charges to a complete statement, then reload the source.",
  "Workflow missing":
    "The invoice is missing this workflow. Include it in the next file.",
  "Workflow scope or attribution changed":
    "The workflow or its assignment changed. Check the account, team, model and project.",
  "Different action documented":
    "A different change was reported. Compare the invoice with the corresponding plan.",
  "Service line missing":
    "Add the missing service charge before comparing totals.",
  "Shared account in later window":
    "The later account covers several records. Separate the charges by workflow.",
  "Partial service window":
    "Only part of the period is covered. Check the dates and include the full period.",
  "Demand or successful outcomes changed or unavailable":
    "Request counts or successful outcomes differ or are missing. Compare periods with the same workload and results.",
};

function explanation(reason, r, c) {
  const { m, index } = c;
  const old = index.get(r.id);
  if (reason === "Service line differs from recorded charge") {
    return `The invoice shows ${m(r.service)} for service, ${m(Math.abs(r.residual))} ${r.residual > 0 ? "above" : "below"} the usage record. ${recovery[reason]}`;
  }
  if (
    reason === "Demand or successful outcomes changed or unavailable" &&
    r.volumeAdjusted != null &&
    r.requests !== old.requests
  ) {
    return `Requests changed from ${n(old.requests)} to ${n(r.requests)}. At the original prices, that workload would cost ${m(r.volumeAdjusted)}${r.volumeAdjusted === r.service ? ", matching the invoiced service charge" : " in service charges"}. Compare similar workloads before judging the plan.`;
  }
  return recovery[reason] || esc(reason);
}

export function invoiceIssue(c, b) {
  const first = b.rows.find((r) => r.reasons.length);
  return first
    ? `${esc(first.workflow)} · ${explanation(first.reasons[0], first, c)}`
    : "";
}

function workflow(c, r) {
  const old = c.index.get(r.id),
    m = c.m;
  return `<section class="billWorkflow">
    <div class="row"><h3>${esc(r.workflow)}</h3><strong>${variance(r.variance, m)}</strong></div>
    <p>${action[r.action]} · ${esc(r.owner)}</p>
    <p>${m(r.planned)} planned including ${m(r.plannedFee)} setup · ${r.actual == null ? "Bill unavailable" : m(r.actual) + " billed"}</p>
    ${r.reasons.length ? `<p class="billIssue">${esc(r.reasons.join(" · "))}</p>` : ""}
    <details><summary>Evidence for ${esc(r.workflow)}</summary>
    ${r.reasons.length ? `<p>${r.reasons.map((reason) => explanation(reason, r, c)).join(" ")}</p>` : ""}
    ${rows({
      "Requests, prior → later": n(old.requests) + " → " + n(r.requests),
      "Successes, prior → later": n(old.outcomes) + " → " + n(r.outcomes),
      "Original service": m(old.amount),
      "Service at original prices for later demand": m(r.volumeAdjusted),
      "Planned service before setup": m(r.planned - r.plannedFee),
      "Invoiced service": m(r.service),
      "Billed setup": m(r.setup),
      Credits: m(r.credit),
      Adjustments: m(r.adjustment),
      "Later service billed minus usage record": m(r.residual),
    })}
    <p>A dash means unavailable. ${r.implementation === "documented" ? "The operator reported this change. Execution is unverified." : "No matching implementation evidence."}</p></details>
    ${c.archive ? "" : `<a href="#owners?row=${esc(c.ref(old))}&amp;scope=selected">Review ${esc(r.owner)} →</a>`}
  </section>`;
}

function charges(b, fee, m) {
  const lines = [
    ["Service", m(b.planned - fee), m(b.service)],
    ["Setup", m(fee), m(b.setup)],
    ["Credits", "None planned", m(b.credit)],
    ["Adjustments", "None planned", m(b.adjustment)],
  ];
  const longAmounts = [...lines.flat(), m(b.planned), m(b.actual)].some(
    (x) => /^[−$]/.test(x) && x.length > 9,
  );
  return `<table class="billCharges${longAmounts ? " longAmounts" : ""}">
    <caption>Selected workflows only</caption>
    <thead><tr><th scope="col">Charge</th><th scope="col">Expected</th><th scope="col">Billed</th></tr></thead>
    <tbody>${lines.map(([name, planned, billed]) => `<tr><th scope="row">${name}</th><td>${planned}</td><td>${billed}</td></tr>`).join("")}</tbody>
    <tfoot><tr><th scope="row">Total</th><td>${m(b.planned)}</td><td>${m(b.actual)}</td></tr></tfoot>
  </table>`;
}

function report(c, b) {
  const { v, plan, m } = c;
  const original = b.rows.reduce((sum, r) => sum + c.index.get(r.id).amount, 0);
  const other = v.amount - original;
  return `${html(c, b)}
    <details id="invoiceProof"><summary>Invoice lines and coverage</summary>
    <div class="billDetail">
      ${charges(b, plan.fee, m)}
      <p class="muted">${n(b.matched)} of ${n(b.total)} comparable · ${n(b.excluded)} other records outside this decision · A dash means unavailable.</p>
    </div>
    <div class="billContext">
      <h3>${period(v.start, v.end)} · Whole workspace</h3>
      <p>${m(v.amount)} recorded · ${m(plan.bill)} with the plan, including setup. The estimate includes ${m(other)} outside the selected workflows.</p>
      <details><summary>How the totals fit together</summary>
        ${rows({
          "Original service for selected workflows": m(original),
          "Estimated reduction before setup": m(plan.gross),
          "Planned setup": m(plan.fee),
          "Estimated reduction after setup": m(plan.net),
          "Expected cost for selected workflows": m(b.planned),
          "Unchanged workspace costs": m(other),
          "Workspace estimate": m(plan.bill),
        })}
        <p>The plan reuses original demand. The comparison table covers selected workflows. The whole bill requires matching charges for every workspace record. It includes invoiced service, setup, credits and adjustments. We show a difference from plan only if all selected records are comparable.</p>
      </details>
    </div>
    <h2>By workflow</h2>
    <div class="billGrid">${b.rows.map((r) => workflow(c, r)).join("")}</div>
    <div class="billTools">
      <details><summary>Invoice totals and coverage</summary>
        ${rows({
          Invoice: scenarios[b.scenario],
          "Service billed minus later usage records": m(b.residual),
          "Other records excluded": n(b.excluded),
          "Duplicate lines ignored": n(b.duplicates),
          "Service dates (UTC, end excluded)": b.start + " to " + b.end,
          Recorded: b.recorded,
          Revision: n(b.revision),
          "Compared on": b.asOf,
        })}
        <p>A dash means unavailable. The service check compares invoice lines with usage records for the same dates. It excludes setup, credits and adjustments.</p>
      </details>
    </div></details>
    <button id="billExport" class="link">Save comparison JSON ↓</button>`;
}

export function bill(c, root) {
  const { v, plan, strategy, settings } = c;
  root.classList.add("invoice");
  root.innerHTML = `<div class="row billOrigin">
      <div class="kicker">${esc(v.workspace)} · ${v.simulated ? "Demo data" : v.source === "synthetic-import" ? "Synthetic example" : "Local import"}</div>

    </div>
    <div class="row billTop">
      <h1>Check the next bill</h1>
      <a href="#opportunities">Return to plan →</a>
      ${
        v.simulated && plan?.items.length
          ? `<label>Invoice scenario <select id="billScenario">
        <option value="" disabled>Choose a scenario</option>
        <option value="upload" disabled hidden>Local file</option>
        ${Object.entries(scenarios)
          .filter(([k]) => k !== "upload")
          .map(([k, name]) => `<option value="${k}">${name}</option>`)
          .join("")}</select></label>`
          : ""
      }
    </div>
    ${c.archive ? `<p class="billOriginal"><strong>Read-only · approval v${c.archive.version} · ${date(c.archive.at)}</strong><br>${c.archive.policy==="legacy-v1"?"Legacy screening allowed some newly failed cases. ":""}${c.archive.selection ? c.archive.selection.percent+"% rollout. ":""}The saved estimate stays fixed. Only a linked rollout can support a savings estimate.</p>` : ""}`;
  if (!plan?.items.length) {
    root.insertAdjacentHTML(
      "beforeend",
      "<p>There are no selected changes to compare. Return to the plan and choose at least one workflow.</p>",
    );
    return;
  }
  root.insertAdjacentHTML(
    "beforeend",
    `
    ${!c.archive && c.result.rollouts?.[strategy] ? "<p>This checks the selected workflows against the plan as proposed. Inspecting 75% rollout leaves that comparison unchanged.</p>" : ""}
    <div id="billProgress" role="status"></div>
    <p id="billError" role="alert"></p>
    <div id="billResult"></div>
    <div class="billTools">
      <details id="billUpload" ${v.simulated ? "" : "open"}>
        <summary>Choose a next invoice</summary>
        <p>Choose follow-1 (charges) or follow-2 (charges and outcomes) JSON for the period starting ${esc(v.end)} UTC. Match the original workspace, source and ${esc(v.currency)} currency. Use a later revision. ${v.simulated ? "Use fictional data only." : ""} Omit names, secrets and conversation text. Validation runs locally.</p>
        <label>Follow-up file <input type="file" id="billFile" accept=".json,application/json"></label>
        <div id="billPreview"></div>
        ${c.archive && !v.simulated ? `<details id="billHelp"><summary>How do I add rollout evidence?</summary>
          <p>Keep the invoice lines and usage records. Add the deployment reference, measured counts and fresh paired checks for each changed workflow. Replace the placeholders before importing. No quality checks yet? Leave evaluation null. Keep this receipt link private.</p>
          <button class="link" id="billTemplate">Save private follow-2 template ↓</button></details>` : ""}
      </details>
      <button id="billReset">Reset comparison</button>
    </div>`,
  );
  const el = (id) => root.querySelector("#bill" + id);
  const result = el("Result"),
    select = el("Scenario"),
    preview = el("Preview"),
    error = el("Error"),
    progress = el("Progress");
  if (el("Template")) el("Template").onclick = () => {
    const selected = plan.items.map((r, i) => ({row:"replace-row-" + (i + 1), action:r.action}));
    const template = {
      schema:"follow-2", receipt:c.archive.digest, simulated:v.source === "synthetic-import",
      evidence:null, lines:[],
      implemented:selected.map(r => ({...r, reference:null})),
      observations:selected.map(r => ({
        ...r, started:null, active:null, baseline:null, candidate:r.action === "clean" ? "" : null,
        eligible:null, percent:null, switched:null, skipped:null, returns:null,
        protectedTouched:null, lostTasks:null, termsConfirmed:null,
        remainingCovered:null, extraFee:null, evaluation:null,
      })),
    };
    save("private-follow-2-template.json", JSON.stringify(template, null, 2));
  };
  let generation = 0, pending;
  function discard(key = pending) {
    if (!key) return;
    if (key === pending) pending = null;
    c.request("follow", {scenario:"upload", discard:key}).catch(() => {});
  }
  c.closeInvoice = () => discard();
  el("Upload").ontoggle = () => {
    if (!el("Upload").open && el("Dismiss") && !el("Dismiss").disabled)
      el("Dismiss").click();
  };
  const valid = (id) =>
    id === generation &&
    result.isConnected &&
    plan === c.plan &&
    strategy === c.strategy &&
    settings === c.settings;
  function sync() {
    if (select) select.value = c.follow?.scenario || "";
  }
  function focusDecision() {
    const title = result.querySelector("h2");
    if (!title) return;
    title.focus({preventScroll:true});
    window.scrollTo(0, 0);
  }
  async function reprice(next) {
    discard();
    const id = ++generation;
    preview.replaceChildren();
    error.textContent = "";
    progress.textContent = "Checking the next period…";
    try {
      const raw = await c.file.text();
      if (!valid(id)) return;
      const updated = await c.request("follow", {scenario:"upload", raw, next});
      if (!valid(id)) return;
      c.next = next;
      const math = result.querySelector("#outcomeWhy")?.open;
      render(updated);
      const proof = result.querySelector("#outcomeWhy");
      if (math && proof) proof.open = true;
      focusDecision();
    } catch {
      if (!valid(id)) return;
      progress.textContent = "";
      error.textContent = "Could not verify this goal. Your earlier result is unchanged. Check the saved decision.";
      error.scrollIntoView({block:"nearest"});
    }
  }
  function render(b) {
    preview.replaceChildren();
    error.textContent = "";
    c.follow = b;
    root.classList.toggle("hasOutcome", !!b);
    el("Reset").hidden = !b;
    el("Upload").querySelector("summary").textContent = b ? "Compare another invoice" : "Choose a next invoice";
    sync();
    result.innerHTML = b
      ? report(c, b)
      : `<p>${v.simulated ? "Select a scenario or upload a local invoice" : "Upload a local invoice"} to compare the ${period(v.start, v.end)} plan with the next bill.</p>`;
    progress.textContent = "";
    if (!b) return;
    bind(result, c, b, reprice);
    const form = result.querySelector("#nextForm");
    const cancelNext = () => {
      if (progress.textContent === "Checking the next period…") {
        generation++;
        progress.textContent = "";
      }
    };
    form?.addEventListener("input", cancelNext);
    form?.addEventListener("reset", cancelNext);
    el("Export").onclick = () => {
        if (!valid(generation) || c.follow !== b) return;
        save(
          "bill-comparison.json",
          JSON.stringify(
            v.simulated ? {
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
            } : {
              schema:"comparison-2", scale:1_000_000, start:v.start, end:v.end,
              comparison:{...b, rows:b.rows.map(({id, workflow, owner, ...row}, i) =>
                ({...row, record:i+1}))},
            },
            null,
            2,
          ),
        );
      };
  }

  async function load(scenario, file, restore) {
    discard();
    const id = ++generation;
    preview.replaceChildren();
    progress.textContent = file
      ? "Checking the local invoice…"
      : "Checking the next bill…";
    error.textContent = "";
    (file ? preview : result).before(error);
    try {
      const payload = { scenario };
      if (file) {
        if (!file.size || file.size > 16_000_000) throw Error();
        payload.raw = new TextDecoder("utf-8", { fatal: true }).decode(
          await file.arrayBuffer(),
        );
        if (!valid(id)) return;
      }
      if (restore) payload.next = restore.next;
      else if (file && c.archive && c.upload) payload.preview = true;
      const b = await c.request("follow", payload);
      if (!valid(id)) return discard(b.reviewHandle || null);
      pending = b.reviewHandle;
      if (restore) {
        c.file = file;
        c.next = restore.next;
        render(b);
        el("Upload").open = false;
        for (const key of restore.disclosed || []) {
          const node = result.querySelector("#" + key);
          if (node) node.open = true;
        }
        window.scrollTo(0, restore.scroll || 0);
        return;
      }
      if (!file) {
        render(b);
        return;
      }
      sync();
      el("File").value = "";
      progress.textContent = "File checked. Preview ready.";
      const risk = b.outcome.records[b.outcome.lead];
      const safety = risk?.quality.status === "critical"
        ? `<p><strong>${esc(b.rows[b.outcome.lead].workflow)} · ${esc(risk.quality.summary)}</strong> ${esc(risk.reason)}</p>`
        : "";
      preview.innerHTML = `<div class="panel"><h2>Invoice preview</h2>
        ${safety}
        <p>${b.simulated ? "Fictional · " : ""}${period(b.start, b.end)} · ${b.matched} of ${b.total} selected workflows comparable · ${b.actual == null ? "Billed total unavailable" : c.m(b.actual) + " billed"}</p>
        <p>${invoiceIssue(c, b)}</p>
        <p>${b.rows.slice(0,3).map(r=>esc(r.workflow)).join(" · ")} · ${esc(strategyLabel(c))} · ${c.archive ? "Saved simulation v"+c.archive.version : "Hypothetical only"}</p>
        <div class="inline"><button class="primary" id="billApply">Use comparison</button>
        <button id="billDismiss">Discard</button></div></div>`;
      if (el("Upload").open) {
        const heading = preview.querySelector("h2");
        heading.tabIndex = -1;
        heading.focus();
      }
      el("Apply").onclick = async () => {
        if (!valid(id) || el("Apply")?.disabled) return;
        el("Apply").disabled = el("Dismiss").disabled = el("File").disabled = el("Reset").disabled = true;
        result.inert = true;
        try {
          const verified = b.reviewHandle
            ? await c.request("follow", {scenario, accept:b.reviewHandle})
            : c.archive && !v.simulated ? await c.request("follow", payload) : b;
          if (!valid(id)) return;
          result.inert = false;
          el("File").disabled = el("Reset").disabled = false;
          pending = null;
          c.file = file;
          c.next = null;
          render(verified);
          el("Upload").open = false;
          focusDecision();
        } catch {
          if (!valid(id)) return;
          result.inert = false;
          el("File").disabled = el("Reset").disabled = false;
          discard();
          preview.replaceChildren();
          progress.textContent = "";
          error.textContent = "Could not recheck this approval. Reopen the saved decision and latest invoice.";
          el("File").focus();
        }
      };
      el("Dismiss").onclick = () => {
        generation++;
        discard();
        preview.replaceChildren();
        progress.textContent = "Preview discarded.";
        el("File").focus();
      };
    } catch {
      if (!valid(id)) return;
      el("File").value = "";
      sync();
      progress.textContent = "";
      error.textContent = file
        ? "File rejected. Comparison unchanged. Use valid follow-1 or follow-2 JSON up to 16 MB. Check the workspace, source, currency, service dates and revision, then choose the corrected file."
        : "Could not check this invoice. Comparison unchanged. Try another scenario or reopen the original data if your session expired.";
      if (file && el("Upload").open) error.scrollIntoView({ block: "nearest" });
    }
  }
  el("Reset").onclick = () => {
    generation++;
    discard();
    c.file = c.next = null;
    render(null);
    if (!select) el("Upload").open = true;
    (select || el("File")).focus();
  };
  el("File").onchange = (e) => {
    const file = e.target.files[0];
    if (file) load("upload", file);
  };
  if (select) select.onchange = () => load(select.value);
  if (v.simulated && !c.follow) return load("matched");
  render(c.follow);
  if (c.pendingBill) {
    const file = c.pendingBill, restore = c.restoreInvoice;
    c.pendingBill = c.restoreInvoice = null;
    return load("upload", file, restore);
  }
}
