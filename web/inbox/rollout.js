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

export function difference(x, m) {
  return x > 0 ? m(x) + " under" : x < 0 ? m(-x) + " over" : "On target";
}

export function line(p, test, target, m) {
  const { delta, bill, headroom } = test;
  const wide = [target, p.headroom, headroom, p.bill, bill].some((x) => m(x).length > 10);
  const change = delta === 0n
    ? "Same as planned"
    : m(delta < 0 ? -delta : delta) + (delta < 0 ? " less" : " more") + " than planned";
  const amount = (value, name, note, fee) =>
    `<div><h2><span>Estimated bill ${name}</span><b>${m(value)}</b></h2>
    <p>${note} · ${m(fee)} setup included</p></div>`;
  return `<div class="rollout${wide ? " longAmounts" : ""}">
    <div class="readout layers" role="status" aria-atomic="true">
      ${amount(p.bill, "as planned", m(p.net) + " less than billed", p.fee)}
      ${amount(bill, "at 75% of plan", change, test.fee)}
    </div>
    ${delta === 0n ? "" : `<button class="play" id="explainRollout" aria-label="Play comparison">
      <span>Play comparison</span><span>Skip to 75% rollout</span>
    </button>`}
    <div class="budgetScale">
      <div class="budgetAxis" aria-hidden="true"><span class="budgetPoint"></span></div>
      <div class="axisLabels"><strong>Target ${m(target)}</strong></div>
    </div>
    <div class="choices" role="group" aria-label="Compare rollout estimates">
      <button data-rollout="plan" aria-pressed="true"><span>As planned</span><strong>${difference(p.headroom, m)}</strong></button>
      <button data-rollout="slow" aria-pressed="false" class="riskNote"><span>75% of planned rollout</span><strong>${difference(headroom, m)}</strong></button>
    </div>
  </div>`;
}

// Escape also dismisses a mouse preview when keyboard focus is elsewhere.
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape")
    document.querySelector(".rollout")?.dispatchEvent(new Event("restore"));
});

// Draw the path in the outside margin, so it never strikes through a figure.
// Long, scrolling selections use the inline rules instead.
function trace(sheet, row, beat) {
  const items = row.parentElement;
  if (items.scrollHeight > items.clientHeight || sheet.querySelector(".wideRow")) return;
  const total = sheet.querySelector(".readout b").getBoundingClientRect();
  const line = row.getBoundingClientRect(), box = sheet.getBoundingClientRect();
  const start = line.top + line.height / 2 - box.top;
  const end = total.top + total.height / 2 - box.top;
  const room = Math.min(34, (document.documentElement.clientWidth - box.width) / 2 - 3);
  if (room < 9 || end <= start) return;
  const x = beat ? room * .58 : room, r = Math.min(x, 12);
  const path = `M 0 ${start} H ${x-r} q ${r} 0 ${r} ${r} V ${end-r} q 0 ${r} -${r} ${r} H 0`;
  sheet.insertAdjacentHTML("beforeend", `<svg class="trace" aria-hidden="true" width="${room}" height="${end+3}">
    <path d="${path}" pathLength="1"/><circle cx="2" cy="${start}" r="2"/>
  </svg>`);
}

// A replay only changes the inspection. There are exactly two priced frames.
// The animation links the two real cost changes to the difference in the bill.
function playback(sheet, show, hold, cancel) {
  const control = sheet.querySelector("#explainRollout");
  if (!control) return () => {};
  const reduce = matchMedia("(prefers-reduced-motion: reduce)");
  const lines = [...sheet.querySelectorAll(".proposalLine")];
  let timer, session;
  function stop() {
    if (!session) return;
    clearTimeout(timer);
    session.abort();
    session = null;
    control.removeAttribute("data-playing");
    control.setAttribute("aria-label", "Play comparison");
    sheet.removeAttribute("data-beat");
    for (const row of lines) row.classList.remove("tracing");
    sheet.querySelectorAll(".trace").forEach(el => el.remove());
  }
  function finish() {
    stop();
    hold(1);
  }
  function step(i) {
    if (!sheet.isConnected) return stop();
    if (i === 3) return finish();
    sheet.dataset.beat = i;
    if (i === 2) {
      show(1);
      control.setAttribute("aria-label", "Finish comparison");
      control.lastElementChild.textContent = "Finish comparison";
    }
    else lines.forEach((row, j) => {
      // Two beats, even when a larger portfolio has many rows.
      if (Math.floor(2 * j / lines.length) === i) {
        row.classList.add("tracing");
        if (lines.length <= 3) trace(sheet, row, i);
      }
    });
    const next = i === 0 && lines.length === 1 ? 2 : i + 1;
    timer = setTimeout(() => step(next), i === 2 ? 1120 : lines.length === 1 ? 1650 : 1190);
  }
  control.onclick = () => {
    if (session || reduce.matches) return finish();
    session = new AbortController();
    const options = { signal: session.signal };
    for (const event of ["resize", "hashchange", "pagehide"])
      window.addEventListener(event, cancel, options);
    reduce.addEventListener("change", cancel, options);
    document.addEventListener("visibilitychange", cancel, options);
    document.addEventListener("click", (e) => {
      if (!control.contains(e.target)) cancel();
    }, { ...options, capture: true });
    control.lastElementChild.textContent = "Skip to 75% rollout";
    control.setAttribute("data-playing", "");
    control.setAttribute("aria-label", "Skip to 75% rollout");
    show(0);
    timer = setTimeout(() => step(0), 400);
  };
  return stop;
}

export function bindLine(panel, c) {
  if (!panel) return;
  const values = [c.plan.headroom, Number(rollout(c).headroom)];
  const extent = Math.max(1, ...values.map(Math.abs));
  const point = panel.querySelector(".budgetPoint");
  const buttons = panel.querySelectorAll("[data-rollout]");
  const sheet = panel.closest(".estimate");
  let held = 0, keyboard = null, mouse = null;
  const stop = playback(sheet, show, hold, restore);
  const live = panel.querySelector(".readout");
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");
  let announcement;
  function show(i) {
    // Only the geometry uses floating point. The shared target is always central.
    point.style.transform = `translate(calc(-50% + ${(-45 * values[i]) / extent}cqw), -50%)`;
    const next = i ? "slow" : "plan";
    if (sheet.dataset.scenario && sheet.dataset.scenario !== next)
      sheet.classList.add("reprint");
    // Only announce a settled result, never the film's temporary opening frame.
    clearTimeout(announcement);
    const playing = sheet.hasAttribute("data-beat") || sheet.querySelector("[data-playing]");
    if (playing || !reduced.matches) {
      live.setAttribute("aria-busy", "true");
      if (!playing) announcement = setTimeout(() => live.removeAttribute("aria-busy"), 290);
    } else live.removeAttribute("aria-busy");
    sheet.dataset.scenario = next;
    for (let k = 0; k < buttons.length; k++) {
      buttons[k].classList.toggle("showing", k === i);
    }
  }
  function hold(i) {
    held = i;
    buttons.forEach((b, k) => b.setAttribute("aria-pressed", String(k === i)));
    restore();
  }
  function restore() {
    stop();
    mouse = keyboard = null;
    show(held);
  }
  panel.addEventListener("restore", restore);
  buttons.forEach((button, i) => {
    // Closing a dialog or collapsing evidence can put a stationary cursor
    // over a button. Only actual pointer movement starts a new preview.
    button.onpointermove = (e) => {
      if (e.pointerType !== "mouse" || e.buttons || mouse === i) return;
      stop();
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
      stop();
      keyboard = i;
      show(i);
    };
    button.onblur = () => {
      keyboard = null;
      show(mouse ?? held);
    };
    button.onclick = () => hold(i);
  });
  show(held);
}
