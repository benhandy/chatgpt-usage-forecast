// Run directly in Node. No browser clock, wall time or synthetic DOM.
const assert = require("node:assert/strict");

(async () => {
  const { Trail, marks } = await import("../web/home/trail.js");
  const trace = new Trail();
  const sample = (t, touch = false) => {
    const list = [];
    trace.draw(t, touch, (...mark) => list.push(mark));
    return list;
  };
  const sweep = (duration, steps, hz) => {
    trace.reset();
    let next = 0;
    for (let i = 0; i <= steps; i++) {
      const t = (duration * i) / steps;
      while (next < t) {
        sample(next);
        next += 1000 / hz;
      }
      trace.add((320 * i) / steps, 30, t);
    }
    return sample(duration);
  };
  const full = sweep(128, 1, 60);
  assert.equal(full.length, marks);
  assert(full.at(-1)[0] > 50 && full.at(-1)[0] < 100);
  for (const hz of [60, 90, 120, 144, 240]) {
    const dense = sweep(128, 256, hz);
    assert.equal(dense.length, marks);
    dense.forEach((mark, i) => {
      mark.forEach((v, j) => assert(Math.abs(v - full[i][j]) < 1e-8));
      const prev = dense[i - 1] || [320, 30, 1, 1];
      assert(prev[0] - mark[0] >= 16 && prev[0] - mark[0] <= 27);
      assert(mark[2] < prev[2] && mark[3] < prev[3] && mark[3] > 0);
    });
  }
  const touch = sample(128, true);
  assert.equal(touch.length, 6);
  assert(touch.at(-1)[0] >= 200);
  assert(sample(380)[0][3] < full[0][3]);
  trace.add(320, 30, 501);
  assert.deepEqual(sample(690), [], "Stationary input must not extend the fade");
  assert(sweep(1600, 100, 60).length < full.length / 2);
  trace.reset();
  trace.add(0, 0, 0);
  trace.add(22, 0, 22);
  assert.deepEqual(sample(22), []);
  trace.add(85, 0, 85);
  trace.add(85, 40, 125);
  const turn = sample(125);
  assert.deepEqual(turn[0].slice(0, 2), [85, 13]);
  assert(turn[1][0] < 85 && turn[1][1] === 0);
  trace.add(85, 27, 138);
  for (const [x, y] of sample(138)) {
    assert(x === 85 || y === 0, "Cut a corner");
    assert(Math.hypot(x - 85, y - 27) > 12);
  }
  trace.add(100, 100, 900);
  assert.deepEqual(sample(900), []);
  for (let i = 0; i < 5000; i++) trace.add(i, 0, 1000 + i);
  assert(trace.count <= 1024);
  assert.equal(sample(6000)[0][0], 4999 - 27);
  trace.reset();
  assert.deepEqual(sample(6000), []);
  console.log(
    "PASS · trail spacing, taper, rate, velocity, corners, reversals, touch, expiry and bounded history",
  );
})();
