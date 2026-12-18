// File bytes stay in this tab and the loopback request. Only a positively
// selected, closed-vocabulary column rule can outlive the visit.
import { currency } from "./common.js";
import { bind, html } from "./outcome.js";

const key = "yawn.spend:layout-1";
function layouts() {
  try {
    const data = JSON.parse(localStorage.getItem(key) || "{}");
    return Object.fromEntries(Object.entries(data).filter(([k,v]) =>
      /^[a-f0-9]{64}$/.test(k) && typeof v === "string" && /^[a-z]{1,24}$/.test(v)).slice(-32));
  } catch { return {}; }
}
function store(data) {
  try { localStorage.setItem(key, JSON.stringify(Object.fromEntries(Object.entries(data).slice(-32)))); }
  catch { /* The caller checks whether the requested rule persisted. */ }
}
export const remembered = layout => layouts()[layout.key] === layout.value;
export const remember = layout => store({...layouts(), [layout.key]:layout.value});
export function forget(layout) {
  const data = layouts();
  delete data[layout.key];
  store(data);
}
export function forgetAll() {
  try { localStorage.removeItem(key); } catch { /* Storage unavailable. */ }
}

// Use the browser's asynchronous encoder. Only the base64 payload goes
// to the local preview. The previous byte-by-byte JS path blocked input.
function encode(file, signal) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    const cancel = () => reader.abort();
    const aborted = () => reject(new DOMException("", "AbortError"));
    if (signal.aborted) return aborted();
    signal.addEventListener("abort", cancel, {once:true});
    reader.onloadend = () => signal.removeEventListener("abort", cancel);
    reader.onerror = () => reject(new Error("File read failed."));
    reader.onabort = aborted;
    reader.onload = () => {
      const data = reader.result;
      resolve(data.slice(data.lastIndexOf(",") + 1));
    };
    reader.readAsDataURL(file);
  });
}

export async function review(files, choices, next, signal, omitLayouts = []) {
  if (files.length > 12 || files.reduce((sum,file) => sum + file.size,0) > 16000000)
    throw Error("Choose up to 12 files, 16 MB combined.");
  try {
    const encoded = [], memory = layouts();
    for (const k of omitLayouts) delete memory[k];
    for (const file of files) encoded.push(await encode(file, signal));
    const response = await fetch("/opportunities", {
      method:"POST", headers:{"Content-Type":"application/json"}, signal,
      body:JSON.stringify({op:"onboard", files:encoded, choices, memory, next}),
    });
    if (response.ok) return await response.json();
  } catch { /* File errors may include document paths. */ }
  throw Error("Could not check these files. Check the local server and retry with a values-only export.");
}

function context({view,previous}) {
  return {v:view, index:new Map(previous.map(r => [r.id,r])), m:currency("USD")};
}
export const renderOutcome = ({outcome:o}) => html(context(o),o.bill);
export const wireOutcome = (root,{outcome:o},update) => bind(root,context(o),o.bill,update);

// Four-column CSVs can also be the legacy daily mapping form. Let the
// general reader handle statement, unit, usage and localized headers.
function ledgerField(k) {
  return /^(amount|cost|column|field)([a-z]|[1-6])$/.test(k) ||
    /^(amountpaid|pricepaid|paidamount|amountdue|balancedue|paymentamount|reportedcost)$/.test(k) ||
    /^(item|amt|tipo|devise|moneda|divisa|betrag|montant|importe|monto|costo|coste|kosten)$/.test(k) ||
    /type|kind|category|lineid|lineitemid|chargeid|transactionid|recordid|service|cents?$|minor/.test(k) ||
    /net|gross|billed|listcost|unit|period|month|status|project|model|description|invoice/.test(k) ||
    /requests|tokens|deployment|eligible|switched|caseid|pass/.test(k);
}

// Preserve the focused daily and strict scenario readers. This is routing,
// never a trust decision. The chosen server parser validates all columns.
export async function ordinary(files) {
  if (files.length !== 1) return true;
  const f = files[0];
  if (!f.size || f.size>16000000) return false;
  const head = await f.slice(0,16384).text();
  if (/\.json$/i.test(f.name))
    return (/^\s*\{/.test(head) && !/"(?:schema|terms|evidence)"\s*:/.test(head) &&
      /"(?:invoice|statement|billing|bill|invoice[ _]?(?:number|no|id|header)|amount[ _]?due|balance[ _]?due|subtotal)"\s*:/i.test(head)) ||
      /^\s*\[/.test(head) || /^\s*\{\s*"rows"\s*:/.test(head) ||
      (/^\s*\{[^{}[\]]*\}/.test(head) && !/"schema"\s*:/.test(head));
  if (!/\.csv$/i.test(f.name)) return true;
  const first = head.split("\n",1)[0];
  if (first.startsWith("workspace,") && first.includes("end_exclusive")) return false;
  if (/[;\t\0]/.test(first) || (first.includes(",") && /[^\x00-\x7f]/.test(first))) return true;
  const fields = first.toLowerCase().split(",").map(k => k.replace(/[^a-z0-9]/g,""));
  if (fields.length === 2 && fields.includes("credits") && fields.includes("date")) return false;
  // Recurring headers and signed ledger entries need row-level checks. Keep
  // the daily provider summary for ordinary nonnegative charge templates.
  const repeated = data => first && data.includes("\n" + first + "\n");
  if (fields.length === 4 && fields.some(k=>["date","servicedate","chargedate"].includes(k))
      && fields.some(k=>["provider","vendor","providername"].includes(k))
      && fields.some(k=>["currency","currencycode"].includes(k))
      && fields.some(k=>["amount","cost","charge"].includes(k))) {
    // Credits and the second page header can both appear late in a bill.
    const data = f.size > 16384 ? await f.text() : head;
    return repeated(data) || /[0-9]\/[0-9]|(?:^|,)[ \t]*"?[-(][0-9]|[0-9]-"?(?:,|$)/m.test(data);
  }
  if (repeated(head)) return true;
  if (fields.length === 4 && fields.includes("date") && fields.includes("amount") &&
      fields.includes("currency") && fields.includes("cost") && !head.split("\n").slice(1,3).some(row => {
        const cells = row.split(",");
        return ["cost","amount"].every(f => /^[0-9.]+$/.test((cells[fields.indexOf(f)] || "").trim()));
      })) return false;
  if (fields.length === 4 && !fields.some(ledgerField)) return false;
  return fields.length > 1 || head.includes("\n");
}
