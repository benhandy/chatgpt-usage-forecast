import { esc } from "/decisions/ui.js";
import { action, api, n, period, rows } from "./common.js";
import { stresses } from "./compare.js";

const evidence = '<button class="link" data-record-proof>View record →</button>';
const goals = { budget: "Meet budget with the least change", savings: "Lower the first bill" };
const count = (x, unit) => n(x) + " " + unit + (x === 1 ? "" : "s");
const effect = (net, m) => net ? m(net > 0 ? net : -net) + (net > 0 ? " less" : " more") : "no change";
const allIn = p => BigInt(p.after) + BigInt(p.fee);
const affected = p => p.routed + p.skipped;
const target = c => c.settings.reserve ? "target after reserve" : "budget";

function balance(c, gap) {
  if (gap == null) return "";
  const x = BigInt(gap);
  return (x === 0n ? "exactly on " : c.m(x < 0n ? -x : x) + (x > 0n ? " over " : " under ")) + target(c);
}

function change(p, r) {
  const active = r.assumptions.activationDays ? " during active days" : "";
  if (!p.percent) return "Keep";
  if (p.action === "clean") return `Remove ${p.percent}% of verified duplicates${active}`;
  if (p.action === "route") return `Switch ${p.percent}% of eligible calls${active}`;
  return `Remove ${p.percent}% of verified duplicates and switch ${p.percent}% of other eligible calls${active}`;
}

function cohort(r, kind) {
  const parts = [];
  if (kind !== "route") parts.push(count(r.duplicates, "verified duplicate"));
  if (kind !== "clean")
    parts.push(count(r.eligible - (kind === "both" ? r.overlap : 0), kind === "both" ? "other eligible call" : "eligible call"));
  const t = r.assumptions;
  if (t.activationDays) parts.push(Math.max(0, t.days - t.activationDays) + " of " + t.days + " days active");
  return parts.join(" · ") + ` · ${n(r.protected)} protected`;
}

function qualityIssue(r) {
  const q = r.quality;
  if (!q) return "Add paired tests of both model versions on the same work before switching.";
  const has = reason => q.reasons.includes(reason);
  if (q.criticalCount) return `${count(q.criticalCount, "critical failure")} in testing. Fix and retest before switching.`;
  if (q.lost) return `${count(q.lost, "new failure")} on previously passing work. ${q.legacyPass ? "Legacy screening passed despite the loss. " : ""}Fix and retest before switching.`;
  if (q.latency > q.ceiling) return `Response time reached ${n(q.latency)} ms at the 95th percentile. Retest at or below ${n(q.ceiling)} ms including retries.`;
  if (has("Evaluation outside 30-day window")) return "Tests fall outside the 30-day window. Run a fresh paired evaluation before switching.";
  if (has("Fallback rate differs from paired evidence")) return "The share sent back to the original model differs from pricing. Reconcile it with the tests.";
  if (has("Below quality floor")) return "Too few test cases passed. Fix and retest for at least 95% passing.";
  if (q.base < 299) return `Only ${n(q.base)} baseline passes. Validate a fresh sample with at least 299 and no new failures.`;
  if (r.investigate) {
    const held = q.count === q.base ? `All ${n(q.count)} tests still passed` : `All ${n(q.base)} baseline passes held`;
    return held + ", but we can’t tell whether they represent real work. Validate a fresh, independent sample before switching.";
  }
  if (has("Model or workflow mismatch") || has("Residency mismatch") || q.reasons.some(x => x.startsWith("Validation ")))
    return "The tests don’t match this switch. Match the workflow, region, model versions, dataset and scoring rules.";
  return "Lock the candidate and test plan first. Validate fresh, independent cases that represent eligible work.";
}

function keepReason(c, r, a) {
  const t = r.assumptions;
  switch (a.reason) {
    case "met": return `The bill is already ${balance(c, a.choice.gap)}. No calls need to change.`;
    case "quality": return qualityIssue(r);
    case "excluded": return "This record is protected. Check exclusions in Plan settings.";
    case "ceiling": return `Setup would exceed the ${c.m(c.settings.ceiling)} limit. Check fees with the owner.`;
    case "cap": return `No change lowers the bill within the ${t.rollout}% limit. Check the supplied rollout and setup costs.`;
    case "slow": return "No eligible change lowers the bill at both speeds. Check the rollout timing and setup costs.";
    case "cost": return (a.breakEven ? `A rollout at the ${t.rollout}% limit can break even. ` : "") +
      "No eligible change lowers the bill after setup. Check fees and contract minimums.";
    default: {
      if (t && r.duplicates && !t.attested) return "Check that duplicates share a successful outcome, then confirm permission to remove them.";
      if (t && !r.eligible) return "No calls qualify. Check the eligible and protected counts with the owner.";
      return (r.reasons[0] || "No independent price available") + ". Check the record and supply updated evidence.";
    }
  }
}

function smaller(c, a) {
  const p = a.previous;
  if (!p) return "";
  const at = p.percent ? `At ${p.percent}%` : "With no change";
  if (p.action === "both" && p.percent && !(p.skipped && p.routed)) return at + ", only part of the combination applies.";
  if (a.status === "fit") {
    if (a.slow && p.percent && p.slowGap > 0)
      return `A ${p.percent}% plan would reach just ${p.slowPercent}% and leave you ${balance(c, p.slowGap)}.`;
    return `${at}, you’d still be ${balance(c, p.gap)}.`;
  }
  if (a.slow) return `${at}, the higher of the two bills would be ${c.m(Math.max(p.bill, p.slowBill))}.`;
  return `${at}, the first bill would be ${c.m(p.bill)} (${effect(p.net, c.m)}).`;
}

function shortfall(c, a) {
  const { gap, slowGap } = a.choice;
  return "Still " + balance(c, a.slow && slowGap > gap ? slowGap : gap) +
    (a.slow ? slowGap > gap ? " at the slower pace" : " as planned" : "");
}

function recommendation(c, r, a) {
  const p = a.choice;
  if (a.status === "keep") return keepReason(c, r, a);
  if (a.status === "partial") {
    const limit = r.assumptions.rollout;
    const scope = limit < 100 && limit === p.percent ? ` within the ${limit}% limit` : " on this record alone";
    return `${change(p, r)}. That’s the closest you can get${scope}${a.slow ? " across both tests" : ""}.`;
  }
  if (a.status === "save") {
    const best = a.slow ? Math.min(p.net, p.slowNet) : p.net;
    return a.slow ? `The first bill falls by at least ${c.m(best)} in both tests after setup. No eligible option here does better across both.` :
      `That’s ${c.m(best)} less on the first bill after setup, the largest reduction for this record.`;
  }
  if (a.slow) return `At a slower rollout of ${p.slowPercent}%${r.assumptions.activationDays ? " during active days" : ""}, the first bill is ${balance(c, p.slowGap)} after setup. ${smaller(c, a)}`;
  return `That puts the first bill ${balance(c, p.gap)} after setup. ${smaller(c, a)}`;
}

function stress(c, r, p) {
  const result = p.slowGap == null ? effect(p.slowNet, c.m) : balance(c, p.slowGap);
  return `At ¾ of the rollout (rounded down to ${p.slowPercent}%${r.assumptions.activationDays ? " during active days" : ""}), the bill would be ${c.m(p.slowBill)} · ${result}.`;
}

function restriction(c, r, p) {
  if (!p.percent) return "";
  const { ceiling, exclude } = c.settings;
  if (p.action !== "clean" && !r.quality?.strictPass) return "Switch blocked. " + qualityIssue(r);
  if (!r.plans.some(x => x.action === p.action)) return "Unsupported change. Check the record.";
  if (exclude.includes(r.id)) return "Protected in Plan settings.";
  if (ceiling != null && p.fee > ceiling) return "Setup exceeds the " + c.m(ceiling) + " limit.";
  if (p.percent > r.assumptions.rollout) return "Outside the supplied " + r.assumptions.rollout + "% limit.";
  if (p.action === "both" && !(p.skipped && p.routed)) return "Both actions must change calls at this step.";
  if (p.net <= 0) return "No reduction after setup at this step.";
  return "";
}

// The server prices every step. Only compare exact amounts from the same record.
function preview(c, a, step, percent) {
  const slowNet = step.stress["Slower adoption"];
  const bill = BigInt(c.v.amount) - BigInt(step.net);
  const slowBill = BigInt(c.v.amount) - BigInt(slowNet);
  const gap = x => a.target == null ? null : x - BigInt(a.target);
  return { ...step, percent, bill, gap: gap(bill), slowPercent: Math.floor(3 * percent / 4),
    slowBill, slowNet, slowGap: gap(slowBill) };
}

function comparison(c, a, p) {
  const rec = a.choice;
  const calls = affected(p) - affected(rec);
  const score = x => BigInt(a.slow ? Math.min(x.net, x.slowNet) : x.net);
  const extra = score(p) - score(rec);
  const quantity = calls ? n(Math.abs(calls)) + (calls > 0 ? " more" : " fewer") + (Math.abs(calls) === 1 ? " call" : " calls") : "the same number of calls";
  const compared = a.status === "fit" && calls > 0 ? "than needed to meet this budget" : "vs. the recommendation";
  if ((!rec.percent && !p.percent) || (p.action === rec.action && p.percent === rec.percent))
    return "This preview matches the recommendation.";
  if (!rec.percent) return `${volumes(p)}. ${p.net ? "The first bill would be " + effect(p.net, c.m) + " than today." : "The bill would stay the same."}` +
    (a.slow ? " At the slower pace, " + effect(p.slowNet, c.m) + "." : "");
  return `You’d change ${quantity} ${compared}. ${a.slow ? "Across both tests, the higher bill" : "The bill"} would be ${extra ? effect(extra, c.m) + " than the recommendation" : "unchanged"}.`;
}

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
      "95th percentile including retries": n(q.before) + " → " + n(q.latency) + " ms",
      "Sent back to the original model": n(q.fallbackCount) + " / " + n(q.count) + " (" + n(100 * q.fallbackCount / q.count) + "%)",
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

function safeguards(r, p, m) {
  const limits = p.action === "clean" ? "" :
    ` Freeze both versions and the rubric. Retest offline on fresh independent, representative outcomes with at least 299 baseline passes. Require ≥95% passing, no new failures or critical misses, p95 ≤450 ms including retries, and ${n(r.assumptions.fallbackBps / 100)}% sent back to the original model.`;
  const duplicates = p.action === "route" ? "" : " Verify duplicate IDs and preserve every distinct outcome.";
  return `${limits}${duplicates} Stop on any breach or scope change. For this work, stop above ${m(allIn(p))} at ${p.percent}% or ${m(BigInt(p.before) - BigInt(p.slowNet))} at ${p.slowPercent}%. Reprice other volumes before proceeding. Restore the original setup and review with the owner. Require independent validation before expanding.`;
}

function volumes(p) {
  return [
    p.action !== "route" && n(p.skipped) + " skipped",
    p.action !== "clean" && n(p.routed) + " switched",
    p.action !== "clean" && n(p.fallbacks) + " sent back to the original model",
  ].filter(Boolean).join(" · ");
}

function limitText(c, r) {
  const s = c.settings;
  return `Rollout limit ${r.assumptions.rollout}% · ${s.ceiling == null ? "No setup limit" : "Setup limit " + c.m(s.ceiling)}${s.exclude.includes(r.id) ? " · Record protected" : ""}`;
}

function billText(c, p) {
  return c.m(p.bill) + (p.gap == null ? "" : " · " + balance(c, p.gap));
}

// Only fixed phrases, dates and aggregate figures cross the clipboard boundary.
// In particular, no identifiers, models, owners or free-form reasons.
function ownerNote(c, r, a, p, manual, constraint) {
  const { m, v } = c;
  const rec = a.choice;
  const summary = `Recommendation — ${a.status === "partial" ? shortfall(c, a) : change(rec, r)}. ${recommendation(c, r, a)}`;
  const goal = goals[a.goal] + (a.slow ? " at both speeds" : "");
  return `Simulation only · ${period(v.start, v.end)}. ${goal}. ${summary}
    ${manual ? "Manual preview — " + change(p, r) + ". " + (constraint ? "Hypothetical only. " + constraint : "") + " " + comparison(c, a, p) : ""}
    ${cohort(r, p.action)}. ${!p.percent ? "No calls changed." : manual && !rec.percent ? "" : volumes(p) + "."}
    This record alone — ${m(p.before)} recorded. ${m(p.after)} service plus ${m(p.fee)} setup = ${m(allIn(p))} in the first period (${effect(p.net, m)}).
    Whole bill ${billText(c, p)} vs. ${m(v.amount)} recorded. ${a.target == null ? "" : "Target " + m(a.target) + "."}
    ${p.percent ? stress(c, r, p) + safeguards(r, p, m) : ""} No live change or verified savings.`.replace(/\s+/g, " ");
}

function proof(c, r, a, data, p, manual) {
  const { m, v, settings: s } = c;
  const t = r.assumptions;
  const { steps, first } = data;
  const route = p.action !== "clean";
  const clean = p.action !== "route";
  const original = r.requests - affected(p) + p.fallbacks;
  const units = BigInt(original) * BigInt(t.baseUnits) + BigInt(p.routed) * BigInt(t.candidateUnits);
  const cases = Object.entries(p.stress)
    .filter(([k]) => route || k !== "More fallbacks")
    .map(([k, value]) => [stresses[k], effect(value, m)]);
  const scope = clean && route ? ` Exclude ${n(r.overlap)} overlapping calls from switching.` : "";
  const point = first == null ? "No whole percentage lowers the bill." :
    `First reduction at ${first}% · ${m(steps[first].net)} less${first > t.rollout ? " (above the limit)" : ""}.`;
  const cap = t.rollout === 100 ? "" : ` At the ${t.rollout}% limit, ${effect(steps[t.rollout].net, m)}.`;
  const allowance = steps[100].freed > 0 && steps[100].before === steps[100].after ?
    (BigInt(r.requests) * BigInt(t.baseUnits) <= BigInt(t.pool) ? " Both options fit the paid allowance." :
      " Full rollout frees units without lowering service cost.") : "";
  const concern = r.projection ? "<p><b>Switch blocked.</b> " + esc(qualityIssue(r)) + "</p>" : "";
  const checks = route ? `<p>${esc(r.model)} → ${esc(r.candidate || "Unspecified candidate")}</p>
    ${concern}
    ${r.quality ? `<p>${n(r.quality.count)} paired tests · ${n(r.quality.base)} → ${n(r.quality.passed)} passes</p>` : ""}
    ${paired(r)}` : concern;
  return `<div class="trialGrid"><div>
    <h4>Why this amount?</h4>
    <p>${goals[a.goal]}${a.slow ? " at both speeds" : ""}. ${a.status === "partial" ? shortfall(c, a) : change(a.choice, r)}. ${esc(recommendation(c, r, a))}
      ${a.status === "fit" ? "" : smaller(c, a)}</p>
    <p>Hold every other charge fixed. Count each original call once, including those sent back to the original model.
      ${a.status === "fit" ? "Changing more calls isn’t needed to reach the target." : ""}</p>
    <small>${limitText(c, r)}</small>
    <h4>${manual ? "Preview" : "First bill"} · ${change(p, r)}</h4>
    <p>${cohort(r, p.action)}. ${volumes(p)}.</p>
    ${rows({
      "Record today": m(p.before),
      "Service + setup": m(p.after) + " + " + m(p.fee),
      "First period": m(allIn(p)),
      "Service difference": effect(p.before - p.after, m),
      "Net after setup": effect(p.net, m),
      "Recorded bill": m(v.amount),
      ...(a.target == null ? {} : { [s.reserve ? "Budget − reserve" : "Budget"]: m(a.target) }),
      "Estimated bill": billText(c, p),
    })}
    <p>Hypothetical 0–100% · ${point}${cap} At 10%, ${effect(steps[10].net, m)}. At 100%, ${effect(steps[100].net, m)}.${allowance} Estimates alone cannot qualify a change.</p>
    <h4>First period vs. recorded cost</h4>${rows(Object.fromEntries(cases))}
    <p>${p.percent ? stress(c, r, p) : "No calls changed."} Each test changes one assumption. Round adoption down to a whole percentage. These tests carry no probability.</p>
  </div><div>
    <h4 data-check tabindex="-1">What to verify</h4>
    ${clean ? "<p>Check duplicate IDs, preserve genuine retries and confirm each distinct outcome.</p>" : ""}
    ${checks}${evidence}
    <h4>Price the whole contract</h4>
    <p>Assume steady demand. Apply ${p.percent}% × ${Math.max(0, t.days - t.activationDays)}/${t.days} active days to each eligible group. Round each count down.${scope}${route ? " Send " + n(t.fallbackBps / 100) + "% of switched calls back to the original model, rounded up." : ""}</p>
    <p>${n(original)} original attempts × ${n(t.baseUnits)}${route ? " + " + n(p.routed) + " candidate attempts × " + n(t.candidateUnits) : ""} = ${n(units)} contract units.
      ${t.tier ? "First " + n(t.tier) + " at " + m(t.price) + ", then " + m(t.tail) + " per unit." : n(t.pool) + " included, then " + m(t.price) + " per unit."}
      Apply the ${m(t.minimum)} minimum, then add ${m(t.fixed)} fixed. Charge setup once per action affecting calls.</p>
    ${r.outcomes ? `<p>Per distinct success, approximately ${perOutcome(p.before,r.outcomes,m)} → ${perOutcome(allIn(p),r.outcomes,m)} with setup. Assumes the same ${n(r.outcomes)} successful outcomes, counted once across retries.</p>` : ""}
  </div></div>`;
}

function answer(c, r, a, p, manual, constraint) {
  const { m } = c;
  const badge = manual ? (constraint ? "Hypothetical preview" : "Manual preview") : "Recommendation";
  const title = manual ? change(p, r) : a.status === "partial" ? shortfall(c, a) :
    a.status === "keep" ? "Keep the current model for now" : change(a.choice, r);
  const reason = manual ? comparison(c, a, p) : recommendation(c, r, a);
  const printed = [goals[a.goal], a.slow ? "Both speeds required" : "As planned",
    cohort(r, p.action), manual ? "Recommended · " + change(a.choice, r) : ""].filter(Boolean).join(" · ");
  const total = manual
    ? `${a.choice.percent ? effect(p.net, m) + " this period · " : ""}${m(allIn(p))} for this record`
    : `${count(affected(p), "call")} changed · ${a.status === "save" ? m(allIn(p)) + " for this record" : m(p.net) + " less"}`;
  return `<div class="eyeline">${badge}</div>
    <h3 class="trialResult">${title}</h3>
    ${constraint ? `<p>${esc(constraint)}</p>` : ""}
    ${p.action === "clean" && r.projection && p.percent ? "<p>Keep the current model. Only duplicate removal passed the checks.</p>" : ""}
    <p>${esc(reason)}</p>
    <small class="trialPrinted">${esc(printed)}</small>
    ${manual || p.percent ? `<small>${total}<br>${a.slow ? "Bill as planned" : "Estimated bill"} ${manual || a.status === "save" || a.slow ? billText(c, p) : m(p.bill)}</small>` :
      p.gap > 0 ? `<small>Unchanged bill · ${billText(c, p)}</small>` : ""}`;
}

function controls(c, r, kinds) {
  const { pref, settings: s } = c;
  return `<div class="trialGrid trialMain">
    <div>
      <div class="scenario" role="status" aria-atomic="true"></div>
      <p class="trialLimit" role="alert"></p>
      <div class="trialActions">
        <button data-select class="primary" hidden>Review simulation →</button>
        <button data-verify class="link" hidden>See what to verify →</button>
        <button data-plan class="link" hidden>See budget plan ↓</button>
      </div>
    </div>
    <div class="trialTuning">
      <div class="trialControls">
        <div class="trialLine">
          ${kinds.length > 1 ? `<select data-action aria-label="Action to preview">${kinds.map(k => `<option value="${k}">${action[k]}</option>`).join("")}</select>` :
            `<b>${kinds[0] === "route" ? esc(r.model) + " → " + esc(r.candidate || "Candidate missing") : action[kinds[0]]}</b>`}
          <div class="trialExact">
            <input type="number" inputmode="numeric" step="1" min="0" max="100" required data-amount aria-label="Type a whole rollout percentage" aria-describedby="trialCohort">
            <span aria-hidden="true">%</span>
            <select data-step aria-label="Choose a rollout percentage" aria-describedby="trialCohort">${Array.from({length:101}, (_, i) => `<option value="${i}">${i}%</option>`).join("")}</select>
          </div>
        </div>
        <small id="trialCohort"></small>
        <small data-tested></small>
        <div class="trialTrack">
          <span aria-hidden="true" hidden></span>
          <input type="range" min="0" max="100" step="1" data-range aria-label="Planned rollout percentage" aria-describedby="trialCohort">
        </div>
        <div class="trialSteps" role="group" aria-label="Rollout shortcuts">
          <button data-route="0">Keep</button><button data-route="10">10%</button><button data-route="100">Full</button>
          <button class="link" data-reset hidden></button>
        </div>
      </div>
      <div class="trialStress">
        <label><input type="checkbox" id="slowAdoption" ${pref.slow ? "checked" : ""} aria-describedby="trialDownside">Allow for slower adoption</label>
        <small id="trialDownside"></small>
      </div>
    </div>
  </div>
  <div class="trialAim">
    ${pref.explicit ? `<label><span>Goal</span> <select id="rollGoal">${Object.keys(goals).map(k =>
      `<option value="${k}" ${pref.goal === k ? "selected" : ""}>${goals[k]}</option>`).join("")}</select></label>` : goals.savings}
    <button class="link" id="rollBudget">${pref.explicit ? "Budget " + c.m(s.budget) : "Set budget"} ↗</button>
    ${s.reserve ? `<span>${c.m(s.reserve)} reserved</span>` : ""}
  </div>
  <details class="math"><summary>Check the math</summary><div></div></details>
  <details class="note"><summary>Preview budget owner note</summary>
    <p></p><button data-copy>Copy note</button><small>Labels omitted. Nothing sent.</small>
  </details>`;
}

function attachReview(c, r, p, el, allowed) {
  const review = el("[data-select]");
  review.hidden = !allowed;
  review.onclick = allowed ? async () => {
    review.disabled = true;
    const clicked = review.onclick;
    const current = () => review.isConnected && review.onclick === clicked;
    try {
      await c.select({ id: r.id, action: p.action, percent: p.percent, base: c.v.fingerprint }, current);
    } catch {
      if (current()) el(".trialLimit").textContent = "Review unavailable. Recheck the source and limits.";
    } finally {
      review.disabled = false;
    }
  } : null;
}

function attachCopy(note, el) {
  const copy = el("[data-copy]");
  el(".note p").textContent = note;
  copy.textContent = "Copy note";
  copy.onclick = async () => {
    try {
      await navigator.clipboard.writeText(note);
      if (el(".note p")?.textContent === note) copy.textContent = "Copied";
    } catch {
      if (el(".note p")?.textContent === note) copy.textContent = "Select the text to copy";
    }
  };
}

function interactive(c, r, a, root, kinds) {
  const el = selector => root.querySelector(selector);
  const range = el("[data-range]");
  const amount = el("[data-amount]");
  const exact = el("[data-step]");
  const reset = el("[data-reset]");
  const actionSelect = el("[data-action]");
  const shortcuts = root.querySelectorAll("[data-route]");
  const rec = a.choice;
  const original = rec.action === "hold" ? kinds[0] : rec.action;
  const prior = c.preview?.id === r.id && kinds.includes(c.preview.action) ? c.preview : null;
  let kind = prior?.action ?? original;
  let percent = prior?.percent ?? rec.percent;
  let data, sequence = 0, announcement;
  function show(i, manual = true) {
    percent = i;
    exact.value = range.value = amount.value = i;
    amount.removeAttribute("aria-invalid");
    el(".trialLimit").textContent = "";
    c.preview = manual ? { id: r.id, action: kind, percent } : null;
    // Use the accepted decision for the default and the server curve for explorations.
    const step = data.steps[i];
    const p = manual ? preview(c, a, step, i) : { ...step, ...rec, action: kind };
    const constraint = restriction(c, r, p);
    const tick = el(".trialTrack span");
    tick.hidden = rec.percent === i || (rec.percent && kind !== rec.action);
    tick.style.left = `calc(8px + (100% - 18px) * ${rec.percent / 100})`;
    range.setAttribute("aria-valuetext", i + "% · " + (manual ? "Preview" : "Recommended"));
    reset.hidden = !manual;
    reset.textContent = "Back to " + (!rec.percent ? "Keep" : kind === rec.action ? rec.percent + "%" : "recommendation");
    reset.setAttribute("aria-label", reset.textContent + " · Return to recommendation · " + change(rec, r));
    shortcuts.forEach(b => b.setAttribute("aria-pressed", String(+b.dataset.route === i)));
    const live = el(".scenario");
    clearTimeout(announcement);
    live.setAttribute("aria-busy", "true");
    live.innerHTML = answer(c, r, a, p, manual, constraint);
    announcement = setTimeout(() => live.removeAttribute("aria-busy"), 180);
    el(".trialStress").hidden = !a.slow && !p.percent && !rec.percent && a.reason !== "met";
    el("#trialDownside").textContent = p.percent ? stress(c, r, p) :
      a.slow ? "Both bills must meet the goal." : "Also test ¾ of the planned rollout.";
    el("[data-verify]").hidden = !constraint && (i > 0 || !["evidence","quality","cost","cap","ceiling"].includes(a.reason));
    el("[data-plan]").hidden = a.status === "fit" || !(p.gap > 0 || (a.slow && p.slowGap > 0));
    el(".math > div").innerHTML = proof(c, r, a, data, p, manual);
    attachReview(c, r, p, el, i > 0 && !constraint);
    attachCopy(ownerNote(c, r, a, p, manual, constraint), el);
  }
  async function load(manual) {
    const generation = ++sequence;
    if (actionSelect) actionSelect.value = kind;
    el("#trialCohort").textContent = cohort(r, kind);
    el("[data-tested]").textContent = kind !== "clean" && r.quality?.strictPass
      ? (kinds.length > 1 ? r.model + " → " + r.candidate + " · " : "") +
        n(r.quality.count) + " paired tests · No new failures" : "";
    el("[data-select]").onclick = null;
    el(".scenario").innerHTML = '<p role="status">Checking contract prices…</p>';
    for (const element of root.querySelectorAll(".trialActions, .trialStress, details")) element.hidden = true;
    for (const x of [range, amount, exact, reset, ...shortcuts]) x.disabled = true;
    const { v } = c;
    try {
      const curve = await api({ op: "trial", snapshot: [v.fingerprint, v.current],
        id: r.id, action: kind, ...(c.upload ? { upload: c.upload } : {}) });
      if (!root.isConnected || generation !== sequence) return;
      data = curve;
      show(percent, manual);
      for (const element of root.querySelectorAll(".trialActions, details")) element.hidden = false;
      for (const x of [range, amount, exact, reset, ...shortcuts]) x.disabled = false;
    } catch {
      if (root.isConnected && generation === sequence) {
        el(".scenario").innerHTML = `<p role="alert">Cannot price this change. Check the contract or refresh the source.</p>
          <button data-retry>Try again</button> ${evidence}`;
        el("[data-retry]").onclick = () => load(manual);
      }
    }
  }
  amount.onfocus = () => amount.select();
  amount.oninput = () => {
    if (amount.validity.valid) show(amount.valueAsNumber);
    else {
      amount.setAttribute("aria-invalid", "true");
      el(".trialLimit").textContent = "Enter a whole percentage from 0 to 100.";
      el("[data-select]").onclick = null;
      el("[data-select]").hidden = true;
    }
  };
  amount.onblur = () => { if (!amount.validity.valid) show(percent, c.preview?.id === r.id); };
  range.oninput = () => show(+range.value);
  exact.onchange = () => show(+exact.value);
  shortcuts.forEach(b => b.onclick = () => show(+b.dataset.route));
  if (actionSelect) actionSelect.onchange = () => {
    kind = actionSelect.value;
    load(true);
  };
  reset.onclick = async () => {
    if (kind === original) show(rec.percent, false);
    else {
      kind = original;
      percent = rec.percent;
      await load(false);
    }
    range.focus({preventScroll:true});
  };
  el("[data-verify]").onclick = () => {
    el(".math").open = true;
    el("[data-check]").focus();
    el("[data-check]").scrollIntoView({block:"start"});
  };
  el("[data-plan]").onclick = () => {
    const title = document.querySelector(".planTitle");
    title.tabIndex = -1;
    title.focus();
    title.scrollIntoView({block:"start"});
  };
  return load(!!prior);
}

export async function trial(c, r, root) {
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
  if (kinds.length) {
    root.innerHTML = controls(c, r, kinds);
    root.querySelector(".scenario").textContent = "Checking this record…";
    for (const element of root.querySelectorAll(".trialControls, .trialStress, details")) element.hidden = true;
    const goal = root.querySelector("#rollGoal");
    const slow = root.querySelector("#slowAdoption");
    if (goal) goal.onchange = () => c.rethink({...c.pref, goal:goal.value}, goal);
    slow.onchange = () => c.rethink({...c.pref, slow:slow.checked}, slow);
    root.querySelector("#rollBudget").onclick = () => c.editBudget();
  }
  try {
    const a = c.advice.get(r.id) || await c.getAdvice(r);
    if (!root.isConnected) return;
    if (kinds.length) {
      root.querySelector(".trialControls").hidden = false;
      return interactive(c, r, a, root, kinds);
    }
    root.innerHTML = `<div class="trialGrid"><div>
      <h3 class="trialResult">Keep the current setup</h3>
      <p>${esc(keepReason(c, r, a))}</p>
      ${a.reason !== "evidence" && r.reasons.length ? "<p>" + esc(r.reasons.join(" · ")) + "</p>" : ""}${evidence}
    </div><div>
      <h3>${esc(r.model || "Model unavailable")}</h3>
      <p>${esc(r.provider)} · ${esc(r.product)} · ${r.owner ? "Owner " + esc(r.owner) : "Owner unknown"}</p>
      ${rows({ "Requests": n(r.requests), "Eligible": n(r.eligible), "Protected": n(r.protected) })}
    </div></div>`;
  } catch {
    if (root.isConnected) root.innerHTML = `<p role="alert">No recommendation available. Check the evidence and refresh the source.</p>${evidence}`;
  }
}
