import {
  $,
  money,
  months,
  ratio,
  count,
  kpis,
  optionsFor,
  url,
  button,
  tab,
  modal,
  save,
  show,
} from "./common.js";
const metrics = [
  [
    "Net benefit",
    (r) => (r.covered ? r.benefit : null),
    "Each cell compares the default policy with doing nothing, after fees. Pooled credits settle at quarter end. Annual totals follow separate running balances.",
  ],
  [
    "Budget exposure",
    (r) => r.paths.Incumbent.exposure,
    "Monthly all-in spending above budget on the sequential incumbent path.",
  ],
  [
    "Forecast error",
    (r) => {
      let f = r.forecasts.Recent.horizons["7"];
      return f == null ? null : f - r.paths.None.cost;
    },
    "Recent seven-day mean forecast minus no-action close, seven days before month end.",
  ],
  [
    "False alarms",
    (r) => {
      let k = r.forecasts.Recent.episode;
      return k === "uncovered" ? null : Number(k === "fp");
    },
    "One per cycle when any eligible warning was followed by a close within budget.",
  ],
  [
    "Cost of waiting",
    (r) => (r.covered ? r.delay["3"] : null),
    "Three days later less immediate cost, holding the same portfolio. Negative means waiting helped.",
  ],
  [
    "Harm",
    (r) => (r.covered ? Math.max(0, -r.benefit) : null),
    "Extra cost compared with no action, including setup fees.",
  ],
  [
    "Regret",
    (r) => (r.covered ? r.regret : null),
    "Cost above the lowest-cost tested action on that day, with the same future demand.",
  ],
];
const ref = (r) => url([r.seed, r.company, r.month]);
const compact = (n) =>
  Math.abs(n) >= 100000
    ? (n < 0 ? "−" : "") + "$" + (Math.abs(n) / 100000).toFixed(1) + "k"
    : money(n);
export function year(data, params) {
  const s = data.summary,
    p = s.policies.Incumbent,
    baseline = s.policies.None;
  const metric = +params.get("metric") || 0;
  const sort = +params.get("sort") || 0;
  const filter = params.has("filter") ? +params.get("filter") : 0;
  const [name, value, note] = metrics[metric] || metrics[0];
  const records = data.rows.filter((r) => !filter || r.company === filter - 1);
  const valid = records.filter((r) => r.covered);
  const extremes = [...valid].sort((a, b) => a.benefit - b.benefit);
  const worst = extremes[0],
    best = extremes.at(-1),
    regret = [...valid].sort((a, b) => b.regret - a.regret)[0];
  const rows = data.companies
    .map((c, i) => records.filter((r) => r.company === i))
    .filter((a) => a.length);
  const peak = (a) => Math.max(...a.map((r) => Math.abs(value(r) || 0)));
  if (sort === 1) rows.sort((a, b) => peak(b) - peak(a));
  if (sort === 2)
    rows.sort((a, b) =>
      data.companies[a[0].company].localeCompare(data.companies[b[0].company]),
    );
  const max = peak(records);
  const format = (v) => (v == null ? "—" : metric === 3 ? String(v) : money(v));
  const open = (r, title) =>
    r ? `<a class="button mini" href="${ref(r)}">${title} ↗</a>` : "";
  const focus = worst?.benefit < 0 ? worst : regret;
  const loss = focus?.benefit < 0;
  const level =
    data.seed === 2 ? "Demo" : data.seed < 100 ? "Development" : "Evaluation";
  $("tools").innerHTML =
    `<select id="seed" aria-label="Annual seed">${data.seeds.map((n) => `<option value="${n}" ${n === data.seed ? "selected" : ""}>${n === 2 ? "Demo" : n < 100 ? "Development" : "Evaluation"} · ${n}</option>`).join("")}</select>` +
    button("download", "Export year ↓", "link");
  $("main").innerHTML =
    `<div class="row"><h1>${!focus ? "No eligible decisions." : loss ? "Acting cost " + money(-focus.benefit) + " extra." : money(focus.regret) + " left on the table."}</h1><a class="button black" href="#blind">Try blind replay →</a></div>
 <p class="lead">${focus ? `<a href="${ref(focus)}">${data.companies[focus.company]} · ${months[focus.month - 1]} ${focus.cutoff}</a> · ${loss ? "The optimizer cost more than doing nothing" : "The optimizer paid more than the best tested alternative"}. ${filter ? "Filtered company · " : ""}Largest ${loss ? "loss" : "regret"} in ${valid.length} eligible decisions.${focus.company === 4 ? " Measured through quarter end." : ""}` : "Check coverage."}</p>
 ${kpis([
   ["Modeled annual reduction", money(p.benefit), "All six companies · After fees"],
   ["Still over budget", money(p.exposure), "Total of monthly overruns"],
   [
     "False alarms",
     s.forecasts.Recent.cycles.fp,
     "Recent pace · One per cycle",
   ],
   ["Harmful decisions", s.losses + " / " + s.covered, "Isolated comparisons"],
 ])}
 <section class="panel annual"><div class="row"><h2>Year in review</h2><div class="inline">
 <select class="mini" id="metric" aria-label="Measure">${optionsFor(
   metrics.map((x) => x[0]),
   metric,
 )}</select>
 <select class="mini" id="filter" aria-label="Filter matrix by company">${optionsFor(["All companies", ...data.companies], filter)}</select>
 <select class="mini" id="sort" aria-label="Sort companies">${optionsFor(["Original order", "Largest magnitude", "Company name"], sort)}</select>
 </div></div>
 ${filter ? "<p>The filter selects the headline case and monthly rows. Annual totals above still cover all six companies.</p>" : ""}
 <div class="wrapx" tabindex="0" role="region" aria-label="Monthly case links"><table class="matrix"><thead><tr><th>${name}</th>${months.map((m) => "<th>" + m + "</th>").join("")}</tr></thead><tbody>
 ${rows
   .map(
     (a) =>
       `<tr><th scope="row">${data.companies[a[0].company]}</th>${a
         .map((r) => {
           const v = value(r),
             shade =
               v == null
                 ? "missing"
                 : v === 0
                   ? "empty"
                   : "tone" + Math.ceil(4 * Math.sqrt(Math.abs(v) / max));
           const text = v == null ? "—" : metric === 3 ? v : compact(v);
           const desc = `${data.companies[r.company]}, ${months[r.month - 1]}, ${name} ${v == null ? "unavailable" : format(v)}`;
           return `<td><a href="${ref(r)}" class="${shade} ${v < 0 ? "negative" : ""}" aria-label="${text} · ${desc}" title="${desc}">${text}</a></td>`;
         })
         .join("")}</tr>`,
   )
   .join("")}</tbody></table></div>
 <div class="row"><small>${records.filter((r) => value(r) != null).length}/${records.length} available · Darker = larger magnitude · ▲ negative · — unavailable</small>${button("exact", "Exact values ↗", "link")}</div><p>${note}</p></section>
 <section class="row"><div class="inline">${open(best, "Largest benefit")}${open(worst, "Lowest benefit")}${open(regret, "Highest regret")}</div><a href="#study">Explore the held-out study →</a></section>
 <details><summary>Compare the annual policies</summary>${policyTable(s)}<p>One ${level.toLowerCase()} seed · Whole-year cash comparisons use each policy’s own balances. The monthly examples hold the opening balance fixed, so their sum can differ from the annual result.</p></details>`;
  for (const k of ["seed", "metric", "sort", "filter"])
    $(k).onchange = (e) => {
      params.set(k, e.target.value);
      location.hash = "year?" + params;
    };
  $("download").onclick = () =>
    save("year-" + data.seed + ".json", JSON.stringify(data));
  $("exact").onclick = () =>
    modal(
      name,
      tab(
        ["Company", ...months],
        rows.map((a) => [
          data.companies[a[0].company],
          ...a.map((r) => format(value(r))),
        ]),
      ) +
        "<p>" +
        note +
        "</p>",
    );
}
export function policyTable(s) {
  return tab(
    [
      "Policy",
      "All-in",
      "Net benefit",
      "Exposure",
      "Fees",
      "Actions",
      "Equal-company benefit",
      "USD / success",
    ],
    ["None", "Threshold", "Incumbent", "Confirmation"].map((k) => {
      const x = s.policies[k];
      return [
        k,
        money(x.cost),
        money(x.benefit),
        money(x.exposure),
        money(x.fee),
        count(x.changes),
        ratio(x.equalCompany),
        x.cpu == null ? "—" : "$" + (x.cpu / 100).toFixed(4),
      ];
    }),
  );
}
