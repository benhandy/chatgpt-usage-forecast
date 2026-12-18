// A reference belongs to exactly one opened bill. It never enters the main
// upload / activation path, and never receives the budget or provider rules.
import { $, esc } from "/decisions/ui.js";

export function columnFields(v) {
  return Object.entries(v.mapping).map(([name, known]) =>
    `<label>${name[0].toUpperCase() + name.slice(1)}
      <select name="${name}" required><option value="">Select…</option>
      ${v.columns.map((column, i) => `<option value="${i}" ${known === String(i) ? "selected" : known ? "disabled" : ""}>${esc(column)}</option>`).join("")}
      </select></label>`).join("");
}

const evidence = ({ start, end, currency, days, total, providers }) =>
  ({ start, end, currency, days, total, providers });

export function bindEarlier(bill, { read, analyze, money, valid, apply }) {
  const host = $("reference");
  if (!host) return;
  const pick = $("pickRef"), file = $("refFile"), remove = $("dropRef");
  const editor = $("refEditor"), budget = $("compareBudget");

  function cancel() {
    editor.replaceChildren();
    budget.disabled = false;
    if (remove) remove.disabled = false;
    pick.focus();
  }

  function draw(html) {
    editor.innerHTML = `<section aria-label="Earlier period">${html}
      <button type="button" class="quiet" id="cancelRef">Cancel</button></section>`;
    $("cancelRef").onclick = cancel;
  }

  function fail(message) {
    draw(`<p tabindex="-1" role="alert" id="refError">${esc(message)} ${bill.change ?
      "Your comparison is unchanged." : "Your current bill is unchanged."}</p>
      <button type="button" class="quiet" id="retryRef">Choose a different file</button>`);
    $("retryRef").onclick = () => file.click();
    $("refError").focus();
  }

  // Every attempt replaces the previous marker. A resolved request cannot
  // target a newer picker, a canceled attempt, or a new source with the same id.
  async function check(load, done) {
    draw('<span role="status">Checking earlier period…</span>');
    const marker = editor.firstElementChild;
    $("cancelRef").focus({ preventScroll: true });
    try {
      const result = await load();
      if (!marker.isConnected || !valid()) return;
      if (result.hint && !result.columns) return fail(result.hint);
      done(result);
    } catch {
      if (marker.isConnected && valid()) fail("Could not read the earlier period. Check the file and local server.");
    }
  }

  function preview(prior) {
    if (prior.columns) {
      draw(`<form id="refColumns"><h3>Match the earlier file’s columns</h3>
        <p>Use charges in major currency units.</p>
        <div class="fields">${columnFields(prior)}</div>
        <button class="primary">Check columns</button></form>`);
      const form = $("refColumns");
      form.querySelector("select").focus();
      form.onsubmit = event => {
        event.preventDefault();
        const mapping = Object.fromEntries(new FormData(form));
        check(() => analyze({ ...prior.data, mapping }), preview);
      };
      return;
    }
    if (prior.kind !== "charges") return fail("Choose a charge CSV. Credits are usage units.");
    if (prior.gaps) return fail("The earlier file has missing days. Check the dates and try a complete export.");
    draw(`<form id="refConfirm">
      <h3>Compare these periods?</h3>
      <p>Earlier · ${prior.start} to ${prior.end} · ${money(prior, prior.total)}<br>
      Current · ${bill.start} to ${bill.end} · ${money(bill, bill.total)}</p>
      <label><input type="checkbox" id="sameScope" required>
        Same accounts, billing basis, filters and provider aliases in both files.</label>
      <button class="primary" id="agree">Compare periods</button></form>`);
    $("sameScope").focus();
    $("refConfirm").onsubmit = event => {
      event.preventDefault();
      if (!$("sameScope").checked) return;
      check(() => analyze({ kind: "period", sameScope: true,
        current: evidence(bill), earlier: evidence(prior) }), change => apply(prior, change));
    };
  }

  host.onkeydown = event => {
    if (event.key === "Escape" && editor.childElementCount) cancel();
  };
  pick.onclick = () => file.click();
  if (remove) remove.onclick = () => { if (valid()) apply(null, null); };
  file.onchange = () => {
    const chosen = file.files[0];
    file.value = "";
    if (!chosen || !valid() || budget.hidden) return;
    budget.disabled = true;
    if (remove) remove.disabled = true;
    if (!/\.csv$/i.test(chosen.name)) return fail("Choose a charge CSV for the earlier period.");
    check(() => read(chosen), preview);
  };
}

export function earlierTools(bill) {
  if (bill.gaps) return '<small>Resolve missing dates before comparing periods.</small>';
  return `<div id="reference">
    <input id="refFile" type="file" hidden accept=".csv,text/csv">
    <button type="button" class="quiet" id="pickRef">${bill.change ?
      "Change earlier period" : "Compare with an earlier period"}</button>
    ${bill.change ? '<button type="button" class="quiet" id="dropRef">Remove comparison</button>' : ""}
    <div id="refEditor"></div></div>`;
}
