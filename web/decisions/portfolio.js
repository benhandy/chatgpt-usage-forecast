import {
  $,
  money,
  modal,
  tab,
  button,
  options,
  esc,
  blocked,
  close,
} from "./ui.js";
export const names = (p) =>
  p.actions
    .map((a) => (a === "skip" ? "Deduplicate" : "Route to " + a))
    .join(" + ") || "No change";
export const gap = (p) => (p.gap ? money(p.gap) + " over" : "Within budget");
export function compare(d, choose) {
  const f = d.model;
  modal(
    "Which changes fit?",
    `<div class="stack">
 <p>Start Jun ${f.cfg.start} · ${f.cfg.rollout}% rollout · ${money(f.cfg.goal)} target. Ranked by smallest gap, then fewer actions, lower burden and lower spend. Search covers the options below.</p>
 ${tab(
   ["Plan", "Burden", "June cost", "Gap", ""],
   f.choices.map((p, i) => [
     names(p),
     p.burden,
     money(p.cost),
     money(p.gap),
     button("pick" + i, i === 0 ? "Best fit" : "Select", i ? "" : "black"),
   ]),
 )}
 <h3>Why these actions?</h3>
 ${Object.entries(f.policies)
   .map(([k, v]) => {
     const a = f.choices.find(
       (p) => p.actions.length === 1 && p.actions[0] === k,
     );
     return `<div><b>${v.label}</b> · Alex Kim
 <p>${a ? money(a.reduction) + "/day · " + money(f.normal - a.cost) + " this cycle · " + (a.skipped || a.routed).toLocaleString("en") + " calls/day" : f.rejected[k]?.join(" · ") || "Unavailable"}</p>
 <small>${v.capacity.toLocaleString("en")} calls/day capacity · From Jun ${v.earliest} · Setup ${money(v.fee)}</small>
 <p>${k === "skip" ? "Only confirmed duplicate IDs. Preserve necessary retries. Revert if unique deliveries fall." : "Triage only. Keep customer replies protected. Revert on a failed quality check."}</p></div>`;
   })
   .join("")}
 ${button("quality", "Compare model evidence →", "link")}</div>`,
  );
  f.choices.forEach(
    (p, i) =>
      ($("pick" + i).onclick = () => {
        close();
        choose(p.actions);
      }),
  );
  $("quality").onclick = () => quality(d, () => compare(d, choose));
}
export function quality(d, back) {
  modal(
    "Model evidence",
    `<p>Simulated triage · Atlas baseline. Same cases, dataset and evaluator. Prices per call in USD.</p>` +
      d.model.tests
        .map(
          (
            t,
          ) => `<section><h3>${t.model} · ${money(t.rate)} · ${t.reasons.length ? "Blocked" : "Eligible"}</h3><p>${t.reasons.join(" · ") || "All safeguards passed."}</p>
 <p>${t.dataset} / ${t.evaluator} · ${t.count} pairs · ${t.missing} missing</p>
 ${tab(
   ["Measure", "Atlas", t.model, "Rule"],
   [
     ["Passed", t.base, t.passed, "≥ " + t.floor + "%"],
     [
       "p95 latency",
       t.before + " ms",
       t.latency + " ms",
       "≤ " + t.ceiling + " ms",
     ],
     ["Critical failures", 0, t.cases.filter((c) => c.critical).length, 0],
   ],
 )}
 <details><summary>Inspect case results</summary>${tab(
   ["Case", "Atlas", t.model, "Latency"],
   t.cases.map((r) => [
     r.id,
     r.before ? "Pass" : "Fail",
     r.critical ? "Critical" : r.after ? "Pass" : "Fail",
     r.ms + " ms",
   ]),
 )}</details></section>`,
        )
        .join("") +
      button("return", "Back to plans"),
  );
  $("return").onclick = back;
}
export function assign(d, write) {
  const f = d.model,
    p = f.current,
    day = d.metrics.through + 1;
  modal(
    "Save this decision",
    `<form id="assign" class="stack">
 <p>${names(p)} · ${money(p.cost)} projected · Starts June ${f.cfg.start}. This freezes the current forecast and assumptions for later review.</p>
 <div class="grid"><label>Decision owner<select id="person">${options(["Alex Kim", "Sam Ellis"])}</select></label><label>Spike context<select id="context">${options(["Unknown", "Expected launch", "Incident", "Demand growth"])}</select></label>
 <label>Due in June<input id="due" type="number" min="${day}" max="${f.cfg.start}" value="${f.cfg.start}" required></label>
 <label>Review in June<input id="review" type="number" min="${f.cfg.start}" max="30" value="${Math.max(27, f.cfg.start)}" required></label></div>
 <p>Stop if quality falls below the agreed floor, critical cases fail or unique deliveries fall. No live changes.</p>
 <button class="black">Save draft →</button></form>`,
  );
  $("assign").onsubmit = (e) => {
    e.preventDefault();
    write(
      {
        op: "save",
        options: f.cfg,
        owner: $("person").value,
        context: $("context").value,
        due: +$("due").value,
        review: +$("review").value,
      },
      "plans",
    );
  };
}
