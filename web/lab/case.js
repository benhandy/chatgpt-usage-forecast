import {
  $,
  button,
  months,
  money,
  post,
  show,
  kpis,
  save,
  close,
  tab,
  count,
  esc,
} from "./common.js";
import { timeline } from "./timeline.js";
import { editor, evidence } from "./evidence.js";
function readPins() {
  try {
    const raw = JSON.parse(localStorage.getItem("stressPins") || "[]");
    return Array.isArray(raw)
      ? raw
          .filter((x) => x?.request && typeof x.blind === "boolean")
          .slice(0, 8)
      : [];
  } catch {
    return [];
  }
}
const pathCost = (r, key) => r.paths[key].horizon;
export function display(r, request, annual) {
  const blind = !!r.token;
  const replay = $("main");
  const scope =
    r.horizon === r.month
      ? months[r.month - 1] + " close"
      : "Through " + months[r.horizon - 1];
  let ticket = 0;
  const net = pathCost(r, "none") - pathCost(r, "engine");
  const frozen = blind ? r.alternatives[r.choice] + r.timing[r.frozen] : null;
  const gap = frozen - r.paths.engine.horizon;
  const changed = blind && (r.optimize || r.delay !== r.frozen);
  const result =
    gap === 0
      ? "You matched the optimizer."
      : money(Math.abs(gap)) +
        (gap < 0 ? " below the optimizer." : " above the optimizer.");
  const x = r.paths.engine;
  const clock = `${r.terms.company} / ${months[r.month - 1]} ${r.cutoff} close / ${blind ? "Blind · revealed" : request.controls ? "Edited scenario" : "Seed " + r.seed}`;
  $("tools").innerHTML =
    `${changed ? button("restore", "Restore decision", "mini") : ""}${button("pin", "Pin case", "mini")}${button("export", "Export ↓", "link")}`;
  replay.innerHTML = `<div class="eyebrow">${clock}</div>
 <div class="row"><h1>${blind ? result : !r.pick ? "Too little evidence." : net < 0 ? money(-net) + " lost by acting." : net > 0 ? money(net) + " less than no action." : "No net cost change."}</h1>${blind ? '<a class="button black" href="#blind">Another blind case →</a>' : button("editButton", "Edit shocks →", "black")}</div>
 <p class="lead">${blind ? "You chose " + show(r.choice) + " · " + r.frozen + "d wait · " + money(frozen) + " all-in. " : ""}Optimizer · ${show(r.pick)}. ${scope}, after ${money(x.fee)} setup. ${r.pick ? (x.start ? "Activated on " + months[r.month - 1] + " " + x.start + "." : r.pick === "hold" ? "No change recommended." : "Approval missed the window.") : "Missing records prevent a recommendation."} ${changed ? "The slider changes the comparison below. Your original result stays locked." : ""}</p>
 ${kpis([
   ["No action", money(r.paths.none.horizon), scope],
   ["Optimizer", money(x.horizon), scope],
   [changed ? "What if" : "Your plan", money(r.paths.mine.horizon), scope],
   [
     "Best tested",
     money(r.alternatives[r.best]),
     show(r.best) + " · Hindsight",
   ],
 ])}
 <div class="casegrid"><div class="panel" id="timeline"></div>
 <div class="panel"><h2>Cost of waiting</h2>
 <div class="stack"><p>${blind ? "Frozen choice · " + show(r.choice) : "Compare another eligible action."}</p>
 ${
   blind
     ? ""
     : `<label>Plan<select id="plan">${Object.keys(r.alternatives)
         .map(
           (k) =>
             `<option value="${k}" ${r.choice === k ? "selected" : ""}>${show(k)}</option>`,
         )
         .join("")}</select></label>`
 }
 <label>Delay · <span id="days">${r.delay}</span> days<input id="delay" type="range" min="0" max="7" value="${r.delay}"></label>
 <label><input type="checkbox" id="later" ${r.optimize ? "checked" : ""}>Re-optimize after waiting</label>
 <div id="delta" aria-live="polite"></div>
 <div class="timing">${[0, 1, 3, 7].map((i) => `<button data-lag="${i}">${i}d<b>${money(r.timing[i], true)}</b></button>`).join("")}</div>
 <small>Fixed plan · Signed difference against acting immediately. Negative means waiting cost less.</small>
 <div>${button("inspect", "Inspect evidence ↗", "link")}</div>
 </div></div></div>
 ${
   r.annual
     ? `<details><summary>Compare the four full policies this month</summary><p>Each policy follows its own history. Quarterly opening balances may differ. The chart above holds the starting balance fixed.</p>${tab(
         [
           "Policy",
           "Request",
           "Plan",
           "Activation",
           "Fee",
           "All-in",
           "Exposure",
           "Abstentions",
         ],
         ["None", "Threshold", "Incumbent", "Confirmation"].map((k) => {
           const p = r.annual.paths[k];
           return [
             k,
             p.day || "—",
             show(p.key || "hold"),
             p.start || "—",
             money(p.fee),
             money(p.cost),
             money(p.exposure),
             p.abstentions ?? "—",
           ];
         }),
       )}<p>Best tested exposure reduction at the original cutoff · ${money(r.annual.avoidable)} through ${months[r.horizon - 1]}, using the combined budget for the remaining horizon.</p></details>`
     : ""
 }
 <section><h2>What changed?</h2><p id="context"></p><hr><div class="row"><a href="#compare">Compare pinned cases →</a>${blind ? '<a href="#blind">Draw another case</a>' : `<a href="#year?seed=${r.seed}">Return to year →</a>`}</div></section>`;
  const container = $("timeline");
  function render() {
    timeline(r);
    const diff = r.paths.mine.horizon - r.alternatives[r.choice];
    $("delta").innerHTML =
      `<h2>${money(diff, true)}</h2><p>${show(r.executed)} · ${r.optimize ? "Re-optimized" : "Fixed plan"} · ${scope} · ${r.paths.mine.start ? "Starts day " + r.paths.mine.start : r.executed === "hold" ? "No activation" : "Expired without fee"}</p>`;
    $("days").textContent = r.delay;
    $("delay").value = r.delay;
    $("context").textContent = describe(r);
  }
  function describe(r) {
    const delta = x.units - r.paths.none.units;
    const feeOnly = x.fee > 0 && x.billed === r.paths.none.billed;
    return [
      feeOnly
        ? "Usage changed by " +
          count(delta) +
          " units, but the monthly bill stayed at " +
          money(x.billed) +
          ". The setup fee increased all-in cost."
        : "Optimizer usage changed by " +
          count(delta) +
          " units. The service bill moved from " +
          money(r.paths.none.billed) +
          " to " +
          money(x.billed) +
          ".",
      x.blockedDays
        ? x.blockedDays + " days of routing paused under the quality guard."
        : "",
      r.updates.length
        ? "By day " +
          r.updates[0].day +
          ", continuing without action changed the advice to “" +
          show(r.updates[0].pick) +
          "”. Inspect evidence for the exact records."
        : "",
      "First divergence " +
        (r.divergence ? "on day " + r.divergence + "." : "absent."),
      r.events.map((e) => e.kind + " · day " + e.start).join(" / "),
    ].join(" ");
  }
  render();
  function pin() {
    const a = readPins();
    a.unshift({
      request: blind
        ? { token: r.token, delay: r.delay, optimize: r.optimize }
        : request,
      blind,
    });
    localStorage.setItem("stressPins", JSON.stringify(a.slice(0, 8)));
    $("pin").textContent = "Pinned ✓";
    $("pin").disabled = true;
  }
  $("pin").onclick = pin;
  $("export").onclick = () =>
    save(
      "stress-case.json",
      JSON.stringify(
        { simulation: true, year: 2025, units: "USD cents", case: r },
        null,
        2,
      ),
    );
  $("inspect").onclick = () => evidence(r);
  if (!blind)
    $("editButton").onclick = () =>
      editor(r, annual, async (payload) => {
        const next = {
          seed: r.seed,
          month: r.month,
          company: r.company,
          ...payload,
        };
        const newCase = await post("case", next);
        if (container.isConnected) {
          close();
          display(newCase, next, annual);
        }
      });
  let timer;
  async function refresh() {
    clearTimeout(timer);
    const id = ++ticket;
    const params = {
      ...request,
      delay: +$("delay").value,
      optimize: $("later").checked,
      choice: $("plan")?.value || r.choice,
    };
    $("days").textContent = params.delay;
    $("delta").textContent = "Repricing…";
    $("tools").inert = true;
    try {
      const updated = await post(blind ? "reopen" : "case", params);
      if (id !== ticket || !container.isConnected) return;
      const focus = document.activeElement;
      const key = focus.dataset.lag;
      const day = $("scrub").value;
      r = updated;
      request = params;
      display(r, request, annual);
      $("scrub").value = day;
      $("scrub").dispatchEvent(new Event("input"));
      const target =
        key != null
          ? document.querySelector(`[data-lag="${key}"]`)
          : $(focus.id);
      (target || $("delay")).focus({ preventScroll: true });
    } finally {
      if (id === ticket) $("tools").inert = false;
    }
  }
  if (changed)
    $("restore").onclick = () => {
      $("delay").value = r.frozen;
      $("later").checked = false;
      refresh();
    };
  $("delay").oninput = () => {
    ++ticket;
    $("tools").inert = true;
    clearTimeout(timer);
    $("days").textContent = $("delay").value;
    timer = setTimeout(() => {
      if (container.isConnected) refresh();
    }, 80);
  };
  if (!blind) $("plan").onchange = refresh;
  $("later").onchange = refresh;
  document.querySelectorAll("[data-lag]").forEach(
    (el) =>
      (el.onclick = () => {
        $("delay").value = el.dataset.lag;
        refresh();
      }),
  );
}
export async function pins(annual, active) {
  const saved = readPins();
  const rows = await Promise.all(
    saved.map((p) =>
      post(p.blind ? "reopen" : "case", p.request).catch(() => null),
    ),
  );
  if (!active()) return;
  const selected = new URLSearchParams(location.hash.split("?")[1]).get("pin");
  if (selected != null && rows[+selected])
    return display(rows[+selected], saved[+selected].request, annual);
  $("main").innerHTML =
    `<h1>Pinned cases.</h1><p class="lead">Up to eight local comparisons. Each uses its own prefix and settlement horizon. Values are not additive.</p>${
      !saved.length
        ? '<section><a href="#year">Open a company-month and pin a case →</a></section>'
        : tab(
            ["Case", "Through", "No action", "Optimizer", "Your plan", ""],
            rows.map((r, i) =>
              r
                ? [
                    button(
                      "open" + i,
                      r.terms.company +
                        " · " +
                        months[r.month - 1] +
                        " " +
                        r.cutoff,
                      "link",
                    ),
                    months[r.horizon - 1],
                    ...["none", "engine", "mine"].map((k) =>
                      money(r.paths[k].horizon),
                    ),
                    button("remove" + i, "Remove"),
                  ]
                : [
                    "Unavailable",
                    "—",
                    "—",
                    "—",
                    "—",
                    button("remove" + i, "Remove"),
                  ],
            ),
          )
    }`;
  rows.forEach((r, i) => {
    if (r)
      $("open" + i).onclick = () => {
        location.hash = "compare?pin=" + i;
      };
    $("remove" + i).onclick = () => {
      saved.splice(i, 1);
      localStorage.setItem("stressPins", JSON.stringify(saved));
      pins(annual, active);
    };
  });
}
