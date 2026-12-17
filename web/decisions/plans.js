import {
  $,
  money,
  button,
  tab,
  modal,
  esc,
  stamp,
  save,
  blocked,
} from "./ui.js";
import { names } from "./portfolio.js";
function driver(p) {
  return p.driver.amount
    ? `Largest variance · ${p.driver.workload} (${p.driver.id}) ${money(p.driver.amount, true)} versus plan.`
    : "No observed cohort variance.";
}
export function plans(d, api) {
  const m = d.metrics;
  $("main").innerHTML =
    `<h1>${m.through > 20 ? "Did the plan hold?" : "Decisions on record."}</h1>
 <p class="lead">Fixed observations are independent of your selections. Each saved plan keeps its original assumptions.</p>
 ${d.plans.length ? "" : `<section><p>No decisions saved for this stage. ${d.model ? '<a href="#overview">Build a plan →</a>' : "Start a fresh run to create a June 20 decision."}</p></section>`}
 ${d.plans
   .map(
     (p, i) => `<section class="panel">
 <div class="row"><span class="eyebrow">Decision ${i + 1} / June ${p.through} / ${p.history.at(-1).status}</span>${button("brief" + i, "Open brief ↗")}</div>
 <h2>${names(p.pick)}</h2><p>${p.owner} · Due Jun ${p.due} · Review Jun ${p.review} · ${p.context}</p>
 <div class="numbers"><div>Planned to date<strong>${money(p.planned)}</strong></div><div>Observed<strong>${money(m.spend)}</strong></div><div>Variance<strong>${money(p.drift, true)}</strong></div></div>
 ${m.through > p.through ? `<h3>${driver(p)}</h3>` : ""}
 <p>Baseline ${money(p.baseline)} → planned close ${money(p.pick.cost)} · ${money(p.baseline - p.pick.cost)} estimated avoidance.</p>
 ${m.through === 30 ? `<p>Finished ${money(m.spend - p.cfg.goal, true)} versus target · ${money(-p.toBaseline, true)} versus baseline. Causal savings unverified. <a href="#invoices">Review invoices →</a></p>` : `<p>Current forecast ${money(d.model?.normal)} · ${money(p.safe)}/day affordable at the saved goal. <a href="#overview">Consider a new plan →</a></p>`}
 <details ${m.through > p.through ? "open" : ""}><summary>Spending since decision · June ${p.through}</summary>
 ${tab(
   ["Source cohort", "Expected", "Observed", "Drift"],
   Object.keys(p.observed).map((k) => [
     k,
     money(p.expected[k]),
     money(p.observed[k]),
     money(p.observed[k] - p.expected[k], true),
   ]),
 )}</details>
 <details><summary>Assumptions &amp; history</summary><p>Goal ${money(p.cfg.goal)} · Demand ${p.cfg.demand}% · Start June ${p.cfg.start} · Rollout ${p.cfg.rollout}% · Extra protection ${p.cfg.protect}</p>
 ${p.history.map((h) => `<p>June ${h.day} · ${h.status} · ${esc(h.reason)}</p>`).join("")}</details>
 <hr><div class="inline">${blocked(d) ? "" : p.next.map((status, j) => button("move" + i + "-" + j, status, j ? "" : "black")).join("")}</div>
 </section>`,
   )
   .reverse()
   .join("")}`;
  d.plans.forEach((p, i) => {
    $("brief" + i).disabled = blocked(d);
    $("brief" + i).onclick = () => brief(d, p);
    if (!blocked(d))
      p.next.forEach(
        (status, j) =>
          ($("move" + i + "-" + j).onclick = () => {
            modal(
              "Mark as " + status,
              `<form id="change" class="stack"><label>Reason<input required maxlength="180" id="reason"></label><button class="black">Record change</button></form>`,
            );
            $("change").onsubmit = (e) => {
              e.preventDefault();
              api.write({
                op: "transition",
                index: i,
                status,
                reason: $("reason").value,
              });
            };
          }),
      );
  });
}
function brief(d, p) {
  const m = d.metrics;
  const line = `${names(p.pick)} · ${p.owner} · ${p.history.at(-1).status}`;
  const task = `Planned start June ${p.cfg.start} at ${p.cfg.rollout}% rollout. Confirmation due June ${p.due}. Review June ${p.review}.`;
  const scope = `${p.pick.skipped} duplicate calls suppressed and ${p.pick.routed} triage calls rerouted per day at modeled demand. Preserve required retries and customer replies.`;
  const stop =
    "Roll back on any critical regression, quality below 95%, p95 above 450 ms or lost unique deliveries.";
  const finance = [
    `${money(m.spend)} recorded · ${money(p.drift, true)} versus plan to date.`,
    driver(p),
    `Original June projection ${money(p.baseline)}. Target ${money(p.cfg.goal)}. With action ${money(p.pick.cost)}. Modeled avoidance ${money(p.baseline - p.pick.cost)}.`,
    `${d.model ? "Latest unchanged forecast " + money(d.model.normal) : "Closed at " + money(m.spend)}. ${money((d.model?.normal ?? m.spend) - p.cfg.goal, true)} versus target. Savings unverified.`,
    ...(p.safe == null
      ? []
      : [
          `${money(p.safe)}/day affordable through June 30. ${d.model?.best.gap && d.model.cfg.goal === p.cfg.goal ? "Available actions cannot close this gap. Review the budget with Finance." : "Review remaining options against the saved goal."}`,
        ]),
    `${p.cfg.demand}% demand · seven-day pace · fixed replay, no causal attribution.`,
  ];
  const views = {
    Finance: [...finance, task, scope, stop],
    Engineering: [
      task,
      scope,
      "Inspect batch, repeat and echo cohorts. Compare inbox-v3 and review-v2 before switching. Test idempotency and monitor unique outcomes.",
      stop,
    ],
    Owner: [task, scope, stop],
  };
  modal(
    "Decision brief",
    `<div class="inline noprint">${Object.keys(views)
      .map((k) => button(k, k))
      .join(
        "",
      )}</div><article id="paper"></article><hr><div class="inline noprint">${button("print", "Print / PDF", "black")}${button("md", "Download Markdown ↓")}</div><p class="noprint">Local previews only. Filters do not restrict access.</p>`,
  );
  function show(k) {
    Object.keys(views).forEach(
      (n) => ($(n).className = k === n ? "black" : ""),
    );
    const lines = [stamp(d), line, ...views[k]];
    $("paper").innerHTML =
      `<div class="brand"><img src="/mark.svg" width="28" alt="">Credit forecast</div><p class="mono">${stamp(d)}</p><h2>${k} · ${names(p.pick)}</h2><p>${p.owner} · ${p.history.at(-1).status}</p><hr>${k === "Finance" ? `<div class="inline briefNumbers"><div>Plan to date<strong>${money(p.planned)}</strong></div><div>Recorded<strong>${money(m.spend)}</strong></div><div>Variance<strong>${money(p.drift, true)}</strong></div></div>` : ""}${views[
        k
      ]
        .slice(k === "Finance" ? 1 : 0)
        .map((x) => "<p>" + x + "</p>")
        .join("")}<hr><b>yawn.</b>`;
    $("md").onclick = () =>
      save(
        k + "-brief.md",
        "# " + k + " · Credit forecast\n\n" + lines.join("\n\n"),
      );
  }
  for (const k in views) $(k).onclick = () => show(k);
  $("print").onclick = () => window.print();
  show("Finance");
}
