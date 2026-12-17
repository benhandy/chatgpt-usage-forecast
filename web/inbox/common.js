import { esc, tab } from "/decisions/ui.js";
export const label = (r) => esc(r.workflow || r.product || "Unassigned");
export const n = (x) =>
  x == null ? "—" : x.toLocaleString("en-US", { maximumFractionDigits: 6 });
export function currency(c) {
  return (x) => {
    if (Number.isSafeInteger(x)) {
      const a = Math.abs(x),
        f = a % 1000000;
      const frac = f
        ? "." +
          String(f)
            .padStart(6, "0")
            .replace(/0{1,4}$/, "")
        : "";
      return (
        (x < 0 ? "−" : "") +
        (c === "USD" ? "$" : esc(c) + " ") +
        Math.floor(a / 1000000).toLocaleString("en-US") +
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
export const when = (v) =>
  `${esc(v.workspace)} &nbsp; / &nbsp; ${v.start} – ${v.end} (exclusive) UTC &nbsp; / &nbsp; ${v.simulated ? "Fictional replay" : "Local import"}`;
export const action = {
  route: "Route eligible calls",
  clean: "Remove duplicates",
  both: "Deduplicate, then route",
  hold: "No change",
};
export const rows = (o) =>
  `<dl class="facts">${Object.entries(o)
    .map(([k, v]) => `<div><dt>${esc(k)}</dt><dd>${esc(v ?? "—")}</dd></div>`)
    .join("")}</dl>`;
export function quality(r) {
  const q = r.quality;
  return q
    ? `<p><strong>${q.passed}/${q.count} candidate passes</strong> vs ${q.base}/${q.count} baseline · p95 ${q.before} → ${q.latency} ms including fallbacks. ${esc(q.reasons.join(" · "))}</p>`
    : "<p>Paired evaluation unavailable. Routing blocked.</p>";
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
let fileToken = null;
export function useSource(token) {
  fileToken = token;
}
export function ref(v, r) {
  return v.simulated
    ? encodeURIComponent(r.id)
    : r.scope.slice(0, 16) + "-" + v.rows.findIndex((w) => w.id === r.id);
}
export async function api(payload) {
  if (
    fileToken &&
    payload.op !== "list" &&
    !["risk", "study", "preflight", "forget"].includes(payload.op)
  )
    payload = { upload: fileToken, ...payload };
  const response = await fetch("/opportunities", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!response.ok)
    throw new Error("Check the local evidence or refresh an expired decision.");
  return response.json();
}
