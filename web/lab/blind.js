import {
  $,
  button,
  post,
  show,
  money,
  months,
  kpis,
  tab,
  count,
} from "./common.js";
export function ledger(r) {
  return tab(
    [
      "Service date",
      "Reported day",
      "Rev",
      "Routine",
      "Overlap",
      "Duplicates",
      "Protected",
      "Retries",
      "Outcomes",
      "Rate",
      "Quality",
    ],
    r.rows.map((d) => [
      d.date,
      d.recorded,
      d.revision,
      d.batch,
      d.overlap,
      d.duplicate,
      d.protected,
      d.retries,
      d.outcomes,
      d.rate + "%",
      d.quality + "%",
    ]),
  );
}
export function menu(r) {
  return (
    tab(
      [
        "Action",
        "Fee",
        "Skipped / day",
        "Routed / day",
        "Projection",
        "Exposure",
        "Wait one day",
      ],
      r.options.map((x) => [
        show(x.key),
        money(x.fee),
        count(x.skipped),
        count(x.routed),
        money(x.cost),
        money(x.gap),
        money(x.tomorrow - x.cost, true),
      ]),
    ) + (r.blocked.length ? "<p>" + r.blocked.join(" · ") + "</p>" : "")
  );
}
export function contract(r) {
  const t = r.terms;
  return `<p>${t.kind} · ${money(t.rate)} per normalized unit${t.tier ? " through " + count(t.tier) + ", then " + money(t.tail) : ""}${t.pool ? " · " + count(t.pool) + " credits included · " + count(r.carry) + " previously used" : ""}${t.minimum ? " · " + money(t.minimum) + " minimum" : ""}${t.fixed ? " · " + money(t.fixed) + " fixed" : ""}${t.seats ? " · " + t.seats + " seats at $30" : ""}${t.credit ? " · " + money(t.credit) + " credit" : ""}.</p>
 <p>${r.controls.rollout}% planned rollout · ${r.controls.approval} approval days · Minimum quality ${r.controls.floor}% · Maximum p95 latency 450 ms. Customer replies and required retries stay protected.</p>
 <p>${r.schedule.map((s) => "Rate factor " + s.rate + "% from day " + s.effective + " through " + Math.min(s.end, r.length) + " · known day " + s.known).join(" / ") || "No rate changes announced."}</p>`;
}
export async function blind(r, commit) {
  $("main").innerHTML =
    `<div class="eyebrow">${r.terms.company} / ${months[r.month - 1]} ${r.cutoff} close · UTC</div>
 <h1>What would you do?</h1><p class="lead">${money(r.terms.budget)} budget · ${r.length - r.cutoff} days left. Decide using the records available today. Your choice locks before the results appear.</p>
 ${kpis([
   ["Unchanged", money(r.forecast), "Recent seven days"],
   [
     "Against budget",
     money(r.forecast - r.terms.budget, true),
     "Forecast less target",
   ],
   ["Model quality", r.quality + "%", "Worst of seven days"],
   ["Latency", r.latency + " ms", "Highest p95"],
 ])}
 <div class="panel"><h2>Available interventions</h2>${menu(r)}
 <form id="decision" class="inline"><label>Choose a plan<select id="choice">${r.options.map((p) => `<option value="${p.key}">${show(p.key)}</option>`).join("")}</select></label>
 <label>Wait before approval<select id="wait">${Array.from({ length: 8 }, (_, i) => `<option value="${i}">${i ? i + " day" + (i === 1 ? "" : "s") : "Act immediately"}</option>`).join("")}</select></label>
 <button class="black">Commit &amp; reveal →</button></form><p>Waiting holds this plan fixed. If approval reaches the end of the cycle, the action can expire without a setup fee.</p>
 </div><section><h2>Terms &amp; records</h2>${contract(r)}${ledger(r)}</section>`;
  $("decision").onsubmit = async (e) => {
    e.preventDefault();
    const form = e.target;
    form.inert = true;
    try {
      const data = await post("commit", {
        token: r.token,
        choice: $("choice").value,
        delay: +$("wait").value,
      });
      if (form.isConnected) commit(data);
    } finally {
      form.inert = false;
    }
  };
}
