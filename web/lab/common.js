export {
  $,
  money,
  esc,
  options,
  tab,
  button,
  modal,
  save,
  close,
} from "/decisions/ui.js";
export const months = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(
  " ",
);
export const labels = {
  hold: "No action",
  route: "Switch model",
  clean: "Remove duplicates",
  both: "Combine both",
};
export const policies = ["None", "Threshold", "Incumbent", "Confirmation"];
export const show = (k) => labels[k] || "Abstain";
export const ratio = (v) => (v == null ? "—" : (v * 100).toFixed(1) + "%");
export const count = (n) => n.toLocaleString("en-US");
export const kpis = (items) =>
  `<div class="kpis">${items.map(([label, v, note]) => `<div><b>${label}</b><strong>${v}</strong><small>${note || ""}</small></div>`).join("")}</div>`;
export const url = ([s, c, m]) => `#case?seed=${s}&company=${c}&month=${m}`;
export async function post(op, payload = {}) {
  const res = await fetch("/stress", {
    method: "POST",
    body: JSON.stringify({ ...payload, op }),
    headers: { "Content-Type": "application/json" },
  });
  const json = await res.json();
  if (!res.ok)
    throw Error(json.error || "Start the local demo to use Stress lab.");
  return json;
}
export const optionsFor = (items, idx) =>
  items
    .map(
      (v, i) =>
        `<option value="${i}" ${idx === i ? "selected" : ""}>${v}</option>`,
    )
    .join("");
