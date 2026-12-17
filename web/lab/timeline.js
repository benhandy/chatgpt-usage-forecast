import { $, money, months, tab, modal, button } from "./common.js";
const lines = [
  ["none", "No action", "#706f6b", "6 4"],
  ["mine", "Your plan", "#161616", "2 4"],
  ["engine", "Optimizer", "#161616", ""],
];
let active;
function plot() {
  if (!active || !$("graph")) return;
  const { r, day } = active;
  const w = $("graph").clientWidth,
    h = w < 500 ? 250 : 310,
    right = w < 500 ? 86 : 116;
  const x = (i) => 6 + ((w - right - 18) * (i - 1)) / (r.length - 1);
  const peak = Math.max(
    r.terms.budget,
    ...lines.map(([k]) => r.paths[k].cost),
    1,
  );
  const y = (v) => h - 33 - ((h - 100) * v) / peak;
  const text = (a, b, t, c = "#161616", anchor = "start") =>
    `<text x="${a}" y="${b}" fill="${c}" text-anchor="${anchor}">${t}</text>`;
  const rule = (a, b, c, d, ink = "#cecdc9", dash = "") =>
    `<line x1="${a}" y1="${b}" x2="${c}" y2="${d}" stroke="${ink}" stroke-dasharray="${dash}"/>`;
  const end = x(r.length);
  let svg = "";
  for (const i of [1, 7, 14, 21, r.length])
    svg +=
      rule(x(i), 49, x(i), y(0)) +
      text(
        x(i),
        h - 10,
        i === 1 ? months[r.month - 1] + " 1" : i,
        "#626262",
        i === 1 ? "start" : "middle",
      );
  svg +=
    rule(6, y(0), end, y(0)) +
    rule(6, y(r.terms.budget), end, y(r.terms.budget), "#777", "3 4") +
    text(6, y(r.terms.budget) - 7, "Budget", "#626262");
  const decision = x(r.cutoff);
  svg +=
    rule(decision, 22, decision, y(0), "#626262", "3 4") +
    text(
      Math.max(44, decision),
      14,
      "Decision " + r.cutoff,
      "#161616",
      "middle",
    );
  const activation = r.paths.mine.start;
  if (activation)
    svg +=
      rule(x(activation), 41, x(activation), y(0), "#626262", "2 3") +
      text(x(activation), 36, "Start " + activation, "#555", "middle");
  for (const e of r.events)
    svg += `<path d="M${x(e.start) - 4} ${y(0) + 3}h8l-4 6z"><title>${e.kind}</title></path>`;
  const ends = [];
  for (const [k, label, ink, dash] of lines) {
    const p = r.paths[k];
    const coords = p.path.map((v, i) => x(i + 1) + "," + y(v)).join(" ");
    svg += `<polyline points="${coords}" fill="none" stroke="${ink}" stroke-width="${k === "engine" ? 2.5 : 2}" stroke-dasharray="${dash}"/>`;
    if (p.crossing)
      svg += `<rect x="${x(p.crossing) - 3}" y="${y(p.path[p.crossing - 1]) - 3}" width="6" height="6" fill="${ink}"/>`;
    ends.push({ label, ink, value: p.cost });
  }
  ends.sort((a, b) => b.value - a.value);
  let nextY = 50;
  ends.forEach(({ label, ink, value }, i) => {
    const pos = Math.min(h - 20 - (2 - i) * 36, Math.max(nextY, y(value)));
    svg +=
      rule(end, y(value), end + 12, pos, ink) +
      text(end + 15, pos - 3, label, ink) +
      text(end + 15, pos + 11, money(value), ink);
    nextY = pos + 36;
  });
  svg += rule(x(day), 48, x(day), y(0), "#161616");
  for (const [k, , ink] of lines)
    svg += `<circle cx="${x(day)}" cy="${y(r.paths[k].path[day - 1])}" r="4" fill="${ink}" stroke="white"/>`;
  $("graph").innerHTML =
    `<svg viewBox="0 0 ${w} ${h}" role="img" aria-label="Cumulative all-in dollars. Daily amounts follow in the table.">${svg}</svg>`;
}
const resize = new ResizeObserver(plot);
export function timeline(r) {
  const section = $("timeline");
  section.innerHTML = `<div class="row"><h2>${months[r.month - 1]} settlement</h2>${button("daily", "Daily values ↗", "link")}</div><div id="graph"></div>
 <small>Solid · optimizer　 Dashed · no action　 Dotted · your plan<br>▼ Incident　 ■ First breach　 Identical paths overlap.</small><hr>
 <label for="scrub" id="readout"></label><input type="range" id="scrub" min="1" max="${r.length}" value="${r.cutoff}">
 <div class="row">${button("jump", r.divergence ? "First divergence →" : "Paths coincide", "link")}${button("end", "Month close →", "link")}</div>
 <p id="why"></p>`;
  active = { r, day: r.cutoff };
  function update(i) {
    active.day = i;
    $("scrub").value = i;
    $("readout").textContent =
      months[r.month - 1] +
      " " +
      i +
      " · " +
      lines
        .map(([k, n]) => n + " " + money(r.paths[k].path[i - 1]))
        .join(" / ");
    const row = r.truth[i - 1];
    $("why").textContent = [
      ...r.events
        .filter((e) => i >= e.start && i < e.start + e.days)
        .map((e) => e.kind),
      row.outcomes.toLocaleString("en") + " outcomes",
      row.retries + " required retries",
      row.quality + "% quality",
      row.adoption + "% adoption",
    ].join(" · ");
    plot();
  }
  $("scrub").oninput = (e) => update(+e.target.value);
  $("jump").disabled = !r.divergence;
  $("jump").onclick = () => update(r.divergence);
  $("end").onclick = () => update(r.length);
  $("daily").onclick = () =>
    modal(
      "Cumulative all-in cost",
      tab(
        ["Day", "No action", "Yours", "Optimizer"],
        r.truth.map((row) => [
          row.day,
          ...lines.map(([k]) => money(r.paths[k].path[row.day - 1])),
        ]),
      ),
    );
  resize.disconnect();
  resize.observe($("graph"));
  update(r.divergence || r.cutoff);
}
