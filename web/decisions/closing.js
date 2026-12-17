import { $, money, tab, options, button, modal, save, close } from "./ui.js";
export function invoices(d, api) {
  const m = d.metrics,
    b = d.invoice;
  $("main").innerHTML =
    `<h1>${b ? "$" + b.totals[0][1] + " payable." : d.case === "Imported" ? "No invoice for this snapshot." : "Waiting for the invoice."}</h1>
 <p class="lead">${money(m.spend)} in recorded usage. ${b ? "Credits affect payment separately." : d.case === "Imported" ? "Imported snapshots stop on June 20 and have no invoice. Choose the June case to replay a full close." : "Advance to Invoice received to review the simulated statement."}</p>`;
  if (!b) return;
  $("main").innerHTML +=
    `<section class="panel"><div class="row"><h2>June service reconciliation</h2>
 <label>Statement<select id="variant">${options(["Standard", "Exceptions", "Conflict"], api.variant())}</select></label></div>
 <div id="conflict" role="alert"></div>
 ${tab(
   ["Provider", "Account", "Recorded", "Billed", "Difference", "Status"],
   b.rows.map((r) => [r[0], r[1], ...r.slice(5)]),
 )}
 <p>USD · June 1–30 · Usage matched on provider, account, service period, currency and charge type.</p>
 ${tab(
   ["Provider", "Other lines", "USD"],
   b.extras.map((r) => [r[0], r[3], r[5]]),
 )}
 ${b.duplicates.map((x) => `<p>Duplicate excluded · ${x}</p>`).join("")}</section>
 <section><h2>Reviewed savings withheld</h2>
 <p>No approved comparable counterfactual. An invoice establishes the amount billed. Savings require a reviewed baseline, comparable scope and supporting records.</p>
 ${d.plans.map((p, i) => `<p><a href="#plans">Decision ${i + 1}</a> · ${money(p.baseline - p.pick.cost)} estimated avoidance · ${money(-p.toBaseline, true)} observed change versus baseline.</p>`).join("")}</section>`;
  $("variant").onchange = async (e) => {
    const value = e.target.value;
    try {
      await api.statement(value);
    } catch (err) {
      $("variant").value = api.variant();
      $("conflict").textContent = err.message + " Kept previous statement.";
    }
  };
}
export function imports(api) {
  modal(
    "Import a fictional snapshot",
    `<p>Use the Northstar template for June 20. USD cents, fixed cohorts and matched May days. Preview before storing in a separate local replay. Use synthetic inputs only.</p>
 <hr>${button("example", "Download JSON template ↓")}<hr>
 <label>Scenario file<input type="file" accept=".json" id="file"></label><div id="preview"></div>`,
  );
  let current = 0;
  $("example").onclick = async () =>
    save(
      "northstar.json",
      JSON.stringify(await api.send({ op: "example" }), null, 2),
    );
  const field = $("file");
  field.onchange = async (e) => {
    const file = e.target.files[0],
      id = ++current;
    $("preview").replaceChildren();
    $("problem").textContent = "";
    if (!file) return;
    try {
      if (file.size > 250000) throw Error("Use a JSON file under 250 KB.");
      const source = JSON.parse(await file.text());
      const { metrics: m, token } = await api.send({ op: "preview", source });
      if (current !== id || !field.isConnected || !$("preview")) return;
      $("preview").innerHTML =
        `<p>${m.coverage[0]} rows · May ${money(m.prior)} · June ${money(m.spend)} · Budget ${money(source.budget)}</p><hr><div class="inline">${button("confirm", "Confirm import", "black")}${button("cancel", "Cancel")}</div>`;
      $("confirm").onclick = () =>
        api.write({ op: "import", source, token }, "overview");
      $("cancel").onclick = close;
    } catch (err) {
      if (current === id && field.isConnected)
        $("problem").textContent =
          err instanceof SyntaxError ? "Check JSON syntax." : err.message;
    }
  };
}
