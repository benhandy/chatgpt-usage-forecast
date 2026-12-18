import { $, esc, modal, close, save } from "/decisions/ui.js";
import { check } from "./importer.js";
import { api, currency, period, n } from "./common.js";

const sheet = (bill) => bill ? {
  start: bill.start, end: bill.end, currency: bill.currency, budget: bill.budget ?? null,
  total: bill.total, providers: bill.providers.map(({name, amount}) => ({name, amount})),
} : null;
const forget = upload => upload && api({op:"forget", upload}).catch(() => {});

function template(bill) {
  const end = new Date(Date.parse(bill.end) + 86400000).toISOString().slice(0,10);
  // Do not copy a private alias or amount into a download.
  const row = ["Workspace","Ledger",1,bill.start,end,bill.currency,
    "Provider","Product","Account","Workflow","Model","0.00"];
  save("workflows.csv", "workspace,source,revision,start,end_exclusive,currency,provider,product,account,workflow,model,amount\n"+row.join(",")+"\n");
}

// One dialog owns one provisional token. Discard superseded results even if
// the user closes the picker while the server is validating a large file.
export function attach(bill, current, apply, replaces) {
  const prior = !!current;
  modal(prior ? "Compare earlier workflows" : replaces ? "Update workflow details" : "Add workflow details", `
    <p>${prior ? "Choose an earlier export from this source covering the same number of days." :
      replaces ? "Choose a newer revision with contract or paired tests. Keep the workspace, source, period and account totals unchanged." :
      "Explain charges already on this bill. The total stays the same."}</p>
    <p>Use a workflow CSV or spend-1 JSON up to 16 MB. Use aliases only. Exclude personal details, messages and keys.</p>
    ${!bill ? "" : `<details><summary>How to prepare a workflow CSV</summary>
      <p>Replace every placeholder. Use one row per provider, product, account, workflow and deployed model. Match provider names exactly. Leave unknown workflows or models blank.</p>
      <p>Use a stable workspace and source, a positive revision number and the same dates throughout. The last date is excluded. Enter charges in ${esc(bill.currency)}, up to six decimal places.</p>
      <button class="link" id="template">Download CSV template</button></details>`}
    ${prior ? "" : `<details><summary>How to add contract and quality evidence</summary>
      <p>Use a complete scenario with evidence, terms and budget. Link each contract to its row ID. Include the full service statement. Amounts use major units, prices and budgets use integer millionths.</p>
      <p>Supply paired outcomes without prompts. Only attest to independent, representative sampling on fresh cases if the candidate and test plan were fixed beforehand.</p>
      <button id="exampleTerms" class="link">Download fictional scenario JSON</button></details>`}
    <p><input id="workflowFile" hidden type="file" accept=".json,.csv">
    <button id="pickDetails">Choose ${prior ? "earlier " : ""}details</button></p>
    <div id="matched" role="status"></div>`);
  const dialog = document.querySelector("dialog"), file = $("workflowFile"),
    pick = $("pickDetails"), matched = $("matched");
  let token;
  const dispose = () => { forget(token); token = null; };
  dialog.addEventListener("close", dispose, {once:true});
  if ($("template")) $("template").onclick = () => template(bill);
  if ($("exampleTerms")) $("exampleTerms").onclick = async () => {
    try {
      const sample = await api({op:"workflow-example"});
      if (dialog.open && file.isConnected) save("fictional-workflows.json",JSON.stringify(sample,null,2));
    } catch {
      if (file.isConnected) $("problem").textContent="Could not load the example. Check the local server.";
    }
  };
  pick.onclick = () => file.click();
  pick.focus();
  file.onchange = async () => {
    const chosen = file.files[0];
    file.value = "";
    if (!chosen || pick.disabled) return;
    dispose();
    pick.disabled = true;
    matched.textContent = "Checking the period and provider totals…";
    const valid = () => dialog.open && matched.isConnected;
    const fail = text => {
      dispose();
      if (valid()) { matched.textContent = text; pick.disabled = false; pick.focus(); }
    };
    try {
      const pre = await check(chosen);
      token = pre.upload;
      if (!valid() || pre.hint) return fail(pre.hint);
      const result = await api({op:"link", upload:token, current, bill:sheet(bill), replaces});
      if (prior) token = null; // Server has already discarded the read-only source.
      if (result.upload) { dispose(); token = result.upload; }
      if (!valid() || result.hint) return fail(result.hint);
      const m = currency(pre.currency);
      matched.innerHTML = `<form id="matchScope">
        <h3>${m(pre.amount)} · ${period(pre.start,pre.end)}</h3>
        <p>${n(pre.records)} records · Revision ${n(pre.revision)}. ${prior ?
          `${n(Object.keys(result.matches).length)} matched · ${n(result.unmatched)} unmatched. Read-only comparison.` :
          `${esc(result.workspace)} / ${esc(result.source)} · ${n(result.accounts)} account groups.
          ${result.remainder ? m(result.remainder)+" stays unmatched. Reporting only." : "Provider totals match."}
          ${replaces ? (result.identical ? "Matched records retain their comparison." : "Record changes reset earlier workflow matches.")+" Plan settings reset." : ""}
          ${result.budget == null ? "" : "Using "+m(result.budget)+(replaces ? " for this period." : bill?.budget == null ? " budget from details." : " budget from the bill.")}`}</p>
        <label><input type="checkbox" id="confirmScope" required>
          I confirm the same accounts, provider aliases, billing basis and filters. Totals alone can’t prove this.</label>
        <p><button class="primary" id="applyDetails">${prior ? "Compare workflows" : "Attach details"}</button></p></form>`;
      pick.disabled = false;
      $("confirmScope").focus();
      $("matchScope").onsubmit = async event => {
        event.preventDefault();
        if (pick.disabled || !$("confirmScope").checked) return;
        if (Date.now() >= pre.deadline) return fail("This preview expired. Choose the file again.");
        pick.disabled = $("applyDetails").disabled = true;
        // init closes the dialog before the first ledger module finishes
        // loading. Transfer ownership before that close event can fire.
        const opening = token;
        token = null;
        try {
          await apply(prior ? result : opening, valid, pre.deadline, result.identical);
          if (valid()) close();
          if (prior) $("earlierWork")?.focus();
          if (replaces) $("replaceWork")?.focus();
        } catch {
          forget(opening);
          fail("Could not open this preview. Choose the file again.");
        }
      };
    } catch {
      fail("Check the file format and local server. Your current analysis is unchanged.");
    }
  };
}
