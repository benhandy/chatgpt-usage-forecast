"use strict";
const $ = (id) => document.getElementById(id);
const icons = {
  refresh: "M20 11a8 8 0 1 0-2 7M20 4v7h-7",
  file: "M5 3h9l5 5v13H5z M14 3v6h5M9 13h6m-6 4h4",
  save: "M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5",
  reset: "M4 11a8 8 0 1 1 2 7M4 4v7h7",
  sliders: "M3 7h4m4 0h10M3 17h10m4 0h4M7 5h4v4H7zM13 15h4v4h-4z",
  table: "M3 4h18v16H3zM3 10h18M10 10v10",
  clock: "M22 12A10 10 0 1 1 2 12a10 10 0 0 1 20 0M12 6v6l4 2",
  calendar: "M4 5h16v16H4zM4 10h16M8 3v4M16 3v4",
  close: "M6 6l12 12M6 18 18 6",
};
const icon = (name) =>
  `<svg class="icon" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="${icons[name]}"/></svg>`;
document
  .querySelectorAll("[data-icon]")
  .forEach((el) => el.insertAdjacentHTML("afterbegin", icon(el.dataset.icon)));
const esc = (value) =>
  String(value).replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");
const dt = (date, year = false) =>
  date
    ? new Date(date + "T00:00Z").toLocaleDateString("en-US", {
        timeZone: "UTC",
        month: "short",
        day: "numeric",
        year: year ? "numeric" : undefined,
      })
    : "—";
const num = (v) => Number(String(v).replaceAll(",", ""));
const signed = (value) => (num(value) > 0 ? "+" : "") + value;
const money = (v) => (num(v) < 0 ? "-$" + v.slice(1) : "$" + v);
const metric = (label, value, detail = "", color = "") =>
  `<div class="metric">${label}<strong class="${color}">${value}</strong><small>${detail}</small></div>`;
function table(headers, rows) {
  return `<div class="scroll" tabindex="0"><table><thead><tr>${headers.map((h) => `<th>${h}</th>`).join("")}</tr></thead><tbody>${rows.map((row) => "<tr>" + row.map((x) => `<td>${esc(x)}</td>`).join("") + "</tr>").join("")}</tbody></table></div>`;
}
const pages = {
  overview: "Credit outlook",
  drivers: "Usage drivers",
  tracking: "Plan tracking",
  backtest: "Forecast backtest",
};
function navigate() {
  const page = Object.hasOwn(pages, location.hash.slice(1)) ? location.hash.slice(1) : "overview";
  $("heading").textContent = pages[page];
  $("meta").hidden = page !== "overview" && page !== "drivers";
  $("brief").parentElement.hidden = page !== "overview";
  for (const id in pages) $(id).hidden = id !== page;
  document.querySelectorAll("nav a").forEach((a) => {
    if (a.hash === "#" + page) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  });
  window.scrollTo(0, 0);
}
window.addEventListener("hashchange", navigate);
navigate();

let loadedPlan,
  model,
  seq = 0,
  revision = 0,
  valid = false;
async function post(route, data = {}) {
  const response = await fetch("/" + route, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ version: model?.version, ...data }),
  });
  const result = await response.json();
  if (!response.ok) throw Error(result.error || "Check the selected inputs.");
  return result;
}
function unavailable(message) {
  $("workspace").hidden = true;
  $("error").hidden = false;
  $("error").textContent = "Forecast unavailable. " + message + " Use refresh to retry.";
}
function enable(ok) {
  valid = ok;
  if (!ok && $("banner").querySelector("button")) $("banner").querySelector("button").disabled = true;
  for (const key of ["save", "brief", "apply", "table", "later"]) $(key).disabled = !ok;
  if (ok) {
    $("save").disabled = !model.days;
    $("apply").disabled = !model.feasible;
  }
}
async function load(refresh = false) {
  const id = ++seq;
  revision++;
  enable(false);
  $("workspace").hidden = true;
  $("error").hidden = false;
  $("error").textContent = "Reading completed days…";
  $("refresh").disabled = true;
  loadedPlan = null;
  $("later").textContent = "Try a week later →";
  $("review").replaceChildren();
  try {
    const result = await post(refresh ? "refresh" : "load");
    if (id !== seq) return;
    $("error").hidden = true;
    $("workspace").hidden = false;
    model = result;
    renderHistory(result);
    drivers(result);
    render(result);
  } catch (err) {
    unavailable(err.message);
  } finally {
    $("refresh").disabled = false;
  }
}
function settings() {
  return {
    scenario: Number($("scenario").value),
    wait: Number($("wait").value),
    target: $("target").value.trim(),
    floor: $("floor").value.trim(),
  };
}
async function update(values = settings()) {
  const id = ++seq;
  enable(false);
  try {
    const result = await post("model", { settings: values });
    if (id === seq) render(result);
  } catch (err) {
    if (id !== seq) return;
    if (err.message.includes("pace") || err.message.includes("target")) {
      $("result").className = "warn";
      $("result").textContent = err.message + " Chart shows last valid plan.";
      $("banner").innerHTML =
        "<strong>Check the plan inputs. Results below reflect the last valid plan.</strong>";
    } else unavailable(err.message);
  }
}
$("refresh").onclick = () => load(true);
$("reset").onclick = () => update({});
$("scenario").onchange = () => update({ ...settings(), target: null });
$("wait").oninput = () => {
  $("date").value = model.points[model.points.length - model.days + Number($("wait").value)].day;
  update();
};
$("date").onchange = () => {
  const i = model.points.findIndex((p) => p.day === $("date").value);
  if (i < model.points.length - model.days) {
    $("date").value = model.start;
    return;
  }
  $("wait").value = i - model.points.length + model.days;
  update();
};
for (const id of ["floor", "target"]) {
  $(id).oninput = () => update();
  $(id).onblur = () => {
    if (valid) $(id).value = model[id];
  };
}
$("apply").onclick = () => update({ ...settings(), target: model.safe });
function decision(m) {
  switch (m.status) {
    case "closed":
      return [
        "This billing cycle is complete",
        "Review final usage against the allowance and check the historical forecast.",
      ];
    case "over":
      return [
        "Allowance already exceeded",
        "The plan can only affect additional charges. Review remaining work with the budget owner.",
      ];
    case "within":
      return [
        "No reduction needed at this pace",
        `At ${m.pace} credits/day, the workspace finishes at ${m.baseline} of ${m.allowance} credits. Check the other scenarios before increasing usage.`,
      ];
    case "unknown":
      return [
        `At ${m.pace} credits/day, usage crosses the allowance on ${dt(m.crossing)}`,
        "Set a minimum sustainable pace to calculate the last day to act.",
      ];
    case "impossible":
      return [
        "The minimum pace exceeds the remaining budget",
        `Even starting on ${dt(m.cutoff)}, ${m.floor} credits/day exceeds the allowance. Review capacity or request more credits.`,
      ];
    default:
      return [
        `Act by ${dt(m.deadline)} to stay within allowance`,
        `At ${m.pace} credits/day, you cross the limit on ${dt(m.crossing)}. Switch to your ${m.floor}/day minimum ${m.offset ? `within ${m.offset} ${m.offset === 1 ? "day" : "days"}` : "on the first forecast day"}.`,
      ];
  }
}
function render(m) {
  model = m;
  enable(true);
  $("mode").textContent = m.demo ? "Local demo" : m.replay ? "Local replay" : "Local snapshot";
  $("meta").innerHTML =
    icon("calendar") +
    `<b>${dt(m.cycleStart)} – ${dt(m.end, true)}</b><span>${m.demo ? "Demo CSV" : m.source}</span><span>Through ${dt(m.through)} UTC${m.replay ? " · Replay" : ""}</span>`;
  $("foot").textContent =
    `${m.source} · Loaded ${new Date(m.loaded).toLocaleString()} · Static snapshot. Refresh to re-read source and reset plan. Estimates exclude taxes.`;
  const [title, subtitle] = decision(m);
  $("banner").innerHTML =
    `<i>${icon("clock")}</i><div><strong>${title}</strong><p>${subtitle}</p></div>`;
  if (m.deadline) {
    const btn = document.createElement("button");
    btn.textContent =
      m.wait === m.offset && m.floor === m.target ? "Latest start selected" : "Try latest start →";
    btn.disabled = !valid || (m.wait === m.offset && m.floor === m.target);
    btn.onclick = () =>
      update({ scenario: m.scenario, wait: m.offset, target: m.floor, floor: m.floor });
    $("banner").append(btn);
  }
  const avg = m.scenarios[0],
    recent = m.scenarios[2];
  $("pace").innerHTML =
    `Cycle average <b>${avg.pace}/day</b> ($${avg.cost}) · Last ${m.recent} ${m.recent === 1 ? "day" : "days"} <b>${recent.pace}/day</b> ($${recent.cost})`;
  const names = ["Cycle average", "Lower pace · P25", "Recent average", "Higher pace · P75"];
  if (!$("scenario").options.length) names.forEach((n, i) => $("scenario").add(new Option(n, i)));
  $("scenario").value = m.scenario;
  $("metrics").innerHTML =
    metric("Credits used", m.used, `of ${m.allowance} credits`) +
    metric(
      "Baseline overage",
      "$" + m.projected,
      `$${m.incurred} incurred`,
      num(m.projected) ? "orange" : "",
    ) +
    metric(
      "Planned overage",
      "$" + m.planned,
      `${m.finish} credits at close`,
      m.fits ? "green" : "orange",
    );
  $("inputs").disabled = !m.days;
  $("wait").max = Math.max(0, m.days - 1);
  $("wait").value = m.wait;
  $("date").min = m.cutoff;
  $("date").max = m.end;
  $("date").value = m.days ? m.start : "";
  $("limits").innerHTML = `<span>${m.days ? dt(m.cutoff) : "Closed"}</span><span>${dt(m.end)}</span>`;
  for (const key of ["floor", "target"]) if (document.activeElement !== $(key)) $(key).value = m[key];
  $("safe").innerHTML = `Safe maximum <b>${m.safe ? m.safe + "/day" : "—"}</b>`;
  $("result").className = m.fits ? "" : "warn";
  const reduction =
    num(m.reduction) > 0
      ? `Reduce by ${m.reduction}/day (${m.percent}%) from ${dt(m.start)}.`
      : num(m.reduction) < 0
        ? `Target exceeds baseline by ${m.reduction.slice(1)}/day.`
        : "Target matches baseline.";
  const outcome = m.more ? "higher" : "lower";
  const penalty = m.fits
    ? ""
    : num(m.planned)
      ? `$${m.planned} overage remains`
      : "Credit allowance exceeded";
  const extra =
    !m.feasible && m.floor
      ? `At the minimum, you are ${m.shortfall} credits over ($${m.minimumCost}).`
      : m.first
        ? `First over on ${dt(m.first)}.`
        : `Finish within ${m.allowance} credits.`;
  $("result").innerHTML = m.days
    ? `<strong>${penalty || (num(m.difference) ? "$" + m.difference + " " + outcome + " overage" : "No change in overage")}</strong><p>${reduction} ${extra}</p><small>${!m.fits && num(m.difference) ? `$${m.difference} ${outcome} than baseline` : "Estimated vs. unchanged pace"}</small>`
    : "No days remaining.";
  $("waiting").innerHTML = m.days
    ? `<p>Hold the target at <b>${m.target}/day</b> and move the start date.</p>` +
      table(
        ["Start", "Safe / day", "Overage", "Δ vs. first day"],
        m.waits.map((w) => [
          dt(w.date),
          (w.safe || "—") + (w.feasible ? "" : " *"),
          money(w.cost),
          money(w.delta),
        ]),
      ) +
      (m.waits.some((w) => !w.feasible) ? "<small>* No feasible target at this start date.</small>" : "")
    : "<p>The cycle has ended.</p>";
  $("math").innerHTML =
    `<p>All scenarios · <b>${m.signal}</b>. Selected baseline · ${m.scenarios[m.scenario].name}. ${m.days} days remain with ${m.remaining} available credits.</p>` +
    table(
      ["Baseline", "Credits/day", "Finish", "First over", "Overage"],
      m.scenarios.map((s) => [s.name, s.pace, s.total, dt(s.crossing), money(s.cost)]),
    ) +
    `<p>${m.used} used + ${m.wait} days × ${m.pace} + ${m.days - m.wait} days × ${m.target} = ${m.finish} credits. Each credit strictly above ${m.allowance} costs $${m.price}. Overages include incurred charges and exclude taxes.</p>
    <p>${m.deadline ? `${m.offset} days at ${m.pace} followed by ${m.days - m.offset} days at ${m.floor} still fit. Waiting one extra day at that baseline would exceed the allowance. ` : ""}The safe maximum divides unused credits at the switch by days left and rounds down to hundredths. The minimum is a ${m.demo ? "fictional demo" : "user-supplied"} assumption. No limits are enforced.</p>
    <p>Displayed credits are rounded to hundredths. Totals use exact values. Recent percentiles are conditional scenarios, not probabilities. Only completed UTC days count. ${m.days ? "A crossing date refers to the first projected day strictly above the allowance." : ""}</p>`;
  $("later").hidden = !m.demo;
  $("save").title = "Export this plan and usage history as a private JSON file";
  if (m.days) $("wait").setAttribute("aria-valuetext", dt(m.start, true));
  draw();
}
function evidence(m) {
  const c = m.change;
  if (!c) return `Two complete ${m.window}-day windows are needed to measure a change.`;
  return `Daily usage moved from ${c.previous} to ${c.recent} credits (${signed(c.change)}/day${c.percent === null ? ", no percentage from zero" : ", " + signed(c.percent) + "%"}).`;
}
function drivers(m) {
  const c = m.change;
  const intro = `<p>${evidence(m)}</p>`;
  $("summary").innerHTML = intro;
  $("drivers").innerHTML = `<section class="card">${intro}</section>`;
  if (!c) return;
  const [a, b, d, e] = c.dates.map((x) => dt(x));
  const teamNote = c.teams
    ? `${c.coverage === null ? "No credits to allocate" : c.coverage + "% of credits allocated"} across both windows. Unallocated is the residual. Changes reflect contributions, not causes.`
    : "Only workspace totals are available. Add --teams for attribution.";
  if (c.teams) {
    const max = Math.max(1, ...c.teams.map((t) => Math.abs(num(t[3]))));
    $("summary").innerHTML += c.teams
      .slice(0, 4)
      .map(
        ([name, , , delta]) =>
          `<div class="bar"><span>${esc(name)}</span><svg><rect width="100%" height="8" rx="4" fill="#eff0f6"/><rect width="${(100 * Math.abs(num(delta))) / max}%" height="8" rx="4" fill="${num(delta) < 0 ? "#0c9875" : "#7861e7"}"/></svg><b>${signed(delta)}/day</b></div>`,
      )
      .join("");
  }
  $("summary").innerHTML += `<small>${teamNote}</small>`;
  const lead = c.teams?.filter((t) => t[0] !== "Unallocated" && num(t[3]) > 0)[0];
  const suggestion =
    lead && num(c.change) > 0
      ? `<p><b>Review ${esc(lead[0])} usage first.</b> This team had the largest recorded increase, up ${lead[3]} credits/day. Check whether that work will recur before asking for a reduction.</p>`
      : "";
  $("drivers").innerHTML =
    `<section class="card"><h2>${a}–${b} compared with ${d}–${e}</h2>${intro}${suggestion}<p>${teamNote}</p>` +
    (c.teams
      ? table(
          ["Team", "Prior / day", "Recent / day", "Change / day"],
          c.teams.map(([n, x, y, z]) => [n, x, y, signed(z)]),
        )
      : "") +
    `</section><section class="card"><h2>Daily contributions</h2><p>Each pair contributes its difference divided by ${m.window} to the change in daily average. Values are rounded for display.</p>` +
    table(
      ["Prior", "Credits", "Recent", "Credits", "Difference", "Contribution / day"],
      c.daily.map(([p, x, r, y, z, q]) => [dt(p), x, dt(r), y, signed(z), signed(q)]),
    ) +
    "</section>";
}
function renderHistory(m) {
  const h = m.history;
  $("backtest").innerHTML =
    `<section class="card"><h2>${m.demo ? "Separate fictional cycle" : "Completed cycle"} · ${dt(m.cycleStart)} – ${dt(m.end, true)}</h2>` +
    (h
      ? `<p>Actual finish · ${h.total} credits · $${h.cost} overage. Each of ${h.count} forecasts used only data available before its cutoff. ${h.eligible} were eligible for warning scoring.</p>` +
        table(
          ["Method", "Mean absolute error (credits)", "Warnings", "False warnings", "Missed warnings"],
          h.rows,
        ) +
        "<p>Warning scoring stops once an overage is observed. Forecasts from one cycle are related and cannot establish future accuracy.</p>"
      : "<p>Replay a completed cycle with --as-of set to the day after cycle end. The cycle must be longer than the recent window.</p>") +
    "</section>";
}
function draw() {
  const svg = $("svg"),
    W = svg.clientWidth,
    H = svg.clientHeight;
  if (!model || !W) return;
  $("tip").hidden = true;
  const m = model,
    pts = m.points,
    n = pts.length,
    cut = n - m.days - 1;
  const same = pts[n - 1].exact === pts[n - 1].exactPlan;
  const labels = document.querySelectorAll(".legend span");
  labels[1].hidden = !m.days;
  labels[2].hidden = !m.days || same;
  labels[1].textContent = same ? "Baseline = plan" : "Baseline";
  const small = W < 510,
    left = small ? 34 : 53,
    right = W - (small ? 18 : 24),
    bottom = H - 27;
  const peak = Math.max(m.ceiling, pts[n - 1].value, pts[n - 1].plan);
  const unit = 10 ** Math.floor(Math.log10(peak / 4));
  const step = [1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10].find((i) => i * unit >= peak / 4) * unit;
  const top = small ? 49 : 39;
  const x = (i) => left + ((right - left) * i) / Math.max(n - 1, 1);
  const y = (v) => bottom - ((bottom - top) * v) / (step * 4);
  const text = (a, b, t, color = "#636b81", anchor = "middle", weight = 450) =>
    `<text x="${a}" y="${b}" text-anchor="${anchor}" font-weight="${weight}" fill="${color}" font-size="${small ? 10 : 12}">${t}</text>`;
  const line = (a, b, c, d, color, dash = "") =>
    `<line x1="${a}" y1="${b}" x2="${c}" y2="${d}" stroke="${color}" stroke-dasharray="${dash}"/>`;
  let out = `<defs><linearGradient id="area" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#684af2" stop-opacity=".19"/><stop offset="1" stop-color="#684af2" stop-opacity=".01"/></linearGradient></defs>`;
  for (let i = 0; i <= 4; i++) {
    const h = y(i * step);
    out +=
      line(left, h, right, h, "#e8eaf2") +
      text(
        left - 8,
        h + 4,
        (i * step).toLocaleString("en-US", {
          notation: small ? "compact" : "standard",
          maximumSignificantDigits: 5,
        }),
        "#606983",
        "end",
      );
  }
  const amount = Math.min(n, small ? 4 : 7);
  for (let i = 0; i < amount; i++) {
    const j = Math.round((i * (n - 1)) / Math.max(1, amount - 1));
    out += text(x(j), bottom + 21, dt(pts[j].day));
  }
  const level = y(m.ceiling);
  out += line(left, level, right, level, "#7d8092", "5 4");
  const point = (i, key) => x(i) + "," + y(pts[i][key]);
  const trace = (a, b, key) =>
    pts
      .slice(a, b + 1)
      .map((_, i) => point(a + i, key))
      .join(" ");
  const actual = trace(0, cut, "value");
  out += `<polygon points="${left},${bottom} ${actual} ${x(cut)},${bottom}" fill="url(#area)"/>`;
  function series(points, end, key, color, dash) {
    out += `<polyline points="${points}" fill="none" stroke="${color}" stroke-width="2.8" stroke-linejoin="round" stroke-linecap="round" stroke-dasharray="${dash}"/><circle cx="${x(end)}" cy="${y(pts[end][key])}" r="4.6" fill="${color}" stroke="white" stroke-width="2"/>`;
  }
  if (m.days) {
    series(trace(cut, n - 1, "value"), n - 1, "value", "#dc6320", "7 6");
    if (pts[n - 1].exact !== pts[n - 1].exactPlan)
      series(trace(cut, n - 1, "plan"), n - 1, "plan", "#069570", "4 4");
  }
  series(actual, cut, "value", "#6545df", "");
  const label = `${m.allowance} limit`;
  const ly = level < top + 5 ? level + 15 : level - 7;
  out +=
    `<rect x="${left}" y="${ly - 12}" width="${label.length * (small ? 5.4 : 6.8) + 10}" height="16" rx="4" fill="white" opacity=".94"/>` +
    text(left + 4, ly, label, "#555e73", "start", 550);
  let last = -Infinity;
  for (const [day, tag, ink, bg] of [
    [m.deadline, "Act by", "#5238c7", "#eee9ff"],
    [m.crossing, "Over", "#ac430f", "#ffeddf"],
  ]) {
    if (!day) continue;
    const pos = x(pts.findIndex((p) => p.day === day)),
      w = small ? 88 : 110;
    const mid = Math.min(W - w / 2, Math.max(w / 2, pos)),
      h = mid - w / 2 < last + 4 ? 24 : 0;
    last = mid + w / 2;
    out +=
      line(pos, h + 22, pos, bottom, ink + "77", "3 4") +
      `<rect x="${mid - w / 2}" y="${h}" width="${w}" height="22" rx="6" fill="${bg}"/>` +
      text(mid, h + 15, `${tag} ${dt(day)}`, ink, "middle", 600);
  }
  svg.innerHTML = out + '<g id="marker"></g>';
  svg.onpointermove = (ev) => {
    const i = Math.max(
      0,
      Math.min(
        n - 1,
        Math.round(((ev.clientX - svg.getBoundingClientRect().left - left) * (n - 1)) / (right - left)),
      ),
    );
    const p = pts[i];
    $("marker").innerHTML = line(x(i), top, x(i), bottom, "#31354a");
    $("tip").innerHTML =
      `<b>${dt(p.day)}</b><br>${i <= cut ? "Actual" : "Baseline"} · ${p.display}` +
      (i > cut ? `<br>Plan · ${p.displayPlan}` : "");
    $("tip").hidden = false;
    $("tip").style.left =
      Math.max(
        0,
        Math.min(W - $("tip").offsetWidth, x(i) + (x(i) > W / 2 ? -$("tip").offsetWidth - 8 : 8)),
      ) + "px";
  };
  svg.onpointerleave = () => {
    $("tip").hidden = true;
    $("marker").replaceChildren();
  };
}
new ResizeObserver(draw).observe($("plot"));
function openDialog(title, content) {
  $("dialogTitle").textContent = title;
  $("contents").innerHTML = content;
  $("modal").showModal();
}
$("close").onclick = () => $("modal").close();
$("table").onclick = () =>
  openDialog(
    "Daily values",
    `<p>Exact cumulative credits. Fractions preserve repeating values. Daily pace follows the plan and is rounded for display.</p>` +
      table(
        ["UTC day", "Stage", "Daily pace", "Actual / baseline", "Actual / plan"],
        model.points.map((p) => [
          p.day,
          p.day < model.cutoff ? "Actual" : "Projected",
          p.daily,
          p.exact,
          p.exactPlan,
        ]),
      ),
  );
function download(name, data, type) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([data], { type }));
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
$("save").onclick = () =>
  download(
    "credit-plan-" + model.cutoff + ".json",
    JSON.stringify(model.snapshot, null, 2),
    "application/json",
  );
function brief(m) {
  const next = new Date(m.cutoff + "T00:00Z");
  next.setUTCDate(next.getUTCDate() + 1);
  const lines = [
    `ChatGPT credit budget · ${m.source} · As of ${m.cutoff} UTC`,
    `Cycle ${m.cycleStart} to ${m.end}. Through ${m.through}, ${m.used} of ${m.allowance} credits used. Estimated overage so far $${m.incurred}.`,
    "",
    ...decision(m),
    evidence(m),
    "",
    `Baseline — ${m.scenarios[m.scenario].name}, ${m.pace} credits/day. Estimated finish ${m.baseline} credits and $${m.projected} total overage.`,
  ];
  if (m.days)
    lines.push(
      `Proposed — switch on ${m.start} to ${m.target} credits/day. Minimum sustainable pace ${m.floor || "unspecified"}. Finish at ${m.finish} credits and $${m.planned} total overage. ${m.first ? "First above allowance on " + m.first + "." : "Within allowance."}`,
      `Estimated difference vs. baseline — $${m.difference} ${m.more ? "higher" : "lower"} overage. ${m.feasible ? "Maximum safe pace at switch is " + m.safe + "/day." : "No feasible target for this date under these assumptions."}`,
      `Review again on ${next.toISOString().slice(0, 10)} UTC after completed data arrives.`,
    );
  lines.push(
    "",
    `Rate $${m.price} per excess credit, excluding taxes. Constant pace assumptions may change. These estimates do not enforce limits or prove savings.`,
  );
  return lines.join("\n");
}
$("brief").onclick = () => {
  const content = brief(model);
  openDialog(
    "Budget brief",
    '<pre id="text"></pre><div class="actions"><button class="primary" id="copy">Copy brief</button><button id="download">Download text</button></div>',
  );
  $("text").textContent = content;
  $("copy").onclick = async () => {
    try {
      await navigator.clipboard.writeText(content);
      $("copy").textContent = "Copied";
    } catch {
      $("copy").textContent = "Select the text to copy manually";
    }
  };
  $("download").onclick = () => download("budget-brief-" + model.cutoff + ".txt", content, "text/plain");
};
async function compare(file) {
  const id = ++revision;
  $("review").textContent = "Comparing completed days…";
  try {
    if (file?.size > 1800000) throw Error("Plan exceeds the 1.8 MB import limit.");
    const saved = file ? JSON.parse(await file.text()) : loadedPlan || model.snapshot;
    const c = await post("compare", { saved, later: !file });
    if (id !== revision) return;
    if (file) {
      loadedPlan = saved;
      $("later").textContent = "Replay loaded plan a week later →";
    }
    $("review").innerHTML =
      `<section class="card"><h2>${file ? "Plan review" : "Demo replay · One week later"}${c.rows.length ? " · Through " + dt(c.rows.at(-1)[0], true) : ""}</h2>
    <p>Original baseline on ${dt(c.cutoff)} · ${c.name} at ${c.pace}/day → ${c.baseline} credits ($${c.baselineCost} overage). Original plan · ${c.target}/day from ${dt(c.start)}, finishing at ${c.original}. Minimum ${c.floor || "unset"}.</p>
    <div class="stats">${metric("Actual vs. plan", signed(c.drift), "credits since cutoff", num(c.drift) > 0 ? "orange" : "green")}${metric("Revised finish", c.finish, "$" + c.cost + " overage")}${metric("Safe daily pace", c.safe || "—", c.below ? "Below original minimum" : "Remaining days")}</div>
    <p>${c.rows.length ? "Revised finish keeps the original path for remaining days." : "No later completed days yet. Load this file again after refreshing the source."} Drift is measured against a plan and does not prove savings.</p>` +
      table(["Date", "Baseline", "Target", "Actual", "Drift"], c.rows) +
      "</section>";
  } catch (e) {
    if (id === revision) $("review").textContent = "Unable to compare. " + e.message;
  }
}
$("upload").onchange = () => {
  const file = $("upload").files[0];
  if (file) compare(file);
  $("upload").value = "";
};
$("later").onclick = () => compare();
load();
