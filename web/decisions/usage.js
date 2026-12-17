import {
  $,
  money,
  pct,
  button,
  options,
  tab,
  modal,
  save,
  stamp,
  blocked,
} from "./ui.js";
const dimensions = [
  "provider",
  "model",
  "project",
  "department",
  "workload",
  "owner",
  "key",
];
let pivot = "provider",
  term = "",
  scope = "All",
  order = "Largest change",
  source;
const title = (k) => k[0].toUpperCase() + k.slice(1);
const unitPrice = (raw) =>
  raw > 0 && raw < 100 ? "$" + (raw / 10000).toFixed(4) : money(raw / 100);
const perDay = (n, m) => money(Math.round(n / m.through), true);
export function usage(d, api) {
  const m = d.metrics;
  if (source !== d.version) {
    source = d.version;
    term = "";
    scope = "All";
  }
  $("main").innerHTML =
    `<h1>${m.valid && m.unitChange < 0 && m.new > m.old ? "More work. Lower unit cost." : "What changed?"}</h1>
 <p class="lead">May 1–${m.through} compared with June 1–${m.through} · UTC · ${m.valid ? "Matched service days" : "Partial evidence"}</p>
 ${
   m.unit != null && m.valid
     ? `<section class="grid"><div class="panel"><h2>Cost per successful outcome</h2>
 <div class="numbers"><div>May<strong>${unitPrice(m.oldUnit)}</strong></div><div>June<strong>${unitPrice(m.unit)}</strong></div></div>
 <p>${m.old.toLocaleString("en")} → ${m.new.toLocaleString("en")} completed outcomes. Costs include failed attempts and retries.</p></div>
 <div class="panel"><h2>Daily spending bridge</h2>
 ${tab(
   ["Driver", "Per day", "Period"],
   [
     ["More or fewer outcomes", perDay(m.volume, m), money(m.volume, true)],
     ["Unit cost change", perDay(m.efficiency, m), money(m.efficiency, true)],
     [
       "Net change",
       perDay(m.spend - m.prior, m),
       money(m.spend - m.prior, true),
     ],
   ],
 )}</div></section>
 <details><summary>Why these numbers?</summary><p>May ${money(m.prior)} ÷ ${m.old} distinct outcomes. June ${money(m.spend)} ÷ ${m.new}. Volume = change in outcomes × unrounded May cost per success. Efficiency = remaining change. The breakdown below explains the same amount by source. Never add both. Outcomes counted once per day across all providers. Daily averages may round.</p></details>`
     : "<p>Comparable unit costs unavailable. Check outcomes and coverage.</p>"
 }
 ${m.spikes
   .map(
     (
       s,
       i,
     ) => `<details class="notice"><summary>${s.workload} · ${money(s.delta, true)} over the daily median on ${s.ref.slice(0, 10)}</summary>
 <p>${money(s.actual)} versus ${money(s.typical)} typical. Prior seven days in order: ${s.series.map((x) => money(x)).join(" · ")}. Screen requires at least $25 and 50% above a positive median. This flags an increase, without assigning a cause.</p>
 ${button("trace" + i, "Show contributing records →", "link")}</details>`,
   )
   .join("")}
 <section><div class="row"><h2>Trace the charges</h2>${button("export", "Export evidence ↓", "link")}</div>
 <div class="inline filters">
 <label>Group by<select id="pivot">${options(dimensions.map(title), title(pivot))}</select></label>
 <label>Provider<select id="scope">${options(["All", "OpenAI API", "Gemini"], scope)}</select></label>
 <label>Search<input id="query" placeholder="Project, key, model…"></label>
 <label>Sort<select id="sort">${options(["Largest change", "June spend", "Name"], order)}</select></label></div>
 <div id="groups"></div><p>Recorded charges before allocation. Select a group for source rows and effective rates. <a href="#owners">Allocate shared spend →</a></p></section>`;
  m.spikes.forEach(
    (s, i) =>
      ($("trace" + i).onclick = () => {
        term = s.workload;
        scope = "All";
        pivot = "workload";
        usage(d, api);
        $("query").focus();
      }),
  );
  $("query").value = term;
  function render() {
    const subset = d.rows.filter(
      (r) =>
        (scope === "All" || r.provider === scope) &&
        dimensions.some((k) => r[k].toLowerCase().includes(term.toLowerCase())),
    );
    const groups = new Map();
    for (const r of subset) {
      const key = r[pivot];
      if (!groups.has(key)) groups.set(key, [0, 0]);
      groups.get(key)[r.date.includes("-06-") ? 1 : 0] += r.amount;
    }
    const diff = (v) => v[1] - v[0];
    const rows = Array.from(groups).sort(([a, v], [b, w]) =>
      order === "Name"
        ? a.localeCompare(b)
        : order === "June spend"
          ? w[1] - v[1]
          : Math.abs(diff(w)) - Math.abs(diff(v)),
    );
    const summary = (v) => [
      money(v[0]),
      money(v[1]),
      money(diff(v), true),
      !m.valid
        ? "Partial"
        : !v[0] && v[1]
          ? "New"
          : v[0] && !v[1]
            ? "Retired"
            : v[0]
              ? (diff(v) < 0 ? "−" : "+") +
                pct(Math.round((diff(v) * 10000) / v[0]))
              : "—",
    ];
    const totals = rows.reduce(
      ([a, b], [k, v]) => [a + v[0], b + v[1]],
      [0, 0],
    );
    $("groups").innerHTML = rows.length
      ? tab(
          [title(pivot), "May", "June", "Change", "Movement"],
          [
            ...rows.map(([k, v], i) => [
              button("drill" + i, k + " ↗", "link"),
              ...summary(v),
            ]),
            ["<b>Filtered total</b>", ...summary(totals)],
          ],
        )
      : "<p>No matching rows. Clear the search or select all providers.</p>";
    rows.forEach(
      ([k], i) =>
        ($("drill" + i).onclick = () => {
          const matches = subset.filter((r) => r[pivot] === k);
          modal(
            k,
            `<p>Fictional rates effective on the service day. Calls × rate = charge. Duplicate status is a synthetic cohort annotation. Required retries are excluded from suppression.</p>` +
              tab(
                [
                  "Source ID",
                  "Rate version",
                  "Calls",
                  "Rate",
                  "USD",
                  "Evidence",
                ],
                matches.map((r) => [
                  r.ref,
                  r.rateId,
                  r.calls,
                  money(r.rate),
                  money(r.amount),
                  r.evidence,
                ]),
              ),
          );
        }),
    );
    $("export").disabled = !subset.length;
    $("export").onclick = () =>
      save(
        "northstar-evidence.json",
        JSON.stringify(
          {
            source: stamp(d),
            currency: "USD cents",
            pivot,
            scope,
            term,
            totals,
            records: subset,
          },
          null,
          2,
        ),
      );
  }
  $("pivot").onchange = (e) => {
    pivot = e.target.value.toLowerCase();
    render();
  };
  $("sort").onchange = (e) => {
    order = e.target.value;
    render();
  };
  $("scope").onchange = (e) => {
    scope = e.target.value;
    render();
  };
  $("query").oninput = (e) => {
    term = e.target.value;
    render();
  };
  render();
}
