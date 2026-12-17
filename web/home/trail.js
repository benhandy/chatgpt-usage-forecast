// Distances are measured along the input path in CSS pixels. A frame only
// reads history, so faster displays cannot pull the tail around a corner.
const capacity = 1024;
export const marks = 11;

export class Trail {
  constructor() {
    this.path = Array.from({ length: capacity }, () => ({}));
    this.reset();
  }

  reset() {
    this.next = 0;
    this.count = 0;
  }

  add(x, y, t) {
    const last = this.path[(this.next || capacity) - 1];
    if (this.count && t - last.t >= 560) this.reset();
    if (this.count && last.x === x && last.y === y) return;
    const p = this.path[this.next];
    p.x = x;
    p.y = y;
    p.t = this.count ? Math.max(t, last.t) : t;
    p.distance = this.count ? last.distance + Math.hypot(x - last.x, y - last.y) : 0;
    this.next = (this.next + 1) % capacity;
    this.count = Math.min(this.count + 1, capacity);
  }

  draw(now, touch, put) {
    if (this.count < 2) return;
    const limit = touch ? 6 : marks;
    const life = touch ? 380 : 560;
    const gap = touch ? 22 : 27;
    let index = (this.next || capacity) - 1;
    const head = this.path[index];
    let newer = head;
    let distance = head.distance;
    let remaining = this.count - 1;

    // Walk backwards once, interpolating both position and age. Shorten
    // the gaps as the marks taper so the last few still read as a curve.
    for (let i = 0; i < limit; i++) {
      const depth = i / (limit - 1);
      distance -= gap * (1 - 0.38 * depth);
      let older = this.path[(index || capacity) - 1];
      while (older.distance > distance) {
        if (--remaining === 0) return;
        newer = older;
        index = (index || capacity) - 1;
        older = this.path[(index || capacity) - 1];
      }
      const f = (newer.distance - distance) / (newer.distance - older.distance);
      const t = newer.t + (older.t - newer.t) * f;
      const age = Math.max(0, now - t) / life;
      if (age >= 1) return;
      const fade = 1 - age * age * (3 - 2 * age);
      const opacity = (0.76 - 0.71 * depth ** 0.82) * fade;
      if (opacity < 0.006) return;
      const x = newer.x + (older.x - newer.x) * f;
      const y = newer.y + (older.y - newer.y) * f;
      // A reversal can bring an old mark directly under the pointer.
      const clearance = Math.min(1, (Math.hypot(head.x - x, head.y - y) - 12) / 8);
      if (clearance > 0) put(x, y, (0.87 - 0.43 * depth) * (0.85 + 0.15 * fade), opacity * clearance);
    }
  }
}
