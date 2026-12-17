export const W = 685,
  D = 251,
  H = 284;
export const columns = [0, W / 3 - 8, (2 * W) / 3 - 8, W - 20];
export const post = [16, 16, 16, 20];
// Pinhole projection. Origin at the front right corner, with height measured
// down from the cap. The three bays have equal widths in world space.
export function p(u, v, h) {
  const k = 1030 / (1030 + 0.587785 * u + 0.809017 * v);
  return [305 + k * (173 - 0.809017 * u + 0.587785 * v), 38 + k * (94 + h)];
}
export const lerp = (a, b, t) => a + (b - a) * t;
export const clamp = (a, b, x) => Math.max(a, Math.min(b, x));

// The glass, the hit region and the travel limits use the same projection.
// u runs left from the nearest post. v recedes along the right return.
const left = p(W, 0, 0),
  corner = p(0, 0, 0),
  right = p(0, D, 0),
  high = p(W, D, 0);
const between = (x, a, b) => lerp(a[1], b[1], (x - a[0]) / (b[0] - a[0]));
function edge(x, h) {
  return between(x, p(0, 0, h), x > corner[0] ? p(0, D, h) : p(W, 0, h));
}

export function inside(x, y, margin = 0) {
  const cap = x < high[0] ? between(x, left, high) : between(x, high, right);
  return x >= left[0] - margin && x <= right[0] + margin && y >= cap - margin && y <= edge(x, H) + margin;
}

export const size = 46;
const radius = size / 2;
const jambs = columns.map((u, i) => [p(u + post[i], 0, 0)[0], p(u, i === 0 ? 16 : 20, 0)[0]]);
const start = jambs[3][1] + radius + 1;
const stop = p(20, D - 20, 0)[0] - radius - 1;

export function travel(x, y, clear = false) {
  x = clamp(start, stop, x);
  // A first tap on a mullion should land in the nearer unobstructed bay.
  // Traversing a post is deliberately different. The metal hides the mark.
  if (clear)
    for (const [a, b] of jambs.slice(0, 3)) {
      if (x > a - radius && x < b + radius) x = x < (a + b) / 2 ? a - radius - 1 : b + radius + 1;
    }
  // Bound the entire footprint, including the change of slope at the return.
  const xs = [x - radius, x, x + radius];
  const top = Math.max(...xs.map((u) => edge(u, 20)), Math.abs(x-corner[0]) < radius ? corner[1] + 20 : 0);
  const sill = Math.min(...xs.map((u) => edge(u, H - 35)));
  return [x, clamp(top + radius + 1, sill - radius - 8, y)];
}

export function optics(x) {
  const side = clamp(0, 1, (x - corner[0] + 12) / (right[0] - corner[0] - 24));
  const turn = side * side * (3 - 2 * side);
  const far = clamp(0, 1, (corner[0] - x) / (corner[0] - left[0]));
  return { scale: 1 - 0.105 * far - 0.14 * turn, shift: 2.3 * turn };
}
