import { esc } from "/decisions/ui.js";
import { action, api, n, rows } from "./common.js";
import { stresses } from "./compare.js";

const evidence = '<button class="link" data-record-proof>View record →</button>';
const effect = (net, m) => net ? m(Math.abs(net)) + (net > 0 ? " less" : " more") : "no change";
const allIn = p => BigInt(p.after) + BigInt(p.fee);

function paired(r) {
  const q = r.quality;
  if (!q) return "<p>Add paired tests of both model versions on the same work.</p>";
  const precision = q.bound == null
    ? "No valid risk bound for this sample."
    : `The one-sided 95% upper bound is about ${(100 * q.bound).toFixed(3)}% (1 − 0.05^(1/${q.base})), assuming a common risk across independent representative baseline passes.`;
  return `<p>${esc(q.dataset)} · ${esc(q.evaluator)} · ${esc(r.assumptions.region)} · tested ${esc(r.tested)}</p>
    ${rows({
      "New failures / new passes": n(q.lost) + " / " + n(q.gained),
      "Critical misses": n(q.criticalCount),
      "p95 including fallback": n(q.before) + " → " + n(q.latency) + " ms",
      "Observed fallbacks": n(q.fallbackCount) + " / " + n(q.count) + " (" + n(100 * q.fallbackCount / q.count) + "%)",
      "Legacy screening": q.legacyPass ? "Passed" : "Failed",
    })}
    <p>${esc(q.reasons.join(" · "))}</p>
    <p>${precision} We set a 1% risk limit for losing a previously passing outcome. That requires at least 299 qualifying baseline passes and no losses. Tests cannot guarantee future quality or cover untested groups.</p>`;
}

function perOutcome(amount, count, m) {
  if (!count) return "Unavailable";
  const value = (2n * BigInt(amount) + BigInt(count)) / (2n * BigInt(count));
  return amount && !value ? "under "+m(1) : m(value);
}

function calculation(r, p, percent, m) {
  const t = r.assumptions;
  const route = p.action !== "clean";
  const clean = p.action !== "route";
  const original = r.requests - p.skipped - p.routed + p.fallbacks;
  const units = BigInt(original) * BigInt(t.baseUnits) + BigInt(p.routed) * BigInt(t.candidateUnits);
  const stress = Object.entries(p.stress)
    .filter(([k]) => route || k !== "More fallbacks")
    .map(([k, v]) => [stresses[k], effect(v, m)]);
  return `<div class="trialGrid"><div>
    <h4>Price the whole contract</h4>
    <p>Assume steady demand. Apply ${percent}% × ${Math.max(0, t.days - t.activationDays)}/${t.days} days after setup to ${clean ? n(r.duplicates) + " duplicates" : ""}${clean && route ? " and " : ""}${route ? n(r.eligible - (clean ? r.overlap : 0)) + " eligible calls" : ""}${clean && route ? " after excluding " + n(r.overlap) + " overlapping calls" : ""}. Round down each count.${route ? " Return " + n(t.fallbackBps / 100) + "% of switched calls to the original model, rounded up." : ""}</p>
    <p>${n(original)} original attempts × ${n(t.baseUnits)}${route ? " + " + n(p.routed) + " candidate attempts × " + n(t.candidateUnits) : ""} = ${n(units)} contract units. ${t.tier ? "First " + n(t.tier) + " at " + m(t.price) + ", then " + m(t.tail) + " per unit." : n(t.pool) + " included, then " + m(t.price) + " per unit."} Apply the ${m(t.minimum)} minimum, then add ${m(t.fixed)} fixed.</p>
    <p>Recurring service at identical volume and timing would mean ${effect(p.before - p.after, m)}. Charge setup once per action affecting any calls. Net reduction = ${m(p.before)} − ${m(p.after)} − ${m(p.fee)} = ${m(p.net)}.</p>
    ${r.outcomes ? `<p>Per distinct success, approximately ${perOutcome(p.before,r.outcomes,m)} → ${perOutcome(allIn(p),r.outcomes,m)} with setup. Assumes the same ${n(r.outcomes)} successful outcomes, counted once across retries.</p>` : ""}
    <h4>First period vs. current cost</h4>${rows(Object.fromEntries(stress))}
    <small>Each test changes one assumption. Adoption rounds down to whole percentages.</small>
  </div><div>
    <h4>${route ? "Paired outcomes" : "Duplicate checks"}</h4>
    ${route ? paired(r) : "<p>Only confirmed duplicates qualify. Keep genuine retries and verify each distinct successful outcome against the original work.</p>"}
    ${evidence}
  </div></div>`;
}

function quality(r, route, first) {
  if (!route)
    return `<h3>Keep ${esc(r.model)}</h3><p>Skip only verified duplicates. Check that they share the same outcome before removing them.</p>${
      r.eligible && r.candidate && !r.plans.some(x => x.action === "route")
        ? "<p>The model switch is blocked. Choose “Switch eligible calls” to check why.</p>"
        : ""}`;
  const q = r.quality;
  const heading = `<h3>${esc(r.model)} → ${esc(r.candidate || "Unspecified candidate")}</h3>`;
  if (!q) return heading + "<p><b>Keep current routing.</b> Upload matched quality tests for both model versions before considering a switch.</p>";
  const issue = q.criticalCount ? "Critical failure." :
    q.lost ? "Previously passing work failed." :
    q.latency > q.ceiling ? "Response time exceeded " + n(q.ceiling) + " ms including fallback." :
    esc(q.reasons[0] || "Check the paired evaluation.") + ".";
  const verdict = q.strictPass
    ? "No regressions observed in these tests. Future quality is uncertain."
    : r.investigate
      ? (first == null ? "Keep current routing." : "Investigate offline only.") +
        " Verify independent, representative sampling before a pilot."
      : "Switch blocked. " + issue;
  const count = (x, label, ending = "es") => n(x) + " " + label + (x === 1 ? "" : ending);
  return heading + `<p>${n(q.count)} paired tests · ${n(q.base)} → ${n(q.passed)} passes<br>
    ${count(q.lost, "new failure", "s")} · ${count(q.gained, "new pass")} · ${count(q.criticalCount, "critical miss")}</p>
    <p><strong>${verdict}</strong>${q.lost && q.legacyPass ? " Legacy screening passed despite the loss." : ""}</p>`;
}

function safeguards(r, p, m) {
  const limits = p.action === "clean" ? "" :
    ` Freeze both versions and the rubric. Retest offline on fresh independent, representative outcomes with at least 299 baseline passes. Require ≥95% passing, no new failures or critical misses, p95 ≤450 ms including fallback, and ${n(r.assumptions.fallbackBps / 100)}% fallback to the current model.`;
  const duplicates = p.action === "route" ? "" : " Verify duplicate IDs and preserve every distinct outcome.";
  return `${limits}${duplicates} Stop on any breach, scope change or cost above ${m(allIn(p))} for this work. Keep current routing and review with the owner after the test. Require separate independent validation before promotion.`;
}

// The copy path takes only fixed text and numeric aggregates. Never interpolate
// the workflow, owner, model, source or free-form reasons into a clipboard note.
function receipt(c, r, p, percent, allowed, constraint) {
  const { m, v, settings: s } = c;
  const bill = BigInt(v.amount) - BigInt(p.net);
  const hasTarget = v.budget != null || s.budget !== v.amount || s.reserve;
  const gap = bill - BigInt(s.budget) + BigInt(s.reserve);
  const against = !hasTarget ? "" : gap === 0n ? " · on target" :
    " · " + m(gap < 0 ? -gap : gap) + (gap > 0 ? " over " : " under ") + m(s.budget - s.reserve) + (s.reserve ? " target after reserve" : " budget");
  const whole = `This change alone · Whole bill ${m(bill)}${against}`;
  const result = effect(p.net, m);
  const count = [
    p.action !== "route" && n(p.skipped) + " skipped",
    p.action !== "clean" && n(p.routed) + " switched",
    p.action !== "clean" && n(p.fallbacks) + " fallbacks",
  ].filter(Boolean).join(" · ");
  const status = p.action !== "clean" && !r.quality?.strictPass
    ? r.investigate ? "Offline estimate only" : "Switch blocked · estimate only"
    : "Simulation only";
  const scenario = `<p class="trialResult">At ${percent}%, <strong>${result}</strong> this period.</p>
    <small>${status} · ${count}</small>
    ${rows({
      "Current cost": m(p.before),
      "Service + setup": m(p.after) + " + " + m(p.fee),
      "First period": m(allIn(p)),
    })}
    <p>${whole}</p>`;
  const change = percent ? action[p.action] + " at " + percent + "% · " + count : "No calls changed";
  const note = `${status}. ${allowed ? "Review locally." : "Keep current configuration."} ${constraint}
    Scenario — ${change}. ${n(r.eligible)} eligible to switch, ${n(r.protected)} protected.
    Current ${m(p.before)}. Service ${m(p.after)} plus ${m(p.fee)} setup = ${m(allIn(p))} in the first period (${result}). ${whole} vs. ${m(v.amount)} recorded.
    ${percent ? safeguards(r, p, m) : ""} No live change or verified savings.`.replace(/\s+/g, " ");
  return { scenario, note };
}

function restriction(c, r, p, percent) {
  const { ceiling, exclude } = c.settings;
  if (!percent) return "";
  if (exclude.includes(r.id)) return "Protected in Plan settings.";
  if (ceiling != null && p.fee > ceiling) return "Setup exceeds the " + c.m(ceiling) + " limit.";
  if (percent > r.assumptions.rollout) return "Outside the supplied " + r.assumptions.rollout + "% limit.";
  if (p.action === "both" && !(p.skipped && p.routed)) return "Only one action applies at this step.";
  if (p.net <= 0) return "No reduction after setup at this step.";
  return "";
}

function nextStep(c, r, p, percent, el) {
  const constraint = restriction(c, r, p, percent);
  const eligible = r.plans.some(x => x.action === p.action) &&
    (p.action === "clean" || r.quality?.strictPass);
  const allowed = eligible && percent > 0 && !constraint;
  const reason = eligible ? constraint : "Strict quality requirements unmet. " + constraint;
  const { scenario, note } = receipt(c, r, p, percent, allowed, reason);
  el(".scenario").innerHTML = scenario;
  el(".math > div").innerHTML = calculation(r, p, percent, c.m);
  el(".note p").textContent = note;
  const copy = el("[data-copy]");
  copy.textContent = "Copy note";
  copy.onclick = async () => {
    try {
      await navigator.clipboard.writeText(note);
      if (el(".note p")?.textContent === note) copy.textContent = "Copied";
    } catch {
      if (el(".note p")?.textContent === note) copy.textContent = "Select the text to copy";
    }
  };
  const review = el("[data-select]");
  review.hidden = !allowed;
  review.onclick = allowed ? async () => {
    review.disabled = true;
    const root = review.closest(".trial");
    const clicked = review.onclick;
    const current = () => root.isConnected && review.isConnected && review.onclick === clicked;
    try {
      await c.select({ id: r.id, action: p.action, percent, base: c.v.fingerprint },
        current);
    } catch {
      if (current()) el(".trialLimit").textContent = "Review unavailable. Recheck the source and limits.";
    } finally {
      review.disabled = false;
    }
  } : null;
  el(".trialLimit").textContent = constraint;
}

function draw(c, r, data, kind, body, percent) {
  const { m } = c;
  const { steps, first } = data;
  const route = kind !== "clean";
  const even = steps[100].net === 0 && steps[100].fee > 0;
  const point = first == null
    ? (even ? "Full adoption breaks even. " : "") + "No whole percentage lowers the bill."
    : `First reduction at ${first}% · ${m(steps[first].net)} less.`;
  const pilot = steps[10].net < 0 ? " A 10% pilot costs " + m(-steps[10].net) + " more." : "";
  const pool = steps[100].freed > 0 && steps[100].before === steps[100].after
    ? "<p>" + (BigInt(r.requests) * BigInt(r.assumptions.baseUnits) <= BigInt(r.assumptions.pool)
      ? "Both options fit the paid allowance." : "Full adoption frees units without lowering the service charge.") +
      " Full setup adds " + m(steps[100].fee) + ".</p>" : "";
  body.innerHTML = `<div class="trialGrid">
    <div>
      <h3>What if we changed this work?</h3>
      <div class="trialControls" role="group" aria-label="Share of eligible work">
        <button data-route="0">Keep</button><button data-route="10">10%</button><button data-route="100">Full</button>
        <select data-step aria-label="Exact adoption percentage">${steps.map((_, i) => `<option value="${i}">${i}%</option>`).join("")}</select>
      </div>
      <div class="scenario" role="status" aria-atomic="true"></div>
      <small>${point}${pilot}</small>
    </div>
    <div>
      ${quality(r, route, first)}
      <small>${n(r.requests)} calls · ${route ? n(r.eligible) + " eligible" : n(r.duplicates) + " duplicates"} · ${n(r.protected)} protected</small>
      ${pool}
      <p class="trialLimit" role="status"></p>
      <button data-select class="primary" hidden>Review simulation →</button>
      <small>No live change. Protected calls stay put.</small>
    </div>
  </div>
  <details class="math"><summary>Check the math</summary><div></div></details>
  <details class="note"><summary>Preview budget owner note</summary>
    <p></p><button data-copy>Copy note</button> <small>Labels omitted. Nothing sent.</small>
  </details>`;
  const el = selector => body.querySelector(selector);
  const exact = el("[data-step]");
  const buttons = body.querySelectorAll("[data-route]");
  function show(i) {
    exact.value = i;
    buttons.forEach(b => b.setAttribute("aria-pressed", String(+b.dataset.route === i)));
    nextStep(c, r, steps[i], i, el);
  }
  exact.onchange = () => show(+exact.value);
  buttons.forEach(b => b.onclick = () => show(+b.dataset.route));
  show(percent);
}

export function trial(c, r, root) {
  const kinds = ["route", "clean", "both"].filter(k =>
    r.plans.some(p => p.action === k) || (k === "route" && r.projection));
  root.onclick = event => {
    if (event.target.closest("[data-record-proof]")) c.evidence(r);
  };
  root.onkeydown = event => {
    const open = event.target.closest("details[open]");
    if (event.key === "Escape" && root.contains(open)) {
      event.stopPropagation();
      open.open = false;
      open.querySelector("summary").focus();
    }
  };
  if (!kinds.length) {
    root.innerHTML = `<div class="trialGrid"><div>
      <h3>${esc(r.model || "Model unavailable")}</h3>
      <p>${esc(r.provider)} · ${esc(r.product)} · ${r.owner ? "Owner " + esc(r.owner) : "Owner unknown"}</p>
      ${rows({ "Requests": n(r.requests), "Eligible": n(r.eligible), "Protected": n(r.protected) })}
    </div><div>
      <h3>Keep current setup</h3>
      <p>${esc(r.reasons.join(" · "))}</p>${evidence}
    </div></div>`;
    return;
  }
  let kind = r.pick?.action ?? kinds[0], percent = r.assumptions.rollout;
  root.innerHTML = (kinds.length > 1 ?
    `<label>Compare <select data-action>${kinds.map(k => `<option value="${k}" ${kind === k ? "selected" : ""}>${action[k]}</option>`).join("")}</select></label>` : "") + "<div></div>";
  const body = root.lastElementChild;
  let generation = 0;
  async function load() {
    const sequence = ++generation;
    body.innerHTML = '<p role="status">Checking contract prices…</p>';
    try {
      const { v } = c;
      const data = await api({ op: "trial", snapshot: [v.fingerprint, v.current],
        id: r.id, action: kind, ...(c.upload ? { upload: c.upload } : {}) });
      if (body.isConnected && sequence === generation) draw(c, r, data, kind, body, percent);
    } catch {
      if (body.isConnected && sequence === generation) {
        body.innerHTML = `<p role="alert">Cannot price this change. Check the contract or refresh the source.</p>
          <button data-retry>Try again</button> ${evidence}`;
        body.querySelector("[data-retry]").onclick = load;
      }
    }
  }
  const selector = root.querySelector("[data-action]");
  if (selector) selector.onchange = () => {
    percent = Number(body.querySelector("[data-step]")?.value ?? percent);
    kind = selector.value;
    load();
  };
  return load();
}
