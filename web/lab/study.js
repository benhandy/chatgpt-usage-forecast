import {
  $,
  money,
  months,
  ratio,
  count,
  kpis,
  button,
  tab,
  url,
  save,
  optionsFor,
} from "./common.js";
import { policyTable } from "./year.js";
export function study(run, annual) {
  if (run.missing) {
    $("main").innerHTML =
      '<h1>Run the study locally.</h1><p class="lead">From the project directory, run <code>python3 stress.py full</code> and reload. Completed seeds resume automatically.</p>';
    return;
  }
  const s = run.summary,
    p = s.policies.Incumbent,
    c = s.policies.Confirmation;
  const win = run.paired.filter((x) => x.Incumbent > x.Confirmation).length;
  const methods = ["Recent", "Cycle", "Robust", "Weekday", "P25", "P75"];
  const how = s.forecasts.Recent;
  const d = run.diagnostics;
  const links = Object.entries(s.extremes)
    .map(
      ([k, ref]) =>
        `<a class="button" href="${url(ref)}">${{ win: "Best outcome", harm: "Worst loss", regret: "Largest regret" }[k]} · ${annual.companies[ref[1]]}, ${months[ref[2] - 1]} · ${money(Math.abs(d.amounts[k]))} ↗</a>`,
    )
    .join("");
  $("tools").innerHTML =
    button("json", "Export study ↓", "link") +
    button("print", "Print brief", "black");
  $("print").onclick = () => window.print();
  $("json").onclick = () =>
    save("held-out-study.json", JSON.stringify(run, null, 2));
  $("main").innerHTML =
    `<article id="report"><div class="eyebrow">Held-out evaluation · ${run.paired.length} paired years · ${count(s.n)} company-months</div>
 <h1>${money(p.benefit)} modeled benefit.</h1><p class="lead">The incumbent beat confirmation in ${win} of ${run.paired.length} annual runs. Combined difference ${money(p.benefit - c.benefit, true)} after fees. Synthetic scenarios cannot establish real-world savings.</p>
 ${kpis([
   ["After-action exposure", money(p.exposure), "Combined across years"],
   [
     "Harmful cases",
     s.losses + " / " + count(s.covered),
     "Isolated comparisons",
   ],
   ["Warning precision", ratio(how.cycles.precision), "Recent · per cycle"],
   [
     "Missed breaches",
     how.cycles.fn,
     "Plus " + how.uncovered + " unscored cycles",
   ],
 ])}
 <h2>Which policy worked?</h2>${policyTable(s)}
 <p>USD over all annual runs. Equal-company benefit averages each company's reduction as a share of its own baseline. Quality guards paused routing on ${p.blockedDays} days. The simulation assumes no lost successful outcomes.</p>
 <section><h2>Where to investigate</h2><p>Exposure fell by ${money(s.policies.None.exposure - p.exposure)}. Median decision benefit ${money(s.median)} · 5th to 95th percentile ${money(s.p05)} to ${money(s.p95)}. ${s.missed} holds had a cheaper tested option. Cost-only hindsight can favor more changes than the budget objective.</p><div class="inline studyLinks">${links}</div></section>
 <p class="mono">Fictional companies / Stress lab · 2025 / Protocol ${run.hash.slice(0, 16)}</p></article>
 <section id="details">
 <h2>Where did the money go?</h2>
 ${tab(
   [
     "Company",
     "Months",
     "Net benefit",
     "Exposure reduced",
     "Guarded months",
     "Harm / scored",
     "1d wait helped",
     "",
   ],
   d.companies.map((t) => [
     annual.companies[t.company],
     t.n,
     money(t.benefit),
     money(t.reduced),
     t.affected,
     t.losses + " / " + t.covered,
     t.wait ? `<a href="${url(t.wait)}">${t.delayHelps} · Best wait ↗</a>` : 0,
     t.lowest ? `<a href="${url(t.lowest)}">Lowest benefit ↗</a>` : "—",
   ]),
 )}
 <p>Dollar columns compare complete policy histories. Guarded months had a restricted action at least once. Harm and wait counts use isolated decisions. A one-day wait can change rollout slippage or skip the fee if the window expires. Choose 1d in the replay to see the difference.</p>
 <hr><h2>Is confirmation worth the wait?</h2>
 <p>Confirmation made ${count(c.changes)} decisions to act versus ${count(p.changes)} for the incumbent. It won ${run.paired.filter((x) => x.Confirmation > x.Incumbent).length} of ${run.paired.length} years. These are the largest monthly differences in each direction, excluding pooled contracts with different opening balances.</p>
 <div class="inline studyLinks">${d.examples.map(({ ref, difference: v }) => `<a class="button" href="${url(ref)}">${annual.companies[ref[1]]} · ${months[ref[2] - 1]} · Confirmation cost ${money(Math.abs(v))} ${v > 0 ? "less" : "more"} ↗</a>`).join("")}</div>
 <hr><div class="row"><h2>Forecast accuracy</h2>
 <select id="horizon" aria-label="Forecast horizon">${optionsFor(["1 day left", "3 days left", "7 days left", "14 days left"], 2)}</select></div>
 <div id="errTable"></div>
 <p>Untouched closes · Bias = forecast minus actual. WAPE divides total absolute error by total absolute close. Sample counts vary with reporting gaps. P90 is the 90th percentile absolute error.</p>
 <hr><div class="row"><h2>Warning quality</h2><select id="unit" aria-label="Warning unit"><option>One episode per cycle</option><option>Eligible daily origins</option></select></div>
 <div id="warnings"></div>
 <p>Only before a strict breach. TP and FP are correct and false warnings. TN and FN are correct silences and misses. Precision = TP / warnings. Recall = TP / breaches. False-positive rate = FP / non-breaches. Actionable counts include same-day activation after expected approval.</p>
 <details><summary>Paired annual benefits</summary>${tab(
   [
     "Seed",
     "Threshold",
     "Incumbent",
     "Confirmation",
     "Incumbent less confirmation",
   ],
   run.paired.map((r) => [
     `<a href="#year?seed=${r.seed}">${r.seed} ↗</a>`,
     money(r.Threshold),
     money(r.Incumbent),
     money(r.Confirmation),
     money(r.Incumbent - r.Confirmation, true),
   ]),
 )}</details>
 <details><summary>Methods &amp; limits</summary><p>Each policy can activate once per month after seven complete days. Threshold uses duplicate removal at 105% projected spend. Confirmation waits for two consecutive recommendations unless the last feasible start would pass. The incumbent minimizes projected exposure, then changes, burden and cost. All use identical underlying demand. Isolated forks compare a common balance through settlement without future actions. The matrix excludes missing evidence from fork rankings.</p><p>Warm-up, edited and blind samples are excluded. Repeated daily origins are correlated. These are scenario outcomes, without statistical confidence claims.</p></details></section>`;
  function tables() {
    $("errTable").innerHTML = tab(
      ["Method", "Origins", "Bias", "MAE", "WAPE", "P90"],
      methods.map((k) => {
        const x = s.forecasts[k].horizons[[1, 3, 7, 14][+$("horizon").value]];
        return [
          k,
          count(x.n),
          money(x.bias, true),
          money(x.mae),
          ratio(x.wape),
          money(x.p90),
        ];
      }),
    );
    const daily = $("unit").selectedIndex;
    $("warnings").innerHTML = tab(
      [
        "Method",
        "TP",
        "FP",
        "TN",
        "FN",
        "Precision",
        "Recall",
        "False positive",
        daily ? "Abstained" : "Unscored",
        "Median lead",
        "Actionable cycles",
      ],
      methods.map((k) => {
        const f = s.forecasts[k],
          x = daily ? f.daily : f.cycles;
        return [
          k,
          x.tp,
          x.fp,
          x.tn,
          x.fn,
          ratio(x.precision),
          ratio(x.recall),
          ratio(x.fpr),
          daily ? f.abstain : f.uncovered,
          f.lead == null ? "—" : f.lead + "d",
          f.actionable,
        ];
      }),
    );
  }
  $("horizon").onchange = $("unit").onchange = tables;
  tables();
}
