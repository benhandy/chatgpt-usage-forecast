import { $, close } from "/decisions/ui.js";
import { label } from "./common.js";
import { defaults } from "./plan.js";

// The guide moves between real screens. Only the ordinary confirmation can save a decision.
export function guide(c, page, refresh) {
  const target = $("walkthrough"),
    start = $("startGuide");
  const { v, m } = c;
  target.hidden = true;
  target.replaceChildren();
  if (!v.simulated || !v.rows.length || page === "study") return;
  const largest = v.rows.reduce((best, r) =>
    r.amount > best.amount ? r : best,
  );
  const gap = v.amount - v.budget;
  const hasPlan = Boolean(c.plan?.items.length);
  const steps = [
    [
      "The closed bill",
      v.budget == null
        ? "Compare the recorded spending with a target in Plan settings."
        : `${m(v.amount)} was ${gap ? m(Math.abs(gap)) + (gap > 0 ? " above" : " below") : "exactly at"} budget. Look at the estimated bill for the same work, then check the slower rollout.`,
      "opportunities",
      "Inspect largest cost",
    ],
    [
      "Where the money went",
      `${label(largest)} cost ${m(largest.amount)}. Compare the service bill and setup fee. Would switching models actually reduce this bill?`,
      "opportunities?row=" + c.ref(largest),
      "Compare plans",
    ],
    [
      "Trade cost for room",
      "Compare setup, estimated bill and the worst test. Choose a plan or close the comparison to keep your current one.",
      "opportunities",
      "Rehearse a decision",
    ],
    [
      "Test without changing traffic",
      hasPlan
        ? "Preview the simulation. Check protected work and quality, then approve or cancel. Roll back from the receipt. Checking a bill also works without approval."
        : "Set a tighter target in Plan settings to try a change. A plan needs at least one change to compare invoices.",
      "opportunities",
      hasPlan ? "Check the next bill" : "Back to plans",
    ],
    [
      "Did it work?",
      "Compare expected and billed costs for the selected workflows. Check what the rest of the original workspace cost. Try Lower demand. Would a smaller bill prove the change caused it?",
      "follow",
      "Finish",
    ],
  ];
  const move = (index) => {
    close();
    c.guide = index;
    c.compareOnEntry = index === 2;
    const hash = "#" + steps[index][2];
    if (location.hash === hash) refresh();
    else location.hash = hash;
  };
  if (start) {
    start.hidden = c.guide != null;
    start.onclick = () => move(0);
  }
  if (c.guide == null) return;
  const i = c.guide,
    [heading, text, route, next] = steps[i];
  const here = location.hash === "#" + route;
  target.innerHTML = `<div><strong>${i + 1} / ${steps.length} &nbsp; ${heading}</strong><p>${here ? text : "You can explore freely. Return to the walkthrough whenever you’re ready."}</p></div>
   <div class="guideActions"><button id="guideNext">${here ? next : "Return to step"}</button>
   <button class="link" id="guideExit">Exit</button>
   <details><summary>Restart</summary>
   <button id="restartGuide">Start over with current plan</button>
   <button id="resetGuide">Reset demo choices</button>
   <p>Reset restores the original plan, filters and bill comparison. Saved approvals and reviews remain. Use the receipt to roll back an approval.</p></details></div>`;
  target.hidden = false;
  const exit = () => {
    c.guide = null;
    target.replaceChildren();
    target.hidden = true;
    if (start) start.hidden = false;
    $("main").focus();
  };
  $("guideExit").onclick = exit;
  $("guideNext").onclick = () => {
    if (!here) return move(i);
    if (i === steps.length - 1) return exit();
    move(i === 3 && !hasPlan ? 2 : i + 1);
  };
  $("restartGuide").onclick = () => move(0);
  $("resetGuide").onclick = async () => {
    const node = $("resetGuide");
    node.disabled = true;
    try {
      if (await c.load(defaults(v), "fewest", () => node.isConnected)) {
        c.explore = {};
        c.scope = 0;
        move(0);
      }
    } finally {
      node.disabled = false;
      if (node.isConnected) node.focus();
    }
  };
  target.focus({ preventScroll: true });
  window.scrollTo(0, 0);
  if (here && i === 2 && c.compareOnEntry) $("stress")?.click();
  c.compareOnEntry = false;
}
