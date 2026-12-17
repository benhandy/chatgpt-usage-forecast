import { $, money, button, options, tab, modal, blocked } from "./ui.js";
const breakdown = (t) =>
  tab(
    ["Department", "June attribution"],
    [
      ["Product", money(t.Product)],
      ["Service", money(t.Service)],
      ["Shared · unsplit", money(t.shared)],
      ["Unassigned", money(t.unassigned)],
    ],
  ) +
  `<p>${money(t.direct)} direct · ${money(t.allocated)} allocated. Reallocation never changes the underlying bill.</p>`;
const checks = (rows) =>
  tab(
    ["Recipient", "Winning rule", "Spent", "Threshold", "Crossing"],
    rows.map((r) => [
      r.owner,
      r.scope || "Excluded",
      money(r.spend),
      money(r.limit),
      r.crossed || "—",
    ]),
  );
export function owners(d, api) {
  const a = d.allocation || {
    mode: "Fixed",
    effective: 1,
    product: 50,
    service: 50,
  };
  const keys = Object.keys(d.limits);
  $("main").innerHTML =
    `<h1>Who owns the spend?</h1><p class="lead">Review direct charges and share platform costs. All limits are simulated and advisory.</p>
 <section class="grid"><div class="panel"><h2>Department costs</h2>${breakdown(d.totals)}</div>
 <form class="panel" id="allocation"><h2>Split shared retrieval</h2>
 <div class="pair"><label>Weights<select id="weights">${options(["Fixed", "Measured"], a.mode)}</select></label><label>Effective June day<input id="effective" required type="number" min="1" max="30" value="${a.effective}"></label></div>
 <div class="pair" id="weightsPair"><label>Product weight<input required type="number" id="product" value="${a.product}" min="0" max="10000"></label><label>Service weight<input required type="number" id="service" value="${a.service}" min="0" max="10000"></label></div>
 <p>Measured weights use direct daily call counts. Zero combined weight leaves the service unsplit.</p><hr>
 <div class="inline"><button class="black">Preview allocation</button>${d.allocations.length ? '<button id="undo" type="button">Undo last change</button>' : ""}</div></form></section>
 <section class="panel"><div class="row"><h2>Personal soft limits</h2>${button("edit", "Edit limits")}</div>
 ${checks(d.checks)}<p>Individual overrides department, then company. Only direct, assigned usage counts. Service keys require explicit limits.</p>
 <hr><h3>Local outbox · ${d.alerts.length} recorded</h3>
 <p>One historical notice per owner, scope and threshold. Nothing is sent.</p>
 ${d.alerts.map((r, i) => button("alert" + i, r.owner + " · " + r.crossed + " ↗", "link")).join(" &nbsp; ")}
 <details><summary>Rule history</summary>
 ${d.allocations.map((x, i) => `<p>Allocation ${i + 1} · ${x.rule ? x.rule.mode + " from June " + x.rule.effective + (x.rule.mode === "Fixed" ? " · " + x.rule.product + " / " + x.rule.service : "") : "Removed"}</p>`).join("") || "<p>No allocations applied.</p>"}
 ${d.rules.map((x, i) => `<p>Limits ${i + 1} · ${keys.map((k) => k + " " + money(x.rule[k])).join(" · ")}</p>`).join("") || "<p>Default soft limits.</p>"}</details></section>`;
  $("weights").onchange = () => {
    $("weightsPair").hidden = $("weights").value === "Measured";
  };
  $("weights").onchange();
  d.alerts.forEach(
    (a, i) =>
      ($("alert" + i).onclick = () =>
        modal(
          a.owner + " · Local notice",
          `<p>Simulated · ${a.crossed} UTC. Your direct usage reached the ${money(a.limit)} ${a.scope} threshold. Review your model mix and confirm unusual traffic. No block is in effect.</p>`,
        )),
  );
  if (blocked(d)) {
    document
      .querySelectorAll("#allocation :is(button,input,select),#edit")
      .forEach((x) => (x.disabled = true));
    return;
  }
  $("allocation").onsubmit = async (e) => {
    e.preventDefault();
    const allocation = {
      mode: $("weights").value,
      effective: +$("effective").value,
      product: +$("product").value,
      service: +$("service").value,
    };
    const res = await api.send({ op: "inspect", allocation });
    modal(
      "Preview allocation",
      breakdown(res.allocation) +
        "<hr>" +
        button("apply", "Apply allocation", "black"),
    );
    $("apply").onclick = () => api.write({ op: "allocate", allocation });
  };
  if ($("undo")) $("undo").onclick = () => api.write({ op: "undo" });
  $("edit").onclick = () => {
    modal(
      "Edit soft limits",
      `<form id="limits"><p>USD per month per person. Clear an override to inherit. A blank service key stays excluded.</p><div class="pair">${keys.map((k, i) => `<label>${k}<input id="bound${i}" type="number" step=".01" min=".01" max="1000000" ${i ? "" : "required"} value="${d.limits[k] ? d.limits[k] / 100 : ""}"></label>`).join("")}</div><button>Preview crossings</button></form><div id="preview"></div>`,
    );
    $("limits").oninput = () => $("preview").replaceChildren();
    $("limits").onsubmit = async (e) => {
      e.preventDefault();
      const limits = Object.fromEntries(
        keys.map((k, i) => [k, Math.round(100 * $("bound" + i).value) || null]),
      );
      const res = await api.send({ op: "inspect", limits });
      $("preview").innerHTML =
        checks(res.checks) + "<hr>" + button("apply", "Save limits", "black");
      $("apply").onclick = () => api.write({ op: "limits", limits });
    };
  };
}
