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

export const names = {
  fewest: "Fewest changes",
  largest: "Largest reduction",
  downside: "Downside protection",
  alternative: "Next best fit",
};
export const strategyLabel = (c, k = c.strategy) =>
  c.result.status === "infeasible" && k === "fewest"
    ? "Closest achievable"
    : names[k];
const meaning = {
  fewest:
    "Minimize changed workflows, then setup cost. Higher net benefit breaks a tie.",
  largest: "Maximize the modeled reduction after fees within your limits.",
  downside:
    "Minimize the largest shortfall across the baseline and four stresses. Prefer fewer changes, then lower fees.",
  alternative:
    "The next qualifying combination by number of changes, setup cost and net reduction.",
};
export const balance = (x, m) =>
  m(Math.abs(x)) + (x < 0 ? " short" : " headroom");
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
    `<p>${esc(v.currency)} · Adjust this replay only. Recorded spend stays at ${m(v.amount)}.</p>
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
        refresh();
      }
    } catch {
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
function comparison(c) {
  const { m, plan: p, settings: s, v } = c;
  const goal = s.budget - s.reserve;
  const worst = v.amount - Math.min(...Object.values(p.stress));
  const peak = Math.max(v.amount, worst, goal, 1);
  const data = [
    ["Recorded", v.amount],
    ["With plan", p.bill],
    [p.worstScenario, worst],
  ];
  return `<div class="plot">
 ${data
   .map(
     (
       [title, x],
       i,
     ) => `<div><div class="row"><span>${title}</span><strong>${m(x)}</strong></div>
 <svg height="17" width="100%" aria-hidden="true"><rect width="100%" height="11" y="3" rx="2" fill="#eeeDE8"/><rect width="${(100 * x) / peak}%" y="3" height="11" rx="2" fill="${["#92928d", "#161616", "#b8b7ae"][i]}"/>
 ${goal >= 0 ? `<line x1="${(100 * goal) / peak}%" x2="${(100 * goal) / peak}%" y1="0" y2="17" stroke="#161616" stroke-width="3"/>` : ""}</svg></div>`,
   )
   .join("")}
 <small>${goal >= 0 ? "│ Spending target " + m(goal) : "Reserve exceeds the budget"}${s.reserve ? " · " + m(s.reserve) + " reserved" : ""}</small></div>`;
}
function stress(c) {
  const { m, v, settings: s, plan: p, result: r } = c;
  const desc = [
    "75% of planned adoption",
    "Activation delayed two days",
    "Fallback rate +10 points, capped at 100%",
    "Twice the setup cost",
  ];
  modal(
    "What could break this plan?",
    `<p>${c.result.status === "infeasible" && c.strategy === "fewest" ? "No fit. Showing the largest available reduction." : meaning[c.strategy]}</p>
 ${tab(
   ["One change at a time", "Net benefit", "After reserve"],
   Object.entries(p.stress).map(([k, x], i) => [
     esc(k) + "<br><small>" + desc[i] + "</small>",
     m(x),
     balance(s.budget - s.reserve - v.amount + x, m),
   ]),
 )}
 <p>${p.headroom >= 0 ? "More than " + m(p.headroom) + " of extra cost would put the plan over target." : "The central estimate already misses the target."} These scenarios have no assigned probabilities.</p>
 <h3>Search results</h3><p>${n(r.fits)} of ${n(r.feasible)} allowed combinations reach the goal. ${n(r.combinations)} combinations before the setup cap. Blocked charges stay in the total.</p>
 ${tab(
   ["Strategy", "Changes", "Setup", "Net", "Worst gap"],
   Object.entries(names)
     .filter(([k]) => r.plans[k])
     .map(([k, title]) => {
       const a = r.plans[k];
       return [
         strategyLabel(c, k),
         n(a.items.length),
         m(a.fee),
         m(a.net),
         m(Math.max(0, -a.worstHeadroom)),
       ];
     }),
 )}
 <p class="muted">A smaller gap under stress can require more changes and higher fees. Plans can coincide.</p>`,
  );
}
function preview(c, q, commit) {
  const { index, m, plan: p, strategy } = c;
  modal(
    "Preview impact",
    `<div class="kicker">Local simulation · ${strategyLabel(c)}</div>
 <h3>${m(p.net)} net reduction · ${balance(p.headroom, m)}</h3><p>Includes ${m(p.fee)} setup. ${esc(p.worstScenario)}${p.worstScenario === "Slower adoption" ? " (75% of planned rollout)" : ""} leaves ${balance(p.worstHeadroom, m)}.</p>
 <p>All ${n(p.protected)} protected calls bypass changes. Shadow approval has no effect on real traffic, spending or provider settings.</p>
 ${p.items
   .map((a) => {
     const r = index.get(a.id);
     return `<h3>${label(r)} · ${esc(r.owner)}</h3>
 <p>${action[a.action]} · ${m(a.before)} → ${m(a.after)} service + ${m(a.fee)} setup.</p>
 <p>${n(a.skipped)} duplicates skipped · ${n(a.routed)} routed ${a.routed ? "to " + esc(r.candidate) : ""} · ${n(a.fallbacks)} fallbacks. ${n(r.outcomes)} distinct successes assumed unchanged.</p>
 ${a.routed ? quality(r) : ""}`;
   })
   .join("")}
 <p>Check for mistaken duplicate removal, missed outcomes and fallback latency before any rollout.</p>
 <p class="muted">Quote expires ${date(q.expires)}. Rules expire ${date(q.ruleUntil)}. All changes succeed or fail together. Pause or roll back from the receipt.</p>
 <div class="inline"><button id="planApprove" class="primary">Approve shadow plan</button><button id="discard">Cancel</button></div>`,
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
      ? `<p><strong>Shadow ${esc(s.status)}</strong> · v${receipt.version} · ${esc(receipt.spec.strategy === "fewest" && receipt.spec.plan.headroom < 0 ? "Closest achievable" : names[receipt.spec.strategy])}</p>
 <small>${n(receipt.rules.length)} simulated rules · expires ${date(receipt.ruleUntil)}. No production effect.</small>`
      : ""
  }
 ${s.status === "changed" ? "<p>A member rule changed. Review individual rules before trying another plan.</p>" : ""}
 ${!current && s.conflicts.length ? `<p>Pause active rules before approval. ${s.conflicts.map(link).join(", ")}</p>` : ""}
 <div class="inline">${current && !s.selected ? '<button id="restorePlan">Return to approved plan</button>' : ""}
 ${selected && s.status === "active" ? '<button id="planPause">Pause plan</button>' : ""}
 ${selected && s.canRollback ? '<button id="planRollback">Roll back plan</button>' : ""}
 ${!current && !s.conflicts.length && p?.items.length ? '<button id="planPreview" class="primary">Preview impact</button>' : ""}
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
        refresh();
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
export async function overview(c, root, refresh) {
  const { m, v, settings: s, plan: p, result: r, strategy, index } = c;
  const gap = v.amount - s.budget;
  const title =
    v.budget == null && s.budget === v.amount
      ? "Recorded " + m(v.amount)
      : gap === 0
        ? "Exactly on budget."
        : m(Math.abs(gap)) + (gap > 0 ? " over" : " under") + " budget.";
  const alt = r.plans.alternative;
  root.innerHTML = `<div class="kicker">${when(v)} · Closed period</div>
 <div class="row headline"><h1>${title}</h1><button id="editGoal">Plan settings</button></div>
 <p class="lede">${m(v.amount)} recorded · ${v.budget === null && s.budget === v.amount ? "No source budget. Using spend as the target." : m(s.budget) + " budget"}${s.reserve ? " · " + m(s.reserve) + " reserve" : ""}${s.ceiling != null ? " · setup capped at " + m(s.ceiling) : ""}${s.exclude.length ? " · " + s.exclude.length + " protected workflows" : ""}</p>
 ${
   p
     ? `<div class="strategy" role="group" aria-label="Compare strategies">${Object.entries(
         names,
       )
         .filter(([k]) => r.plans[k])
         .map(
           ([k, t]) =>
             `<button id="${k}" aria-pressed="${k === strategy}">${strategyLabel(c, k)}</button>`,
         )
         .join("")}</div>
 <div class="planGrid"><div><div class="kicker">If this period repeated</div>
 <h2>${r.status === "infeasible" ? "No eligible plan reaches the target." : p.items.length ? balance(p.headroom, m) + "." : p.headroom < 0 ? "No tested change improves the downside." : "No changes needed."}</h2>
 <p>${r.status === "infeasible" || (!p.items.length && p.headroom < 0) ? balance(p.headroom, m) + " with this selection. " : ""}${r.status === "infeasible" && strategy === "fewest" ? "Showing the largest available reduction after fees." : meaning[strategy]}</p>
 ${comparison(c)}
 <p><b>${p.worstHeadroom < 0 ? "At risk" : "Within tested scenarios"}</b> · ${esc(p.worstScenario)}${p.worstScenario === "Slower adoption" ? " (75% of planned rollout)" : ""} leaves ${balance(p.worstHeadroom, m)}.</p>
 <button id="stress" class="link">Compare plans & risks →</button></div>
 <article class="panel proposal">
 <div class="kicker">${p.items.length} workflow${p.items.length === 1 ? "" : "s"} · ${m(p.fee)} setup included</div>
 <h2>${m(p.net)} net reduction</h2>
 <div class="picked">${[...p.items]
   .sort((a, b) => b.net - a.net)
   .map(
     (a) =>
       `<button data-proof="${esc(a.id)}" class="choice"><span>${label(index.get(a.id))}<small>${action[a.action]}</small></span><b>${m(a.net)}</b><i>↗</i></button>`,
   )
   .join("")}</div>
 ${p.items.length ? `<p class="muted">${n(p.protected)} protected calls · ${n(p.fallbacks)} fallbacks · service outcomes assumed unchanged</p>` : "<p>Keep recorded spend unchanged.</p>"}
 <div id="bundle" tabindex="-1" aria-live="polite">Checking shadow rules…</div>
 ${p.items.length ? '<a href="#follow" class="billLink">Check the next bill →</a>' : ""}
 </article></div>
 ${strategy === "fewest" && alt ? `<p class="why">${n(r.fits)} of ${n(r.feasible)} allowed combinations fit. The next best fit leaves ${m(alt.headroom)} headroom for ${m(alt.fee)} in setup.</p>` : ""}`
     : `<article class="panel"><h2>${r.status === "limited" ? "Search bound reached" : "More evidence needed"}</h2><p>${r.status === "limited" ? "Narrow the eligible workflows. No optimality claim is possible." : "Check statement totals, source freshness, currency and contract coverage before modeling changes."} <a href="#archive">Compare a past approval →</a></p></article>`
 }
 <div class="row closing"><div><b>${n(v.rows.length)} records · ${v.currency} ${v.totals.unallocated} unallocated</b><br><small>${v.coverage.represented}/${v.coverage.days} days · recorded ${v.recorded.slice(0, 10)} · ${v.totals.statement_delta === "0" ? "Statement matched" : "Statement missing or disputed"}</small></div>
 <a href="#opportunities?row=${c.ref(v.rows[0])}">All workflow decisions →</a></div>`;
  $("editGoal").onclick = () => edit(c, refresh);
  if (p) {
    $("stress").onclick = () => stress(c);
    for (const btn of root.querySelectorAll("[data-proof]"))
      btn.onclick = () => c.evidence(index.get(btn.dataset.proof));
    for (const btn of root.querySelectorAll(".strategy button"))
      btn.onclick = () => {
        if (c.strategy === btn.id) return;
        c.sequence++;
        c.strategy = btn.id;
        c.plan = r.plans[btn.id];
        c.follow = null;
        refresh(btn.id);
      };
    const el = $("bundle"),
      st = r.initial || (await c.request("bundle-state"));
    delete r.initial;
    if (el.isConnected) state(c, el, st, refresh);
  }
}
