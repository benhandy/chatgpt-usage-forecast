// The projected edges of one continuous strip. Each run of three
// coordinates after the first describes a cubic segment of its contour.
(() => {
  const button = document.getElementById("art");
  const canvas = button?.querySelector("canvas");
  const ink = canvas?.getContext?.("2d");
  if (!ink || !window.ResizeObserver || !window.IntersectionObserver) return;
  const outside = [
    [67, 375], [119, 200], [265, 438], [451, 279],
    [566, 181], [567, 29], [425, 45],
    [170, 74], [100, 448], [322, 475],
    [439, 489], [516, 384], [569, 255],
  ];
  const inside = [
    [48, 190], [144, 41], [264, 306], [406, 186],
    [441, 156], [464, 111], [423, 125],
    [316, 161], [328, 320], [412, 327],
    [501, 334], [523, 184], [553, 77],
  ];
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");
  let x = 305, y = 260, toX = x, toY = y;
  let lift = 0, target = 0, held = false;
  let visible = true, frame = 0, last = 0;

  function trace(points, start, direction) {
    for (let i = start; i !== start + 6 * direction; i += 3 * direction) {
      ink.bezierCurveTo(...points[i + direction], ...points[i + 2 * direction], ...points[i + 3 * direction]);
    }
  }

  function draw() {
    const w = canvas.clientWidth, h = canvas.clientHeight;
    if (!w || !h) return;
    // Supersample once, then let the browser composite to the display.
    const s = Math.min(w / 610, h / 520);
    if (canvas.width !== w * 2 || canvas.height !== h * 2) {
      canvas.width = w * 2;
      canvas.height = h * 2;
    }
    ink.resetTransform();
    ink.clearRect(0, 0, canvas.width, canvas.height);
    ink.setTransform(s * 2, 0, 0, s * 2, w - 610 * s, h - 520 * s);
    const count = Math.max(8, Math.min(32, Math.round(s * Math.min(devicePixelRatio, 1.6) * 17.5)));
    ink.lineWidth = 18.6 / count;
    ink.lineCap = "round";
    ink.strokeStyle = "#161616";
    ink.fillStyle = "#f7f6f2";

    // The lift falls to zero by the opposite edge. A knot and its two
    // handles share the same displacement coefficient to preserve tangency.
    const offsets = outside.map((_, i) => {
      const k = Math.round(i / 3) * 3;
      const dx = (outside[k][0] + inside[k][0]) / 2 - x;
      const dy = (outside[k][1] + inside[k][1]) / 2 - y;
      return .153 * lift * Math.max(0, 1 - (dx * dx + dy * dy) / 214000) ** 2;
    });
    for (const start of [0, 6]) {
      for (let layer = 0; layer < 3; layer++) {
        const line = fraction => outside.map(([u, v], i) => {
          const t = (layer + fraction) / 3 + (layer - 1) * offsets[i];
          return [u + (inside[i][0] - u) * t, v + (inside[i][1] - v) * t];
        });
        // Cover the return beneath each layer, leaving paper between them.
        const outer = line(0), inner = line(1);
        ink.beginPath();
        ink.moveTo(...outer[start]);
        trace(outer, start, 1);
        ink.lineTo(...inner[start + 6]);
        trace(inner, start + 6, -1);
        ink.closePath();
        ink.fill();

        ink.beginPath();
        for (let i = 0; i < count; i++) {
          const p = line(i / count);
          ink.moveTo(...p[start]);
          trace(p, start, 1);
        }
        ink.stroke();
      }
    }
  }

  function wake() {
    if (!frame && visible && !document.hidden) frame = requestAnimationFrame(tick);
  }
  function tick(time) {
    frame = 0;
    if (!visible || document.hidden) return;
    const dt = last ? Math.min(40, time - last) : 16;
    const blend = reduced.matches ? 1 : 1 - Math.exp(-dt / 94);
    lift += (target - lift) * blend;
    x += (toX - x) * blend;
    y += (toY - y) * blend;
    if (Math.abs(target - lift) < .001 && (!target || Math.abs(x - toX) + Math.abs(y - toY) < .6)) {
      lift = target;
      x = toX;
      y = toY;
      last = 0;
    } else {
      last = time;
      wake();
    }
    draw();
  }
  function point(event) {
    const box = canvas.getBoundingClientRect();
    toX = (event.clientX - box.left) / box.width * 610;
    toY = (event.clientY - box.top) / box.height * 520;
    if (!lift) { x = toX; y = toY; }
  }
  function setHeld(value) {
    held = value;
    button.setAttribute("aria-pressed", String(held));
    button.querySelector(".cue").textContent = held ? "Fold back" : "Unfold";
    button.setAttribute("aria-label", held ? "Fold back the ink drawing" : "Unfold the ink drawing");
    target = held ? 1 : 0;
    wake();
  }
  button.addEventListener("pointermove", event => {
    if (held || event.pointerType !== "mouse" || reduced.matches) return;
    point(event);
    target = .9;
    wake();
  });
  button.addEventListener("pointerleave", () => {
    if (!held && target) { target = 0; wake(); }
  });
  button.addEventListener("click", event => {
    if (!event.detail || reduced.matches) { toX = 305; toY = 260; }
    else point(event);
    setHeld(!held);
  });
  document.addEventListener("keydown", event => {
    if (event.key === "Escape" && target) setHeld(false);
  });
  reduced.addEventListener("change", () => {
    toX = 305;
    toY = 260;
    setHeld(held);
  });
  new ResizeObserver(wake).observe(canvas);
  new IntersectionObserver(([entry]) => {
    visible = entry.isIntersecting;
    wake();
  }).observe(canvas);
  document.addEventListener("visibilitychange", wake);
  canvas.hidden = false;
  draw();
  button.querySelector("img").hidden = true;
  button.disabled = false;
})();
