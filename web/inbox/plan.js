import { bindLine, line, rollout } from "./rollout.js";
import { $, esc, modal, close, save, tab } from "/decisions/ui.js";
import {
  currency,
  api,
  action,
  rows,
  quality,
  n,
  label,
  date,
  when,
} from "./common.js";

import {
  names,
  strategyLabel,
  why,
  balance,
  stresses,
  compare,
} from "./compare.js";
export { names, strategyLabel, balance };
export const defaults = (v) => ({
  budget: v.budget ?? v.amount,
  reserve: 0,
  ceiling: null,
  exclude: [],
});
export function workspace(v) {
  const index = new Map(v.rows.map((r) => [r.id, r]));
  const ctx = {
    v,
    index,
    m: currency(v.currency),
    settings: defaults(v),
    strategy: "fewest",
    follow: null,
    study: null,
  };
  ctx.request = (op, fields = {}) =>
    api({
      op,
      snapshot: [v.fingerprint, v.current],
      constraints: ctx.settings,
      upload: ctx.upload,
      ...(op === "plan" ? {} : { strategy: ctx.strategy }),
      ...fields,
    });
  ctx.load = async (
    settings = ctx.settings,
    strategy = ctx.strategy,
    valid = () => true,
  ) => {
    const seq = (ctx.sequence = (ctx.sequence || 0) + 1);
    const result = await ctx.request("overview", {
      constraints: settings,
      strategy,
    });
    if (seq !== ctx.sequence || !valid()) return false;
    const key = result.plans[strategy] ? strategy : "fewest";
    Object.assign(ctx, {
      settings,
      strategy: key,
      result,
      plan: result.plans[key],
      follow: null,
    });
    return true;
  };
  return ctx;
}
const readMoney = (input, optional = false) => {
  if (optional && !input.value) return null;
  if (!/^\d+(\.\d{1,6})?$/.test(input.value)) throw Error();
  const [u, f = ""] = input.value.split(".");
  const amount = Number(u + f.padEnd(6, "0"));
  if (!Number.isSafeInteger(amount)) throw Error();
  return amount;
};
function edit(c, refresh) {
  const { v, settings: s, m } = c;
  const money = (id, text, num) =>
    `<label>${text}<input inputmode="decimal" id="${id}" value="${
      num === null
        ? ""
        : String(num)
            .padStart(7, "0")
            .replace(/(\d{6})$/, ".$1")
            .replace(/\.?0+$/, "") || "0"
    }" autocomplete="off" maxlength="21"></label>`;
  modal(
    "Plan settings",
    `<p>${esc(v.currency)} · Set a target for the same workload. A reserve keeps part of the budget unspent. Recorded spend stays at ${m(v.amount)}.</p>
 <form id="limits"><div class="goalInputs">${money("budget", "Budget", s.budget)}${money("reserve", "Reserve", s.reserve)}${money("ceiling", "Setup limit (optional)", s.ceiling)}</div>
 <h3>Protect entire workflows</h3><p class="muted">Checked records stay unchanged. Existing protected calls always bypass routing.</p>
 <div class="protectList">${
   v.rows
     .filter((r) => r.pick)
     .map(
       (r) =>
         `<label><input type="checkbox" name="lock" value="${esc(r.id)}" ${s.exclude.includes(r.id) ? "checked" : ""}> ${label(r)} · ${esc(r.id)}</label>`,
     )
     .join("") || "No eligible changes."
 }</div>
 <p id="limitProblem" role="alert"></p>
 <div class="inline"><button class="primary" id="applyGoal">Apply changes</button><button id="resetGoal" type="button">Reset defaults</button></div></form>`,
  );
  const run = async (settings, reset = false) => {
    const btn = $("applyGoal");
    btn.disabled = true;
    try {
      if (
        (await c.load(
          settings,
          reset ? "fewest" : c.strategy,
          () => btn.isConnected && !!document.querySelector("dialog[open]"),
        )) &&
        btn.isConnected
      ) {
        close();
        refresh("editGoal");
      }
    } catch {
      if (btn.isConnected)
        $("limitProblem").textContent =
          "Unable to price these settings. Check the amounts or reload your evidence.";
    } finally {
      btn.disabled = false;
    }
  };
  $("limits").onsubmit = (e) => {
    e.preventDefault();
    try {
      const settings = {
        budget: readMoney($("budget")),
        reserve: readMoney($("reserve")),
        ceiling: readMoney($("ceiling"), true),
        exclude: new FormData(e.target).getAll("lock").sort(),
      };
      run(settings);
    } catch {
      $("limitProblem").textContent =
        "Use nonnegative amounts with up to six decimal places. Leave setup blank for no ceiling.";
    }
  };
  $("resetGoal").onclick = () => run(defaults(v), true);
}
function preview(c, q, commit) {
  const { index, m, plan: p, strategy } = c;
  modal(
    "Review the planned changes",
    `<div class="kicker">Local simulation · ${strategyLabel(c)}</div>
 <p>This review uses the plan as proposed${rollout(c) ? ", even when you inspect the 75% estimate" : ""}. Estimated bill <strong>${m(p.bill)}</strong>.</p>
 <h3>${m(p.net)} net reduction · ${balance(p.headroom, m)}</h3><p>Includes ${m(p.fee)} setup. ${stresses[p.worstScenario]} · ${balance(p.worstHeadroom, m)}.</p>
 <p>All ${n(p.protected)} protected calls bypass changes. Approving saves a simulation here. No provider settings, real requests or charges will change.</p>
 ${p.items
   .map((a) => {
     const r = index.get(a.id);
     return `<h3>${label(r)} · ${esc(r.owner)}</h3>
 <p>${n(r.protected)} protected calls stay unchanged. ${action[a.action]} · ${m(a.before)} → ${m(a.after)} service + ${m(a.fee)} setup.</p>
 <p>${n(a.skipped)} duplicates skipped · ${n(a.routed)} routed ${a.routed ? "to " + esc(r.candidate) : ""} · ${n(a.fallbacks)} fallbacks. ${n(r.outcomes)} distinct successes assumed unchanged.</p>
 ${a.skipped ? "<p>Check the business IDs before removing duplicates. A repeated request can represent a separate job.</p>" : ""}
 ${a.routed ? quality(r) : ""}`;
   })
   .join("")}
 <p>Check for mistaken duplicate removal, missed outcomes and fallback latency before any rollout.</p>
 <p class="muted">Quote expires ${date(q.expires)}. Rules expire ${date(q.ruleUntil)}. All changes succeed or fail together. Pause or roll back from the receipt.</p>
 <div class="inline"><button id="planApprove" class="primary">Approve simulation</button><button id="discard">Cancel</button></div>`,
  );
  $("discard").onclick = close;
  $("planApprove").onclick = async (e) => {
    e.target.disabled = true;
    try {
      await commit();
    } finally {
      e.target.disabled = false;
    }
  };
}
function state(c, el, s, refresh) {
  const { plan: p, index } = c;
  const current = ["active", "paused"].includes(s.status);
  const selected = current && s.selected;
  const receipt = s.receipt;
  const link = (id) =>
    `<a href="#opportunities?row=${c.ref(index.get(id))}">${label(index.get(id))}</a>`;
  el.innerHTML = `${
    receipt
      ? `<p><strong>Simulation ${s.status === "active" ? "approved" : esc(s.status)}</strong> · v${receipt.version} · ${esc(receipt.spec.strategy === "fewest" && receipt.spec.plan.headroom < 0 ? "Closest achievable" : names[receipt.spec.strategy])}</p>
 <small>${n(receipt.rules.length)} simulated rules · expires ${date(receipt.ruleUntil)}. Saved on this machine. No live traffic changed. No savings have been verified.</small>`
      : ""
  }
 ${s.status === "changed" ? "<p>A member rule changed. Review individual rules before trying another plan.</p>" : ""}
 ${!current && s.conflicts.length ? `<p>Pause active rules before approval. ${s.conflicts.map(link).join(", ")}</p>` : ""}
 <div class="inline">${current && !s.selected ? '<button id="restorePlan">Return to approved plan</button>' : ""}
 ${selected && s.status === "active" ? '<button id="planPause">Pause simulation</button>' : ""}
 ${selected && s.canRollback ? '<button id="planRollback">Roll back simulation</button>' : ""}
 ${!current && !s.conflicts.length && p?.items.length ? '<button id="planPreview" class="primary">Preview simulation</button>' : ""}
 ${receipt ? '<button id="exportPlan">Export receipt</button>' : ""}
 ${s.history.length ? '<button id="planLog" class="link">Plan history</button>' : ""}</div>`;
  const update = async (op, fields) => {
    const next = await c.request("bundle-" + op, fields);
    if (!el.isConnected) return;
    close();
    state(c, el, next, refresh);
    if (op === "rollback")
      el.insertAdjacentHTML(
        "afterbegin",
        "<p><strong>Plan rolled back.</strong> Prior rule state restored.</p>",
      );
    el.focus();
  };
  if ($("planPreview"))
    $("planPreview").onclick = async (e) => {
      const btn = e.currentTarget;
      btn.disabled = true;
      try {
        const q = await c.request("bundle-preview");
        if (el.isConnected && !document.querySelector("dialog[open]"))
          preview(c, q, () => update("approve", { token: q.token }));
      } finally {
        btn.disabled = false;
      }
    };
  if ($("exportPlan"))
    $("exportPlan").onclick = () =>
      save("shadow-plan.json", JSON.stringify(receipt, null, 2));
  if ($("planPause"))
    $("planPause").onclick = () => update("pause", { version: s.version });
  if ($("planRollback"))
    $("planRollback").onclick = () =>
      update("rollback", { version: s.version });
  if ($("restorePlan"))
    $("restorePlan").onclick = async () => {
      if (await c.load(receipt.spec.constraints, receipt.spec.strategy))
        refresh("editGoal");
    };
  if ($("planLog"))
    $("planLog").onclick = () =>
      modal(
        "Plan history",
        tab(
          ["Version", "Operation", "Time", "State"],
          s.history.map((h) => [
            h.version,
            esc(h.operation),
            date(h.at),
            esc(h.status),
          ]),
        ),
      );
}
function recommendation(r, a) {
  const switchText = `Use ${esc(r.candidate)} for ${n(a.routed)} calls`;
  return a.skipped
    ? `Skip ${n(a.skipped)} duplicate calls${a.routed ? ", then " + "use " + switchText.slice(4) : ""}`
    : switchText;
}
function explanation(c, test) {
  const { m, plan: p, v, settings: s } = c;
  const target = s.budget - s.reserve;
  const slow = p.stress["Slower adoption"];
  const comparison = ([name, plan, slower]) =>
    `<tr><th scope="row">${name}</th><td data-label="As planned">${m(plan)}</td><td data-label="75% of plan">${m(slower)}</td></tr>`;
  const byWorkflow = test?.reductions && p.items.length > 1
    ? [...p.items].sort((a, b) => b.net - a.net).map((item) => [
        label(c.index.get(item.id)), item.net, BigInt(test.reductions[item.id]),
      ])
    : [];
  const summary = test
    ? `<table class="rolloutMath">
 <caption>Estimated bill by rollout</caption>
 <thead><tr><th scope="col">Same work</th><th scope="col">As planned</th><th scope="col">75% of plan</th></tr></thead>
 <tbody>${[
   ["Recorded bill", v.amount, v.amount],
   ["Lower service charges", p.gross, BigInt(slow) + test.fee],
   ["One-time setup", p.fee, test.fee],
   ["Net reduction", p.net, slow],
   ["Estimated bill", p.bill, test.bill],
   ["Target after reserve", target, target],
 ].map(comparison).join("")}</tbody>
 ${byWorkflow.length ? `<tbody><tr class="byWork"><th colspan="3" scope="rowgroup">Net reduction by workflow</th></tr>${byWorkflow.map(comparison).join("")}</tbody>` : ""}
 </table>`
    : rows({ "Recorded bill": m(v.amount), "Lower service charges": m(p.gross), "One-time setup": m(p.fee), "Reduction after setup": m(p.net), "Estimated bill": m(p.bill), "Target after reserve": m(target) });
  return `<details class="calculation"><summary>How we calculated this</summary>
 ${summary}
 <p>${why(c, c.strategy)} We assume the same workload and successful outcomes under the original contracts.</p>
 <p>${v.amount > target ? m(v.amount - target) + " reduction needed. " : ""}${p.headroom >= 0 ? `An extra cost above ${m(p.headroom)} would put you over target.` : "The estimated bill already exceeds the target."} We test each risk separately. None is a probability.</p>
 ${test ? "<p>For slower rollout we take 75% of each workflow’s planned adoption and round down to a whole percentage point.</p>" : ""}
 ${tab(
   ["Test", "Bill", "Against target"],
   Object.entries(p.stress).map(([k, x]) => [
     stresses[k],
     m(BigInt(v.amount) - BigInt(x)),
     balance(s.budget - s.reserve - v.amount + x, m),
   ]),
   true,
 )}
 <p>Protected calls stay unchanged. An estimated ${n(p.fallbacks)} calls return to the original model if the proposed model cannot handle them. Check quality and duplicate detection with each owner.</p>
 </details>`;
}
function contribution(item, test, m) {
  const net = test?.reductions?.[item.id];
  if (net == null)
    return `<strong>${m(item.net)}<small>planned reduction</small></strong>`;
  const slow = BigInt(net);
  const reduced = slow === 0n ? "No change" :
    slow > 0n ? m(slow) + " less" : m(-slow) + " more";
  const wide = Math.max(m(item.net).length, m(slow).length) > 9;
  return `<strong class="${wide ? "longMoney" : ""}">${m(item.net)} less <span aria-hidden="true">↗</span><small>${reduced} at 75%</small></strong>`;
}
function story(c) {
  const { m, v, plan: p, result: r, settings: s, index, strategy } = c;
  const expanded = r.plans.step;
  const test = rollout(c);
  const worst = p.worstScenario;
  const target = s.budget - s.reserve;
  const required = v.amount - target;
  const title =
    v.budget == null && !p.items.length && target === v.amount
      ? "Set a target to evaluate the budget."
      : r.status === "infeasible"
        ? "No eligible plan reaches the target."
        : p.items.length
          ? p.headroom < 0
            ? "This plan still leaves a gap."
            : `${p.items.length === 1 ? "One proposed change" : p.items.length === 2 ? "Two proposed changes" : n(p.items.length) + " proposed changes"}.`
          : p.headroom >= 0
            ? "No changes needed."
            : "No improvement under this goal.";
  const risk = test && worst !== "Slower adoption"
    ? `<p><strong>Largest tested risk</strong> · ${stresses[worst]} · ${balance(p.worstHeadroom, m)}</p>`
    : "";
  return `<div class="decision">
 <div class="proposed">
 <div class="row"><div class="kicker">${strategyLabel(c)} · Simulation</div><button class="link" id="stress">Compare plans →</button></div>
 <h2>${title}</h2>
 ${r.status === "infeasible" ? `<p>${strategy === "fewest" ? "Closest achievable at these settings. " : ""}Try a different target, setup limit or protected list.</p>` : ""}
 </div>
 <section class="estimate" aria-label="Estimated outcome">
 <div class="kicker">If this period repeated</div>
 ${test ? line(p, test, target, m) : `<h2>${m(p.bill)} <span>estimated bill</span></h2>
 <p><strong>${p.headroom === 0 ? "Matches" : m(Math.abs(p.headroom)) + (p.headroom < 0 ? " over" : " below")} the ${m(target)} target</strong>. Includes ${m(p.fee)} setup.</p>
 <p>Estimated reduction after setup <b>${m(p.net)}</b>.</p>`}
 ${risk}${explanation(c, test)}
 </section>
 <div class="workflows">
 ${
   p.items.length
     ? `<div class="picked">${[...p.items]
         .sort((a, b) => b.net - a.net)
         .map((a) => {
           const w = index.get(a.id);
           return `<button data-proof="${esc(w.id)}" class="proposalLine"><span><b>${label(w)}</b><span>${recommendation(w, a)}</span><small>${esc(w.owner || "Owner unknown")} · ${m(a.fee)} setup</small></span>${contribution(a, test, m)}</button>`;
         })
         .join("")}</div>`
     : `<p>Keep the current bill unchanged. ${required > 0 ? "Try comparing other plans." : "Choose Compare plans to see any further reductions."}</p>`
 }
 ${strategy === "fewest" && expanded ? `<p class="suggestion"><b>Another option</b> · ${m(expanded.fee)} setup leaves ${m(expanded.headroom)} to spare with ${expanded.items.length === 1 ? "one change" : n(expanded.items.length) + " changes"}.</p>` : ""}
 </div>
 <div class="takeAction"><div id="bundle" tabindex="-1" aria-live="polite">Checking local rules…</div>
 ${p.items.length ? '<a href="#follow" class="billLink">Check the next bill →</a>' : ""}</div></div>`;
}
export async function overview(c, root, refresh) {
  const { m, v, settings: s, plan: p, result: r, index } = c;
  const gap = v.amount - v.budget;
  const title =
    v.budget == null
      ? m(v.amount) + " in recorded spend."
      : !gap
        ? "You spent exactly the budget."
        : `You spent ${m(Math.abs(gap))} ${gap > 0 ? "over" : "under"} budget.`;
  const limits = [
    s.budget !== v.budget ? "Plan target " + m(s.budget) : "",
    s.reserve ? m(s.reserve) + " reserved" : "",
    s.ceiling != null ? "Setup capped at " + m(s.ceiling) : "",
    s.exclude.length ? s.exclude.length + " protected workflows" : "",
  ].filter(Boolean);
  const issue =
    r.status === "limited"
      ? "There are too many combinations to compare exactly. Protect more workflows in Plan settings to narrow the search."
      : "Check for missing prices, an unsupported currency, an old file or a disputed total. Open workflow decisions to see why a change is blocked.";
  root.innerHTML = `<div class="mast"><div class="kicker">${when(v)} &nbsp; / &nbsp; Closed period</div>
 <div class="row"><h1>${title}</h1><div class="mastActions"> ${v.simulated && v.rows.length ? '<button id="startGuide" class="link">Start walkthrough</button>' : ""}<button id="editGoal">Plan settings</button></div></div>
 ${s.reserve > s.budget ? '<p class="warning">Reserve exceeds the budget. Reduce the reserve or increase the budget in Plan settings.</p>' : ""}
 <p>${v.budget == null ? (s.budget === v.amount ? "No budget supplied. Using recorded spend for comparison until you set a target." : "No original budget supplied.") : `${m(v.amount)} spent against a ${m(v.budget)} budget.`} ${limits.length ? limits.join(" · ") + "." : "The original bill stays unchanged."}</p></div>
 ${p ? story(c) : `<article class="panel"><h2>${r.status === "limited" ? "Search limit reached" : "More evidence needed"}</h2><p>${issue} <a href="#archive">Compare a past approval →</a></p><div id="bundle" tabindex="-1" aria-live="polite">Checking saved decisions…</div></article>`}
 <div class="row closing"><details><summary>${n(v.rows.length)} records · ${v.totals.statement_delta === "0" ? "Statement matched" : "Check statement"}</summary>
 <p>${v.coverage.represented} of ${v.coverage.days} days covered · ${v.currency} ${v.totals.unallocated} unallocated. ${v.totals.statement_delta === "0" ? "The recorded charges add up to the statement. This does not verify savings." : "Check the statement total in Data before relying on the estimate."}</p>
 <p>${esc(v.source)} · ${v.start} to ${v.end} (end excluded, UTC) · recorded ${v.recorded}</p></details>
 ${v.rows.length ? `<a href="#opportunities?row=${c.ref(v.rows[0])}">All workflow decisions →</a>` : ""}</div>`;
  $("editGoal").onclick = () => edit(c, refresh);
  if (p) {
    bindLine(root.querySelector(".rollout"), c);
    $("stress").onclick = () => compare(c, refresh);
    for (const btn of root.querySelectorAll("[data-proof]"))
      btn.onclick = () => c.evidence(index.get(btn.dataset.proof));
  }
  const el = $("bundle");
  try {
    const st = r.initial || (await c.request("bundle-state"));
    delete r.initial;
    if (el.isConnected) state(c, el, st, refresh);
  } catch {
    if (el.isConnected)
      el.textContent =
        "Saved decisions unavailable. Reopen the source in Data to check for conflicts before approving.";
  }
}
