// A selection is speculative until the visitor explicitly opens it. The DOM
// node that initiated a request owns its response, even across rapid retries.
import { $, esc, close, modal } from "/decisions/ui.js";
import { api, rows } from "./common.js";
import { investigation, percentage } from "./drivers.js";
import { bindEarlier, columnFields, earlierTools } from "./earlier.js";
import { intake } from "./intake.js";
import { ordinary } from "./ordinary.js";
import { check, preview } from "./importer.js";
import { agentReview } from "./connected.js";

const problem = "Could not check the input. Check file access and the local server, then retry.";
const lifetime = 3600_000;
const releaseToken = (upload) => {
  if (upload) api({ op: "forget", upload }).catch(() => {});
};

// Monetary responses are exact decimal strings in major units. Group the
// integer without converting the fractional part to floating point.
function number(value) {
  const [whole, fraction] = value.split(".");
  return BigInt(whole).toLocaleString("en-US") +
    (fraction ? "." + fraction.padEnd(2, "0") : "");
}
const money = (v, x) => (v.currency === "USD" ? "$" : v.currency + " ") + number(x);
const source = { manual: "Manual entry", credits: "Daily credits", charges: "Charge CSV" };
const dates = new Intl.DateTimeFormat("en-US", {
  month: "short", day: "numeric", year: "numeric", timeZone: "UTC",
});

function reading(v, story) {
  const days = (Date.parse(v.end) - Date.parse(v.start)) / 86400000 + 1;
  const partial = v.kind === "charges" && days > v.days;
  const credits = v.kind === "credits";
  const first = v.providers?.[0];
  const amount = x => money(v, x);
  const total = credits ? number(v.total) : amount(v.total);
  const delta = v.difference;
  const gap = delta == null ? null : amount(delta.replace("-", ""));
  const under = delta?.startsWith("-");
  const same = delta === "0";
  const compare = delta != null && !partial;
  const figure = compare && !same && !v.change ? gap : total;
  const caption = story?.caption || (credits ? "credits used" : !compare ? (v.kind === "manual" ? "spent" : "in recorded charges")
    : same ? "on budget" : under ? "under budget" : "over budget");
  const relative = story && compare && !same && v.budget !== "0"
    ? ` (${percentage(delta, v.budget)} ${under ? "below" : "above"})` : "";
  let detail = "";
  if (credits) {
    const peak = v.peak;
    detail = v.total === "0" ? "Every recorded day shows zero usage."
      : peak.count === 1 ? `Highest daily use · ${number(peak.amount)} credits on ${dates.format(new Date(peak.date))}.`
      : `${peak.count} days tied at ${number(peak.amount)} credits. First on ${dates.format(new Date(peak.date))}.`;
    detail += " A bill needs the plan’s rates and allowance.";
  }
  else if (v.change && gap != null)
    detail = same ? "On budget." : `${gap} ${under ? "under" : "over"} the ${amount(v.budget)} budget${relative}.`;
  else if (compare) detail = `${total} spent against a budget of ${amount(v.budget)}${relative}.`;
  else if (partial && gap != null)
    detail = (same ? "Recorded charges alone match the budget."
      : `Recorded charges alone are ${gap} ${under ? "below" : "above"} the ${amount(v.budget)} budget.`)
      + " The final difference is unknown.";
  else if (!first) detail = "Add a budget to see how this compares with your target.";
  if (first && v.unallocated !== "0")
    detail += ` ${amount(v.unallocated)} of the total has no provider assigned. Check the split against the invoice before ranking providers.`;
  const caution = partial
    ? `<p class="missing"><b>Only ${v.days} of ${days} days show charges.</b> The rest are unknown. Check for missing records.</p>`
    : "";
  const missing = v.gaps?.ranges.map(([start, end]) =>
    dates.formatRange(new Date(start), new Date(end)));
  const more = missing && v.gaps.count - missing.length;
  const ranges = missing ? `<p><b>Dates to check</b> · ${missing.join(" · ")}${more ? " · " + more + (more === 1 ? " more gap" : " more gaps") : ""}</p>` : "";
  const parts = (v.providers || []).map(p => amount(p.amount));
  if (first && v.unallocated !== "0") parts.push(amount(v.unallocated));
  const sum = parts.length < 2 ? "" : parts.length <= 5
    ? `<p class="equation">${parts.join(" + ")} = <b>${total}</b></p>`
    : "<p>The total includes all listed providers and any unallocated spend.</p>";
  const facts = rows({
    "Dates (inclusive)": v.start === v.end ? v.start : v.start + " to " + v.end,
    ...(v.kind === "manual" ? {} : { "Rows checked": v.count.toLocaleString("en-US") }),
    ...(v.kind === "charges" ? { "Days with charges": v.days + " of " + days } : {}),
    [credits ? "Recorded credits" : "Recorded spend · " + v.currency]: total,
    ...(delta == null ? {} : {
      "Budget": amount(v.budget),
      [partial ? "Difference on recorded days only" :
        same ? "Difference" : under ? "Below budget" : "Above budget"]: gap,
    }),
  });
  const equation = delta == null ? "" :
    `<p class="equation">${total} − ${amount(v.budget)} = <b>${under ? "−" : ""}${gap}</b></p>`;
  const note = credits ? "One total per completed UTC day. Credits are usage units."
    : (partial ? "Days without records are unknown. No zeroes were added."
        : v.kind === "charges" ? "Check the supplied charges against your statement."
        : delta == null ? "This total is based on your entry. No budget was supplied."
        : "This uses the figures you entered. A budget difference does not prove savings.");
  return {
    title: `<span class="amount${figure.length > 18 ? " long" : figure.length > 9 ? " wide" : ""}">${figure}</span> <span class="unit">${caption}</span>`,
    dates: dates.formatRange(new Date(v.start), new Date(v.end)),
    caution,
    lead: detail ? `<p>${detail.trim()}</p>` : "",
    proof: `<section id="proof" aria-label="Calculation" hidden>${sum}${equation}${v.budget && v.budget !== "0" && !partial && !same ?
      `<p>${percentage(delta, v.budget)} ${under ? "below" : "above"} budget (rounded).</p>` : ""}
      ${story?.proof || ""}${ranges}${facts}<p>${note}</p></section>`,
  };
}

// These widths show shares of recorded spend. Never round a charge to draw it.
function breakdown(v) {
  if (v.kind === "credits")
    return `<div class="legend"><h2>Daily usage</h2></div>${rows({
      "First day": v.start, "Last day": v.end, "UTC days checked": number(String(v.days)),
    })}<p>To forecast a bill, use this CSV with a matching credit plan in the local forecast tool. No prices were supplied here.</p>`;
  if (!v.providers.length)
    return `<div class="legend"><h2>Period totals</h2><span>${v.currency}</span></div>
      ${rows({ "Amount spent": money(v, v.total), Budget: v.budget == null ? "Not supplied" : money(v, v.budget) })}
      <p>Only a total was supplied. Edit your figures to add a provider split from the invoice.</p>`;
  const render = items => `<dl class="contributions">${items.map(p =>
    `<div><dt>${esc(p.name)}</dt><dd>${money(v, p.amount)}</dd>
    ${v.total === "0" ? "" : `<svg aria-hidden="true" viewBox="0 0 ${v.total} 1" preserveAspectRatio="none"><rect width="${p.amount}" height="1" /></svg>`}</div>`).join("")}</dl>`;
  const remainder = v.unallocated === "0" ? "" : render([{ name: "Unallocated (no provider)", amount: v.unallocated }]);
  return `<div class="legend"><h2>By provider</h2><span>${v.total === "0" ? v.currency : "Share of " + money(v, v.total)}</span></div>
    ${render(v.providers.slice(0, 4))}
    ${v.providers.length > 4 ? `<button type="button" class="quiet" id="more" aria-controls="remaining" aria-expanded="false">Show ${v.providers.length - 4} more</button>
      <div id="remaining" hidden>${render(v.providers.slice(4))}</div>` : ""}
    ${remainder}`;
}

async function analyze(data) {
  const response = await fetch("/intake", {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data),
  });
  if (response.status === 413) return { hint: "The encoded file is too large. Try a smaller export." };
  if (!response.ok) throw Error();
  return response.json();
}

async function read(file) {
  if (!file.size) return { hint: "The file is empty. Choose a CSV or JSON file with records." };
  if (file.size > 16_000_000) return { hint: "Use a file of at most 16 MB." };
  if (/\.json$/i.test(file.name)) return check(file, true);
  if (!/\.csv$/i.test(file.name)) return { hint: "Choose a CSV or JSON file. Save spreadsheets as CSV first." };
  const bytes = await file.arrayBuffer();
  let raw;
  try {
    raw = new TextDecoder("utf-8", { fatal: true }).decode(bytes);
  } catch {
    return { hint: "Save the CSV as UTF-8 text." };
  }
  if (raw.startsWith("workspace,") && raw.split("\n", 1)[0].includes("end_exclusive")) return check(file);
  const data = { kind: "csv", raw, details: true };
  const v = await analyze(data);
  return v.columns ? { ...v, data } : v;
}

const button = (id, title, primary = false) =>
  `<button type="button" id="${id}" class="${primary ? "primary" : "quiet"}">${title}</button>`;
const submit = (label) => `<button id="check" class="primary" type="submit">${label}</button>`;
const actions = (content) => `<div class="tools">${content}</div>`;
const hint = '<p id="hint" role="alert" tabindex="-1" hidden></p>';
const input = (name, title, attrs = "", value = "") =>
  `<label>${title}<input name="${name}" value="${esc(value)}" ${attrs}></label>`;
// Let the server reject an overlong paste. Truncation can change the amount.
const decimal = 'inputmode="decimal"';
const budget = (value) => input("budget", "Budget (optional)", decimal, value);

export function createDesk({ init, hasBill, restore, release }) {
  let current, batch, draft, previewToken, expiry, sessionDeadline, timer, returnView;
  const active = () => current || batch || hasBill();
  const resume = () => {
    if (expiry && Date.now() >= expiry) return expire();
    draft = null;
    if (batch) return batch();
    if (hasBill()) {
      surface(true);
      restore();
    } else if (current) {
      result();
      if (returnView) {
        returnView();
        returnView = null;
        $("showMath").focus({ preventScroll: true });
      }
    } else setup();
  };
  function discard() {
    releaseToken(previewToken);
    previewToken = null;
  }
  function reset() {
    agent.leave();
    discard();
    clearTimeout(timer);
    batch = current = draft = expiry = sessionDeadline = returnView = null;
    release();
  }
  function clear(message) {
    reset();
    history.replaceState(null, "", "/workspace");
    setup(typeof message === "string" ? message : "Session cleared. Saved local reviews are unchanged.");
  }
  function confirmClear() {
    close();
    modal("Clear this session?", `<p>This closes your analysis. You’ll need to reopen the file or enter the figures again. Saved local reviews stay on disk.</p>
      ${actions(button("keep", "Keep analysis") + button("confirmClear", "Clear session", true))}`);
    $("keep").onclick = close;
    $("confirmClear").onclick = clear;
    $("keep").focus();
  }
  // A short-lived review caps this view without shortening a later source's
  // session or extending the original Workspace deadline.
  function startTimer(deadline = Date.now() + lifetime, reviewDeadline = Infinity) {
    clearTimeout(timer);
    sessionDeadline = deadline;
    expiry = Math.min(deadline, reviewDeadline);
    timer = setTimeout(expire, expiry - Date.now());
  }
  function expire() {
    clear("Session ended. Reopen your source to continue.");
  }
  window.addEventListener("sourceexpired", expire);
  document.addEventListener("visibilitychange", () => {
    if (expiry && Date.now() >= expiry) expire();
  });
  window.addEventListener("pagehide", () => {
    if (expiry || !$("simpleHeader").hidden) {
      reset();
      close();
      $("main").replaceChildren();
      $("body").replaceChildren();
      $("walkthrough").replaceChildren();
    }
  });
  window.addEventListener("pageshow", e => {
    if (e.persisted && !$("main").childNodes.length)
      clear("Reopen your source to continue.");
  });

  function surface(bill) {
    agent.leave();
    close();
    discard();
    $("simpleHeader").hidden = bill;
    $("analysisHeader").hidden = !bill;
    document.querySelector("footer").hidden = !bill;
    document.body.classList.toggle("simple", !bill);
    $("walkthrough").hidden = true;
    $("error").hidden = true;
    for (const link of document.querySelectorAll('header a[href="/home"]')) {
      link.target = expiry && (bill || active()) ? "_blank" : "_self";
      link.rel = "noopener";
      if (expiry && (bill || active())) link.setAttribute("title", "Home opens separately so this session stays here");
      else link.removeAttribute("title");
    }
  }
  function openBill(upload, deadline) {
    batch = current = draft = returnView = null;
    clearTimeout(timer);
    expiry = sessionDeadline = null;
    if (upload) startTimer(deadline);
    surface(true);
    document.title = "yawn.spend · Spending analysis";
  }

  function page(title, html, label = "", focus = true, spread = null) {
    surface(false);
    // Billing dates belong in the page only, never in the browser history title.
    document.title = "yawn.spend · Workspace";
    const heading = `${label ? `<p class="caption">${label}</p>` : ""}<h1>${title}</h1>`;
    $("main").innerHTML = spread
      ? `<section class="desk spread"><div class="lead">${heading}${spread.lead}</div><div class="sheet">${html}</div>
          <div class="shelf">${spread.foot || ""}</div></section>`
      : `<section class="desk">${heading}${html}</section>`;
    $("here").onclick = event => {
      event.preventDefault();
      if (active()) resume();
      else { setup(); $("main").focus(); }
    };
    for (const value of $("main").querySelectorAll(".desk dd"))
      if (value.textContent.length > 20) value.parentElement.classList.add("precise");
    if ($("resume")) $("resume").onclick = resume;
    if ($("cancel")) $("cancel").onclick = () => setup();
    window.scrollTo(0, 0);
    if ($("clear")) $("clear").parentElement.classList.add("manage");
    if (focus) {
      $("main").focus({ preventScroll: true });
    }
  }
  function showError(text) {
    const node = $("hint");
    if ($("choose")) $("pickLabel").textContent = "Retry with a file";
    node.hidden = false;
    node.textContent = text + (active() && !$("choose") ? " Your previous analysis is still available." : "");
    node.focus();
  }
  const back = () => button("cancel", "Choose another source") +
    (active() ? button("resume", "Return to analysis") : "");
  const sample = () => active()
    ? '<a id="sample" target="_blank" rel="noopener" href="/demo">Try the fictional example ↗</a><small>Opens in a new tab. Your analysis stays here.</small>'
    : '<a id="sample" href="/demo">Try the fictional example →</a>';

  const agent = agentReview({
    page, active, change: setup, clear: confirmClear, deadline: () => sessionDeadline,
    valid: () => expiry && Date.now() < expiry,
    exit() {
      if (active()) return resume();
      setup();
      $("useAgent").focus();
    },
    commit(open, deadline) {
      release();
      current = draft = returnView = null;
      batch = open;
      startTimer(sessionDeadline, deadline);
      history.replaceState(null, "", "/workspace#analysis");
      open();
    },
  });

  function setup(message = "", invoice = null) {
    if (typeof message !== "string") message = "";
    draft = null;
    if (!expiry) startTimer();
    page(active() ? "Change your source" : "Bring your AI bill.",
      `<input id="file" type="file" multiple hidden accept=".csv,.tsv,.xlsx,.json,.jsonl,.ndjson,text/csv,application/json">
       <div id="progress" role="status"></div>${hint}
       <button id="choose" class="pick" tabindex="0"><span><span id="pickLabel">Choose files</span><small>Drop here · Excel, CSV, TSV, JSON or JSON Lines</small></span><span aria-hidden="true">↑</span></button>
       <button id="manual" class="pick" tabindex="0"><span>Enter a total<small>Check a budget or split costs by provider</small></span><span aria-hidden="true">→</span></button>
       <button id="useAgent" class="pick"><span>Use an agent<small>Check approved sources without uploading again</small></span><span aria-hidden="true">→</span></button>
       <div class="formats"><a href="/charges.csv" download>CSV template ↓</a>
       <details><summary>Supported files</summary>
        <p>Up to 12 files, 16 MB combined. Try a bill on its own or add supporting files together.</p>
        <p><strong>Excel, CSV or TSV</strong> · Use values only. Include a header with amount and currency for bills. Include dates to compare statements.</p>
        <p><strong>Operational records</strong> · One row per deployment, usage record, traffic count or paired check. Flat JSON and JSON Lines also work.</p>
        <p><strong>Charges CSV</strong> · date, provider, amount, currency. One currency. Use YYYY-MM-DD and decimal amounts without symbols.</p>
        <p><strong>Credits CSV</strong> · date, credits. One total per day.</p>
        <p><strong>JSON</strong> · spend-1 or an opportunity scenario for contract and workflow analysis.</p>
       </details></div>`, "Workspace", !!active() || !!message, {
        lead: `${message ? `<p role="status">${esc(message)}</p>` : ""}
          <p>${active() ? "Your current analysis stays open until you accept a new one." : "Check your total and see what changed. Add usage, deployment or quality records anytime."}</p>
          ${active() ? button("resume", "← Return to analysis") : ""}`,
        foot: `<p class="privacy">Use aliases and remove names, prompts and keys. Whole files go to the local server on this computer. Sessions end on reload or after an hour. Saved reviews stay on disk.</p><div>${sample()}</div>`,
      });
    const file = $("file");
    if (active()) $("choose").focus({ preventScroll: true });
    $("choose").onclick = () => file.click();
    $("manual").onclick = () => manual();
    $("useAgent").onclick = () => agent.start();
    const drop = file.closest(".desk");
    drop.ondragover = event => event.preventDefault();
    drop.ondrop = event => {
      event.preventDefault();
      choose(Array.from(event.dataTransfer.files));
    };
    file.onchange = () => choose(Array.from(file.files));
    async function choose(files) {
      const f = files[0];
      if (!f || !file.isConnected) return;
      file.value = "";
      const status = document.createElement("span");
      status.textContent = "Checking locally…";
      $("progress").replaceChildren(status);
      $("hint").hidden = true;
      try {
        if (!invoice && await ordinary(files)) {
          if (!status.isConnected) return;
          return intake(files, {
            page, valid: () => expiry && Date.now() < expiry,
            exit() {
              if (active()) return resume();
              setup();
              $("choose").focus({preventScroll:true});
            },
            clear: confirmClear, change: setup, replacing: !!active(),
            commit(open) {
              release();
              current = draft = returnView = null;
              batch = open;
              startTimer(sessionDeadline);
              history.replaceState(null, "", "/workspace#analysis");
            },
          });
        }
        if (!status.isConnected) return;
        const v = await read(f);
        if (!status.isConnected) return releaseToken(v.upload);
        if (v.invoice) return setup("Invoice ready. Choose the original spending file to find the exact decision saved on this computer.", v.invoice);
        if (invoice && !v.saved) {
          releaseToken(v.upload);
          return showError("No matching approval here. Choose the original file on the computer where the simulation was saved.");
        }
        if (v.columns) return mapping(v);
        if (v.hint) return showError(v.hint);
        review(v, invoice);
      } catch {
        if (status.isConnected) showError(problem);
      } finally {
        status.remove();
      }
    };
  }

  function mapping(v) {
    page("Match your columns",
      `<p>${esc(v.hint)} Amount must be a charge in major currency units.</p>
      <form id="match"><div class="fields">${columnFields(v)}</div>${hint}${actions(submit("Check columns") + back())}</form>`);
    bind($("match"), form => ({ ...v.data, mapping: Object.fromEntries(new FormData(form)) }));
  }

  function bind(form, collect) {
    form.onsubmit = async event => {
      event.preventDefault();
      if ($("check").disabled) return;
      $("check").disabled = true;
      $("hint").hidden = true;
      const data = collect(form);
      const fields = form.querySelectorAll("input,select,.allocation button,#addProvider");
      for (const field of fields) field.disabled = true;
      try {
        const v = await analyze(data);
        if (!form.isConnected) return;
        if (v.hint) return showError(v.hint);
        if (data.kind === "manual") draft = data;
        review(v);
      } catch {
        if (form.isConnected) showError(problem);
      } finally {
        if (form.isConnected) {
          for (const field of fields) field.disabled = false;
          $("check").disabled = false;
        }
      }
    };
  }

  function manual(data = {}, last) {
    const required = "required type=date";
    const previous = last && reading(last);
    page(previous ? previous.title : "Enter your totals",
      `<div class="legend"><h2>${last ? "Edit figures" : "Billing period"}</h2></div>
      <form id="totals" autocomplete="off">
        <div class="fields">
          ${input("start", "Start date", required, data.start)}
          ${input("end", "End date", required, data.end)}
          ${input("currency", "Currency code", 'required autocapitalize="characters" placeholder="e.g. USD"', data.currency)}
          ${input("total", "Amount spent", decimal + " required", data.total)}
          ${budget(data.budget ?? "")}
        </div>
        <div id="providers"></div>
        ${button("addProvider", "+ Add a provider breakdown")}
        ${hint}${actions(submit(last ? "Check changes →" : "Check figures →") +
          (last ? button("undo", "Cancel edit") : back()))}
      </form>`, previous ? "Last checked · " + previous.dates : "Manual entry", true, {
        lead: previous ? previous.lead + "<small>Check your edits to update the preview.</small>" : "<p>Include the first and last day. Use completed days in UTC.</p>",
      });
    if (last) $("undo").onclick = () => last === current ? result() : review(last);
    function add(p = {}) {
      const row = document.createElement("div");
      row.className = "allocation";
      row.innerHTML = input("alias", "Provider alias", "required", p.name) +
        input("amount", "Amount", decimal + " required", p.amount) + '<button type="button">Remove</button>';
      row.querySelector("button").onclick = () => { row.remove(); $("addProvider").focus(); };
      $("providers").append(row);
      if (!p.name) row.querySelector("input").focus();
    }
    data.providers?.forEach(add);
    $("addProvider").onclick = () => add();
    bind($("totals"), form => {
      const { start, end, currency, total, budget } = form.elements;
      const providers = Array.from(form.querySelectorAll(".allocation"), row => ({
        name: row.querySelector("[name=alias]").value, amount: row.querySelector("[name=amount]").value,
      }));
      return { kind: "manual", start: start.value, end: end.value, currency: currency.value.toUpperCase(),
        total: total.value, budget: budget.value, providers };
    });
  }

  function review(v, invoice = null) {
    const replace = active() ? "<p>Opening replaces this tab’s previous analysis.</p>" : "";
    if (v.upload) {
      const saved = v.saved;
      const receipt = saved ? `<p>Saved simulation v${saved.version} · ${saved.percent ? saved.percent + "% planned" : saved.count + " selected"}</p>
        <button id="openSaved" class="primary">${invoice ? "Compare with this invoice" : "Check next invoice"} →</button>` : "";
      page("Review your evidence", replace + receipt + preview(v) + hint + actions(back()), "Local JSON");
      previewToken = v.upload;
      const analysis = $("useFile"), archive = $("openSaved");
      if (archive) analysis.classList.remove("primary");
      for (const open of [analysis, archive].filter(Boolean)) open.onclick = async () => {
        if (analysis.disabled) return;
        analysis.disabled = true;
        if (archive) archive.disabled = true;
        open.disabled = true;
        open.textContent = "Opening analysis…";
        try {
          // The active source now owns the token. Cancelled opens must retire it.
          previewToken = null;
          await init(v.upload, () => open.isConnected, v.deadline, open === archive ? {archive:true, invoice} : {});
        } catch {
          releaseToken(v.upload);
          if (open.isConnected) {
            open.textContent = "Preview unavailable";
            showError("The preview expired or could not open. Choose the file again.");
          }
        }
      };
      return;
    }
    report(v, false);
  }

  function result() {
    report(current, true);
  }

  function report(v, opened) {
    const story = v.kind === "charges" ? investigation(v, x => money(v, x), dates) : null;
    const view = reading(v, story);
    const edit = v.kind === "manual" ? button("edit", "Edit figures") : "";
    const replace = !opened && active() ? "<small>Opening replaces the current analysis in this tab.</small>" : "";
    const comparison = v.kind === "credits" ? "" :
      button("compareBudget", v.budget == null ? "+ Compare with a budget" : "Change budget");
    const controls = opened ? edit : button("openAnalysis", "Open analysis →", true) + edit;
    const earlier = opened && v.kind === "charges" ? earlierTools(v) : "";
    const title = `<button type="button" id="showMath" aria-expanded="false" aria-controls="proof">
      ${view.title}<span class="explain">Check the math</span></button>`;
    const foot = opened ? `${actions(button("change", "Change source") + button("clear", "Clear session"))}
      <div>${sample()}</div>` : actions(back());
    const sourceNote = opened ? "This session ends on reload or after an hour." : "Checked locally. Open to use these figures in this tab.";
    const guide = story && !opened && !v.gaps ? "<small>Open analysis to compare with an earlier charge CSV.</small>" : "";
    const offer = earlier && !v.change && !v.gaps;
    const work = opened && story && !v.gaps
      ? `<div class="workAdd"><p>These charges show who billed you. Which work used it?</p>
          ${button("addWork", "Add workflow details →")}</div>` : "";
    const sheet = (story?.statement ?? breakdown(v)) + guide + comparison +
      (offer ? "" : earlier) + (opened && story ? story.note : "") + replace;
    page(title, sheet + (controls ? actions(controls) : ""),
      (opened ? "Analysis" : "Preview") + " · " + source[v.kind] + " · " + view.dates + (story ? " · " + v.currency : ""), true, {
        lead: view.caution + view.lead + (story?.lead || "") + view.proof + (offer ? earlier : "") + work,
        foot: `<p class="privacy">${sourceNote}</p>${foot}`,
      });
    $("showMath").onclick = () => {
      const proof = $("proof");
      proof.hidden = !proof.hidden;
      $("showMath").setAttribute("aria-expanded", String(!proof.hidden));
    };
    $("showMath").focus({ preventScroll: true });
    const foldedLabel = $("more")?.textContent;
    if ($("more")) $("more").onclick = () => {
      const hidden = !$("remaining").hidden;
      $("remaining").hidden = hidden;
      $("more").setAttribute("aria-expanded", String(!hidden));
      $("more").textContent = hidden ? foldedLabel : "Show fewer";
    };
    story?.bind();
    if ($("addWork")) $("addWork").onclick = async e => {
      const trigger = e.currentTarget;
      const {attach} = await import("./link.js");
      if (!trigger.isConnected || $("compareBudget").hidden) return;
      const linked = {bill:v, restore:rememberDetails(), deadline:expiry};
      const active = document.querySelector('.ledger .columns[aria-expanded=true]');
      linked.provider = active?.querySelector("span")?.textContent.trim();
      attach(v, null, (token, valid, deadline) =>
        init(token, () => valid() && current === v, Math.min(expiry, deadline), {linked}));
    };
    bindComparison(v, opened);
    if (earlier) bindEarlier(v, {
      async read(chosen) {
        const response = await read(chosen);
        if (response.upload) releaseToken(response.upload);
        return response;
      }, analyze, money,
      valid() {
        if (current !== v) return false;
        if (Date.now() < expiry) return true;
        expire();
        return false;
      },
      apply(earlier, change) {
        const showProof = !$("proof").hidden;
        current = { ...v, earlier, change };
        report(current, true);
        if (showProof) $("showMath").click();
      },
    });
    if (edit) $("edit").onclick = () => manual(opened ? v : draft, v);
    if (opened) {
      $("change").onclick = () => {
        returnView = rememberDetails();
        setup();
      };
      $("clear").onclick = confirmClear;
    } else $("openAnalysis").onclick = () => {
      const restore = rememberDetails();
      release();
      draft = null;
      returnView = null;
      batch = null;
      startTimer(sessionDeadline);
      current = v;
      history.replaceState(null, "", "/workspace#analysis");
      result();
      restore();
      $("showMath").focus({ preventScroll: true });
    };
  }

  function rememberDetails() {
    // Remember disclosure ids only. Never carry a draft, note or label across views.
    const buttons = Array.from(document.querySelectorAll(
      '#showMath[aria-expanded=true], #more[aria-expanded=true], .ledger .columns[aria-expanded=true]'
    ), b => b.id);
    return () => {
      const y = window.scrollY;
      for (const id of buttons) {
        const control = $(id);
        if (control?.getAttribute("aria-expanded") === "false" && !control.closest("[hidden]"))
          control.click();
      }
      window.scrollTo(0, y);
    };
  }

  function bindComparison(v, opened) {
    const start = $("compareBudget");
    if (!start) return;
    start.onclick = () => {
      const open = $("openAnalysis");
      const edit = $("edit");
      if (open) open.disabled = true;
      if (edit) edit.disabled = true;
      start.hidden = true;
      if ($("addWork")) $("addWork").disabled = true;
      const reference = $("reference");
      if (reference) reference.hidden = true;
      const form = document.createElement("form");
      form.id = "comparison";
      form.autocomplete = "off";
      form.innerHTML = `<label for="limit">Budget for this period · ${esc(v.currency)}</label>
        ${hint}<div class="pair">
          <input id="limit" name="budget" ${decimal} required value="${v.budget ?? ""}">
          <button id="applyBudget" class="primary" type="submit">Compare</button>
        </div><div class="pair">${button("cancelBudget", "Cancel")}
        ${v.budget != null ? button("removeBudget", "Remove budget") : ""}</div>`;
      start.after(form);
      const field = $("limit");
      const cancel = () => {
        form.remove();
        if (open) open.disabled = false;
        if (edit) edit.disabled = false;
        start.hidden = false;
        if ($("addWork")) $("addWork").disabled = false;
        if (reference) reference.hidden = false;
        start.focus();
      };
      $("cancelBudget").onclick = cancel;
      form.onkeydown = event => { if (event.key === "Escape") cancel(); };
      field.oninput = () => { $("hint").hidden = true; };
      field.focus();
      field.select();

      // The form owns this response. A later view can never receive its data.
      async function update(budget) {
        if (field.disabled) return;
        const submit = $("applyBudget");
        const remove = $("removeBudget");
        submit.disabled = field.disabled = true;
        if (remove) remove.disabled = true;
        // Keep Escape available while the submitted control is disabled.
        $("cancelBudget").focus({ preventScroll: true });
        try {
          const delta = await analyze({ kind: "compare", total: v.total, budget });
          if (!form.isConnected || (opened && current !== v)) return;
          if (Date.now() >= expiry) return expire();
          if (delta.hint) return showError(delta.hint);
          const next = { ...v, budget: delta.budget, difference: delta.difference };
          if (opened) current = next;
          else if (draft) draft.budget = delta.budget ?? "";
          const restore = rememberDetails();
          report(next, opened);
          restore();
          $("showMath").focus({ preventScroll: true });
        } catch {
          if (form.isConnected) showError("Could not compare. Check the local server and try again.");
        } finally {
          submit.disabled = field.disabled = false;
          if (remove) remove.disabled = false;
        }
      }
      if ($("removeBudget")) $("removeBudget").onclick = () => update("");
      form.onsubmit = event => {
        event.preventDefault();
        update(field.value);
      };
    };
  }

  // Previous demo hashes may still be in this document's history after
  // replacing a source. Do not give a private result a reloadable demo URL.
  function alignHistory(upload) {
    if (upload) {
      if (location.pathname !== "/workspace")
        history.replaceState(null, "", "/workspace#analysis");
    } else if (!hasBill()) {
      history.replaceState(null, "", current || batch ? "/workspace#analysis" : "/workspace");
    }
  }
  function detach({bill, deadline, restore}) {
    release();
    current = bill;
    startTimer(deadline);
    history.replaceState(null, "", "/workspace#analysis");
    result();
    restore();
    $("addWork")?.focus({preventScroll:true});
  }
  return { setup, clear: confirmClear, openBill, alignHistory, detach };
}
