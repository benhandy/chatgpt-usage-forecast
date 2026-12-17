// Rebuild the two static WebP plates with the same Chromium used by verification.
// No build step or canvas work is required when starting or viewing the app.
const { chromium } = require("playwright");
const fs = require("node:fs");
const path = require("node:path");
const home = path.resolve(__dirname, "../web/home");

async function render() {
  const geometry = fs.readFileSync(path.join(home, "geometry.js"), "utf8");
  const browser = await chromium.launch({ executablePath: process.env.CHROMIUM });
  try {
    const page = await browser.newPage();
    // Run the drawing function in the same module as its projection. No server.
    await page.addScriptTag({ type: "module", content: geometry + "\nwindow.engrave=" + engrave.toString() });
    const plates = await page.evaluate(() => window.engrave());
    for (const [name, data] of Object.entries(plates)) {
      if (!data.startsWith("data:image/webp;base64,")) throw new Error("Missing WebP encoder");
      const bytes = Buffer.from(data.split(",")[1], "base64");
      fs.writeFileSync(path.join(home, name + ".webp"), bytes);
      console.log(name, bytes.length);
    }
  } finally {
    await browser.close();
  }
}
render();

function engrave() {
  const mix = (a, b, t) => [lerp(a[0], b[0], t), lerp(a[1], b[1], t)];
  const deck = (u, v, t, w, d) => [p(u, v, t), p(w, v, t), p(w, d, t), p(u, d, t)];
  const end = (u, v, t, d, h) => [p(u, v, t), p(u, d, t), p(u, d, h), p(u, v, h)];
  const front = (u, v, t, w, h) => [p(u, v, t), p(w, v, t), p(w, v, h), p(u, v, h)];

  const paper = "#f7f6f2",
    ink = "#141411";
  let seed = 19279;
  const rand = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  function path(q) {
    c.beginPath();
    q.forEach(([x, y], i) => (i ? c.lineTo(x, y) : c.moveTo(x, y)));
    if (q.length > 2) c.closePath();
  }
  function fill(q, a = 1, color = paper) {
    path(q);
    c.fillStyle = color;
    c.globalAlpha = a;
    c.fill();
  }
  function line(q, width = 0.65, a = 1, color = ink) {
    path(q);
    c.strokeStyle = color;
    c.globalAlpha = a;
    c.lineWidth = width;
    c.stroke();
  }
  function dot([x, y], r, a = 1, color = ink) {
    c.beginPath();
    c.arc(x, y, r, 0, Math.PI * 2);
    c.fillStyle = color;
    c.globalAlpha = a;
    c.fill();
  }
  function cut(q, draw) {
    c.save();
    path(q);
    c.clip();
    if (draw === silver) {
      c.fillStyle = paper;
      c.fillRect(0, 0, 610, 520);
    }
    draw();
    c.restore();
  }
  // Parallel graver strokes in paper space, with just perceptible variation
  // in pressure and pitch. Cut the hatches to the projected surface.
  function hatch(q, angle, pitch, width, a, color = ink) {
    const s = Math.sin(angle),
      t = Math.cos(angle);
    const x = q.map(([x, y]) => t * x + s * y),
      y = q.map(([x, y]) => t * y - s * x);
    const x0 = Math.min(...x),
      x1 = Math.max(...x),
      y1 = Math.max(...y);
    cut(q, () => {
      for (let i = Math.min(...y); i < y1; i += pitch * (0.88 + rand() * 0.24)) {
        line(
          [
            [x0 * t - i * s, x0 * s + i * t],
            [x1 * t - i * s, x1 * s + i * t],
          ],
          width * (0.75 + rand() * 0.5),
          a * (0.72 + 0.28 * rand()),
          color,
        );
      }
    });
  }
  function stone(q, density = 0) {
    fill(q);
    if (density) hatch(q, -0.73, 1.44, 0.68, density);
    if (density > 0.78) hatch(q, 0.78, 2, 0.41, density * 0.76);
    line(q, 0.81);
  }
  function box(u, v, t, w, d, h, dark = 0.83) {
    stone(front(u, v, t, w, h));
    stone(end(u, v, t, d, h), dark);
    if (t !== H - 35 || (v !== 0 && v !== 20)) stone(deck(u, v, t, w, d), 0.22);
  }
  function shadow() {
    const [n, l, f, r] = deck(0, 0, H, W, D);
    for (let i = 0; i < 120; i++) {
      const k = rand() ** 2,
        y = k * 13,
        x = k * 27;
      for (const point of [l, r]) {
        let a = mix(n, point, rand() * 0.45),
          b = mix(n, point, 0.56 + 0.43 * rand());
        line(
          [
            [a[0] + x, a[1] + y],
            [b[0] + x, b[1] + y],
          ],
          0.49,
          0.2 * (1 - k),
        );
      }
    }
    for (let i = 0; i < 800; i++) {
      const b = mix(n, rand() < 0.43 ? r : l, rand()),
        k = rand() ** 2;
      dot([b[0] + k * (16 + rand() * 12), b[1] + k * (9 + rand() * 10)], 0.18 + rand() * 0.33, 0.66 * (1 - k));
    }
    fill([n, l, f, r], 1, ink);
    for (let i = 1; i < 5; i++)
      line(
        [l, n, r].map(([x, y]) => [x + i * 0.3, y + i * 0.53]),
        0.87,
        1 - i * 0.15,
      );
  }
  const fLine = (u, w, v, y, width, a) => line([p(u, v, y), p(w, v, y)], width, a);
  const eLine = (v, d, u, y, width, a) => line([p(u, v, y), p(u, d, y)], width, a);
  function upright(u, v, w, d) {
    box(u, v, 20, w, d, H - 35);
    for (const [x, b, a] of [
      [u + 1.9, 0.6, 0.85],
      [w - 2, 0.64, 0.53],
      [w - 3.6, 0.4, 0.65],
    ]) {
      line([p(x, v, 20), p(x, v, H - 35)], b, a);
    }
    for (const y of [v + 2, d - 2, d - 3.7]) line([p(u, y, 20), p(u, y, H - 35)], 0.75, 0.92);
    hatch(front(u, v, 20, w, 28), -0.76, 1.55, 0.44, 0.64);
    for (let i = 0; i < 24; i++) {
      let h = 20 + rand() * 220,
        x = u + rand() * (w - u);
      line([p(x, v, h), p(x, v, h + rand() ** 3 * 9)], 0.42, 0.37);
    }
    for (const y of [27, H - 42]) {
      const a = p((u + w) / 2, v, y);
      dot(a, 1.15, 0.94);
      dot([a[0] - 0.24, a[1] - 0.35], 0.66, 1, paper);
    }
  }
  function rail(u, v, w, d) {
    box(u + 0.5, v + 0.5, H - 16, w, d, H, 0.78);
    for (const y of [H - 13, H - 3, H - 1.4]) {
      fLine(u, w, v + 0.5, y, 0.62, 0.78);
      eLine(v, d, u + 0.5, y, 0.66, 0.86);
    }
    hatch(front(u, v + 0.5, H - 16, w, H - 11), 0.94, 1.35, 0.55, 0.92);
    box(u, v, H - 35, w, d, H - 16);
    box(u, v, 0, w, d, 20);
    for (const h of [2.1, 16.7, 18.2, H - 32.5, H - 19]) {
      fLine(u, w, v, h, 0.62, 0.84);
      eLine(v, d, u, h, 0.66, 0.97);
    }
    for (let i = 0; i < 225; i++) {
      const y = (rand() > 0.5 ? 3 : H - 32) + rand() * 12;
      const x = lerp(u, w, rand());
      fLine(x, Math.min(w, x + rand() ** 4 * 28), v, y, 0.4, 0.45);
    }
    for (const x of columns.filter((x) => x >= u && x < w)) {
      for (const h of [0, H - 35]) {
        line([p(x, v, h), p(x, v, h + 19)], 0.62, 0.78);
        line([p(x, v, h), p(x, d, h)], 0.6, 0.78);
      }
    }
  }
  function back() {
    shadow();
    const floor = deck(0, 0, H - 35, W, D);
    stone(floor, 0.09);
    for (let i = 0; i < 36; i++) {
      const v = D - 4 - i * 1.91;
      fLine(rand() ** 2 * i * 6, W - rand() * i * 3, v, H - 35, 0.54, 0.78 * (1 - i / 36));
    }
    for (let i = 0; i < 130; i++) {
      const u = rand() * W,
        v = rand() * D;
      fLine(u, Math.min(W, u + rand() ** 2 * 95), v, H - 35, 0.42, 0.48);
    }
    for (const u of columns) {
      const shade = deck(u, 26, H - 35, u + 14, D);
      hatch(shade, 0.74, 2, 0.51, 0.47);
      line([p(u, 25, H - 35), p(u, D, H - 35)], 0.61, 0.66);
    }
    const rear = front(0, D - 20, 20, W, H - 35);
    hatch(rear, 1.52, 3.35, 0.41, 0.11);
    for (let i = 0; i < 4; i++) upright(columns[i], D - 20, columns[i] + post[i], D);
    rail(0, D - 20, W, D);
    rail(W - 20, 0, W, D - 20);
    for (const h of [23, 25, H - 38, H - 41]) {
      fLine(10, W, D - 20, h, 0.61, 0.92);
      eLine(12, D - 20, W - 20, h, 0.67, 0.85);
    }
    // The two intervening sheets soften the far edges.
    fill([p(W, 0, 0), p(W, D, 0), p(0, D, 0), p(0, D, H - 35), p(W, D, H - 35), p(W, 0, H - 35)], 0.595);
    fill(floor, 0.17);
    const roof = deck(20, 20, 0, W - 20, D - 20);
    fill(roof, 0.45);
    hatch(roof, 0.54, 2.22, 0.48, 0.48);
    for (const u of columns.slice(1, -1)) {
      stone(deck(u, 20, 0, u + 16, D - 20), 0.2);
      eLine(20, D - 20, u + 4, 0, 0.65, 0.92);
      eLine(20, D - 20, u + 13, 0, 0.52, 0.78);
    }
  }
  // The black engraving goes on the far sheet. Replay the transparent
  // reflections on the face plate, where they cross the moving mark.
  const glints = [];
  function glass(q, bay) {
    const side = bay === 3;
    const [a, b, c, d] = q;
    const at = (x, y) => mix(mix(a, b, x), mix(d, c, x), y);
    const patch = (x, y, w, h) => [at(x, y), at(w, y), at(w, h), at(x, h)];
    // A dark glazing channel, the open polished edge and a hairline just
    // inside it give the pane thickness without outlining every reflection.
    for (const quad of [
      patch(0, 0, 1, 0.08),
      patch(0, 0, 0.08, 1),
      patch(0.94, 0, 1, 1),
      patch(0, 0.93, 1, 1),
    ]) {
      hatch(quad, -1.14, 1.82, 0.46, 0.37);
    }
    line(patch(0.019, 0.013, 0.987, 0.991), 1, 0.85);
    line(patch(0.038, 0.021, 0.966, 0.98), 0.56, 0.88);
    if (side) hatch(q, -1.14, 2.37, 0.43, 0.19);
    cut(q, () => {
      // Break the reflected light at each bevel. No highlight follows the emblem.
      const ribbons = [
        [
          [-0.16, 0.29, 0.14],
          [0.15, 0.045, 0.19],
          [0.64, 0.21, 0.13],
          [0.876, 0.018, 0.22],
        ],
        [
          [-0.28, 0.38, 0.105],
          [0.13, 0.022, 0.16],
          [0.26, 0.052, 0.1],
          [0.82, 0.16, 0.14],
        ],
        [
          [-0.2, 0.23, 0.13],
          [0.06, 0.041, 0.19],
          [0.57, 0.15, 0.14],
          [0.78, 0.026, 0.21],
        ],
        [
          [0.024, 0.19, 0.1],
          [0.25, 0.038, 0.18],
          [0.71, 0.29, 0.115],
          [1.34, 0.22, 0.14],
        ],
      ];
      for (const [x, w, strength] of ribbons[bay]) {
        const point = (x, y) => at(x + (side ? -1 : 1) * y * 0.75, y);
        const pane = [point(x, 0), point(x + w, 0), point(x + w, 1), point(x, 1)];
        glints.push(() => cut(q, () => fill(pane, strength * 0.64)));
        hatch(pane, side ? 1.1 : -1.12, 2.06, 0.52, strength * 1.38);
      }
      for (let i = 0; i < (bay === 1 ? 32 : 68); i++) {
        const x = rand(),
          y = rand() ** 4,
          l = rand() ** 3;
        const base = at(x, y);
        line([base, [base[0] + (side ? -1 : 1) * l * 17, base[1] - l * 35]], 0.46, 0.32);
      }
      for (let i = 0; i < 105; i++) {
        const x = rand(),
          y = rand() ** 4;
        dot(at(x, i % 2 ? 1 - y : y), 0.19 + 0.25 * rand(), 0.55);
      }
    });
  }
  function silver() {
    back();
    stone(deck(20, 0, H - 35, W - 20, 20), 0.22);
    stone(deck(0, 20, H - 35, 20, D - 20), 0.22);
    for (let i = 0; i < 3; i++) glass(front(columns[i] + post[i], 0, 20, columns[i + 1], H - 35), i);
    glass(end(0, 16, 20, D - 20, H - 35), 3);
  }
  function face() {
    for (const glint of glints) glint();
    for (let i = 3; i > 0; i--) upright(columns[i], 0, columns[i] + post[i], 20);
    upright(0, D - 20, 20, D);
    rail(0, 20, 20, D);
    upright(0, 0, post[0], 16);
    rail(0, 0, W, 20);
  }

  const sheet = document.createElement("canvas");
  const plate = document.createElement("canvas");
  const c = sheet.getContext("2d");
  // Downsample from four times the design resolution for a clean ink edge.
  sheet.width = 610 * 4;
  sheet.height = 520 * 4;
  plate.width = 610 * 2;
  plate.height = 520 * 2;
  c.scale(4, 4);
  c.lineJoin = "round";
  const out = plate.getContext("2d");
  out.imageSmoothingQuality = "high";
  function print(draw) {
    c.clearRect(0, 0, 610, 520);
    if (draw === silver) {
      c.fillStyle = paper;
      c.fillRect(0, 0, 610, 520);
    }
    draw();
    out.clearRect(0, 0, plate.width, plate.height);
    out.drawImage(sheet, 0, 0, plate.width, plate.height);
    return plate.toDataURL("image/webp", draw === silver ? 0.68 : 0.79);
  }
  return { interior: print(silver), glass: print(face) };
}
