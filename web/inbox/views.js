import { ref, action } from "./common.js";
import { $, esc, tab, modal, save } from "/decisions/ui.js";
import { api, when, rows, n, label, currency, quality } from "./common.js";
import { evidence } from "./policy.js";
export function usage(v, root, memory = {}, selected) {
  const fields = {
    provider: "Provider",
    product: "Product",
    unit: "Unit",
    team: "Team",
    actor_type: "Actor type",
    workflow: "Workflow",
    model: "Model",
  };
  let data = v,
    offset = 0;
  const options = (xs) => xs.map((x) => `<option>${esc(x)}</option>`).join("");
  root.innerHTML = `<div class="kicker">${when(v)}</div><h1>Where did spending go?</h1><p class="lede">Follow the cost from a workflow to its model, owner and alternatives.</p>
<form><div class="searchBar">
 <label>Search<input id="search" type="search" placeholder="Workflow, team, model…" autocomplete="off"></label>
 <label>Group by<select id="group">${options(["Workflow", "Team", "Model"])}</select></label>
 <label>Rank by<select id="ranking"><option>Spend</option><option>Native usage</option></select></label>
<button type="button" id="filters" aria-controls="dimensions" aria-expanded="false">Filters</button></div>
<div class="filters" hidden id="dimensions">${Object.entries(fields)
    .map(
      ([k, text]) =>
        `<label>${text}<select id="${k}"><option value="">All</option>${options([...new Set(v.rows.map((r) => r[k] ?? "Unassigned"))].sort())}</select></label>`,
    )
    .join("")}
 <label>From<input type="date" id="from" value="${v.start}"></label><label>Until (exclusive)<input type="date" id="until" value="${v.end}"></label>
</div>
 <div class="row"><div class="inline" id="chips"></div><button class="link" type="button" id="clear">Reset filters</button>
 <button type="button" id="actors">Show account aliases</button></div></form>
 <p class="muted" id="privacy">Only complete records within the dates count. Native usage ranks comparable units separately. High usage alone does not imply waste.</p><div id="results" aria-live="polite"></div>`;
  function render() {
    const native = $("ranking").value === "Native usage",
      group = $("group").value.toLowerCase(),
      groups = new Map(),
      m = currency(v.currency);
    const keys = Object.keys(fields);
    const query = $("search").value.trim().toLowerCase();
    const from = $("from").value || v.start,
      until = $("until").value || v.end;
    const active = keys.filter((k) => $(k).value).map((k) => [k, $(k).value]);
    const chips = [...active];
    if (query) chips.push(["search", $("search").value]);
    if (from !== v.start) chips.push(["from", from]);
    if (until !== v.end) chips.push(["until", until]);
    $("chips").innerHTML = chips
      .map(
        ([k, x]) =>
          `<button type="button" data-clear="${k}">${esc(fields[k] || k)} · ${esc(x)} ×</button>`,
      )
      .join("");
    $("clear").hidden = !chips.length && group === "workflow" && !native;
    for (const btn of $("chips").querySelectorAll("button"))
      btn.onclick = () => {
        const k = btn.dataset.clear;
        $(k).value = k === "from" ? v.start : k === "until" ? v.end : "";
        reset();
        $("search").focus();
      };
    const selection = [...keys, "group", "ranking", "from", "until", "search"];
    memory.values = Object.fromEntries(selection.map((k) => [k, $(k).value]));
    if (group === "actor") memory.values.group = "Workflow";
    memory.offset = offset;
    for (const r of data.rows) {
      if (
        r.start < from ||
        r.end > until ||
        active.some(([k, x]) => x !== (r[k] ?? "Unassigned"))
      )
        continue;
      if (
        query &&
        ![r.workflow, r.model, r.provider, r.team, r.product].some((x) =>
          x?.toLowerCase().includes(query),
        )
      )
        continue;
      const name = group === "model"
        ? [r.provider, r.product, r.model || "Unassigned"].join(" · ")
        : r[group] || "Unassigned",
        unit = r.unit
          ? [
              r.provider,
              r.product,
              r.unit,
              r.unit.toLowerCase() === "tokens"
                ? r.model || "Unknown model / row " + r.id
                : r.account,
            ].join(" · ")
          : "Unknown",
        key = JSON.stringify([native ? unit : null, name, r[group] ?? null]);
      if (!groups.has(key))
        groups.set(key, { unit, name, amount: 0, units: 0n, rows: [] });
      const g = groups.get(key);
      if (g.unit !== unit) g.unit = "Mixed";
      g.amount += r.amount;
      if (g.unit !== "Mixed") g.units += BigInt(r.units || 0);
      g.rows.push(r);
    }
    const grouped = [...groups.values()].sort((a, b) =>
      native
        ? a.unit.localeCompare(b.unit) || Number(b.units - a.units)
        : b.amount - a.amount,
    );
    let rank = 0,
      last = "";
    for (const g of grouped) {
      if (native && last !== g.unit) rank = 0;
      last = g.unit;
      g.rank = ++rank;
    }
    if (offset >= grouped.length) offset = 0;
    const page = grouped.slice(offset, offset + 25);
    const total = grouped.reduce((sum, g) => sum + g.amount, 0);
    $("results").innerHTML = page.length
      ? `<p id="rankSummary" tabindex="-1">${grouped.length > 25 ? `Showing ${n(offset + 1)}–${n(offset + page.length)} of ${n(grouped.length)} groups. ` : ""}<strong>${m(total)}</strong> across ${n(grouped.length)} ${grouped.length === 1 ? "group" : "groups"}. ${native ? "Ranks restart for each comparable unit." : `Largest · <b>${esc(grouped[0].name)}</b> at ${m(grouped[0].amount)}.`}</p>` +
        tab(
          ["Rank", esc($("group").value), "Spend", "Usage", "Unit"],
          page.map((g, i) => [
            native && g.unit === "Unknown" ? "—" : g.rank,
            `<button class="link" data-drill="${i}">${esc(g.name)} <small>${g.rows.length === 1 ? "View evidence" : g.rows.length + " records"} ↗</small></button>`,
            m(g.amount),
            ["Mixed", "Unknown"].includes(g.unit) ? "—" : n(g.units),
            esc(g.unit),
          ]),
        ) +
        `<div class="inline">${offset ? '<button id="prev">Previous</button>' : ""}${offset + 25 < grouped.length ? '<button id="next">Next</button>' : ""}</div>`
      : "<p>No complete records match these filters. Check the dates or reset filters.</p>";
    const pageBy = (count) => {
      offset += count;
      render();
      $("rankSummary").focus({ preventScroll: true });
      $("rankSummary").scrollIntoView({ block: "start" });
    };
    if ($("next")) $("next").onclick = () => pageBy(25);
    if ($("prev")) $("prev").onclick = () => pageBy(-25);
    for (const btn of root.querySelectorAll("[data-drill]"))
      btn.onclick = () => {
        memory.position = { idx: btn.dataset.drill, scroll: window.scrollY };
        const rs = page[+btn.dataset.drill].rows;
        if (rs.length === 1) return evidence(v, rs[0], selected);
        const show = (start) => {
          modal(
            "Matching records",
            rs
              .slice(start, start + 25)
              .map(
                (r, i) =>
                  `<button class="choice" data-index="${start + i}">${label(r)} · ${esc(r.id)}<b>${m(r.amount)}</b>→</button>`,
              )
              .join("") +
              `<div class="inline">${start ? '<button id="backPage">Previous</button>' : ""}${start + 25 < rs.length ? '<button id="more">Next</button>' : ""}</div>`,
          );
          $("body")
            .querySelector("[data-index]")
            ?.focus({ preventScroll: true });
          if ($("more")) $("more").onclick = () => show(start + 25);
          if ($("backPage")) $("backPage").onclick = () => show(start - 25);
          for (const b of $("body").querySelectorAll("[data-index]"))
            b.onclick = () => evidence(v, rs[+b.dataset.index], selected);
        };
        show(0);
      };
  }
  const reset = () => {
    offset = 0;
    memory.position = null;
    render();
  };
  $("filters").onclick = () => {
    const menu = $("dimensions");
    menu.hidden = !menu.hidden;
    memory.open = !menu.hidden;
    $("filters").setAttribute("aria-expanded", String(!menu.hidden));
  };
  $("search").oninput = reset;
  root.querySelector("form").onchange = (e) => {
    if (e.target.id !== "search") reset();
  };
  root.querySelector("form").onsubmit = (e) => e.preventDefault();
  $("clear").onclick = () => {
    root.querySelector("form").reset();
    reset();
  };
  $("actors").onclick = async () => {
    const reveal = data === v;
    const btn = $("actors");
    btn.disabled = true;
    let next;
    try {
      next = reveal
        ? await api({ op: "actors", snapshot: [v.fingerprint, v.current] })
        : v;
    } finally {
      btn.disabled = false;
    }
    if (!root.isConnected) return;
    data = next;
    $("actors").textContent = reveal
      ? "Hide account aliases"
      : "Show account aliases";
    if (reveal) $("group").add(new Option("Actor", "Actor"));
    else $("group").remove(3);
    $("group").value = reveal ? "Actor" : "Workflow";
    $("privacy").textContent = reveal
      ? "Local cost investigation only. Shared keys stay unassigned. Never score productivity."
      : "Only complete records within the dates are included.";
    reset();
  };
  if (memory.open) $("filters").click();
  if (memory.values)
    for (const [k, x] of Object.entries(memory.values)) $(k).value = x;
  offset = memory.offset || 0;
  render();
  if (memory.position) {
    const { idx, scroll } = memory.position;
    memory.position = null;
    if (root.isConnected) {
      root
        .querySelector(`[data-drill="${idx}"]`)
        ?.focus({ preventScroll: true });
      window.scrollTo(0, scroll);
    }
  }
}
export async function owners(v, root, r, c) {
  const m = currency(v.currency);
  root.innerHTML = `<div class="kicker">${when(v)}</div><h1>Owner reviews</h1>
 <p class="lede">Decisions stay local. <a href="#archive">Compare a past approval →</a>  ${c.plan?.items.length ? '<a href="#follow">Check the next bill →</a>' : ""}</p>
 <label>Review scope <select id="scope"><option>Selected plan</option><option>Standalone workflow</option></select></label>
 <p class="muted" id="scopeHelp"></p>
 <div class="split"><section><label class="selectrow">Workflow record<select id="ownerRow"></select></label><div id="metrics"></div></section><section class="panel" id="review"></section></div>`;
  const fill = (term = "") => {
    const select = $("ownerRow");
    const options = [];
    for (const [i, w] of v.rows.entries()) {
      if (
        (w.workflow || w.product).toLowerCase().includes(term) ||
        w.id.toLowerCase().includes(term) ||
        r === w
      )
        options.push(
          new Option(
            (w.workflow || w.product) + " · " + w.id,
            String(i),
            false,
            r === w,
          ),
        );
      if (options.length >= 100) break;
    }
    if (!options.some((o) => o.selected))
      options.unshift(
        new Option(
          (r.workflow || r.product) + " · " + r.id,
          String(v.rows.indexOf(r)),
          false,
          true,
        ),
      );
    select.replaceChildren(...options);
  };
  fill();
  if (v.rows.length > 100) {
    $("ownerRow").parentElement.insertAdjacentHTML(
      "beforebegin",
      '<label>Search by workflow or ID (first 100 matches) <input type="search" id="lookup"></label>',
    );
    $("lookup").oninput = (e) => fill(e.target.value.trim().toLowerCase());
  }
  $("ownerRow").onchange = () =>
    (location.hash = "owners?row=" + ref(v, v.rows[+$("ownerRow").value]));
  let serial = 0;
  const call = (op, version) =>
    $("scope").selectedIndex === 0
      ? c.request("choice", { id: r.id, operation: op, version })
      : api({ op, id: r.id, version, snapshot: [v.fingerprint, v.current] });
  const show = async (op, version) => {
    const seq = ++serial;
    const o = await call(op, version);
    if (!root.isConnected || seq !== serial) return;
    const t = o.metrics,
      act = {
        open: ["start", "Start review"],
        reviewing: ["resolve", "Resolve review"],
        resolved: ["reopen", "Reopen review"],
      }[o.status];
    $("scopeHelp").textContent =
      $("scope").selectedIndex === 0
        ? "These numbers follow the plan selected in Overview. Review status belongs to the workflow."
        : "This view considers the largest reduction for this workflow alone, outside your plan limits.";
    $("metrics").innerHTML =
      `<h3>${o.action ? esc(action[o.action]) : o.action === null ? "No supported plan" : "Standalone workflow"}</h3>${rows({ Recorded: m(t.actual), "Reference at this volume": m(t.volumeAdjusted), Difference: m(t.variance), "Prior reviewed plan": m(t.reviewedPlan), "Difference from prior plan": m(t.drift), "Proposed cost with fees": m(t.planned), Setup: m(t.fee), "Retry rate": t.retryBps == null ? "—" : t.retryBps / 100 + "%", "Paired quality change": t.qualityDeltaBps == null ? "—" : t.qualityDeltaBps / 100 + " pp", "Unallocated in source": v.currency + " " + v.totals.unallocated, "Statement difference": v.totals.statement_delta })}
 <p class="muted">— means missing or incomparable. A prior plan comparison requires the same volume and outcomes in adjacent periods. Actual savings remain unverified.</p><button id="evidence">View evidence</button>`;
    $("evidence").onclick = () => evidence(v, r, c.plan);
    $("review").innerHTML =
      `<div class="kicker">${esc(o.status)} · ${o.due ? "Due " + o.due : "No deadline"}</div><h2>${esc(o.owner)}</h2>
 <ul>${o.signals.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>
 <h3>Message preview</h3><blockquote>${esc(o.message)}</blockquote><small>No notification will be sent.</small>
 <div class="inline">${act ? `<button class="primary" id="transition">${act[1]}</button>` : ""}<a href="#opportunities?row=${ref(v, r)}">View workflow →</a></div>`;
    if (act) $("transition").onclick = async () => show(act[0], o.version);
  };
  $("scope").selectedIndex = c.scope || 0;
  $("scope").onchange = () => {
    c.scope = $("scope").selectedIndex;
    return show("show");
  };
  await show("show");
}
