"use strict";
let audit, pinned, assignment;
function initReview(m) {
  audit = m;
  pinned = null;
  assignment = { owner: "", review: "" };
  $("mode").title = "View source and refresh history";
  drawOwners();
  drawLedger();
}
$("mode").onclick = () => {
  if (!audit || $("workspace").hidden) return;
  const a = audit.audit;
  openDialog(
    "Source status",
    `<p>${audit.source} · ${audit.replay ? "Historical replay" : "Current snapshot"}</p>` +
      table(
        ["Refresh record", "UTC"],
        [
          ["Last attempt", a.attempt],
          ["Last success", a.success],
          ["Complete through", a.through],
          ["Days covered", a.days],
          ["Revised days", a.revisions],
          ["Cycle or terms changed", a.rollover ? "Yes" : "No"],
        ],
      ) +
      "<p>Refresh re-reads the source and clears unsaved changes. A missing day blocks the forecast. All alerts remain local.</p>",
  );
};
function planRecord(m) {
  return { format: "review-v2", plan: m.snapshot, owner: assignment.owner, review: assignment.review };
}
function renderPlans(m) {
  $("pin").disabled = !m.days;
  $("pin").textContent = pinned ? "Compare plans" : "Pin plan A";
  $("latest").hidden = !m.deadline;
  $("latest").disabled = m.wait === m.offset && m.floor === m.target;
  $("latest").textContent = $("latest").disabled ? "Latest start selected" : "Try latest start";
  $("latest").onclick = () =>
    update({ scenario: m.scenario, wait: m.offset, target: m.floor, floor: m.floor });
  const last = m.wait === m.days - 1;
  const cost = num(m.marginal);
  const impact =
    cost === 0
      ? "no change in overage"
      : `$${m.marginal?.replace("-", "")} ${cost < 0 ? "less" : "more"} in overage`;
  $("delay").innerHTML = m.days
    ? `<b>Wait one day</b> · ${impact}. ${last ? "The cycle ends." : m.nextSafe ? `Safe pace ${m.nextSafe}/day${num(m.drop) > 0 ? ` (down ${m.drop})` : ""}.` : "No safe pace remains."}`
    : "";
  $("delay").hidden = !m.days;
  if (m.impossibleFrom) $("delay").innerHTML += ` Minimum no longer fits from ${dt(m.impossibleFrom)}.`;
  if (assignment.key !== JSON.stringify(m.snapshot?.settings)) {
    assignment = { owner: "", review: "" };
    $("save").lastChild.textContent = "Save plan";
  }
  const box = $("comparison");
  box.hidden = !pinned;
  if (!pinned) return;
  const compatible =
    pinned.version === m.version && m.scenario === pinned.scenario && m.floor === pinned.floor;
  box.innerHTML =
    `<div class="row"><h2>Compare plans</h2><button class="link" id="clear">Clear pin</button></div>` +
    (compatible
      ? `<p>Plan A is pinned. Change the date or target above to test plan B at the same ${m.pace}/day baseline.</p>` +
        table(
          ["Option", "Start", "Target / day", "Finish", "First over", "Total overage"],
          [pinned, m].map((v, i) => [
            i ? "B · Current" : "A · Pinned",
            dt(v.start),
            v.target,
            v.finish,
            dt(v.first),
            money(v.planned),
          ]),
        ) +
        '<div class="actions"><button id="chooseA">Choose A</button><button id="chooseB">Choose B</button></div>'
      : '<p>The baseline or minimum changed. Restore the original assumptions before comparing.</p><button id="restore">Restore A</button>');
  $("clear").onclick = () => {
    pinned = null;
    renderPlans(m);
  };
  if (!compatible) {
    $("restore").onclick = () => update(pinned.snapshot.settings);
    return;
  }
  $("chooseA").onclick = async () => {
    await update(pinned.snapshot.settings);
    if (valid) assign();
  };
  $("chooseB").onclick = assign;
}
$("pin").onclick = () => {
  if (!pinned) pinned = model;
  renderPlans(model);
  $("comparison").scrollIntoView({ block: "nearest" });
};
function assign() {
  openDialog(
    "Save this plan",
    `<p>${dt(model.start, true)} · ${model.target} credits/day · ${money(model.planned)} projected overage</p>
 <div class="pair"><label>Owner<input id="owner" list="people" maxlength="100" placeholder="Unassigned"></label>
 <label>Review date<input type="date" id="reviewDate" min="${model.cutoff}"></label></div>
 <datalist id="people"></datalist><button id="exportPlan" class="primary">Save & download JSON</button><p>Includes the original daily totals and planned path. Keep the file private.</p>`,
  );
  $("owner").value = assignment.owner;
  $("reviewDate").value = assignment.review || model.cutoff;
  audit.departments.forEach((d) => {
    if (d.owner) $("people").append(new Option(d.owner, d.owner));
  });
  $("exportPlan").onclick = () => {
    if (!$("reviewDate").reportValidity()) return;
    assignment = {
      owner: $("owner").value.trim(),
      review: $("reviewDate").value,
      key: JSON.stringify(model.snapshot.settings),
    };
    const record = planRecord(model);
    loadedPlan = record;
    $("later").textContent = "Replay saved plan a week later →";
    download(
      "credit-plan-" + model.cutoff + ".json",
      JSON.stringify(record, null, 2),
      "application/json",
    );
    $("modal").close();
    $("save").lastChild.textContent = "Plan saved";
  };
}
$("save").onclick = assign;

function showWeekly(m) {
  const w = m.week;
  const rows = w.rows;
  $("drivers").insertAdjacentHTML(
    "afterbegin",
    `<section class="card"><div class="row"><h2>Weekly signals</h2><a href="#owners">Review owners →</a></div><p>${w.note}</p>` +
      (rows.length
        ? table(["Day", "Week before", "Actual", "Weekday median", "Signal"], rows) +
          (w.detail.length
            ? `<details><summary>Investigate ${w.spikes.join(", ")} by department</summary><p>Differences compare each flagged day with the same weekday one week earlier. Review positive and negative contributions together.</p>${table(
                ["Day", "Department", "Prior", "Actual", "Change"],
                w.detail.map(([day, name, a, b, v]) => [day, name, a, b, signed(v)]),
              )}<a href="#owners">Open department reviews →</a></details>`
            : "") +
          `<p>Five of seven paired weekdays and the weekly mean must each move by at least 20 credits and 20%. Spikes exceed the weekday median by at least 50 credits, 50% and three median absolute deviations. ${w.limited ? "Some days have fewer than three prior matches. Spike detection is unavailable for those days." : ""}</p>`
        : "") +
      "</section>",
  );
}
function drawOwners() {
  const d = audit.departments,
    alerts = audit.alerts;
  const pending = alerts.filter((a) => a.state === "Open");
  $("count").textContent = pending.length || "";
  if (!d.length) {
    $("owners").innerHTML =
      '<section class="card"><h2>Workspace totals only</h2><p>Use a private team CSV and budget directory to route reviews. No owner has been inferred.</p></section>';
    return;
  }
  $("owners").innerHTML =
    `<section class="card"><div class="row"><h2>Review queue · ${pending.length} open</h2><button id="outbox">Local outbox (${pending.filter((a) => a.preview).length})</button></div>
 <p>Through ${dt(audit.through, true)} UTC. No messages leave this device.</p><div id="issues"></div></section>
 <section class="card"><h2>Department budgets</h2><p>${audit.unassigned} of ${audit.used} credits have no assigned owner. This includes ${audit.unallocated} unallocated credits.</p>
 ${table(
   ["Department", "Owner", "Cycle usage", "Budget period", "Used / budget", "Review at", "Status"],
   d.map((x) => [
     x.team,
     x.owner || "Unassigned",
     x.total,
     x.start ? dt(x.start) + " – " + dt(x.end) : "—",
     x.limit ? x.used + " / " + x.limit : "—",
     x.threshold ? x.threshold + "%" : "—",
     x.status,
   ]),
 )}
 <p>Usage is attributed only where detail is available. The workspace allowance stays pooled. Department budgets are review thresholds. They do not enforce a cap.</p></section>`;
  $("issues").innerHTML =
    alerts
      .map(
        (a, i) =>
          `<div class="issue"><div><strong>${esc(a.team)} · ${a.percent}%</strong><p>${esc(a.owner || "Unassigned")} · ${a.used} of ${a.limit} credits · ${a.state}${a.until ? " until " + a.until : ""}</p></div><button data-review="${i}">Review</button></div>`,
      )
      .join("") || "<p>No thresholds reached.</p>";
  document
    .querySelectorAll("[data-review]")
    .forEach((b) => (b.onclick = () => inspectIssue(alerts[Number(b.dataset.review)])));
  $("outbox").onclick = () =>
    openDialog(
      "Local outbox",
      pending
        .filter((a) => a.preview)
        .map((a) => `<pre>${esc(a.preview)}</pre>`)
        .join("") || "<p>No open owner previews.</p>",
    );
}
function inspectIssue(a) {
  openDialog(
    "Owner preview",
    `<pre>${esc(a.preview || "Unassigned. Add a budget owner before routing.")}</pre><p>Local only · ${a.state}</p>
 <div class="actions">${Object.entries({
   Acknowledged: "Acknowledge",
   Snoozed: "Snooze one day",
   Resolved: "Resolve",
   Open: "Reopen",
 })
   .filter(([key]) => key !== a.state)
   .map(([key, name]) => `<button data-state="${key}">${name}</button>`)
   .join("")}</div>`,
  );
  document.querySelectorAll("[data-state]").forEach(
    (b) =>
      (b.onclick = async () => {
        document.querySelectorAll("[data-state]").forEach((x) => (x.disabled = true));
        try {
          Object.assign(audit, await post("issue", { id: a.id, state: b.dataset.state }));
          $("modal").close();
          drawOwners();
        } catch (e) {
          unavailable(e.message);
        }
      }),
  );
}
function drawLedger() {
  const s = audit.statement;
  if (!s) {
    $("ledger").innerHTML =
      '<section class="card"><h2>No statement loaded</h2><p>Launch with --ledger and a private statement file. Matching requires an account, period, currency and charge type.</p></section>';
    return;
  }
  const problems = s.rows.filter((r) => r.at(-1) !== "Matched");
  $("ledger").innerHTML =
    `<section class="card"><h2>${audit.demo ? "Northstar · Fictional statement" : "Imported statement"}</h2>
 <div class="stats">${metric("Invoice total", esc(s.totals.map((x) => x.join(" ")).join(" · ") || "—"), "Includes separate line items")}${metric("Items to review", problems.length, "Usage exceptions")}${metric("Duplicates excluded", s.duplicates.length, "By invoice and line ID")}</div>
 <p>${problems.map((r) => esc(r[0] + " · " + r[1] + " · " + r.at(-1) + (r[7] !== "—" ? " " + r[3] + " " + signed(r[7]) : ""))).join("<br>") || "No usage exceptions found."}</p>
 ${table(["Provider", "Account", "Period", "Unit", "Source / basis", "Recorded", "Billed", "Δ", "Status"], s.rows)}
 <p>File imports only. The ChatGPT credit pool is excluded from these provider amounts. Recorded and billed usage are compared, never added together.</p></section>
 <section class="card"><h2>Separate invoice lines</h2>${table(["Provider", "Account", "Period", "Type", "Currency", "Amount"], s.extras)}<p>Excluded duplicates · ${esc(s.duplicates.join(", ") || "None")}</p></section>
 <section class="card"><h2>Verified savings</h2>${s.verified.length ? table(["Provider", "Account", "Currency", "Savings", "Baseline", "Evidence", "Reviewer", "Basis"], s.verified) : "<p>Insufficient evidence. A matched bill confirms charges. Savings need a reviewed, comparable baseline with supporting records.</p>"}</section>`;
}
$("brief").onclick = () => openBrief(false);
async function openBrief(archive) {
  let content;
  try {
    content = (await post("brief", { archive, settings: model.snapshot?.settings, ...assignment })).text;
  } catch (e) {
    unavailable(e.message);
    return;
  }
  $("modal").close();
  openDialog(
    archive ? "Sync brief" : "Weekly brief",
    '<img src="/mark.svg" width="30" alt=""><article id="text"></article><div class="actions"><button class="primary" id="copy">Copy</button><button id="download">Markdown</button><button id="print">Print</button><button id="swap"></button></div>',
  );
  $("swap").textContent = archive ? "Current plan" : "Original sync brief";
  $("swap").onclick = () => openBrief(!archive);
  for (const line of content.split("\n").slice(1)) {
    if (!line.trim()) continue;
    const el = document.createElement(line.startsWith("## ") ? "h3" : "p");
    el.textContent = line
      .replace(/^## /, "")
      .replace(/\\([.*_-])/g, "$1")
      .replaceAll("&amp;", "&")
      .replaceAll("&lt;", "<")
      .replaceAll("&gt;", ">");
    $("text").append(el);
  }
  $("copy").onclick = async () => {
    try {
      await navigator.clipboard.writeText(content);
      $("copy").textContent = "Copied";
    } catch {
      $("copy").textContent = "Select text to copy";
    }
  };
  $("download").onclick = () => download("weekly-" + model.cutoff + ".md", content, "text/markdown");
  $("print").onclick = () => window.print();
}
async function checkSource() {
  if (!model || $("workspace").hidden) return;
  const version = model.version;
  try {
    const status = await post("status");
    if (model.version !== version) return;
    if (
      status.current &&
      status.automatic &&
      status.version !== version &&
      !pinned &&
      !assignment.key &&
      valid &&
      !loadedPlan &&
      !$("modal").open &&
      JSON.stringify(model.snapshot?.settings) === JSON.stringify(audit.snapshot?.settings)
    ) {
      await load();
      return;
    }
    if (!status.current || status.version !== version)
      unavailable("Source changed or stale. Refresh to load current data.");
  } catch (e) {
    if (model.version === version) unavailable("The local server is unavailable.");
  }
}
setInterval(checkSource, 30000);
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) checkSource();
});
