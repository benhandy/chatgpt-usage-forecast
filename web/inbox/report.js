import { $, esc, tab, modal, save } from "/decisions/ui.js";
import { action, label, n, period, when } from "./common.js";
import { strategyLabel, stresses } from "./compare.js";
import { recordedEvidence, sourceAmount, decisionText } from "./plan.js";
import { rollout } from "./rollout.js";
import { invoiceIssue, variance } from "./bill.js";
const csvCell = (x) => {
  const s = String(x ?? "");
  return (
    '"' +
    (typeof x === "string" && /^\s*[=+@-]/.test(s) ? "'" : "") +
    s.replaceAll('"', '""') +
    '"'
  );
};

function workspacePosition({ v, m }, issues) {
  if (v.budget == null) return m(v.amount) + " recorded · No budget supplied";
  if (issues.length) return "Budget comparison withheld";
  const difference = v.amount - v.budget;
  return difference === 0
    ? "Exactly on budget"
    : m(Math.abs(difference)) +
        (difference > 0 ? " over budget" : " under budget");
}

function simulation(c, context) {
  const { plan: p, settings: s, m, index, v } = c;
  const limits = [
    ...(s.reserve
      ? [m(s.budget) + " planning budget", m(s.reserve) + " reserved"]
      : ["No reserve"]),
    s.ceiling == null ? "No setup limit" : m(s.ceiling) + " setup limit",
    n(s.exclude.length) +
      " excluded workflow" +
      (s.exclude.length === 1 ? "" : "s"),
  ];
  const target = s.budget - s.reserve;
  const title = c.archive ? "Past approval v" + c.archive.version + " · " : "";
  const settings = `<p class="briefLimits">${v.budget == null && s.budget === v.amount ? "Using recorded spend as budget · " : ""}${target < 0 ? "Reserve exceeds the planning budget" : "Target " + m(target)} · ${limits.join(" · ")}</p>`;
  if (!p)
    return `<h3>${context}</h3>
    <p>${c.result.status === "limited" ? "The search limit prevented a complete comparison. Narrow the list of workflows before planning." : "No estimate is available. Check the statement, dates, currency and contract prices."}</p>${settings}`;
  if (!p.items.length)
    return `<h3>${title}${context} · No changes</h3><p>Spending would stay at ${m(p.bill)}. ${p.headroom < 0 ? "Review the spending target or limits." : "The plan meets the target without changing any workflows."}</p>${settings}`;
  const slow = rollout(c);
  const risk =
    p.worstHeadroom === 0
      ? "exactly on target"
      : m(Math.abs(p.worstHeadroom)) +
        (p.worstHeadroom < 0 ? " above target" : " below target");
  return `<h3>${title}Simulation · ${context}</h3>
    <p><strong>${m(p.net)} estimated reduction</strong> after ${m(p.fee)} setup, assuming the same demand and outcomes. ${n(p.protected)} protected requests in these workflows stay unchanged.</p>
    ${tab(
      ["Workflow", "Proposed change", "Setup", "Net reduction"],
      [...p.items]
        .sort((a, b) => b.net - a.net)
        .slice(0, 4)
        .map((a) => [
          label(index.get(a.id)) +
            (v.simulated ? `<br><small>${esc(index.get(a.id).owner || "Owner unknown")}</small>` : ""),
          action[a.action],
          m(a.fee),
          m(a.net),
        ]),
    )}
    ${p.items.length > 4 ? "<small>First four shown. Totals cover all " + n(p.items.length) + " workflows.</small>" : ""}
    ${slow ? `<p><strong>75% of planned rollout</strong> · ${m(slow.bill)} including ${m(slow.fee)} setup. ${slow.headroom === 0n ? "On target." : m(slow.headroom < 0 ? -slow.headroom : slow.headroom) + (slow.headroom < 0 ? " over target." : " under target.")}</p>` : ""}
    ${!slow || p.worstScenario !== "Slower adoption" ? `<p><strong>Largest tested risk</strong> · ${esc(stresses[p.worstScenario] || p.worstScenario)}. Spending would be ${risk}.</p>` : ""}
    ${settings}`;
}

function invoice(c) {
  const { follow: f, m, plan: p } = c;
  if (!f || !p) return "";
  const issue = invoiceIssue(c, f);
  const unchanged = p.bill - f.planned;
  const charges =
    f.actual == null
      ? ""
      : f.setup === 0 && f.credit === 0 && f.adjustment === 0
        ? "Billed setup, credits and adjustments each totalled zero."
        : `Billed ${m(f.service)} for service, ${m(f.setup)} for setup, ${m(f.credit)} in credits and ${m(f.adjustment)} in adjustments.`;
  return `<div class="briefInvoice">
    <h3>${period(f.start, f.end)} · Selected workflows only</h3>
    <p>${f.simulated ? "Fictional invoice" : "Imported invoice"} · ${n(f.matched)} of ${n(f.total)} comparable · ${n(f.excluded)} other records excluded</p>
    <p><strong>${m(f.planned)} expected · ${f.actual == null ? "Billed total unavailable" : m(f.actual) + " billed"} · ${variance(f.variance, m)}</strong></p>
    <p>Expected ${m(f.planned - p.fee)} for service plus ${m(p.fee)} setup. ${charges} The workspace estimate also includes ${m(unchanged)} outside these workflows.</p>
    ${f.outcome?.records.map((r,i) => `<p><strong>Record ${i+1}</strong> · ${esc(r.note)}</p>`).join("") || ""}
    ${issue ? `<p>${issue}</p>` : ""}
  </div>`;
}

function source(v, p, coverage) {
  const amount = (x) => sourceAmount(x, v.currency);
  const delta = v.totals.statement_delta;
  return `<div class="briefSource">
    <p><strong>Workspace records</strong> · ${amount(v.totals.assigned)} assigned to teams · ${amount(v.totals.unallocated)} unassigned · ${delta === "0" ? "Statement matched" : delta == null ? "Statement missing" : "Statement minus charges " + amount(delta)}</p>
    <p>Source ${esc(v.source)} · ${coverage} · Revision ${n(v.revision)} · Recorded ${esc(v.recorded.replace("T", " ").replace("Z", " UTC"))} · ${v.fingerprint.slice(0, 12)}</p>
    ${p ? "<p>The plan is a simulation. Implementation and realized savings remain unverified.</p>" : ""}
  </div>`;
}

// Keep the local record names in Workspace. The shareable brief ties amounts
// together with aliases that have meaning only within this export.
function financeView(c) {
  const { v, plan, follow } = c;
  if (v.simulated) return c;
  const ids = new Map(v.rows.map((r, i) => [r.id, "Record " + (i + 1)]));
  const key = r => ids.get(r.id);
  const settings = s => ({ ...s, exclude: s.exclude.map(id => ids.get(id)) });
  const selection = s => s && ({
    id:key(s), action:s.action, percent:s.percent,
    ...(s.basis ? {preference:s.basis.preference} : {}),
  });
  const clean = a => a && ({...a, id:key(a)});
  const rows = v.rows.map(r => ({
    id:key(r), workflow:key(r), start:r.start, end:r.end, amount:r.amount,
    requests:r.requests, protected:r.protected, eligible:r.eligible,
    duplicates:r.duplicates, outcomes:r.outcomes, reasons:r.reasons,
  }));
  const view = {
    workspace:"Local analysis", source:"Local import", simulated:false,
    policy:v.policy, start:v.start, end:v.end, recorded:v.recorded,
    revision:v.revision, currency:v.currency, amount:v.amount, budget:v.budget,
    fingerprint:v.fingerprint, coverage:v.coverage, totals:v.totals, rows,
    selection:selection(v.selection), recommendation:clean(v.recommendation),
  };
  return {
    ...c, v:view, index:new Map(rows.map(r => [r.id,r])), settings:settings(c.settings),
    plan:plan && {...plan, items:plan.items.map(clean)},
    follow:follow && {...follow, rows:follow.rows.map(({owner, workflow, ...r}) => ({...clean(r), workflow:key(r)}))},
    archive:c.archive && {...c.archive, selection:selection(c.archive.selection)},
    advice:new Map([...c.advice.values()].map(a => [key(a), clean(a)])),
  };
}

export function finance(ctx) {
  const c = financeView(ctx);
  const { v, plan: p, m, settings: s, follow: f, strategy } = c;
  const { issues, coverage } = recordedEvidence(v);
  const chosen = new Map(p?.items.map((a) => [a.id, a]));
  const later = new Map(f?.rows.map((a) => [a.id, a]));
  const context = v.recommendation ? "Single change" : p
    ? (c.result.status === "infeasible" ? "No fit · " : "") + strategyLabel(c)
    : c.result.status === "limited"
      ? "Incomplete search"
      : "No supported plan";
  const stats = [
    ["Recorded", m(v.amount)],
    ["Original budget", v.budget == null ? "Unavailable" : m(v.budget)],
  ];
  if (p)
    stats.push(
      ["Plan estimate", m(p.bill)],
      [
        p.headroom < 0
          ? "Above target"
          : p.headroom === 0
            ? "On target"
            : "Below target",
        m(Math.abs(p.headroom)),
      ],
    );
  modal(
    "Finance brief",
    `<div class="inline noprint briefActions"><button class="primary" id="print">Print / PDF</button><button id="csv">Save CSV</button><button id="json">Evidence JSON</button></div>
    <article id="paper">
      <div class="briefBrand"><span class="brand"><img src="/mark.svg" width="25" height="24" alt="">yawn.spend</span>Finance brief</div>
      <div class="kicker">${when(v)} · Closed period · ${esc(v.currency)}</div>
      <h2>${workspacePosition(c, issues)}</h2>
      ${!v.simulated ? "<p>Private labels omitted. Record numbers apply only to this brief.</p>" : ""}
      ${c.archive?.policy==="legacy-v1"?"<p>Historical screening allowed some new failures.</p>":""}
      ${issues.length ? `<p>${issues.join(" ")}</p>` : ""}
      <div class="summary${stats.some(([, amount]) => amount.length > 10) ? " wideAmounts" : ""}">${stats.map(([k, x]) => `<div><span>${k}</span><b>${x}</b></div>`).join("")}</div>
      ${v.recommendation && !c.archive ? `<p>${decisionText(v,m)}</p>` : ""}
      ${simulation(c, context)}
      ${invoice(c)}
      ${source(v, p, coverage)}
    </article>`,
  );
  $("print").onclick = () => window.print();
  $("json").onclick = () =>
    save(
      "finance.json",
      JSON.stringify(
        {
          schema: v.simulated ? "finance-2" : "finance-3",
          ...(!v.simulated && !c.archive ? {
            standalone: v.recommendation ? [v.recommendation] : [...c.advice.values()],
            searchLimited: c.limited,
          } : {}),
          screeningPolicy: c.archive?.policy ?? v.policy,
          intervention: c.archive?.selection ?? v.selection,
          scale: 1e6,
          view: v,
          selection: {
            approval: c.archive?.digest,
            strategy,
            settings: s,
            plan: p,
            status: c.result.status,
            version: c.result.version,
          },
          follow: f,
        },
        null,
        2,
      ),
    );
  $("csv").onclick = () => {
    const cells = [
      [
        "workflow",
        "team",
        "start",
        "end_exclusive",
        "currency",
        "amount_micros",
        "setup_micros",
        "modeled_net_micros",
        "strategy",
        "decision",
        "target_micros",
        "reserve_micros",
        "later_start",
        "later_end_exclusive",
        "billed_micros",
        "variance_micros",
        "snapshot",
        "source",
        "revision",
        "method",
        "approval_digest",
        "worst_headroom_micros",
        "evidence",
        "planning_budget_micros",
        "original_budget_micros",
        "source_mode",
        "plan_basis",
        "invoice_mode",
        "workflow_comparison",
        "selected_total_comparison",
        "savings_status",
        "screening_policy",
        "single_rollout_percent",
        "standalone_goal",
        "standalone_require_slow",
        "standalone_status",
        "standalone_action",
        "standalone_percent",
        "standalone_bill_micros",
        "standalone_slow_bill_micros",
      ],
      ...v.rows.map((r) => {
        const rec = c.archive ? null : v.recommendation?.id === r.id ? v.recommendation : c.advice.get(r.id);
        const a = chosen.get(r.id),
          b = later.get(r.id);
        return [
          r.workflow,
          r.team,
          r.start,
          r.end,
          v.currency,
          r.amount,
          a?.fee,
          a?.net,
          context,
          a?.action || (p ? "hold" : ""),
          s.budget - s.reserve,
          s.reserve,
          f?.start,
          f?.end,
          b?.actual,
          b?.variance,
          v.fingerprint,
          v.source,
          v.revision,
          c.result.version,
          c.archive?.digest,
          p?.worstHeadroom,
          [b?.reasons.join(" · ") || r.reasons.join(" · "),
            ...(issues.length ? [coverage, ...issues] : []),
          ].filter(Boolean).join(" · "),
          s.budget,
          v.budget,
          v.simulated ? "demo" : "local import",
          p ? "simulation" : "unavailable",
          f ? (f.simulated ? "fictional" : "local import") : "none",
          !f
            ? "no invoice"
            : !b
              ? "outside selection"
              : b.variance == null
                ? "withheld"
                : "comparable",
          !f ? "no invoice" : f.variance == null ? "withheld" : "comparable",
          "unverified",
          c.archive?.policy ?? v.policy,
          (c.archive?.selection ?? v.selection)?.percent,
          rec?.goal, rec?.slow, rec?.status, rec?.choice.action, rec?.choice.percent,
          rec?.choice.bill, rec?.choice.slowBill,
        ];
      }),
    ];
    save(
      "finance.csv",
      cells.map((line) => line.map(csvCell).join(",")).join("\r\n"),
    );
  };
}
