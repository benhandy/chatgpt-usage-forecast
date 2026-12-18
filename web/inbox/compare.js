import { $, esc, modal, close, tab } from "/decisions/ui.js";
import { n, label, action } from "./common.js";

export const names = {
  fewest: "Fewest changes",
  step: "Lowest setup for a larger reduction",
  alternative: "Next fewest changes",
  largest: "Largest reduction",
  downside: "Smallest worst-case gap",
};
export function strategyLabel(c, k = c.strategy) {
  const intervention = c.archive?.selection ?? c.v?.selection;
  if (intervention) return "Single change · " + intervention.percent + "%";
  return c.result.status === "infeasible" && k === "fewest" ? "Closest achievable" : names[k];
}
export const balance = (x, m) =>
  x === 0 ? "Exactly on target" : m(Math.abs(x)) + (x < 0 ? " over target" : " under target");
export const why = (c, k = c.strategy) =>
  ({
    fewest:
      c.result.status === "infeasible"
        ? "No eligible plan reaches the target. This one gets closest."
        : "Meets the target with the fewest workflows, then the lowest setup cost.",
    alternative:
      "Next distinct fit by number of changes, setup cost and net reduction.",
    step: "Lowest setup cost among plans that improve on the minimum-change estimate.",
    largest: "Cuts the bill the most after setup, within your limits.",
    downside:
      "Keeps the biggest shortfall across the tested cases as small as possible.",
  })[k];
export const stresses = {
  "Slower adoption": "Only 75% of the planned rollout",
  "Two extra days": "Start two days later",
  "More fallbacks":
    "Return to the original model 10 percentage points more often, capped at 100%",
  "Double setup": "Setup costs twice as much",
};
export function difference(p, q, m) {
  const fee = p.fee - q.fee,
    gain = p.net - q.net,
    count = p.items.length - q.items.length;
  return [
    fee
      ? m(Math.abs(fee)) + (fee > 0 ? " more setup" : " less setup")
      : "Same setup",
    count
      ? n(Math.abs(count)) +
        (count > 0 ? " more" : " fewer") +
        " workflow" +
        (Math.abs(count) === 1 ? "" : "s")
      : "same workflow count",
    gain
      ? m(Math.abs(gain)) + (gain > 0 ? " more reduction" : " less reduction")
      : "same reduction",
  ].join(" · ");
}
function key(p) {
  return JSON.stringify(p.items.map((a) => [a.id, a.action]));
}
export function options(c) {
  const unique = new Map();
  for (const k of Object.keys(names)) {
    const p = c.result.plans[k];
    if (!p) continue;
    const id = key(p);
    if (!unique.has(id)) unique.set(id, { plan: p, goals: [] });
    unique.get(id).goals.push(k);
  }
  return Array.from(unique.values());
}
function changedWork(c, proposal, current) {
  const changes = [];
  const selected = new Map(current.items.map((a) => [a.id, a.action]));
  const proposed = new Map(proposal.items.map((a) => [a.id, a.action]));
  for (const [id, k] of proposed) {
    if (selected.get(id) === k) continue;
    changes.push(
      `${selected.has(id) ? "Revise" : "Add"} ${label(c.index.get(id))} · ${action[k].toLowerCase()}`,
    );
  }
  for (const id of selected.keys())
    if (!proposed.has(id)) changes.push("Remove " + label(c.index.get(id)));
  return (
    changes.slice(0, 2).join(" / ") +
    (changes.length > 2 ? " and " + n(changes.length - 2) + " more" : "")
  );
}
function work(c, item) {
  const row = c.index.get(item.id);
  const changes = [];
  if (item.skipped) changes.push(`skip ${n(item.skipped)} duplicates`);
  if (item.routed) changes.push(`route ${n(item.routed)} calls to ${esc(row.candidate)}`);
  return `<p><b>${label(row)}</b> · ${esc(row.owner || "Owner unknown")} · ${changes.join(", then ")} · ${n(item.protected)} protected · ${c.m(item.net)} net</p>`;
}
export function compare(c, refresh) {
  const { result: r, settings: s, m, v, plan: p } = c,
    all = options(c),
    goal = s.budget - s.reserve;
  const slow = r.bestSlowHeadroom;
  const sharedWorst = all.every(
    ({ plan: a }) =>
      goal - v.amount + a.stress["Slower adoption"] === a.worstHeadroom,
  );
  modal(
    "Compare plans",
    `<p>Target <strong>${m(goal)}</strong> after reserve. ${n(r.fits)} of ${n(r.feasible)} combinations fit including setup. Showing ${n(all.length)} distinct goal winners.${c.follow ? " Choosing a different plan clears the invoice comparison." : ""}</p>
 ${goal < 0 ? "<p>Reserve exceeds the budget. Adjust Plan settings before choosing.</p>" : ""}
 <p class="warning">${slow == null ? "Check risk for each plan." : slow < 0 ? `<b>No plan stays within target at 75% of planned rollout.</b> Even the best case is ${m(-slow)} short.` : `At 75% of planned rollout, the best result across all allowed combinations leaves ${m(slow)}. This is a scenario, not a probability.`}</p>
 <div class="alternatives">${all
   .map(({ plan: a, goals }) => {
     const selected = goals.includes(c.strategy),
       k = selected ? c.strategy : goals[0];
     const others = goals.filter((x) => x !== k);
     return `<article class="alternative">
 <div class="row"><h3>${strategyLabel(c, k)}</h3>${selected ? "<strong>Selected</strong>" : `<button data-select="${k}" id="${k}" aria-label="Choose plan · ${strategyLabel(c, k)}">Choose plan</button>`}</div>
 ${others.length ? `<small>Also <b>${others.map((x) => strategyLabel(c, x)).join(" and ")}</b>.</small>` : ""}
 <div class="compareStats${sharedWorst ? " together" : ""}">${[
   ["Setup", m(a.fee)],
   ["Net reduction", m(a.net)],
   ["Estimated bill", m(a.bill)],
   ["Against target", balance(a.headroom, m)],
   [
     sharedWorst ? "75% of planned rollout (worst)" : "75% of planned rollout",
     balance(goal - v.amount + a.stress["Slower adoption"], m),
   ],
   ...(sharedWorst
     ? []
     : [["Worst of four tests", balance(a.worstHeadroom, m)]]),
 ]
   .map(([title, val]) => `<div><small>${title}</small><b class="${val.split(" ")[0].length > 10 ? "longMoney" : ""}">${val}</b></div>`)
   .join("")}</div>
 <div class="delta">${
   selected
     ? "Selected workflows · " +
       (a.items
         .slice(0, 3)
         .map((x) => label(c.index.get(x.id)))
         .join(", ") || "None") +
       (a.items.length > 3 ? " and " + n(a.items.length - 3) + " more" : "")
     : changedWork(c, a, p)
 }</div>
 <div class="delta">${selected ? n(a.items.length) + (a.items.length === 1 ? " change" : " changes") : "vs selected · " + difference(a, p, m)} · ${n(a.protected)} protected calls in affected workflows</div>
 <details><summary>Actions and risks</summary><p>${why(c, k)}</p>
 ${a.items.map((x) => work(c, x)).join("") || "Keep current usage."}
 ${others.map((x) => `<p>${strategyLabel(c, x)} · ${why(c, x)}</p><button data-select="${x}" id="${x}">Use ${strategyLabel(c, x)} as goal</button>`).join("")}
 ${tab(
   ["If this changes", "Reduction", "Against target"],
   Object.entries(a.stress).map(([k, b]) => [
     stresses[k],
     m(b),
     balance(goal - v.amount + b, m),
   ]),
   true,
 )}
 </details></article>`;
   })
   .join("")}</div>
 <p>${sharedWorst ? "75% of the planned rollout gives the worst result or ties it for each choice. " : ""}Each test changes one assumption across all affected workflows. Tests have no assigned probabilities.</p>
 <p>${n(r.combinations)} combinations before the setup cap. Work without reliable evidence stays at its original cost.</p>`,
  );
  // Opening the last disclosure can otherwise reveal nothing above the fold.
  for (const details of $("body").querySelectorAll(".alternative details")) {
    details.ontoggle = () => {
      if (details.open)
        details.closest(".alternative").scrollIntoView({ block: "nearest" });
    };
  }
  for (const btn of $("body").querySelectorAll("[data-select]")) {
    btn.onclick = () => {
      c.sequence++;
      c.strategy = btn.dataset.select;
      c.plan = r.plans[c.strategy];
      c.follow = null;
      close();
      refresh("stress");
    };
  }
}
