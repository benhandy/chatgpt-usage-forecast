// A selection is speculative until the visitor explicitly opens it. The DOM
// node that initiated a request owns its response, even across rapid retries.
import { $, esc, close, modal } from "/decisions/ui.js";
import { api, rows } from "./common.js";
import { check, preview } from "./importer.js";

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
const period = (v) => v.start === v.end ? v.start : v.start + " to " + v.end;
const source = { manual: "Manual entry", credits: "Daily credits", charges: "Charge CSV" };

function facts(v) {
  const credits = v.kind === "credits";
  const coverage = (Date.parse(v.end) - Date.parse(v.start)) / 86400000 + 1;
  return rows({
    "Dates (inclusive)": period(v),
    ...(v.kind === "manual" ? {} : { Rows: v.count.toLocaleString("en-US") }),
    [credits ? "Usage" : "Total · " + v.currency]: credits ? number(v.total) + " credits" : money(v, v.total),
    ...(v.budget != null ? { Budget: money(v, v.budget) } : {}),
    ...(v.difference && money(v, v.difference.replace("-", "")).length > 12
      ? { [v.difference.startsWith("-") ? "Under budget" : "Over budget"]: money(v, v.difference.replace("-", "")) }
      : {}),
  }) + (coverage > v.days ? `<p class="notice">Charges appear on ${v.days} of ${coverage} days. Other days are unknown. Check for missing rows.</p>` : "");
}

function answer(v) {
  if (v.kind === "credits") return number(v.total).length > 12
    ? "Your recorded credit usage" : `You used ${number(v.total)} credits.`;
  if (v.difference === "0") return "You spent exactly your budget.";
  if (v.difference != null) {
    const under = v.difference.startsWith("-");
    const gap = money(v, v.difference.replace("-", ""));
    if (gap.length > 12) return under ? "You came in under budget." : "You went over budget.";
    return `You spent ${gap} ${under ? "less" : "more"} than your budget.`;
  }
  const [first, second] = v.providers;
  if (v.kind === "charges" && second && first.amount !== second.amount)
    return `${esc(first.name)} had the highest total${money(v, first.amount).length > 12 ? "" : " at " + money(v, first.amount)}.`;
  if (money(v, v.total).length > 12) return "Your recorded spend";
  return v.kind === "manual" ? `You spent ${money(v, v.total)}.` : `Recorded charges total ${money(v, v.total)}.`;
}

function breakdown(v) {
  if (!v.providers?.length) return "";
  const partial = v.unallocated !== "0";
  const detail = v.providers.map(p =>
    `<div><dt>${esc(p.name)}</dt><dd>${money(v, p.amount)}</dd></div>`).join("");
  return `<h2>By provider</h2><dl class="facts">${detail}
    ${partial ? `<div><dt>Unallocated (no provider)</dt><dd>${money(v, v.unallocated)}</dd></div>` : ""}</dl>`;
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
  if (/\.json$/i.test(file.name)) return check(file);
  if (!/\.csv$/i.test(file.name)) return { hint: "Choose a CSV or JSON file. Save spreadsheets as CSV first." };
  const bytes = await file.arrayBuffer();
  let raw;
  try {
    raw = new TextDecoder("utf-8", { fatal: true }).decode(bytes);
  } catch {
    return { hint: "Save the CSV as UTF-8 text." };
  }
  const data = { kind: "csv", raw };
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
  let current, draft, previewToken, expiry, timer;
  const active = () => current || hasBill();
  const resume = () => {
    draft = null;
    if (hasBill()) {
      surface(true);
      restore();
    } else if (current) result();
    else setup();
  };
  function discard() {
    releaseToken(previewToken);
    previewToken = null;
  }
  function reset() {
    discard();
    clearTimeout(timer);
    current = draft = expiry = null;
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
  function startTimer(deadline = Date.now() + lifetime) {
    clearTimeout(timer);
    expiry = deadline;
    timer = setTimeout(expire, deadline - Date.now());
  }
  function expire() {
    clear("Session ended. Reopen your file or enter your figures again.");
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
    current = draft = null;
    clearTimeout(timer);
    expiry = null;
    if (upload) startTimer(deadline);
    surface(true);
    document.title = "yawn.spend · Spending analysis";
  }

  function page(title, html, label = "", focus = true, spread = null) {
    surface(false);
    document.title = "yawn.spend · " + (label || "Workspace");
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
      if (value.textContent.length > 24) value.parentElement.classList.add("precise");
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

  function setup(message = "") {
    draft = null;
    if (!expiry) startTimer();
    page(active() ? "Change your source" : "What did you spend?",
      `<input id="file" type="file" hidden accept=".csv,.json,text/csv,application/json">
       <div id="progress" role="status"></div>${hint}
       <button id="choose" class="pick"><span><span id="pickLabel">Choose a file</span><small>Charges or credits in CSV · Detailed records in JSON</small></span><span aria-hidden="true">↑</span></button>
       <button id="manual" class="pick"><span>Enter a total<small>Compare a budget or split costs by provider</small></span><span aria-hidden="true">→</span></button>
       <div class="formats"><a href="/charges.csv" download>CSV template ↓</a>
       <details><summary>Supported files</summary>
        <p>UTF-8, up to 16 MB. Use completed UTC days.</p>
        <p><strong>Charges CSV</strong> · date, provider, amount, currency. One currency. Use YYYY-MM-DD and decimal amounts without symbols.</p>
        <p><strong>Credits CSV</strong> · date, credits. One total per day.</p>
        <p><strong>JSON</strong> · spend-1 or an opportunity scenario for contract and workflow analysis.</p>
       </details></div>`, "Workspace", !!active() || !!message, {
        lead: `${message ? `<p role="status">${esc(message)}</p>` : ""}
          <p>${active() ? "Your current analysis stays open until you accept a new one." : "See which providers account for your bill, or check a total against your budget."}</p>
          ${active() ? button("resume", "← Return to analysis") : ""}`,
        foot: `<p class="privacy">Use aliases and remove names, prompts and keys. A local server checks your data on this computer. Sessions end on reload or after an hour. Saved reviews stay on disk.</p><div>${sample()}</div>`,
      });
    const file = $("file");
    $("choose").onclick = () => file.click();
    $("manual").onclick = () => manual();
    file.onchange = async () => {
      const f = file.files[0];
      if (!f) return;
      file.value = "";
      const status = document.createElement("span");
      status.textContent = "Checking locally…";
      $("progress").replaceChildren(status);
      $("hint").hidden = true;
      try {
        const v = await read(f);
        if (!status.isConnected) return releaseToken(v.upload);
        if (v.columns) return mapping(v);
        if (v.hint) return showError(v.hint);
        review(v);
      } catch {
        if (status.isConnected) showError(problem);
      } finally {
        status.remove();
      }
    };
  }

  function mapping(v) {
    const fields = Object.entries(v.mapping).map(([name, known]) =>
      `<label>${name[0].toUpperCase() + name.slice(1)}
        <select name="${name}" required><option value="">Select…</option>
        ${v.columns.map((column, i) => `<option value="${i}" ${known === String(i) ? "selected" : known ? "disabled" : ""}>${esc(column)}</option>`).join("")}
        </select></label>`).join("");
    page("Match your columns",
      `<p>${esc(v.hint)} Amount must be a charge in major currency units.</p>
      <form id="match"><div class="fields">${fields}</div>${hint}${actions(submit("Check columns") + back())}</form>`);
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
    page("Enter your totals",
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
      </form>`, "Manual entry", true, {
        lead: "<p>Include the first and last day. Use completed days in UTC.</p>",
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

  function review(v) {
    const replace = active() ? "<p>Opening replaces this tab’s previous analysis.</p>" : "";
    if (v.upload) {
      page("Review your evidence", replace + preview(v) + hint + actions(back()), "Local JSON");
      previewToken = v.upload;
      const open = $("useFile");
      open.onclick = async () => {
        open.disabled = true;
        try {
          // The active source now owns the token. Cancelled opens must retire it.
          previewToken = null;
          await init(v.upload, () => open.isConnected, v.deadline);
        } catch {
          releaseToken(v.upload);
          if (open.isConnected) showError("The preview expired or could not open. Choose the file again.");
        }
      };
      return;
    }
    const edit = v.kind === "manual" ? button("edit", "Edit figures") : "";
    const providers = v.providers?.length
      ? `<details><summary>Check provider totals (${v.providers.length})</summary>${breakdown(v)}</details>` : "";
    page("Does this look right?", facts(v) + providers + replace +
      actions(button("openAnalysis", "Open analysis →", true) + edit + back()), source[v.kind]);
    if (edit) $("edit").onclick = () => manual(draft, v);
    $("openAnalysis").onclick = () => {
      release();
      draft = null;
      current = v;
      startTimer();
      history.replaceState(null, "", "/workspace#analysis");
      result();
    };
  }

  function result() {
    const v = current;
    let next;
    if (v.kind === "credits")
      next = "A service contract and its prices are needed to turn credits into a cost.";
    else if (v.kind === "charges")
      next = "Check these totals against your statement. Testing a model change requires a JSON file with usage, pricing and quality evidence.";
    else if (v.budget == null)
      next = "Add a budget to compare your spend with a target.";
    else next = "This compares your total with your budget. A difference alone can’t establish why it happened or prove savings.";
    page(answer(v),
      actions((v.kind === "manual" ? button("edit", "Edit figures", true) : "") +
        button("change", "Change source", v.kind !== "manual") + button("clear", "Clear session")) +
      facts(v) + breakdown(v) + `<p>${next}</p><div class="sample">${sample()}</div>`, source[v.kind]);
    if ($("edit")) $("edit").onclick = () => manual(v, v);
    $("change").onclick = () => setup();
    $("clear").onclick = confirmClear;
  }
  // Previous demo hashes may still be in this document's history after
  // replacing a source. Do not give a private result a reloadable demo URL.
  function alignHistory(upload) {
    if (upload) {
      if (location.pathname !== "/workspace")
        history.replaceState(null, "", "/workspace#analysis");
    } else if (!hasBill()) {
      history.replaceState(null, "", current ? "/workspace#analysis" : "/workspace");
    }
  }
  return { setup, clear: confirmClear, openBill, alignHistory };
}
