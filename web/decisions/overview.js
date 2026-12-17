import {
  $,
  money,
  pct,
  button,
  options,
  tab,
  modal,
  close,
  blocked,
} from "./ui.js";
import { chart } from "./chart.js";
import { compare, assign, names, gap, scenarios } from "./portfolio.js";
let pin;
const stat = (label, val) =>
  `<div><div class="muted">${label}</div><strong>${money(val)}</strong></div>`;
export function overview(d, api) {
  const m = d.metrics,
    f = d.model;
  if (pin?.version !== d.version) pin = null;
  $("main").innerHTML = `<div id="summary"></div><div class="workspace">
 <div class="panel"><div class="row"><h2>June spending</h2>${button("daily", "Daily values ↗", "link")}</div>
 <div id="numbers" class="numbers"></div><div id="plot"></div>
 <hr><div id="caption"></div></div>
 <div id="editor" class="panel"></div></div>
 <section id="below"></section>`;
  if (!f) {
    $("summary").innerHTML =
      `<h1>${m.valid ? "June closed " + (m.spend > d.budget ? money(m.spend - d.budget) + " over budget." : "within budget.") : "Forecast paused."}</h1><p class="lead">${m.valid ? "Compare the fixed replay with the plan you saved." : "Only recorded amounts are shown. Restore complete data to make a decision."}</p>`;
    $("numbers").innerHTML =
      stat("Recorded", m.spend) + stat("Budget", d.budget);
    $("editor").innerHTML =
      `<h2>${m.valid ? "Review the month" : "Check the source"}</h2><p>${m.valid ? "Compare observed spending with the frozen June plan and review invoice evidence." : "A partial or stale snapshot cannot support a recommendation."}</p><hr><a class="button black" href="#${m.valid ? "plans" : "usage"}">${m.valid ? "Review plans" : "Inspect records"} →</a>`;
    chart(d);
    return;
  }
  const cfg = f.cfg;
  $("editor").innerHTML =
    `<div class="row"><h2>Intervention plan</h2>${button("reset", "Reset", "link")}</div>
 <div id="mobile" aria-live="polite"></div><div class="pair"><label>Budget · USD<input id="goal" type="number" min=".01" max="1000000" step=".01" value="${cfg.goal / 100}" required></label>
 <label>Demand · %<input type="number" id="demand" min="50" max="150" value="${cfg.demand}" required></label></div>
 <label class="row" for="start">Start date <strong id="when"></strong></label>
 <input id="start" type="range" min="${m.through + 1}" max="30" value="${cfg.start}">
 <div id="controls"></div>
 <details id="advanced"><summary>Rollout &amp; protected traffic</summary>
 <div class="pair"><label>Rollout · %<input id="rollout" type="number" min="0" max="100" value="${cfg.rollout}" required></label>
 <label>Also protect<select id="protect">${options(["None", "Triage", "Indexing"], cfg.protect)}</select></label></div>
 <small>Customer replies and required retries are always protected. Demand scales the last seven days.</small></details>
 <div id="result" aria-live="polite"></div>
 <div id="actions" class="inline">${button("find", "Find a plan →", "black")}${button("pin", "Pin A")}${button("save", "Save plan")}</div>`;
  let serial = 0,
    timer;
  function paint() {
    const f = d.model,
      p = f.current,
      c = f.cfg,
      excess = f.normal - c.goal;
    const title =
      excess <= 0
        ? "On track for June."
        : f.best.gap
          ? money(f.best.gap) + " still uncovered."
          : f.best.latest === m.through + 1
            ? "Act tomorrow to stay on budget."
            : "Act by June " + f.best.latest + ".";
    const change = (v) =>
      v === 0 ? "was flat" : (v > 0 ? "rose " : "fell ") + pct(v);
    $("summary").innerHTML =
      `<h1>${title}</h1><p class="lead">${excess > 0 ? "At this pace, June ends <b>" + money(excess) + " over budget</b>." : "At this pace, " + money(-excess) + " remains."} ${m.unitChange != null ? `<a href="#usage">Spend ${change(m.growth)}</a> while cost per success ${change(m.unitChange)}.` : `<a href="#usage">Check unit cost coverage</a>.`}</p>`;
    $("numbers").innerHTML =
      stat("Spent", m.spend) +
      stat("Unchanged", f.normal) +
      stat("With plan", p.cost);
    $("caption").innerHTML =
      `<div class="row"><span>${money(f.base.pace)}/day · ${c.demand}% of recent demand</span><b>${f.crossing ? "Over on Jun " + f.crossing : "Within budget"}</b></div><p>Last 7 complete days · ${money(f.safe)}/day affordable through June 30</p>${button("sensitivityOpen", "Test demand scenarios →", "link")}`;
    $("sensitivityOpen").disabled = blocked(d);
    $("sensitivityOpen").onclick = () =>
      scenarios(d, api, (demand) => {
        $("demand").value = demand;
        manual = null;
        schedule();
      });
    $("when").textContent = "June " + c.start;
    $("start").setAttribute("aria-valuetext", "June " + c.start);
    const focusKey = document.activeElement.dataset.key;
    $("controls").innerHTML =
      ["skip", "Swift"]
        .map((k) => {
          const a = f.choices.find(
            (x) => x.actions.length === 1 && x.actions[0] === k,
          );
          return `<label class="row check"><span><input type="checkbox" data-key="${k}" ${a ? "" : "disabled"} ${p.actions.includes(k) ? "checked" : ""}>${f.policies[k].label}</span><span>${a ? money(a.reduction) + "/day" : "Blocked"}</span></label>`;
        })
        .join("") +
      `<small>${p.overlap ? money(p.overlap) + "/day overlap removed · " + p.routed.toLocaleString("en") + " calls rerouted" : "Only eligible calls count. Review exclusions below."}</small>`;
    if (focusKey)
      document
        .querySelector('[data-key="' + focusKey + '"]')
        ?.focus({ preventScroll: true });
    $("result").innerHTML =
      `<strong>${money(f.normal - p.cost)} projected avoidance</strong><p>${gap(p)} · Wait one day ${money(p.delay, true)}</p>${f.changed ? "<p>Prior choice unavailable. Showing best fit.</p>" : ""}`;
    $("mobile").textContent =
      money(p.cost) + " · " + gap(p) + " · Delay " + money(p.delay, true);
    $("pin").textContent = pin ? "Compare" : "Pin A";
    $("save").disabled = blocked(d);
    const dayFocus = document.activeElement.dataset.day;
    const expanded = $("below").querySelector("details")?.open;
    $("below").innerHTML =
      `<div class="row"><h2>Why this plan?</h2>${button("breakdown", "Compare all options →", "link")}</div>
 <p>${names(p)} · ${money(p.pace)}/day from June ${c.start}. ${!p.actions.length ? "No intervention selected." : p.latest ? "Latest start for this plan is June " + p.latest + "." : "No start fits the current constraints."} ${p.overlap ? "Remove duplicate calls before routing the rest." : ""}</p>
 <div class="calendar">${f.calendar.map((point) => `<button data-day="${point.day}" aria-pressed="${point.day === c.start}" title="June ${point.day} · ${money(point.cost)} projected"><span>Jun ${point.day}</span><b>${point.gap ? money(point.gap) : "Fits"}</b></button>`).join("")}</div>
 <small>Budget gap by start date · Select a day to keep these actions and move the start.</small>
 <details ${expanded ? "open" : ""}><summary>See the calculation</summary><p>${money(m.spend)} spent + ${c.start - m.through - 1} days × ${money(f.base.pace)} + ${31 - c.start} days × ${money(p.pace)} + ${money(p.fee)} setup = ${money(p.cost)}. Daily totals round once to cents, ties to even. Safe pace rounds down. Demand and rollout are assumptions.</p></details>`;
    $("breakdown").onclick = $("find").onclick;
    document.querySelectorAll("[data-day]").forEach((el) => {
      el.onclick = () => {
        $("start").value = el.dataset.day;
        manual = p.actions;
        schedule();
      };
      if (el.dataset.day === dayFocus) el.focus({ preventScroll: true });
    });
    chart(d);
  }
  const inputs = ["goal", "demand", "rollout", "start", "protect"];
  let manual = cfg.actions;
  const editor = $("editor").firstElementChild;
  async function update() {
    if (!editor.isConnected) return;
    const values = Object.fromEntries(
      inputs.map((k) => [k, k === "protect" ? $(k).value : +$(k).value]),
    );
    values.goal = Math.round(values.goal * 100);
    values.actions = manual;
    const id = ++serial;
    try {
      const data = await api.send({ op: "model", options: values });
      if (id !== serial || !editor.isConnected || api.current() !== d) return;
      d.model = data.model;
      manual = d.model.changed ? null : manual;
      $("actions").inert = false;
      $("below").inert = false;
      paint();
    } catch (e) {
      if (id === serial) api.fail(e);
    }
  }
  function schedule() {
    clearTimeout(timer);
    serial++;
    $("actions").inert = true;
    $("sensitivityOpen").disabled = true;
    $("below").inert = true;
    const bad = inputs.find((k) => !$(k).checkValidity());
    if (bad) {
      $("mobile").textContent = "Check " + bad;
      $("result").textContent =
        "Check " + bad + ". Showing last valid forecast.";
      return;
    }
    timer = setTimeout(update, 55);
  }
  inputs.forEach((k) => ($(k).oninput = schedule));
  $("controls").onchange = () => {
    manual = Array.from(
      document.querySelectorAll("[data-key]:checked"),
      (e) => e.dataset.key,
    );
    schedule();
  };
  $("find").onclick = () =>
    compare(d, (actions) => {
      manual = actions;
      schedule();
    });
  $("save").onclick = () => assign(d, api.write);
  $("reset").onclick = () => {
    manual = null;
    pin = null;
    for (const k of inputs)
      $(k).value = {
        goal: d.budget / 100,
        demand: 100,
        rollout: 100,
        start: m.through + 1,
        protect: "None",
      }[k];
    schedule();
  };
  $("pin").onclick = () => {
    if (!pin) {
      pin = { version: d.version, f: d.model };
      paint();
      return;
    }
    const same = ["demand", "goal"].every(
      (k) => pin.f.cfg[k] === d.model.cfg[k],
    );
    modal(
      "Compare interventions",
      (same
        ? tab(
            ["Plan", "Start", "Rollout", "Forecast", "Gap"],
            [pin.f, d.model].map((f, i) => [
              (i ? "B · " : "A · ") + names(f.current),
              "Jun " + f.cfg.start,
              f.cfg.rollout + "%",
              money(f.current.cost),
              money(f.current.gap),
            ]),
          )
        : "<p>Demand or budget changed. Restore the pinned assumptions to compare.</p>") +
        `<hr><div class="inline">${button("restore", "Restore A")}${button("clear", "Clear A")}</div>`,
    );
    $("clear").onclick = () => {
      pin = null;
      close();
      paint();
    };
    $("restore").onclick = () => {
      d.model = pin.f;
      close();
      overview(d, api);
    };
  };
  paint();
}
