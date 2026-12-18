import { bindLine, difference, line, rollout } from "./rollout.js";
import { $, esc, modal, close, save, tab } from "/decisions/ui.js";
import {
  currency,
  watchQuote,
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
export const goalFor = v => ({goal: v.budget == null ? "savings" : "budget",
  explicit: v.budget != null, slow: false});

export function workspace(v) {
  const index = new Map(v.rows.map((r) => [r.id, r]));
  const ctx = {
    v,
    index,
    m: currency(v.currency),
    settings: defaults(v),
    pref: v.selection?.basis?.preference ?? goalFor(v),
    advice: new Map(),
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
      selection: v.selection,
      ...(op === "plan" ? {} : { strategy: ctx.strategy }),
      ...fields,
    });
  const advice = (constraints, preference, id = null) => api({
    op: "advice", snapshot: [v.fingerprint, v.current], upload: ctx.upload,
    constraints, preference, id,
  });
  ctx.getAdvice = async row => {
    const pref = ctx.pref, settings = ctx.settings;
    const result = await advice(settings, pref, row.id);
    if (pref !== ctx.pref || settings !== ctx.settings) throw Error();
    const decision = result.decisions[0];
    ctx.advice.set(row.id, decision);
    return decision;
  };
  // A change to one-record ranking must not discard an open portfolio review.
  const decisions = result => new Map(result.decisions.map(a => [a.id, a]));
  ctx.changeGoal = async (pref, valid) => {
    const seq = ++ctx.sequence;
    const answers = await advice(ctx.settings, pref);
    if (!valid() || seq !== ctx.sequence) return false;
    Object.assign(ctx, {pref, advice: decisions(answers), limited: answers.limited});
    return true;
  };
  ctx.load = async (
    settings = ctx.settings,
    strategy = ctx.strategy,
    valid = () => true,
    pref = ctx.pref,
  ) => {
    const seq = (ctx.sequence = (ctx.sequence || 0) + 1);
    const [result, answers] = await Promise.all([
      ctx.request("overview", {constraints: settings, strategy}),
      !v.simulated && !v.selection && advice(settings, pref),
    ]);
    if (seq !== ctx.sequence || !valid()) return false;
    const key = result.plans[strategy] ? strategy : "fewest";
    Object.assign(ctx, {
      pref,
      advice: answers ? decisions(answers) : new Map(),
      limited: !!answers.limited,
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
    `<p>${esc(v.currency)} · The target is your planning budget minus the reserve. Setup counts toward the target. Recorded spend stays at ${m(v.amount)}.</p>
 <form id="limits"><div class="goalInputs">${money("budget", "Planning budget", s.budget)}${money("reserve", "Reserve", s.reserve)}${money("ceiling", "Total setup limit (optional)", s.ceiling)}</div>
 <h3>Protect entire workflows</h3><p class="muted">Checked records stay unchanged. Existing protected calls always bypass routing.</p>
 <div class="protectList">${
   v.rows
     .filter((r) => r.pick || (r.assumptions && r.plans.length > 1))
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
          reset ? goalFor(v) : {...c.pref, explicit: true, goal: "budget"},
        )) &&
        btn.isConnected
      ) {
        c.preview = null;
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
function reviewItem(r, a, m) {
  return `<h3>${label(r)} · ${esc(r.owner)}</h3>
 <p class="muted">Source record · ${esc(r.id)}</p>
 <p>${n(r.protected)} protected calls stay unchanged. ${action[a.action]} · ${m(a.before)} → ${m(a.after)} service + ${m(a.fee)} setup.</p>
 <p>${n(a.skipped)} duplicates skipped · ${n(a.routed)} routed ${a.routed ? "to " + esc(r.candidate) : ""} · ${n(a.fallbacks)} fallbacks. ${n(r.outcomes)} distinct successes assumed unchanged.</p>
 ${a.skipped ? "<p>Check the business IDs before removing duplicates. A repeated request can represent a separate job.</p>" : ""}
 ${a.routed ? quality(r) : ""}`;
}

// A pending price must not race another selection or an approval.
async function reviewAction(button, run) {
  const controls = $("body").querySelectorAll("button");
  const current = () => button.isConnected && button.closest("dialog[open]");
  if (!current()) return;
  for (const b of controls) b.disabled = true;
  try {
    await run(current);
  } catch {
    if (!current()) return;
    $("problem").textContent =
      "This review is unavailable. The quote may have expired or a rule or source changed. Close this review and check the current plan.";
    $("close").focus({ preventScroll: true });
    $("problem").scrollIntoView({ block: "center" });
  } finally {
    for (const b of controls) b.disabled = false;
  }
}

function reviewMember(c, r, q, back) {
  const { m, plan: p, settings: s } = c;
  const a = q.item, other = r.pick;
  const workflow = "#opportunities?row=" + c.ref(r);
  const alternative = a.action === other.action
    ? "This also matches the lowest-cost option for this workflow alone."
    : `<strong>Separate alternative</strong> · ${recommendation(r, other)}. That could reduce the bill by ${m(other.net)} after ${m(other.fee)} setup without plan limits. ${s.ceiling != null && other.fee > s.ceiling ? "This exceeds your setup limit. " : ""}<a href="${workflow}">Explore that alternative →</a>`;
  modal(
    "Review one change",
    `<div class="kicker">Local simulation · As planned</div>
 <h3>${m(q.bill)} estimated bill · ${balance(s.budget - s.reserve - q.bill, m)}</h3>
 <p>Changing only ${label(r)} could reduce the bill by <strong>${m(a.net)} after setup</strong>. The bill would be ${m(q.bill - p.bill)} more than the combined plan of ${m(p.bill)}. All other workflows keep their recorded costs.</p>
 ${reviewItem(r, a, m)}
 <p>Approval saves only this rule on this machine. No live traffic or charges change. Pause or roll back from the workflow receipt.</p>
 <p class="muted">Quote expires ${date(q.expires)}. Rule expires ${date(q.ruleUntil)}.</p>
 <div class="inline"><button id="memberApprove" class="primary">Approve this change only</button><button id="backToPlan">Back to combined review</button></div>
 <p>${alternative}</p>`,
  );
  $("close").focus({ preventScroll: true });
  const discard = watchQuote(q);
  $("backToPlan").onclick = () => { discard(); back(); };
  $("memberApprove").onclick = (e) =>
    reviewAction(e.currentTarget, async (current) => {
      await c.request("bundle-member-approve", { id: r.id, token: q.token });
      if (current()) location.hash = workflow;
    });
}

export function decisionText(v, m) {
  const a = v.recommendation;
  if (!a || !v.selection) return "";
  const p = a.choice, s = v.selection;
  const match = s.action === p.action && s.percent === p.percent;
  const goal = a.status === "partial" ? "This record alone cannot meet the target" :
    a.goal === "budget" ? "Goal · Meet the target with the fewest affected calls" : "Goal · Lower the first bill";
  const selected = match ? "Recommended simulation" : "Manual preview";
  const alternative = match ? "" : p.percent ? ` The recommendation was ${action[p.action].toLowerCase()} at ${p.percent}%.` : " The recommendation was to keep the current setup.";
  const slow = a.slow ? " Allow for slower adoption." : "";
  const target = a.target == null ? "" : ` Target ${m(a.target)}.`;
  return `${selected} · ${action[s.action]} at ${s.percent}%. ${goal}.${target}${slow}${alternative}`;
}

function preview(c, q, commit, focus) {
  const { index, m, plan: p } = c;
  modal(
    "Review the planned changes",
    `<div class="kicker">Local simulation · ${c.v.selection ? "Single change" : strategyLabel(c)}</div>
 ${c.v.recommendation ? `<p>${decisionText(c.v,m)}</p>` : ""}
 <p>Estimated workspace bill as planned <strong>${m(p.bill)}</strong>.${c.v.recommendation?.slow ?
    ` At three quarters of the rollout, the estimate is ${m(rollout(c).bill)}. Only the planned percentage goes to review.` :
    rollout(c) ? " The 75% rollout is a risk test only." : ""}</p>
 <h3>${m(p.net)} net reduction · ${balance(p.headroom, m)}</h3><p>Includes ${m(p.fee)} setup. ${stresses[p.worstScenario]} · ${balance(p.worstHeadroom, m)}.</p>
 <p>All ${n(p.protected)} protected calls in these workflows bypass changes. Approving saves a simulation here. No provider settings, real requests or charges will change.</p>
 ${p.items
   .map((a) => {
     const r = index.get(a.id);
     return reviewItem(r, a, m) + (p.items.length > 1
       ? `<button class="link" data-member="${esc(a.id)}">Review ${label(r)} alone · ${esc(r.id)} →</button>`
       : "");
   })
   .join("")}
 <p>${p.skipped ? "Verify duplicate IDs before removal. " : ""}${p.routed ? "Retest outcomes and timing including calls sent back to the original model." : "Preserve each distinct successful outcome."}</p>
 <p class="muted">Quote expires ${date(q.expires)}. Rules expire ${date(q.ruleUntil)}. All changes succeed or fail together. Pause or roll back from the receipt.</p>
 <div class="inline"><button id="planApprove" class="primary">Approve simulation</button><button id="discard">Cancel</button></div>`,
  );
  for (const btn of $("body").querySelectorAll("[data-member]")) {
    const id = btn.dataset.member;
    if (id === focus) btn.focus();
    btn.onclick = () => reviewAction(btn, async (current) => {
      const quote = await c.request("bundle-member-preview", { id });
      if (!current()) return watchQuote(quote, false);
      const selected = p.items.find((a) => a.id === id);
      if (quote.item.action !== selected.action || quote.item.net !== selected.net)
        throw Error();
      reviewMember(c, index.get(id), quote, () => preview(c, q, commit, id));
    });
  }
  $("discard").onclick = close;
  $("planApprove").onclick = (e) => reviewAction(e.currentTarget, commit);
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
      ? `<p><strong>Simulation ${s.status === "active" ? "approved" : esc(s.status)}</strong> · v${receipt.version} · ${c.v.selection ? "Single change · " + c.v.selection.percent + "%" : esc(receipt.spec.strategy === "fewest" && receipt.spec.plan.headroom < 0 ? "Closest achievable" : names[receipt.spec.strategy])}</p>
 <small>${n(receipt.rules.length)} simulated rules · expires ${date(receipt.ruleUntil)}. Saved on this machine. No live traffic changed. No savings have been verified.</small>`
      : ""
  }
 ${s.status === "changed" ? "<p>A member rule changed. Review individual rules before trying another plan.</p>" : ""}
 ${!current && s.conflicts.length ? `<p>Pause active rules before approval. ${s.conflicts.map(link).join(", ")}</p>` : ""}
 <div class="inline">${current && !s.selected ? '<button id="restorePlan">Return to approved plan</button>' : ""}
 ${selected && s.status === "active" ? '<button id="planPause">Pause simulation</button>' : ""}
 ${selected && s.canRollback ? '<button id="planRollback">Roll back simulation</button>' : ""}
 ${!current && !s.conflicts.length && p?.items.length ? `<button id="planPreview" class="primary">${c.v.selection ? "Review this change" : "Review full plan"} <span aria-hidden="true">→</span></button>` : ""}
 ${receipt && s.selected ? '<a class="billLink" href="#archive">Check next invoice →</a>' : ""}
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
        const visible = el.isConnected && !document.querySelector("dialog[open]");
        watchQuote(q, visible);
        if (visible) preview(c, q, () => update("approve", { token: q.token }));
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
  const parts = [];
  if (a.skipped) parts.push(`Skip ${n(a.skipped)} duplicate calls`);
  if (a.routed)
    parts.push(`${a.skipped ? "send" : "Send"} ${n(a.routed)} calls to ${esc(r.candidate)}`);
  return parts.join(", then ") || "Keep the current calls";
}
function ownerCheck(row, item) {
  const checks = [];
  if (item.skipped) checks.push("verify duplicate IDs");
  if (item.routed) {
    const q = row.quality;
    checks.push(`check quality (${n(q.passed)}/${n(q.count)} passed) and fallback delays`);
  }
  return `<small>Owner ${esc(row.owner)} · ${checks.join(" and ")}</small>`;
}
function changeRows(c, test) {
  const { m, plan: p } = c;
  return [...p.items].sort((a, b) => b.net - a.net).map((a, i) => {
    const w = c.index.get(a.id);
    const e = test?.effects?.[a.id];
    const amount = (net) => net > 0 ? "−" + m(net) : net < 0 ? "+" + m(-net) : m(net);
    const slower = e && BigInt(test.reductions[a.id]);
    const delta = e && BigInt(e.billDelta);
    const note = !delta ? "Same cost" : (delta > 0n ? "+" : "−") +
      m(delta < 0n ? -delta : delta);
    const pair = (planned, slow) => e
      ? `<span class="layers"><span>${planned}</span><span>${slow}</span></span>`
      : planned;
    const wide = [a.net, slower, delta].some(x => x != null && m(x).length > 9);
    return `<button data-proof="${esc(w.id)}" class="proposalLine${wide ? " wideRow" : ""}">
      <span class="ordinal" aria-hidden="true">${String(i+1).padStart(2, "0")}</span>
      <span class="task"><b>${label(w)} <i aria-hidden="true">↗</i></b>
        <span>${pair(recommendation(w, a), e && recommendation(w, e))}</span>
        ${c.upload ? ownerCheck(w, a) : ""}
      </span>
      <span class="effect">
        <strong>${pair(amount(a.net), e && amount(slower))}</strong>
        <small>${pair(m(a.fee) + " setup included", `<span class="deltaAt">At 75% </span>${note}<span class="deltaVs"> vs. plan</span>`)}</small>
      </span>
    </button>`;
  }).join("");
}
function explanation(c, test) {
  const { m, plan: p, v, settings: s } = c;
  const target = s.budget - s.reserve;
  const slow = p.stress["Slower adoption"];
  const comparison = ([name, plan, slower]) =>
    `<tr><th scope="row">${name}</th><td data-label="As planned">${m(plan)}</td><td data-label="75% of plan">${m(slower)}</td></tr>`;
  const byWorkflow = test?.reductions
    ? [...p.items].sort((a, b) => b.net - a.net).map((item) => [
        label(c.index.get(item.id)), item.net, BigInt(test.reductions[item.id]),
      ])
    : [];
  const summary = test
    ? `<table class="rolloutMath">
 <caption>Estimated workspace bill by rollout</caption>
 <thead><tr><th scope="col">Same work</th><th scope="col">As planned</th><th scope="col">75% of plan</th></tr></thead>
 <tbody>${[
   ["Recorded bill", v.amount, v.amount],
   ["Service reduction", p.gross, BigInt(slow) + test.fee],
   ["One-time setup", p.fee, test.fee],
   ["Net reduction", p.net, slow],
   ["Estimated bill", p.bill, test.bill],
 ].map(comparison).join("")}
 <tr><th scope="row">Against ${m(target)} target${s.reserve ? " after reserve" : ""}</th>
 <td data-label="As planned">${difference(p.headroom, m)}</td>
 <td data-label="75% of plan">${difference(test.headroom, m)}</td></tr></tbody>
 ${byWorkflow.length ? `<tbody><tr class="byWork"><th colspan="3" scope="rowgroup">Net reduction by workflow after setup</th></tr>${byWorkflow.map(comparison).join("")}</tbody>` : ""}
 </table>`
    : rows({ "Recorded bill": m(v.amount), "Lower service charges": m(p.gross), "One-time setup": m(p.fee), "Reduction after setup": m(p.net), "Estimated bill": m(p.bill), "Target after reserve": m(target) });
  return `<details class="calculation"><summary>Check the math</summary>
 <p>Subtract the service reduction from the recorded bill, then add setup once.${test ? " Both estimates assume the same workload and successful outcomes. Only the planned rollout goes to review." : ""}</p>
 ${summary}
 ${slow < 0 || test && Object.values(test.reductions).some(x => BigInt(x) < 0n)
   ? "<p>A negative reduction means a higher bill.</p>" : ""}
 <p>${v.recommendation ? decisionText(v, m) : `<strong>${strategyLabel(c)}</strong> · ${why(c, c.strategy)}`} ${v.amount > target ? m(v.amount - target) + " net reduction needed to reach the target." : ""}</p>
 <h3>What could change the estimate?</h3>
 <p>Each test changes one assumption under the original contracts. None predicts the likelihood of an outcome.${test ? " For slower rollout, we take 75% of each workflow’s planned adoption and round down to a whole percentage point." : ""}</p>
 ${tab(
   ["Test", "Bill", "Against target"],
   Object.entries(p.stress).map(([k, x]) => [
     stresses[k],
     m(BigInt(v.amount) - BigInt(x)),
     balance(s.budget - s.reserve - v.amount + x, m),
   ]),
   true,
 )}
 <p>Protected calls stay unchanged. As planned, an estimated ${n(p.fallbacks)} calls return to the original model if the proposed model cannot handle them. Check quality and duplicate detection with each owner.</p>
 </details>`;
}
export function planNotice(c) {
  const { plan: p, settings: s, v, result: r } = c;
  if (v.selection)
    return p.headroom < 0 ? "This preview leaves " + c.m(-p.headroom) + " over the target." : "";
  if (r.status === "infeasible")
    return "No eligible plan reaches the target. Check the target, setup limit and protected workflows.";
  if (p.headroom < 0)
    return "This plan still leaves a gap. Compare plans to see which meet the target.";
  if (p.items.length) return "";
  if (c.upload)
    return !r.plans.largest.items.length
      ? "No eligible change reduces the bill after setup within these limits."
      : v.budget == null && s.budget - s.reserve === v.amount
        ? "No changes selected. You can compare plans without setting a budget."
        : "No changes needed to meet the target.";
  return v.budget == null && s.budget - s.reserve === v.amount
    ? "Set a target to compare the options."
    : "No changes needed. Compare plans to look for further reductions.";
}

function unchanged(c) {
  const { result: r, plan: p, index, m } = c;
  const alternative = r.plans.largest;
  const lead = [...alternative.items].sort((a, b) => b.net - a.net)[0];
  if (lead) {
    const row = index.get(lead.id);
    return `<p>Optional simulation · The largest reduction plan could lower costs by ${m(alternative.net)} after ${m(alternative.fee)} setup. Worst test · ${stresses[alternative.worstScenario]} · ${balance(alternative.worstHeadroom, m)}. No savings verified.</p>
      <p><strong>${label(row)}</strong>${alternative.items.length > 1 ? " · " + m(lead.net) + " of that reduction" : ""} · ${recommendation(row, lead)}. ${ownerCheck(row, lead)}</p>`;
  }
  if (r.included)
    return `<p>Keep ${label(index.get(r.included.id))} as is. Both models fit the allowance. Switching would add ${m(r.included.fee)} in setup without lowering the service charge.</p>`;
  const row = c.v.rows.find(w => !w.pick && w.reasons.length);
  return row ? inspect(row, m) : `<p>With no changes · ${balance(p.headroom, m)}.</p>`;
}

function inspect(row, m) {
  return `<p><button class="link" data-proof="${esc(row.id)}">Check ${label(row)} · ${m(row.amount)} →</button>
    ${row.owner ? "Owner " + esc(row.owner) + " · " : ""}${esc(row.reasons[0])}.</p>`;
}

function story(c) {
  const { m, v, plan: p, result: r, settings: s } = c;
  const test = rollout(c);
  const target = s.budget - s.reserve;
  const empty = !p.items.length;
  const issue = planNotice(c);
  const allowance = r.included && c.upload && !empty && !v.selection;
  return `<div class="decision">
    ${issue ? `<p class="warning">${issue}</p>` : ""}
    ${allowance ? `<p><button id="includedCost" class="link">${label(c.index.get(r.included.id))} · ${m(r.included.amount)} →</button>
      Both models fit the allowance. Switching would add ${m(r.included.fee)} in setup.</p>` : ""}
    ${c.upload && !empty && !v.selection ? "<p>Contract simulation · Ranked by planned reduction after setup. No savings verified.</p>" : ""}
    <section class="estimate" aria-label="Estimated outcome">
      ${empty ? "" : `<div class="picked">${changeRows(c, test)}</div>`}
      ${empty && c.upload ? unchanged(c) : test ? line(p, test, target, m) : `<h2>${m(p.bill)} <span>estimated bill</span></h2>
      <p><strong>${p.headroom === 0 ? "Matches" : m(Math.abs(p.headroom)) + (p.headroom < 0 ? " over" : " below")} the ${m(target)} target</strong>. Includes ${m(p.fee)} setup.</p>
      <p>Estimated reduction after setup <b>${m(p.net)}</b>.</p>`}
      ${test && p.worstScenario !== "Slower adoption" ? `<p><strong>Largest tested risk</strong> · ${stresses[p.worstScenario]} · ${balance(p.worstHeadroom, m)}</p>` : ""}
      <div class="takeAction">
        <div id="bundle" tabindex="-1" aria-live="polite">Checking local rules…</div>
        ${!v.selection && (!c.upload || r.plans.largest.items.length) ? '<button class="link" id="stress">Compare plans →</button>' : ""}
        ${!empty ? '<a href="#follow" class="billLink">Check the next bill →</a>' : ""}
      </div>
      <div class="auditLinks">
        ${r.included && !allowance && !v.selection ? `<button id="includedCost" class="link">Why keep ${label(c.index.get(r.included.id))} at ${m(r.included.amount)}?</button>` : ""}
        ${explanation(c, test)}
      </div>
    </section>
  </div>`;
}

function opening(c) {
  const { v, result: r, plan: p, m } = c;
  if (!p) return "What can this AI bill tell us?";
  if (r.initial?.selected && ["active", "paused"].includes(r.initial.status))
    return "Review the simulated AI bill.";
  if (!p.items.length) return "Review your AI costs.";
  if (v.simulated) return `Where can ${esc(v.workspace)} cut its AI bill?`;
  if (v.budget == null) return "What could this AI workload cost?";
  return v.amount <= v.budget ? "AI spending is within budget." : "Where can you cut AI costs?";
}

// Allocation totals arrive as decimal strings, sometimes with more precision
// than the plan's integer millionths. Keep each digit when formatting them.
export function sourceAmount(raw, currency) {
  if (raw == null) return "unavailable";
  const [whole, fraction] = raw.replace(/^-/, "").split(".");
  return (
    (raw.startsWith("-") ? "−" : "") +
    (currency === "USD" ? "$" : esc(currency) + " ") +
    esc(whole.replace(/\B(?=(\d{3})+(?!\d))/g, ",")) +
    (fraction ? "." + esc(fraction) : "")
  );
}

export function recordedEvidence(v) {
  const { statement_delta: delta, unallocated } = v.totals;
  const { days, represented } = v.coverage;
  const coverage = `${n(represented)}/${n(days)} days`;
  const notes = [
    `Source ${esc(v.source)}`,
    coverage,
    unallocated !== "0" ? sourceAmount(unallocated, v.currency) + " unassigned" : "",
  ].filter(Boolean);
  const issues = [];
  if (represented < days) issues.push("Check missing days. Their cost is unknown.");
  if (delta == null) issues.push("No statement supplied.");
  else if (delta !== "0")
    issues.push(`The statement is ${sourceAmount(delta.replace(/^-/, ""), v.currency)} ${delta.startsWith("-") ? "below" : "above"} recorded charges.`);
  return { notes, issues, coverage };
}

function recordedBill({ m, v, upload, settings, pref }) {
  const { notes, issues } = recordedEvidence(v);
  const revised = !v.simulated && pref.explicit && settings.budget !== v.budget;
  const gap = v.amount - v.budget;
  const caption = v.budget == null ? "No budget supplied"
    : issues.length ? "Budget comparison withheld"
    : !gap ? "Exactly on budget"
    : `${m(Math.abs(gap))} ${gap > 0 ? "over" : "under"} budget`;
  const kind = issues.length ? "Recorded charges" : "Recorded bill";
  const budget = revised && !issues.length ?
    (v.budget == null ? "No original budget" : "Original budget " + m(v.budget)) :
    caption + (v.budget != null ? " (" + m(v.budget) + ")" : "");
  return `<div class="recorded">
    ${upload ? `<h1>${m(v.amount)} <span>${kind}</span></h1><b>${budget}</b>`
      : `<span><b>${kind}</b> <span>${budget}</span></span><strong>${m(v.amount)}</strong>`}
    <small>${notes.join(" · ")}</small>
    ${issues.length ? `<small><b>${issues.join(" ")}</b></small>` : ""}
  </div>`;
}

function evidenceIssue(v, status) {
  if (status === "limited")
    return "There are too many combinations to compare exactly. Protect more workflows in Plan settings to narrow the search.";
  if (v.totals.statement_delta == null)
    return "Add the statement total to your source and reopen it in Data to check the charges.";
  if (v.totals.statement_delta !== "0")
    return "Reconcile the charges with the statement, then reopen the corrected source in Data.";
  if (v.coverage.represented < v.coverage.days)
    return "Check the export for missing days, then reopen the full period in Data.";
  if (v.currency !== "USD")
    return "Only USD contracts support price comparisons. You can still inspect charges in Explore.";
  if (v.rows.some((row) => row.reasons?.includes("Stale or future evidence")))
    return "Open a recent file in Data. Pricing needs a period closed and recorded within the past seven days.";
  return v.rows.length ? inspect(v.rows[0], currency(v.currency)) : "No workflow records supplied.";
}

export async function overview(c, root, refresh) {
  const { m, v, settings: s, plan: p, result: r, index } = c;
  const ledger = !v.simulated && !v.selection;
  const limits = [
    p && v.budget == null && s.budget === v.amount ? "Recorded spend is the starting target" : "",
    !ledger && s.budget !== (v.budget ?? v.amount) ? "Planning budget " + m(s.budget) : "",
    s.reserve ? m(s.reserve) + " reserved" : "",
    s.ceiling != null ? "Setup capped at " + m(s.ceiling) : "",
    s.exclude.length ? n(s.exclude.length) + " protected workflows" : "",
    !v.selection && (c.strategy !== "fewest" || r.status === "infeasible") ? strategyLabel(c) : "",
  ].filter(Boolean);
  root.className = "statement";
  root.innerHTML = `<div class="mast">
    <div class="kicker">${when(v)} · ${c.upload ? esc(v.currency) : "Closed period"}</div>
    ${c.upload ? "" : `<h1>${opening(c)}</h1>${p?.items.length ? "<p>Simulation only. No savings verified.</p>" : ""}`}
    ${recordedBill(c)}
    ${ledger ? `<div class="planningLine"><button id="editGoal" class="link">${c.pref.explicit ? "Planning budget " + m(s.budget) : "Set a planning budget"} <span aria-hidden="true">↗</span></button>${s.reserve ? " · "+m(s.reserve)+" reserved" : ""}</div>` : ""}
    ${!ledger && limits.length ? `<p>${limits.join(" · ")}</p>` : ""}
    ${s.reserve > s.budget ? '<p class="warning">Reserve exceeds the budget. Reduce the reserve or increase the budget in Plan settings.</p>' : ""}
    </div>
    ${ledger ? `<section id="work" aria-label="Workflow costs"></section><h2 class="planTitle" tabindex="-1">Budget plan at supplied limits</h2>
      <p>This comparison stays separate from your rollout above. It ${p?.items.length ? "combines only the eligible actions listed here." : "doesn’t include any changes."}</p>` : ""}
    ${ledger && limits.length ? `<p>${limits.join(" · ")}</p>`:""}
    ${v.selection ? `<h2>Single change · ${v.selection.percent}%</h2><p>${decisionText(v,m)}</p><button id="backReview" class="link">Return to all workflows</button>` : ""}
    ${p ? story(c) : `<article class="panel"><h2>${r.status === "limited" ? "Search limit reached" : "More evidence needed"}</h2>${evidenceIssue(v, r.status)}<p><a href="#archive">Compare a past approval →</a></p><div id="bundle" tabindex="-1" aria-live="polite">Checking saved decisions…</div></article>`}
    <div class="mastActions">
      ${ledger ? "" : '<button id="editGoal" class="link">Plan settings</button>'}
      ${v.simulated && v.rows.length ? '<button id="startGuide" class="link">Start walkthrough</button>' : ""}
    </div>
 <div class="row closing"><details><summary>${n(v.rows.length)} ${v.rows.length === 1 ? "record" : "records"} · ${v.totals.statement_delta === "0" ? "Statement matched" : "Check statement"}</summary>
 <p>${v.coverage.represented} of ${v.coverage.days} days covered · ${v.currency} ${v.totals.unallocated} unallocated. ${v.totals.statement_delta === "0" ? "The recorded charges add up to the statement. This does not verify savings." : "Check the statement total in Data before relying on the estimate."}</p>
 <p>${esc(v.source)} · ${v.start} to ${v.end} (end excluded, UTC) · recorded ${v.recorded}</p></details>
 ${v.rows.length ? `<a href="#opportunities?row=${c.ref(v.rows[0])}">All workflow decisions →</a>` : ""}</div>`;
  c.editBudget = () => edit(c, refresh);
  $("editGoal").onclick = c.editBudget;
  if (v.recommendation) {
    $("editGoal").textContent = "Return to edit budget";
    $("editGoal").onclick = () => c.reopen(() => root.isConnected, true).catch(() => {
      if (root.isConnected) $("editGoal").textContent = "Reopen the source to edit the budget";
    });
  }
  if (v.selection) $("backReview").onclick = e => {
    const button = e.currentTarget;
    button.disabled = true;
    c.reopen(() => button.isConnected).catch(() => { button.disabled = false; });
  };
  if (ledger) c.work(c, $("work"));
  if (p) {
    bindLine(root.querySelector(".rollout"), c);
    if (r.included && !v.selection) {
      const hint = r.included;
      const row = index.get(hint.id);
      $("includedCost").onclick = () => {
        modal("Why switching models costs more", `
          <h3>${label(row)} · ${m(hint.amount)}</h3>
          <p>For this workflow, switching from ${esc(row.model)} to ${esc(row.candidate)} would add <strong>${m(hint.fee)} in setup</strong>. The service charge would stay at ${m(hint.amount)}.</p>
          <p>The contract includes ${n(hint.pool)} units. Both the current usage (${n(hint.before)}) and the proposed usage (${n(hint.after)}) fit inside that allowance.</p>
          <button id="seeTerms" class="link">Check the contract and prices →</button>`);
        $("seeTerms").onclick = () => c.evidence(row);
      };
    }
    if ($("stress")) $("stress").onclick = () => compare(c, refresh);
  }
  for (const btn of root.querySelectorAll("[data-proof]"))
    btn.onclick = () => c.evidence(index.get(btn.dataset.proof));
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
