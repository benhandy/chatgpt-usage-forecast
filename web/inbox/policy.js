import { ref, watchQuote } from "./common.js";
import { $, esc, modal, close, tab, save } from "/decisions/ui.js";
import {
  api,
  action,
  when,
  quality,
  n,
  label,
  rows,
  plans,
  bars,
  date,
  currency,
} from "./common.js";
export function handoff(r) {
  if (r.product === "ChatGPT Enterprise")
    return "For ChatGPT Enterprise, an owner or admin can review Admin Console → Usage limits. Check billing units and the effective workspace default, group defaults and individual override. A monthly user limit affects unrelated tasks too.";
  if (r.product === "Claude Enterprise")
    return "Claude Enterprise on usage pricing or eligible seats with usage credits can pool monthly group budgets. An owner or role with Billing management can check Organization settings → Usage. Individual limits still apply. Group coverage extends beyond this task.";
  return "";
}
function context(r, selected, m, test) {
  if (!r.pick) return "";
  const picked = selected?.items.find((item) => item.id === r.id);
  const line = (a) =>
    `${action[a.action]} · ${m(a.net)} estimated reduction after ${m(a.fee)} setup.`;
  const separate = picked?.action !== r.pick.action;
  const net = picked ? test?.reductions?.[r.id] : null;
  const cohort = net == null ? null : test.effects?.[r.id];
  const calls = (a) => [
    picked.routed ? n(a.routed) + " switched" : "",
    picked.skipped ? n(a.skipped) + " duplicates skipped" : "",
    picked.routed ? n(a.fallbacks) + " fallbacks" : "",
  ].filter(Boolean).join(" · ");
  return `<p class="scopeNote"><strong>Selected plan</strong> · ${picked ? line(picked) : selected ? "This workflow stays unchanged." : "No plan available."}
    ${net == null ? "" : `<br><strong>75% of planned rollout</strong> · ${BigInt(net) < 0n ? m(-BigInt(net)) + " cost increase" : m(BigInt(net)) + " net reduction"} after setup.`}
    ${cohort ? `<br>Planned · ${calls(picked)}<br>At 75% · ${calls(cohort)}<br>${n(r.protected)} protected calls stay unchanged in both cases.` : ""}
    ${separate ? `<br><strong>Best standalone option</strong> · ${line(r.pick)} This comparison ignores your plan limits.` : ""}</p>`;
}
function switchUnits(row, route) {
  const t = row.assumptions;
  if (!t || !route.routed) return "";
  const retained = row.requests - route.routed;
  const total = (BigInt(retained) + BigInt(route.fallbacks)) * BigInt(t.baseUnits)
    + BigInt(route.routed) * BigInt(t.candidateUnits);
  return `<details><summary>How the switch uses ${n(total)} units</summary>
    <p>Keep ${n(retained)} calls at ${n(t.baseUnits)} units and switch ${n(route.routed)} calls to ${n(t.candidateUnits)} units each.</p>
    <p>Allow for ${n(route.fallbacks)} extra calls to the original model at ${n(t.baseUnits)} units each. The scenario assumes ${n(t.fallbackBps / 100)}% of switched calls fall back, rounded up to whole calls.</p></details>`;
}
function proposal(r, m) {
  const p = r.pick;
  if (!p) {
    const lost = r.plans.find(
      (x) => x.action === "route" && x.before === x.after,
    );
    return `<p class="lede">Keep the current approach.</p><p>${esc(r.reasons.join(" · "))}</p>${lost ? `<p>A model switch would leave the service bill unchanged at ${m(lost.after)}. Setup adds ${m(lost.fee)}. ${r.assumptions?.pool ? `This contract includes ${n(r.assumptions.pool)} units.` : ""} The switch would ${lost.freed >= 0 ? "free" : "require an extra"} ${n(Math.abs(lost.freed))} units.</p>${switchUnits(r, lost)}` : ""}<p>${handoff(r)}</p>`;
  }
  return `<p class="lede">${p.skipped ? "Skip " + n(p.skipped) + " calls marked as duplicates. " : ""}${p.routed ? "Route " + n(p.routed) + " calls to " + esc(r.candidate) + "." : ""}</p>
 ${bars(r.amount, p.after + p.fee, m)}
 ${rows({ "Net benefit": m(p.net), "Protected calls": n(r.protected), "Fallback calls": n(p.fallbacks), "All-in per success": r.outcomes ? m((p.after + p.fee) / r.outcomes) : "Unavailable" })}`;
}
function checks(r, selected, q, strict) {
  const picked = selected?.items.find((item) => item.id === r.id);
  const duplicate = picked?.skipped
    ? `<p><strong>Check ${n(picked.skipped)} duplicates</strong> against business IDs with ${esc(r.owner || "the owner")}. Confirm every distinct outcome is preserved.</p>`
    : "";
  if (!q) return duplicate;
  const model = `${quality(r)}
 <p>${esc(q.dataset)} · ${esc(q.evaluator)} · ${r.tested}. ${strict ?
   "Strict review requires a fresh, independent, representative sample with at least 299 baseline passes and no new failures." :
   "Legacy screen requires at least 40 pairs and allows up to two percentage points lost."}
   Require ${q.floor}% passing, p95 ≤${q.ceiling} ms including retries and no critical failures.</p>`;
  return duplicate + (picked?.routed
    ? model
    : `<details><summary>Model checks · outside the selected plan</summary>${model}</details>`);
}
export function evidence(v, r, selected, test) {
  const m = currency(v.currency),
    t = r.assumptions,
    q = r.quality,
    b = r.bridge;
  modal(
    "Workflow evidence",
    `<div class="kicker">${when(v)}</div><h3>${label(r)} · ${esc(r.attribution)}</h3>
 ${r.pick ? context(r, selected, m, test) : proposal(r, m)}
 ${checks(r, selected, q, v.policy === "strict-v1")}
 ${location.hash.startsWith("#usage") ? `<a href="#opportunities?row=${ref(v, r)}">Inspect decision →</a>` : ""}
 <p>${esc([r.provider, r.product, r.model || "Unknown model", r.team || "No team", r.owner || "No owner"].join(" · "))}</p>
 ${rows({ "Service cost": m(r.amount), "Billed units": n(r.units) + " " + (r.unit || ""), "Cached / uncached": n(r.cached) + " / " + n(r.uncached), "Requests / distinct successes": n(r.requests) + " / " + n(r.outcomes), "Cost per success": r.outcomes ? m(r.amount / r.outcomes) : "Unavailable", "Failures / retries": n(r.failures) + " / " + n(r.retries), "Duplicates / route overlap": n(r.duplicates) + " / " + n(r.overlap), "Eligible / protected": n(r.eligible) + " / " + n(r.protected), "Latency (ms)": n(r.latency_ms) })}
 <details><summary>Source and definitions</summary>
 <p>${esc([v.source, r.account, r.project || "No project", r.id].join(" · "))} · ${r.start} to ${r.end} exclusive · recorded ${v.recorded} · revision ${v.revision}</p>
 <p class="muted">— means unknown. Success counts require upstream deduplication by business ID. One row represents one model or an unresolved aggregate.</p></details>
 ${
   b
     ? `<details><summary>Why the cost changed</summary>${rows({ "Reference at prior rates": m(b.reference), Volume: m(b.volume), Price: m(b.price), "Model / unit mix": m(b.mix), "Contract effects and unexplained": m(b.residual), "Current bill": m(r.amount) })}
 <p>Reference assumes ${n(t.priorCalls)} calls × ${t.priorBaseUnits} units at ${m(t.priorPrice)}. The ordered bridge describes changes without establishing cause.</p></details>`
     : ""
 }
 <details><summary>Compare prices and assumptions</summary>${plans(r, m)}<p>${esc(r.reasons.join(" · "))} ${handoff(r)}</p>
 ${
   t
     ? `<p>${n(t.days)} days · ${t.region} · ${m(t.price)} per contract unit, ${t.baseUnits} baseline vs ${t.candidateUnits} candidate units per call. ${n(t.pool)} included, ${m(t.fixed)} fixed, ${m(t.minimum)} minimum. ${t.tier ? "After " + n(t.tier) + " units, " + m(t.tail) + " each." : ""}</p>
 <p>${t.rollout}% adoption after ${t.activationDays} days. Setup ${m(t.routeFee)} to route, ${m(t.cleanFee)} to deduplicate. Unchanged retry traffic stays in the bill.</p>`
     : ""
 }
 </details>
 <p class="muted">Retry reduction, new caching and batch discounts excluded. The record cannot prove safe retries, reusable inputs or delivery deadlines.</p>`,
  );
}
export async function detail(v, r, el, selected) {
  const m = currency(v.currency),
    p = r.pick;
  const call = (op, fields = {}) =>
    api({ op, id: r.id, snapshot: [v.fingerprint, v.current], ...fields });
  const s = await call("state"),
    a = s.receipt,
    x = a?.replay;
  if (!el.isConnected) return;
  const update = async (op, fields) => {
    await call(op, fields);
    if (!el.isConnected) return;
    close();
    await detail(v, r, el, selected);
    if (op === "rollback" && el.isConnected)
      el.insertAdjacentHTML(
        "afterbegin",
        '<p role="status"><b>Simulation rolled back.</b> Prior rule state restored.</p>',
      );
    el.focus();
  };
  const active = s.status === "active";
  const separate = a && a.spec.action !== p?.action;
  const matchesPlan = separate && selected?.items.some(
    (item) => item.id === r.id && item.action === a.spec.action,
  );
  el.innerHTML = `<div class="row"><span class="kicker">${esc(r.team || "Unassigned")} &nbsp; / &nbsp; ${esc(r.owner || "No owner")}</span><small>${a ? "Simulation · " + s.status : p ? "Proposed" : "On hold"}</small></div>
 <h2>${label(r)}</h2><small>${esc([r.provider, r.product, r.model].filter(Boolean).join(" · "))}</small>
 ${
   a
     ? `<h3>Simulation ${active ? "approved" : esc(s.status)} · v${a.version}</h3>
 <p><strong>${action[a.spec.action]}</strong> · ${m(a.spec.after)} service + ${m(a.spec.fee)} setup.</p>
 <p>${n(x.routed)} would route · ${n(x.skipped)} would skip · ${n(x.protected)} protected · ${n(x.fallbacks)} fallbacks.</p>
 <p>${m(x.net)} modeled net. Expires ${date(a.ruleUntil)}. No real traffic changed. Savings remain unverified.</p>`
     : ""
 }
 ${context(r, selected, m)}
 ${active ? "" : (separate ? "<h3>Separate standalone proposal</h3>" : "") + proposal(r, m)}
 ${(active ? x.routed : p?.routed) ? quality(r) : ""}
 <div class="inline">
 ${p && !active ? '<button class="primary" id="preview">Preview impact</button>' : ""}
 ${active ? '<button id="pause" class="primary">Pause rule</button>' : ""}
 ${s.canRollback ? '<button id="rollback">Roll back</button>' : ""}
 <button id="evidence">View evidence</button>
 ${a ? '<button id="exportRule">Export rule</button>' : ""}</div>
 <div class="inline"><a href="#owners?row=${ref(v, r)}&amp;scope=${matchesPlan ? "selected" : "standalone"}">Owner review${separate && !matchesPlan ? " · standalone estimate" : ""} →</a>
 ${s.history.length ? '<button class="link" id="history">Audit trail</button>' : ""}</div>`;
  $("evidence").onclick = () => evidence(v, r, selected);
  if (a)
    $("exportRule").onclick = () =>
      save("shadow-rule.json", JSON.stringify(a, null, 2));
  if (s.history.length)
    $("history").onclick = () =>
      modal(
        "Local audit trail",
        tab(
          ["Version", "Action", "Time", "State"],
          s.history.map((h) => [
            h.version,
            esc(h.operation),
            date(h.at),
            esc(h.status),
          ]),
        ),
      );
  // Pause and rollback consume the same version. Keep both locked through
  // the state refresh so a second click cannot submit the stale version.
  const actions = el.querySelectorAll("#pause, #rollback");
  for (const button of actions) {
    button.onclick = async () => {
      for (const action of actions) action.disabled = true;
      try {
        await update(button.id, { version: s.version });
      } finally {
        for (const action of actions) action.disabled = false;
      }
    };
  }
  if (!p || !$("preview")) return;
  $("preview").onclick = async () => {
    const trigger = $("preview");
    trigger.disabled = true;
    let q;
    try {
      q = await call("preview");
    } finally {
      trigger.disabled = false;
    }
    if (
      !el.isConnected ||
      $("detail") !== el ||
      document.querySelector("dialog[open]")
    )
      return watchQuote(q, false);
    watchQuote(q);
    modal(
      "Preview impact",
      `<div class="kicker">Standalone simulation · ${esc(r.owner)}</div>
 <h3>${label(r)} · ${action[p.action]}</h3><p>${esc(r.account)} / ${esc(r.project || "No project")} / ${esc(r.model)} · ${n(r.requests)} calls · ${n(r.outcomes)} distinct successes assumed unchanged.</p>
 <p>${n(p.routed)} would route ${p.routed ? "to " + esc(r.candidate) : ""} · ${n(p.skipped)} would skip · ${n(p.fallbacks)} extra fallback calls. All ${n(r.protected)} protected calls bypass changes.</p>
 ${bars(p.before, p.after + p.fee, m)}
 <p>${m(p.after)} service + ${m(p.fee)} setup. <b>${m(p.net)} net benefit.</b> Setup breaks even at ${m(p.breakEvenFee)}.</p>
 ${p.routed ? quality(r) : ""}
 <p>Review ${p.routed ? "quality regressions and slower fallback requests" : "duplicate identification"}${p.routed && p.skipped ? " and mistaken duplicate removal" : ""}. Check failed outcomes before considering rollout.</p>
 <h3>Estimated reduction if conditions change</h3>${rows(Object.fromEntries(Object.entries(r.sensitivity).map(([k, x]) => [k, m(x)])))}
 <p class="muted">One change at a time. Adoption × 0.75, delay +2 days, fallback +10 points or setup × 2. These are scenarios, without assigned probabilities.</p>
 <p>Approval expires ${date(q.expires)}. The simulated rule expires ${date(q.ruleUntil)}. Pause or roll back here. No live requests, charges or provider settings will change.</p>
 <div class="inline"><button class="primary" id="approve">Approve simulation</button><button id="cancel">Cancel</button></div>`,
    );
    $("approve").onclick = e => {
      if (e.currentTarget.closest("dialog[open]")) update("approve", { token: q.token });
    };
    $("cancel").onclick = close;
  };
}
