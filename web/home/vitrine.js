import { travel, size, optics } from "./geometry.js";
import { Trail, marks } from "./trail.js";

const scene = document.querySelector("#art");
const control = scene.querySelector("#explore");
const glass = scene.querySelector(".glass");
const head = scene.querySelector(".emblem");
const still = matchMedia("(prefers-reduced-motion: reduce), (forced-colors: active)");
const mouse = matchMedia("(any-pointer: fine) and (any-hover: hover)");
const path = new Trail();
const ink = [];
let frame = 0;
let drawn = 0;
let finger = false;
let origin;
let bounds;
let muted = false;
let contact;
let pending;
let point;

function place(el, x, y, scale = 1) {
  el.style.transform = `translate(${x}px, ${y}px) translate(-50%, -50%) scale(${scale})`;
}

// Transparent transformed elements still contribute to scrollable width.
function erase(el) {
  el.style.opacity = 0;
  el.style.transform = "";
}

function clearInk() {
  if (frame) cancelAnimationFrame(frame);
  frame = 0;
  while (drawn) erase(ink[--drawn]);
  path.reset();
}

function hide() {
  delete scene.dataset.mode;
  head.style.transform = "";
  control.setAttribute("aria-pressed", "false");
  point = null;
  origin = null;
  bounds = null;
}

function reset() {
  hide();
  clearInk();
  contact = null;
  pending = null;
}

// Stop intercepting input if an asset or a render fails. Removing the
// control also removes the only element allowed to hide the system cursor.
function fallback() {
  control.hidden = true;
  head.hidden = true;
  reset();
  scene.querySelector(".interior").alt = "An ink engraving of an empty, three-panel glass case.";
}

function stamp(x, y, scale, opacity) {
  const el = ink[drawn++];
  place(el, x, y, scale * (finger ? 20 / 24 : 1));
  el.style.opacity = opacity;
}

function render(now) {
  frame = 0;
  const previous = drawn;
  drawn = 0;
  try {
    path.draw(now, finger, stamp);
    for (let i = drawn; i < previous; i++) erase(ink[i]);
    if (drawn) frame = requestAnimationFrame(render);
  } catch (error) {
    drawn = ink.length;
    fallback();
    throw error;
  }
}

// The leading mark is synchronous. Only the echoes need an animation loop.
function follow(e, touch) {
  const mode = touch ? "drag" : "mouse";
  const entering = scene.dataset.mode !== mode;
  if (entering) {
    clearInk();
    point = null;
    finger = touch;
    origin = scene.getBoundingClientRect();
    bounds = control.getBoundingClientRect();
  }
  const dx = origin.left;
  const dy = origin.top + (touch ? 32 : 0);
  const x = e.clientX - dx;
  const y = e.clientY - dy;
  if (touch && (x < 0 || x > origin.width || y < -32 || y > origin.height)) {
    hide();
    return;
  }
  place(head, x, y);
  if (entering) {
    scene.dataset.mode = mode;
    control.setAttribute("aria-pressed", "true");
  }
  if (still.matches) return;
  const now = performance.now();
  // The browser may batch an earlier movement over the text with the
  // first event over the art. Never import a path from another surface.
  const samples = entering ? [] : e.getCoalescedEvents?.() || [];
  for (const s of samples) {
    if (
      s.clientX < bounds.left ||
      s.clientX > bounds.right ||
      s.clientY < bounds.top ||
      s.clientY > bounds.bottom
    ) {
      path.reset();
      continue;
    }
    path.add(s.clientX - dx, s.clientY - dy, now - Math.max(0, e.timeStamp - s.timeStamp));
  }
  path.add(x, y, now);
  if (!frame) frame = requestAnimationFrame(render);
}

// A tap or keyboard action places a single mark within the projection.
function reveal(x = 223, y = 229, clear = false) {
  clearInk();
  point = travel(x, y, clear);
  const [u, v] = point;
  const { scale, shift } = optics(u);
  const rect = glass.getBoundingClientRect();
  const box = scene.getBoundingClientRect();
  const k = rect.width / 610;
  place(
    head,
    rect.left - box.left + (u - shift) * k,
    rect.top - box.top + (v - shift * 0.6) * k,
    (k * size * scale) / 24,
  );
  scene.dataset.mode = "still";
  control.setAttribute("aria-pressed", "true");
}

function move(e) {
  if (!e.isPrimary) return;
  if (e.pointerType === "mouse") {
    if (!muted && mouse.matches && !still.matches && !contact && !e.buttons) follow(e, false);
    return;
  }
  if (scene.dataset.mode === "mouse") reset();
  if (contact?.id !== e.pointerId) return;
  const dx = Math.abs(e.clientX - contact.x);
  if (!contact.drag && dx > 7 && dx > Math.abs(e.clientY - contact.y)) contact.drag = true;
  if (contact.drag) follow(e, true);
}

function activate(e) {
  // WebKit can label the compatibility click following a tap as a mouse click.
  const action = e.detail ? pending : null;
  pending = null;
  if (action === "drag") return;
  if (scene.dataset.mode) {
    reset();
  } else if (action === "tap") {
    const r = glass.getBoundingClientRect();
    reveal(((e.clientX - r.left) * 610) / r.width, ((e.clientY - r.top) * 520) / r.height - 40, true);
  } else if (e.detail && mouse.matches && !still.matches) {
    muted = false;
    follow(e, false);
  } else {
    reveal();
  }
}

function guard(fn) {
  return (event) => {
    try {
      fn(event);
    } catch (error) {
      fallback();
      throw error;
    }
  };
}

function enable() {
  // Without the layered stylesheet, cloned images would enter normal flow.
  if (getComputedStyle(head).position !== "absolute") return;
  for (let i = 0; i < marks; i++) {
    const echo = head.cloneNode();
    echo.className = "echo";
    echo.hidden = false;
    head.before(echo);
    ink.push(echo);
  }
  control.addEventListener("pointermove", guard(move));
  control.addEventListener("pointerleave", (e) => {
    if (e.pointerType === "mouse" && scene.dataset.mode === "mouse") hide();
  });
  control.addEventListener("pointerdown", (e) => {
    if (!e.isPrimary) return;
    pending = null;
    if (e.pointerType !== "mouse") {
      if (scene.dataset.mode === "mouse") reset();
      contact = { id: e.pointerId, x: e.clientX, y: e.clientY };
      control.setPointerCapture(e.pointerId);
    } else if (scene.dataset.mode === "mouse") {
      // Restore the native pointer for a press, including drags out of the art.
      reset();
      pending = "drag";
    }
  });
  control.addEventListener("pointerup", (e) => {
    if (contact?.id !== e.pointerId) return;
    pending = contact.drag ? "drag" : "tap";
    if (contact.drag) hide();
    contact = null;
  });
  control.addEventListener("lostpointercapture", (e) => {
    if (contact?.id === e.pointerId) reset();
  });
  control.addEventListener("pointercancel", reset);
  control.addEventListener("click", guard(activate));
  control.addEventListener("keydown", (e) => {
    const delta = { ArrowLeft: [-22, 0], ArrowRight: [22, 0], ArrowUp: [0, -18], ArrowDown: [0, 18] }[e.key];
    if (!delta || e.ctrlKey || e.altKey || e.metaKey) return;
    e.preventDefault();
    const [x, y] = point || [223, 229];
    reveal(x + delta[0], y + delta[1]);
  });
  // WebKit blurs a keyboard-focused button before delivering the click.
  // The next pointerdown or keyboard activation discards a stale action.
  control.addEventListener("blur", () => {
    if (!pending) reset();
  });
  document.addEventListener("pointerdown", (e) => {
    if (e.target !== control) reset();
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" || e.key === "Tab") {
      if (e.key === "Escape" && (scene.dataset.mode || e.target === control)) muted = true;
      reset();
    }
  });
  for (const name of ["resize", "scroll", "blur", "pagehide"]) window.addEventListener(name, reset);
  window.visualViewport?.addEventListener("scroll", reset);
  window.visualViewport?.addEventListener("resize", reset);
  document.addEventListener("visibilitychange", reset);
  // Inter can reflow the column without resizing the viewport.
  document.fonts.addEventListener("loadingdone", reset);
  still.addEventListener("change", reset);
  mouse.addEventListener("change", reset);
  new IntersectionObserver(([entry]) => {
    if (!entry.isIntersecting) reset();
  }).observe(control);
  scene.querySelector(".interior").alt = "";
  head.hidden = false;
  control.hidden = false;
}

if (window.PointerEvent && window.IntersectionObserver && HTMLImageElement.prototype.decode) {
  const layers = Array.from(scene.querySelectorAll("img"));
  for (const layer of layers) layer.addEventListener("error", fallback);
  Promise.all(layers.map((image) => image.decode())).then(enable, fallback);
}
