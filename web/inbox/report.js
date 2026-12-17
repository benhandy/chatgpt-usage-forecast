import { $, esc, tab, modal, save } from "/decisions/ui.js";
import { action, label, when } from "./common.js";
import { strategyLabel, balance } from "./plan.js";
const csvCell = (x) => {
  const s = String(x ?? "");
  return (
    '"' +
    (typeof x === "string" && /^\s*[=+@-]/.test(s) ? "'" : "") +
    s.replaceAll('"', '""') +
    '"'
  );
};
export function finance(c) {
  const { v, plan: p, m, settings: s, follow: f, strategy, index } = c;
  const chosen = new Map(p?.items.map((a) => [a.id, a]));
  const later = new Map(f?.rows.map((a) => [a.id, a]));
  const context = p
    ? (c.result.status === "infeasible" ? "No fit · " : "") + strategyLabel(c)
    : c.result.status === "limited"
      ? "Incomplete search"
      : "No supported plan";
  const stats = [
    ["Recorded", m(v.amount)],
    [
      v.budget === null && s.budget === v.amount
        ? "Spend as target"
        : s.budget !== v.budget
          ? "Edited target"
          : "Budget",
      m(s.budget),
    ],
    ["With fees", m(p?.bill)],
    [
      p?.headroom < 0 ? "Shortfall" : "Headroom",
      p ? m(Math.abs(p.headroom)) : "—",
    ],
  ];
  modal(
    "Finance brief",
    `<article id="paper"><div class="kicker">yawn.spend · ${when(v)}</div>
 <h2>${p ? m(p.net) + " modeled reduction" : context}</h2>
 <div class="summary">${stats.map(([k, x]) => `<div><span>${k}</span><b>${x}</b></div>`).join("")}</div>
 <h3>${c.archive ? "Historical approval v" + c.archive.version + " · " : ""}${context} · ${p?.items.length || 0} changes</h3>
 <p>${m(s.reserve)} reserve · ${s.ceiling === null ? "No setup ceiling" : m(s.ceiling) + " setup cap"} · ${s.exclude.length} exclusions · ${p ? m(p.fee) + " setup included" : "Pricing unavailable"}.</p>
 ${
   p?.items.length
     ? tab(
         ["Workflow", "Decision", "Setup", "Net"],
         p.items
           .slice(0, 4)
           .map((a) => [
             label(index.get(a.id)),
             action[a.action],
             m(a.fee),
             m(a.net),
           ]),
       )
     : ""
 }
 ${p?.items.length > 4 ? "<small>First four shown. Totals include all selected workflows.</small>" : ""}
 ${p ? `<h3>What could change</h3><p>${esc(p.worstScenario)} leaves ${balance(p.worstHeadroom, m)}. ${p.protected.toLocaleString("en-US")} protected calls. Assumes unchanged outcomes at recorded volume.</p>` : ""}
 ${f ? `<h3>Selected workflows only · ${f.start} to ${f.end} exclusive</h3><p>${f.simulated ? "Synthetic comparison" : "Imported lines"} · ${m(f.planned)} planned vs ${m(f.actual)} billed. ${f.variance == null ? "Comparison withheld" : m(f.variance) + " variance (billed less planned)"}. ${f.matched} of ${f.total} comparable. ${esc(f.reasons.slice(0, 2).join(" · "))}</p>` : ""}
 <h3>Source reconciliation</h3><p>${v.currency} ${v.totals.assigned} assigned · ${v.totals.unallocated} unallocated · statement difference ${v.totals.statement_delta ?? "unavailable"}.</p>
 <p>${esc(v.source)} · revision ${v.revision} · recorded ${v.recorded} · ${v.fingerprint.slice(0, 12)}</p>
 <p>Local estimates only. No provider action or realized savings established.</p></article>
 <div class="inline noprint"><button class="primary" id="print">Print / PDF</button><button id="csv">Save CSV</button><button id="json">Evidence JSON</button></div>`,
  );
  $("print").onclick = () => window.print();
  $("json").onclick = () =>
    save(
      "finance.json",
      JSON.stringify(
        {
          schema: "finance-2",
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
      ],
      ...v.rows.map((r) => {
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
          s.budget,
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
          b?.reasons.join(" · ") || r.reasons.join(" · "),
        ];
      }),
    ];
    save(
      "finance.csv",
      cells.map((line) => line.map(csvCell).join(",")).join("\r\n"),
    );
  };
}
