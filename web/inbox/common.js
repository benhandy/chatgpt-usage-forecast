import { esc, tab } from "/decisions/ui.js";
export const label = (r) => esc(r.workflow || r.product || "Unassigned");
export const n = (x) =>
  x == null ? "—" : x.toLocaleString("en-US", { maximumFractionDigits: 6 });
export function currency(c) {
  return (x) => {
    if (Number.isSafeInteger(x) || typeof x === "bigint") {
      // A loss added to a large bill can exceed the safe range of either input.
      const a = BigInt(x < 0 ? -x : x),
        f = a % 1000000n;
      const frac = f
        ? "." +
          String(f)
            .padStart(6, "0")
            .replace(/0{1,4}$/, "")
        : "";
      return (
        (x < 0 ? "−" : "") +
        (c === "USD" ? "$" : esc(c) + " ") +
        (a / 1000000n).toLocaleString("en-US") +
        frac
      );
    }
    return x == null
      ? "—"
      : (x < 0 ? "−" : "") +
          (c === "USD" ? "$" : esc(c) + " ") +
          (Math.abs(x) / 1e6).toLocaleString("en-US", {
            minimumFractionDigits: x % 1000000 ? 2 : 0,
            maximumFractionDigits: 6,
          });
  };
}
export const date = (s) =>
  new Date(s * 1000).toISOString().slice(0, 16).replace("T", " ") + " UTC";
// Source windows have an exclusive end. Calendar labels include the last billed day.
export function period(start, end) {
  const first = new Date(start + "T00:00:00Z"),
    stop = new Date(end + "T00:00:00Z");
  const last = new Date(stop.getTime() - 86400000);
  const format = (date, fields) =>
    date.toLocaleDateString("en-US", { timeZone: "UTC", ...fields });
  if (
    first.getUTCDate() === 1 &&
    stop.getUTCDate() === 1 &&
    first.getUTCFullYear() === last.getUTCFullYear() &&
    first.getUTCMonth() === last.getUTCMonth()
  )
    return format(first, { month: "long", year: "numeric" });
  const stamp = (d) =>
    format(d, { month: "short", day: "numeric", year: "numeric" });
  return start === last.toISOString().slice(0, 10)
    ? stamp(first)
    : stamp(first) + " – " + stamp(last);
}
export const when = (v) =>
  `${esc(v.workspace)} &nbsp; / &nbsp; ${period(v.start, v.end)} &nbsp; / &nbsp; ${v.simulated ? "Demo data · Legacy screen allows some new failures" : v.source === "synthetic-import" ? "Local import · synthetic example" : "Local import"}`;
export const action = {
  route: "Switch eligible calls",
  clean: "Remove duplicates",
  both: "Remove duplicates, then switch",
  hold: "No change",
};
export const rows = (o) =>
  `<dl class="facts">${Object.entries(o)
    .map(([k, v]) => `<div><dt>${esc(k)}</dt><dd>${esc(v ?? "—")}</dd></div>`)
    .join("")}</dl>`;
export function quality(r) {
  const q = r.quality;
  if (q?.reasons.includes("Model or workflow mismatch"))
    return `<p>These checks cannot establish quality for this switch. ${esc(q.reasons.join(" · "))}.</p>`;
  const missed = q && q.base === q.count && q.passed < q.count && !q.reasons.length
    ? `It met the threshold but missed ${n(q.count - q.passed)} ${q.count - q.passed === 1 ? "check" : "checks"} the current model passed. `
    : "";
  return q
    ? `<p><strong>${q.passed}/${q.count} quality checks passed</strong> on ${esc(r.candidate)} vs ${q.base}/${q.count} on ${esc(r.model)}. ${missed}${q.count && !q.reasons.length ? "No critical failures flagged in these pairs. " : ""}Response time at the 95th percentile ${q.before} → ${q.latency} ms including retries on the original model. ${esc(q.reasons.join(" · "))}</p>`
    : "<p>A model switch needs comparable quality checks.</p>";
}
export function plans(r, m) {
  return r.plans.length
    ? tab(
        ["Approach", "Service", "Setup", "Net benefit"],
        r.plans.map((p) => [action[p.action], m(p.after), m(p.fee), m(p.net)]),
      )
    : "";
}
export const bars = (before, after, m) =>
  `<div class="costs">${[
    ["Current", before],
    ["With fees", after],
  ]
    .map(
      ([k, v]) =>
        `<div><span>${k}</span><svg width="100%" height="13" aria-hidden="true"><rect width="${(100 * v) / Math.max(1, before, after)}%" height="13" rx="2"/></svg><b>${m(v)}</b></div>`,
    )
    .join("")}</div>`;
let fileToken = null, choice;
export function useSource(token, selection) {
  choice = selection;
  fileToken = token;
}
// Track upload previews for the lifetime of the visible review dialog. A
// member preview and its parent can coexist until the dialog is dismissed.
export function watchQuote(q, visible = true) {
  const upload = fileToken;
  if (!upload) return () => {};
  const dialog = document.querySelector("dialog");
  function discard() {
    dialog.removeEventListener("close", discard);
    api({op:"discard-quote", upload, token:q.token}).catch(() => {});
  }
  if (visible) dialog.addEventListener("close", discard, {once:true});
  else discard();
  return discard;
}
export function ref(v, r) {
  return v.simulated
    ? encodeURIComponent(r.id)
    : r.scope.slice(0, 16) + "-" + v.rows.findIndex((w) => w.id === r.id);
}
const example = location.pathname === "/demo" && document.body.hasAttribute("data-configured");
export async function api(payload) {
  if (
    fileToken &&
    payload.op !== "list" &&
    !["risk", "study", "preflight", "forget", "link", "workflow-example"].includes(payload.op)
  )
    payload = { upload: fileToken, ...payload };
  if (choice && !["list","link","preflight","trial","advice","discard-quote","forget","risk","study"].includes(payload.op))
    payload = { selection: choice, ...payload };
  // An explicit example must not resolve to a configured operator file.
  const sample = example && !payload.upload;
  const response = await fetch(sample ? "/example-data" : "/opportunities", {
    method: "POST",
    keepalive: payload.op === "forget",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!response.ok) {
    if (response.status === 400 && payload.upload && (await response.json()).expired &&
        payload.upload === fileToken)
      window.dispatchEvent(new Event("sourceexpired"));
    throw new Error("Check the local evidence or refresh an expired decision.");
  }
  return response.json();
}
