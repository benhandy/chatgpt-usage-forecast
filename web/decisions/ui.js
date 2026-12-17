export const $ = (id) => document.getElementById(id);
export const money = (c, signed = false) =>
  c == null
    ? "—"
    : (c < 0 ? "−" : signed && c > 0 ? "+" : "") +
      "$" +
      (Math.abs(c) / 100).toLocaleString("en-US", {
        minimumFractionDigits: c % 100 ? 2 : 0,
        maximumFractionDigits: 2,
      });
export const pct = (v) =>
  v == null ? "—" : (Math.abs(v) / 100).toFixed(2) + "%";
export const esc = (s) =>
  String(s)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
export const options = (items, value) =>
  items
    .map((i) => `<option ${i === value ? "selected" : ""}>${esc(i)}</option>`)
    .join("");
export const tab = (
  heads,
  rows,
  reflow = heads.length >= 4 && rows.length <= 12,
) =>
  `<div class="scroll" role="region" aria-label="${heads[0]} table" tabindex="0"><table class="${reflow ? "reflow" : ""}"><thead><tr>${heads.map((x) => "<th>" + x + "</th>").join("")}</tr></thead><tbody>${rows.map((r) => "<tr>" + r.map((x, i) => `<td data-label="${esc(heads[i])}">${x}</td>`).join("") + "</tr>").join("")}</tbody></table></div>`;
export const button = (id, label, style = "") =>
  `<button id="${id}" class="${style}">${label}</button>`;
export function modal(title, body) {
  $("title").textContent = title;
  $("body").innerHTML = body;
  $("problem").textContent = "";
  const dialog = document.querySelector("dialog");
  dialog.showModal();
  dialog.scrollTop = 0;
}
export const close = () => document.querySelector("dialog").close();
export function save(file, value) {
  const a = document.createElement("a");
  a.download = file;
  a.href = URL.createObjectURL(
    new Blob([value], { type: "text/plain;charset=utf-8" }),
  );
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
export function stamp(d) {
  return `Northstar · Simulated ${d.case} · Jun ${d.metrics.through}, 2025 UTC · ${d.metrics.coverage.join("/")} rows${d.metrics.valid ? "" : " · Unavailable"}`;
}
export const blocked = (d) => !d.metrics.valid || d.metrics.rewind;
