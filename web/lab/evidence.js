import {
  $,
  show,
  button,
  money,
  count,
  esc,
  modal,
  tab,
  optionsFor,
} from "./common.js";
import { ledger, contract, menu } from "./blind.js";
const fields = {
  approval: "Approval days",
  rollout: "Rollout %",
  floor: "Quality floor %",
  budget: "Budget %",
  fee: "Setup fee %",
  demand: "Forecast demand %",
  lag: "Extra feed lag",
};
export function editor(r, annual, apply) {
  modal(
    "Build a stress case",
    `<p>Changes apply to this month only. The annual benchmark remains frozen. Demand changes the forecast assumption. Shocks change the generated records.</p>
 <form id="edit"><div class="pair">${Object.entries(fields)
   .map(
     ([k, l]) =>
       `<label>${l}<input type="number" id="${k}Input" min="${annual.bounds[k][0]}" max="${annual.bounds[k][1]}" value="${r.controls[k]}" required></label>`,
   )
   .join("")}
 <label>Decision day<input type="number" id="dayInput" value="${r.cutoff}" min="7" max="${r.length - 1}" required></label></div>
 <h3>Incidents</h3><p>Use up to six. Intensity applies to demand, duplicates, retries and rate shocks. Other events are switches. Quiet with no other events clears all shocks.</p>
 <div id="shocks"></div><button id="add" type="button">Add incident</button><hr>
 <div class="inline"><button class="black">Preview changes</button><button type="button" id="original">Reset to annual case</button></div></form>`,
  );
  function add(e) {
    const el = document.createElement("div");
    el.className = "shock";
    el.innerHTML = `<label>Incident<select>${optionsFor(annual.events, annual.events.indexOf(e.kind))}</select></label>
 ${[
   ["Start", e.start, 1, r.length],
   ["Days", e.days, 1, 31],
   ["Size %", e.strength, 100, 400],
 ]
   .map(
     ([name, n, low, hi]) =>
       `<label>${name}<input type="number" required min="${low}" max="${hi}" value="${n}"></label>`,
   )
   .join("")}<button type="button" aria-label="Remove incident">−</button>`;
    $("shocks").append(el);
    $("add").disabled = $("shocks").children.length >= 6;
    el.querySelector("button").onclick = () => {
      el.remove();
      $("add").disabled = false;
    };
  }
  r.events.forEach(add);
  $("add").onclick = () =>
    add({
      kind: "Flash spike",
      start: Math.min(r.cutoff + 1, r.length),
      days: 2,
      strength: 200,
    });
  $("original").onclick = () => apply({});
  $("edit").onsubmit = (e) => {
    e.preventDefault();
    const controls = Object.fromEntries(
      Object.keys(fields).map((k) => [k, +$(k + "Input").value]),
    );
    const events = Array.from(document.querySelectorAll(".shock"), (row) => {
      const [start, days, strength] = Array.from(
        row.querySelectorAll("input"),
        (el) => +el.value,
      );
      return {
        kind: annual.events[+row.querySelector("select").value],
        start,
        days,
        strength,
      };
    });
    apply({ controls, events, cutoff: +$("dayInput").value });
  };
}
export function evidence(r) {
  const rows = Object.entries(r.alternatives);
  const best = r.alternatives[r.best];
  modal(
    "Decision evidence",
    `<h3>What did we know?</h3>${contract(r)}
 <p>${r.rows.length} published days · ${r.missing.length ? "Missing days " + r.missing.join(", ") : "Complete through day " + r.cutoff} · Owner ${r.owner}.</p>
 <details><summary>Source rows at decision time</summary>${ledger(r)}</details>
 <hr><h3>Why this action?</h3><p>${show(r.pick)} · Lowest forecast budget gap, then fewest changes, lower operational burden and lowest bill. Duplicate removal runs before model switching. Only surviving eligible calls can move.</p>${menu(r)}
 <hr><h3>What happened?</h3>
 <p>${r.events.map((e) => e.kind + " from day " + e.start + " for " + Math.min(e.days, r.length - e.start + 1) + " days").join(" · ") || "No injected incident"}. No-action forecast error ${r.forecast == null ? "unavailable" : money(r.forecast - r.paths.none.cost, true)}.</p>
 ${tab(
   [
     "Path",
     "Activation",
     "Billed",
     "Setup",
     "Crossed",
     "Units",
     "Successful",
     "Quality pauses",
   ],
   ["none", "mine", "engine"].map((k) => {
     const a = r.paths[k];
     return [
       k,
       a.start || "—",
       money(a.billed),
       money(a.fee),
       a.crossing || "—",
       count(a.units),
       count(a.outcomes),
       a.blockedDays,
     ];
   }),
 )}
 <details open><summary>New evidence that changed the recommendation</summary><p>Reassessed each evening assuming no action. Each switch reflects the whole updated record and a shorter time to act.</p>${
   r.updates.length
     ? tab(
         [
           "Day",
           "Previous",
           "Revised",
           "Forecast",
           "New evidence",
           "Constraints",
         ],
         r.updates.map((u) => [
           u.day,
           show(u.previous),
           show(u.pick),
           money(u.forecast),
           [
             ...u.published.map(
               (d) =>
                 d.date +
                 " v" +
                 d.revision +
                 " · " +
                 count(d.outcomes) +
                 " outcomes · " +
                 d.quality +
                 "% quality",
             ),
             ...u.terms.map((t) => t.rate + "% rate from day " + t.effective),
             ...u.missing.map((d) => "Missing day " + d),
           ].join(" / ") || "One day less",
           u.blocked.join(" / ") || "—",
         ]),
       )
     : "<p>No later change before close.</p>"
 }</details>
 <details><summary>Final source records</summary>${tab(
   [
     "Day",
     "Routine",
     "Duplicates",
     "Retries",
     "Protected",
     "Unit factor",
     "Adoption",
     "Slip days",
   ],
   r.truth.map((d) => [
     d.date,
     d.batch,
     d.overlap + d.duplicate,
     d.retries,
     d.protected,
     d.rate + "%",
     d.adoption + "%",
     d.slip,
   ]),
 )}</details>
 <hr><h3>What would have changed the decision?</h3><p>Hindsight · Same eligible menu, same cutoff and immediate approval request. Lowest all-in cost through month ${r.horizon}. This comparison ignores the burden tie-breaker.</p>
 ${tab(
   ["Tested action", "Realized cost", "Above minimum"],
   rows.map(([key, cost]) => [show(key), money(cost), money(cost - best)]),
 )}
 <details open><summary>Decision boundaries</summary><p>Each row varies one input. Shown at the first sampled value of each new recommendation. Changes between grid points are unknown.</p>
 ${Object.entries(r.switches)
   .map(
     ([k, points]) =>
       `<p><b>${fields[k]}</b> · ${points
         .filter(([v, label], i) => !i || label !== points[i - 1][1])
         .map(([v, label]) => v + " → " + show(label))
         .join(
           " / ",
         )} (tested ${points[0][0]}–${points.at(-1)[0]}, step ${points[1][0] - points[0][0]})</p>`,
   )
   .join("")}</details>
 ${
   r.origins
     ? `<details><summary>Untouched forecast origins</summary>${tab(
         ["As of", "Cycle", "Recent", "P25", "P75", "Weekday", "Robust"],
         Object.entries(r.origins).map(([k, o]) => [
           k,
           ...["Cycle", "Recent", "P25", "P75", "Weekday", "Robust"].map((n) =>
             money(o[n]),
           ),
         ]),
       )}</details>`
     : ""
 }`,
  );
}
