import { $, money, tab, modal } from "./ui.js";
let state;
function draw() {
  const el = $("plot");
  if (!el || !state) return;
  const { metrics: m, model: f, budget } = state,
    goal = f?.cfg.goal ?? budget;
  const w = el.clientWidth,
    h = w < 500 ? 220 : 285,
    right = w < 450 ? 66 : 95;
  const x = (i) => 5 + ((w - right - 10) * i) / 30;
  let sum = 0;
  const actual = m.daily.map((a) => (sum += a)),
    baseline = f?.unchanged ?? actual,
    plan = f?.path ?? actual;
  const max = Math.max(goal, ...baseline, ...plan, 1);
  const y = (a) => h - 28 - ((h - 75) * a) / max;
  const label = (x, y, t, anchor = "start", fill = "#161616", bold = 0) =>
    `<text x="${x}" y="${y}" text-anchor="${anchor}" fill="${fill}" font-weight="${bold ? 650 : 500}">${t}</text>`;
  const line = (x1, y1, x2, y2, c = "#ccc", d = "") =>
    `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="${c}" stroke-dasharray="${d}"/>`;
  const points = (a, start) =>
    a.map((v, i) => (i + 1 < start ? "" : x(i + 1) + "," + y(v))).join(" ");
  const end = m.through;
  let parts = `<defs><pattern id="hatch" patternUnits="userSpaceOnUse" width="5" height="5"><path d="M0 5L5 0" stroke="#d1d0c9"/></pattern></defs>`;
  const ticks = w < 450 ? [1, 10, 20, 30] : [1, 5, 10, 15, 20, 25, 30];
  for (const i of ticks)
    parts +=
      line(x(i), 35, x(i), y(0), "#eeede9") +
      label(
        x(i),
        h - 5,
        i === 1 ? "Jun 1" : i,
        i === 1 ? "start" : "middle",
        "#626262",
      );
  parts += line(x(0), y(0), x(30), y(0));
  const ay = y(m.spend);
  parts += `<polygon points="${x(0)},${y(0)} ${points(actual, 1)} ${x(end)},${y(0)}" fill="url(#hatch)"/>`;
  parts +=
    line(x(0), y(goal), x(30), y(goal), "#737373", "3 3") +
    label(x(0), y(goal) - 8, "Budget " + money(goal), "start", "#555");
  if (f) {
    const ly = f.current.latest;
    if (ly && f.normal > goal) {
      parts +=
        line(x(ly), 23, x(ly), y(0), "#777", "2 4") +
        label(x(ly), 15, "By Jun " + ly, "middle", "#161616", 1);
    }
    const by = y(baseline.at(-1)),
      py = y(plan.at(-1)),
      same = baseline.at(-1) === plan.at(-1);
    parts += `<polyline fill="none" points="${points(baseline, end)}" stroke="#161616" stroke-width="2.25" stroke-dasharray="7 5"/>`;
    if (!same)
      parts += `<polyline points="${points(plan, end)}" fill="none" stroke="#161616" stroke-width="2.5"/><circle cx="${x(30)}" cy="${py}" r="4" fill="white" stroke="#161616" stroke-width="2"/>`;
    parts +=
      label(x(30) + 9, by - 4, w < 450 ? "Pace" : "Unchanged") +
      label(x(30) + 9, by + 11, short(f.normal), "start", "#161616", 1);
    if (!same) {
      const yy = Math.min(h - 14, Math.max(by + 34, py));
      parts +=
        label(x(30) + 9, yy - 4, "Plan") +
        label(x(30) + 9, yy + 11, short(f.current.cost), "start", "#161616", 1);
    }
  }
  function short(c) {
    return money(c).length > (w < 450 ? 7 : 10)
      ? "$" + (c / 100000).toFixed(1) + "k"
      : money(c);
  }
  parts += `<polyline points="${x(0)},${y(0)} ${points(actual, 1)}" fill="none" stroke="#161616" stroke-width="3"/><circle cx="${x(end)}" cy="${ay}" r="5" fill="#161616" stroke="white" stroke-width="1.5"/>`;
  const tagY =
    Math.abs(ay - y(goal)) < 32 ? Math.min(ay, y(goal)) - 12 : ay - 13;
  parts += label(
    x(end) - 7,
    Math.min(h - 34, tagY),
    "Actual",
    "end",
    "#161616",
    1,
  );
  el.innerHTML = `<svg viewBox="0 0 ${w} ${h}" role="img" aria-label="Cumulative USD. Actual ${money(m.spend)}, budget ${money(goal)}, unchanged ${money(baseline.at(-1))}, plan ${money(plan.at(-1))}.">${parts}</svg>`;
}
const resize = new ResizeObserver(draw);
export function chart(d) {
  state = d;
  resize.disconnect();
  resize.observe($("plot"));
  draw();
  $("daily").onclick = () => {
    let sum = 0;
    const { model: f, metrics: m } = d;
    modal(
      "Cumulative spend · USD",
      tab(
        ["June", "Actual", "Unchanged", "Plan"],
        Array.from({ length: f ? 30 : m.through }, (_, i) => [
          i + 1,
          i < m.through ? money((sum += m.daily[i])) : "—",
          money(f?.unchanged[i]),
          money(f?.path[i]),
        ]),
      ),
    );
  };
}
