import { $, esc, tab, modal, save } from "/decisions/ui.js";
import { api, when, rows, n, label, currency, quality } from "./common.js";
import { evidence } from "./policy.js";
export function summary(v) {
  const m = currency(v.currency),
    gap = v.budget == null ? null : v.amount - v.budget;
  return `<div class="summary">${[
    [
      "Current spend",
      m(v.amount),
      v.coverage.represented + " / " + v.coverage.days + " days represented",
    ],
    [
      "Budget",
      m(v.budget),
      gap == null
        ? "No target"
        : m(Math.abs(gap)) + (gap > 0 ? " over" : " headroom"),
    ],
    ["After changes", m(v.amount - v.benefit), "Including setup fees"],
    ["Remaining exposure", m(v.residual), "If all changes hold"],
  ]
    .map(
      ([k, x, y]) =>
        `<div><span>${k}</span><b>${x}</b><small>${y}</small></div>`,
    )
    .join("")}</div>`;
}
export function finance(v) {
  const m = currency(v.currency),
    eligible = v.rows.filter((r) => r.pick),
    top = eligible[0],
    t = v.totals;
  const fees = eligible.reduce((x, r) => x + BigInt(r.pick.fee), 0n);
  modal(
    "Finance brief",
    `<article id="paper"><div class="kicker">yawn.spend &nbsp; / &nbsp; ${when(v)}</div>
 <h2>${m(v.benefit)} in modeled net benefit</h2>${summary(v)}
 <h3>${eligible.length} supported changes · ${v.currency} ${(fees / 1000000n).toLocaleString("en-US")}${fees % 1000000n ? "." + String(fees % 1000000n).padStart(6, "0") : ""} in setup</h3>
 ${
   eligible.length
     ? tab(
         ["Workflow", "Owner", "Current", "Setup", "Net"],
         eligible
           .slice(0, 4)
           .map((r) => [
             label(r),
             esc(r.owner),
             m(r.amount),
             m(r.pick.fee),
             m(r.pick.net),
           ]),
       )
     : "<p>Resolve missing or blocked evidence before changing spend.</p>"
 }
 ${eligible.length > 4 ? "<p>Showing the four highest estimates. Totals cover all changes.</p>" : ""}
 ${top ? `<h3>Start with ${label(top)}</h3><p>${n(top.pick.routed)} calls routed, ${n(top.pick.fallbacks)} fallbacks and ${n(top.pick.skipped)} duplicates removed in replay. ${n(top.outcomes)} successes assumed. Net benefit falls to ${m(Math.min(...Object.values(top.sensitivity)))} in the least favorable single stress.</p>${top.pick.routed ? quality(top) : ""}` : ""}
 <h3>Source reconciliation</h3><p>Assigned ${v.currency} ${t.assigned} · Unallocated ${t.unallocated} · Statement difference ${t.statement_delta ?? "unavailable"}. Investigate differences before relying on a bill.</p>
 <p>${esc(v.source)} · revision ${v.revision} · recorded ${v.recorded} · ${v.fingerprint.slice(0, 12)}</p>
 <p>Independent contract estimates at observed volume. Successful outcomes and current terms must hold. These figures do not establish realized savings or provider action.</p></article>
 <div class="inline noprint"><button id="print" class="primary">Print / PDF</button><button id="csv">Save CSV</button><button id="json">Evidence JSON</button></div>`,
  );
  $("print").onclick = () => window.print();
  $("json").onclick = () =>
    save(
      "finance.json",
      JSON.stringify({ schema: "finance-1", scale: 1000000, view: v }, null, 2),
    );
  $("csv").onclick = () => {
    const cell = (x) => {
      const s = String(x ?? "");
      return (
        '"' +
        (typeof x === "string" && /^\s*[=+@-]/.test(s) ? "'" : "") +
        s.replaceAll('"', '""') +
        '"'
      );
    };
    const data = [
      [
        "workflow",
        "team",
        "start",
        "end_exclusive",
        "currency",
        "amount_micros",
        "setup_micros",
        "modeled_net_micros",
      ],
      ...v.rows.map((r) => [
        r.workflow,
        r.team,
        r.start,
        r.end,
        v.currency,
        r.amount,
        r.pick?.fee,
        r.pick?.net,
      ]),
    ];
    save(
      "finance.csv",
      data.map((line) => line.map(cell).join(",")).join("\r\n"),
    );
  };
}
export function usage(v, root) {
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
  root.innerHTML = `<div class="kicker">${when(v)}</div><h1>Highest usage</h1><p class="lede">Compare like units. High usage alone says nothing about waste.</p>
 <form class="filters">${Object.entries(fields)
   .map(
     ([k, text]) =>
       `<label>${text}<select id="${k}"><option value="">All</option>${options([...new Set(v.rows.map((r) => r[k] ?? "Unassigned"))].sort())}</select></label>`,
   )
   .join("")}
 <label>Group by<select id="group">${options(["Workflow", "Team", "Model"])}</select></label>
 <label>Rank by<select id="ranking"><option>Spend</option><option>Native usage</option></select></label>
 <label>From<input type="date" id="from" value="${v.start}"></label><label>Until (exclusive)<input type="date" id="until" value="${v.end}"></label>
 </form><div class="row"><button id="clear">Reset filters</button><button id="actors">Inspect pseudonyms</button></div>
 <p class="muted" id="privacy">Includes only complete rows within the dates. Native ranks compare the same product and model for tokens or account for other units. No conversation data.</p><div id="results" aria-live="polite"></div>`;
  function render() {
    const native = $("ranking").value === "Native usage",
      group = $("group").value.toLowerCase(),
      groups = new Map(),
      m = currency(v.currency);
    for (const r of data.rows) {
      if (
        r.start < $("from").value ||
        r.end > $("until").value ||
        Object.keys(fields).some(
          (k) => $(k).value && $(k).value !== (r[k] ?? "Unassigned"),
        )
      )
        continue;
      const name = r[group] || "Unassigned",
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
        key = JSON.stringify([native ? unit : null, r[group] ?? null]);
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
    const page = grouped.slice(offset, offset + 25);
    $("results").innerHTML = page.length
      ? tab(
          ["Rank", "Unit", esc($("group").value), "Usage", "Spend", "Evidence"],
          page.map((g, i) => [
            native && g.unit === "Unknown" ? "—" : g.rank,
            esc(g.unit),
            esc(g.name),
            ["Mixed", "Unknown"].includes(g.unit) ? "—" : n(g.units),
            m(g.amount),
            `<button data-drill="${i}">${g.rows.length} ${g.rows.length === 1 ? "record" : "records"}</button>`,
          ]),
        ) +
        `<div class="inline">${offset ? '<button id="prev">Previous</button>' : ""}${offset + 25 < grouped.length ? '<button id="next">Next</button>' : ""}</div>`
      : "<p>No complete records match these filters.</p>";
    if ($("next"))
      $("next").onclick = () => {
        offset += 25;
        render();
      };
    if ($("prev"))
      $("prev").onclick = () => {
        offset -= 25;
        render();
      };
    for (const btn of root.querySelectorAll("[data-drill]"))
      btn.onclick = () => {
        const rs = page[+btn.dataset.drill].rows;
        if (rs.length === 1) return evidence(v, rs[0]);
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
          if ($("more")) $("more").onclick = () => show(start + 25);
          if ($("backPage")) $("backPage").onclick = () => show(start - 25);
          for (const b of $("body").querySelectorAll("[data-index]"))
            b.onclick = () => evidence(v, rs[+b.dataset.index]);
        };
        show(0);
      };
  }
  const reset = () => {
    offset = 0;
    render();
  };
  root.querySelector("form").onchange = reset;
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
    $("actors").textContent = reveal ? "Hide pseudonyms" : "Inspect pseudonyms";
    if (reveal) $("group").add(new Option("Actor", "Actor"));
    else $("group").remove(3);
    $("group").value = reveal ? "Actor" : "Workflow";
    $("privacy").textContent = reveal
      ? "Local cost investigation only. Shared keys stay unassigned. Never score productivity."
      : "Only complete records within the dates are included.";
    reset();
  };
  render();
}
export async function owners(v, root, r) {
  const m = currency(v.currency);
  root.innerHTML = `<div class="kicker">${when(v)}</div><h1>Owner reviews</h1>
 <p class="lede">One investigation per workflow record. Decisions stay local.</p>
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
    (location.hash =
      "owners?row=" + encodeURIComponent(v.rows[+$("ownerRow").value].id));
  const call = (op, version) =>
    api({ op, id: r.id, version, snapshot: [v.fingerprint, v.current] });
  const show = (o) => {
    if (!root.isConnected) return;
    const t = o.metrics,
      act = {
        open: ["start", "Start review"],
        reviewing: ["resolve", "Resolve review"],
        resolved: ["reopen", "Reopen review"],
      }[o.status];
    $("metrics").innerHTML =
      `<h3>Financial evidence</h3>${rows({ Recorded: m(t.actual), "Volume-adjusted reference": m(t.volumeAdjusted), Variance: m(t.variance), "Prior reviewed plan": m(t.reviewedPlan), "Drift from plan": m(t.drift), "Proposed cost with fees": m(t.planned), Setup: m(t.fee), "Retry rate": t.retryBps == null ? "—" : t.retryBps / 100 + "%", "Paired quality change": t.qualityDeltaBps == null ? "—" : t.qualityDeltaBps / 100 + " pp", "Unallocated in source": v.currency + " " + v.totals.unallocated, "Statement delta": v.totals.statement_delta })}
 <p class="muted">— means missing or incomparable. Drift requires the same volume and outcomes in adjacent periods. Actual savings remain unverified.</p><button id="evidence">View evidence</button>`;
    $("evidence").onclick = () => evidence(v, r);
    $("review").innerHTML =
      `<div class="kicker">${esc(o.status)} · ${o.due ? "Due " + o.due : "No deadline"}</div><h2>${esc(o.owner)}</h2>
 <ul>${o.signals.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>
 <h3>Message preview</h3><blockquote>${esc(o.message)}</blockquote><small>No notification will be sent.</small>
 <div class="inline">${act ? `<button class="primary" id="transition">${act[1]}</button>` : ""}<a href="#opportunities?row=${encodeURIComponent(r.id)}">View workflow →</a></div>`;
    if (act)
      $("transition").onclick = async () => show(await call(act[0], o.version));
  };
  show(await call("show"));
}
