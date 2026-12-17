import { inside, lerp, optics, size, travel } from "./geometry.js";

const scene = document.querySelector("#art");
const control = scene.querySelector("#explore");
const emblem = scene.querySelector(".emblem");
const cue = scene.querySelector(".cue");
const reduced = matchMedia("(prefers-reduced-motion: reduce)");
const touch = matchMedia("(hover: none)");
const home = [223, 229];
let [x, y] = home,
  [goalX, goalY] = home;
let mode = null,
  opacity = 0;
let visible = true,
  frame = 0,
  last = null;
let pointer,
  contact,
  downType,
  dragged = false,
  dismissed = false;

// Only this image moves. The two print plates stay in place throughout.
function paint() {
  const [u, v] = travel(x, y);
  const { scale, shift } = optics(u);
  const dx = ((u - shift) / size) * 100 - 50;
  const dy = ((v - shift * 0.6 + 4 * (1 - opacity)) / ((size * 30) / 32)) * 100 - 50;
  emblem.style.transform = `translate(${dx}%, ${dy}%) scale(${scale})`;
  emblem.style.opacity = opacity;
}

function stop() {
  if (frame) cancelAnimationFrame(frame);
  frame = 0;
  last = null;
}

function step(now) {
  frame = 0;
  if (document.hidden || !visible) return;
  const dt = last === null ? 16 : Math.max(0, now - last);
  const ease = (a, b, tau, epsilon) => {
    const value = lerp(a, b, 1 - Math.exp(-dt / tau));
    return reduced.matches || Math.abs(value - b) < epsilon ? b : value;
  };
  if (mode) {
    x = ease(x, goalX, 86, 0.05);
    y = ease(y, goalY, 86, 0.05);
  }
  opacity = ease(opacity, mode ? 1 : 0, mode ? 64 : 62, 0.003);
  paint();
  if (opacity !== Number(!!mode) || (mode && (x !== goalX || y !== goalY))) {
    last = now;
    frame = requestAnimationFrame(step);
  } else {
    last = null;
  }
}

function describe() {
  control.setAttribute("aria-pressed", String(!!mode));
  const label =
    mode === "keys"
      ? "Arrow keys to move · Esc to hide"
      : mode === "tap"
        ? "Drag to move · Tap again to hide"
        : touch.matches && mode !== "hover" && mode !== "mouse"
          ? "Tap to find our logo"
          : "Hover to find our logo";
  // Recreating the same text node can stall the first frame of a hover.
  if (cue.textContent !== label) cue.textContent = label;
}

function show(next, point = home) {
  if (!next && !mode) return;
  if (next) {
    [goalX, goalY] = point;
    if (!opacity) [x, y] = point;
  }
  if (next !== mode) {
    mode = next;
    describe();
  }
  if (!frame && visible && !document.hidden) step(performance.now());
}

function locate(event) {
  const box = scene.getBoundingClientRect();
  return [((event.clientX - box.left) * 610) / box.width, ((event.clientY - box.top) * 520) / box.height];
}

function leave() {
  pointer = null;
  dismissed = false;
  if (mode === "hover" || mode === "mouse") show(null);
}
function move(event) {
  if (contact && event.pointerId === contact.id) {
    if (Math.abs(event.clientX - contact.x) > 6) dragged = true;
    if (dragged) {
      const [u, v] = locate(event);
      show("tap", travel(u, v - 37));
    }
    return;
  }
  if (event.pointerType === "touch") return;
  const { clientX, clientY } = event;
  pointer = { clientX, clientY };
  track();
}

// Scrolling or resizing can move the case beneath a stationary pointer.
function track() {
  if (!pointer || !visible || document.hidden) return;
  const [u, v] = locate(pointer);
  const near = inside(u, v, 8);
  control.style.cursor = near ? "pointer" : "default";
  if (!near) {
    leave();
    return;
  }
  if (dismissed) return;
  show(mode && mode !== "hover" ? "mouse" : "hover", travel(u, v));
}

function activate(event) {
  const keyboard = !event.detail;
  // WebKit can label the compatibility click as a mouse event after
  // releasing touch capture. Trust the primary pointer that began the tap.
  const source = downType || event.pointerType;
  downType = null;
  const tapped = !keyboard && (source === "touch" || source === "pen");
  if (dragged && !keyboard) return;
  const useHome = keyboard || event.target === cue;
  const [u, v] = useHome ? home : locate(event);
  if (!useHome && !inside(u, v, 8)) {
    show(null);
    return;
  }
  if (keyboard || tapped) pointer = null;
  if (mode) {
    dismissed = !!pointer;
    show(null);
    return;
  }
  dismissed = false;
  show(keyboard ? "keys" : tapped ? "tap" : "mouse", travel(u, v - (tapped && !useHome ? 37 : 0), true));
}

function enterKeys(event) {
  const delta = { ArrowLeft: [-22, 0], ArrowRight: [22, 0], ArrowUp: [0, -18], ArrowDown: [0, 18] }[
    event.key
  ];
  if (!delta || event.ctrlKey || event.altKey || event.metaKey) return;
  event.preventDefault();
  pointer = null;
  const [u, v] = mode ? [goalX, goalY] : home;
  show("keys", travel(u + delta[0], v + delta[1]));
}

function suspend() {
  stop();
  if (!visible || document.hidden) {
    dismissed = false;
    contact = null;
    pointer = null;
    opacity = 0;
    mode = null;
    paint();
    describe();
  }
}

function enable() {
  if (!window.IntersectionObserver || !window.PointerEvent) return;
  window.addEventListener("scroll", track, { passive: true });
  window.addEventListener("resize", track);
  control.addEventListener("pointerenter", () => {
    dismissed = false;
  });
  control.addEventListener("pointermove", move);
  control.addEventListener("pointerleave", (event) => {
    if (event.pointerType !== "touch") leave();
  });
  control.addEventListener("pointerdown", (event) => {
    if (!event.isPrimary) return;
    downType = event.pointerType;
    dragged = false;
    if (event.pointerType === "mouse" || !inside(...locate(event), 8)) return;
    pointer = null;
    contact = { id: event.pointerId, x: event.clientX };
    control.setPointerCapture(event.pointerId);
  });
  control.addEventListener("lostpointercapture", (event) => {
    if (contact?.id === event.pointerId) contact = null;
  });
  control.addEventListener("pointercancel", () => {
    downType = null;
    contact = null;
    show(null);
  });
  control.addEventListener("click", activate);
  control.addEventListener("keydown", enterKeys);
  control.addEventListener("blur", () => {
    pointer = null;
    show(null);
  });
  document.addEventListener("pointerdown", (event) => {
    if (!control.contains(event.target)) show(null);
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && mode) {
      dismissed = !!pointer;
      contact = null;
      show(null);
    }
  });
  reduced.addEventListener("change", () => {
    stop();
    step(performance.now());
  });
  touch.addEventListener("change", describe);
  document.addEventListener("visibilitychange", suspend);
  new IntersectionObserver(([entry]) => {
    visible = entry.isIntersecting;
    if (!visible) suspend();
  }).observe(scene);
  scene.querySelector(".interior").alt = "";
  emblem.style.width = (size / 610) * 100 + "%";
  describe();
  emblem.hidden = false;
  control.hidden = false;
}

// Keep a complete, non-interactive print if scripting or compositing fails.
if (HTMLImageElement.prototype.decode) {
  Promise.all(Array.from(scene.querySelectorAll("img"), (image) => image.decode())).then(enable, () => {});
}
