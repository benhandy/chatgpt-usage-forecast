// The planner prices both cases, including setup. Never scale a net reduction.
export function rollout(c) {
  const test = c.result.rollouts?.[c.strategy];
  if (!test) return null;
  return {
    delta: BigInt(test.delta),
    bill: BigInt(test.bill),
    headroom: BigInt(test.headroom),
    fee: BigInt(test.fee),
    reductions: test.reductions,
    effects: test.effects,
  };
}

function difference(x, m) {
  return x > 0 ? m(x) + " under" : x < 0 ? m(-x) + " over" : "On target";
}

export function line(p, test, target, m) {
  const { delta, bill, headroom } = test;
  const wide = [target, p.headroom, headroom, p.bill, bill].some((x) => m(x).length > 10);
  const change = delta === 0n
    ? "Same as planned"
    : m(delta < 0 ? -delta : delta) + (delta < 0 ? " less" : " more") + " than planned";
  const amount = (value, name, note, fee) =>
    `<div><h2>${m(value)} <span>${name}</span></h2><p>${note} · ${m(fee)} setup included</p></div>`;
  return `<div class="rollout${wide ? " longAmounts" : ""}">
    <div class="readout" role="status" aria-atomic="true">
      ${amount(p.bill, "as planned", m(p.net) + " net reduction", p.fee)}
      ${amount(bill, "at slower rollout", change, test.fee)}
    </div>
    <div class="budgetScale">
      <div class="budgetAxis" aria-hidden="true"><span class="budgetPoint"></span></div>
      <div class="axisLabels"><span aria-hidden="true">Under</span><strong>Target ${m(target)}</strong><span aria-hidden="true">Over</span></div>
    </div>
    <div class="choices" role="group" aria-label="Compare rollout estimates">
      <button data-rollout="plan" aria-pressed="true">As planned<strong>${difference(p.headroom, m)}</strong></button>
      <button data-rollout="slow" aria-pressed="false" class="riskNote">75% of planned rollout<strong>${difference(headroom, m)}</strong></button>
    </div>
  </div>`;
}

// Escape also dismisses a mouse preview when keyboard focus is elsewhere.
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape")
    document.querySelector(".rollout")?.dispatchEvent(new Event("restore"));
});

export function bindLine(panel, c) {
  if (!panel) return;
  const values = [c.plan.headroom, Number(rollout(c).headroom)];
  const extent = Math.max(1, ...values.map(Math.abs));
  const point = panel.querySelector(".budgetPoint");
  const buttons = panel.querySelectorAll("[data-rollout]");
  const notes = panel.querySelector(".readout").children;
  let held = 0, keyboard = null, mouse = null;
  function show(i) {
    // Only the geometry uses floating point. The shared target is always central.
    point.style.left = 50 - (45 * values[i]) / extent + "%";
    for (let k = 0; k < buttons.length; k++) {
      notes[k].style.visibility = k === i ? "visible" : "hidden";
      buttons[k].classList.toggle("showing", k === i);
    }
  }
  function restore() {
    mouse = keyboard = null;
    show(held);
  }
  panel.addEventListener("restore", restore);
  buttons.forEach((button, i) => {
    button.onpointerenter = (e) => {
      if (e.pointerType !== "mouse" || e.buttons) return;
      mouse = i;
      show(i);
    };
    button.onpointerleave = (e) => {
      if (e.pointerType !== "mouse") return;
      mouse = null;
      show(keyboard ?? held);
    };
    button.onfocus = () => {
      if (!button.matches(":focus-visible")) return;
      keyboard = i;
      show(i);
    };
    button.onblur = () => {
      keyboard = null;
      show(mouse ?? held);
    };
    button.onclick = () => {
      held = i;
      buttons.forEach((b, k) => b.setAttribute("aria-pressed", String(k === i)));
      restore();
    };
  });
  show(held);
}
