// Exercise the actual composited Home print, in a disposable demo server.
const assert = require("node:assert/strict");
const { chromium } = require("playwright");
const url = "http://127.0.0.1:" + (process.env.DEMO_PORT || 8765) + "/home";
const desktop = { width: 1440, height: 900 };
const phone = { width: 390, height: 844 };
const supports = [
  [31, 52],
  [144.5, 165],
  [289, 311],
  [463.5, 485.5],
  [550, 573],
];
const reveal = "#explore";
const mark = "#art .emblem";

async function projection(page) {
  // Compare the projected travel to the actual transparency of the shipped plate.
  // A change to either must still leave four clear apertures and five solid posts.
  const result = await page.evaluate(async () => {
    const { travel, optics, inside, size, p, W, D, H } = await import("/home/geometry.js");
    const glass = document.querySelector("#art .glass");
    const canvas = document.createElement("canvas");
    canvas.width = glass.naturalWidth;
    canvas.height = glass.naturalHeight;
    const ctx = canvas.getContext("2d");
    ctx.drawImage(glass, 0, 0);
    const pixels = ctx.getImageData(0, 0, canvas.width, canvas.height).data;
    const solid = (x, y) => pixels[4 * (Math.floor(y * 2) * canvas.width + Math.floor(x * 2)) + 3] > 237;
    const rows = [];
    for (const y of [185, 230, 254]) {
      const edges = [];
      for (let x = 0.5; x < 610; x += 0.5) if (solid(x, y) !== solid(x - 0.5, y)) edges.push(x);
      rows.push(edges);
    }
    for (const [x, y] of [p(0, 0, H), p(W, 0, H), p(0, D, H), p(W, D, 0), p(W, 0, 0), p(0, D, 0)]) {
      if (!inside(x, y, 1e-8) || inside(x, y + (y > 200 ? 0.01 : -0.01)))
        throw Error("Incorrect hull at " + [x, y]);
    }
    // Sweep upper and lower stops, both outside limits, every half-unit
    // either side of the posts, and the snapped positions for first taps.
    let samples = 0;
    for (let u = -1; u <= 611; u += 0.5)
      for (const v of [-500, 230, 900])
        for (const clear of [false, true]) {
          const [x, y] = travel(u, v, clear),
            { scale, shift } = optics(x);
          const r = (size * scale) / 2;
          for (const dx of [-r, 0, r])
            for (const dy of [-r, 0, r + 4]) {
              const a = x + dx - shift,
                b = y + dy - 0.6 * shift;
              if (!inside(a, b) || a <= 52 || a >= 550 || (clear && solid(a, b)))
                throw Error("Footprint crossed a boundary at " + [u, v, clear, a, b]);
            }
          samples++;
        }
    return { rows, samples };
  });
  for (const row of result.rows) assert.deepEqual(row, supports.flat());
  console.log("PASS ·", result.samples, "projected footprints and four aperture boundaries");
}

async function crossPosts(page, browser) {
  const art = page.locator("#art"),
    emblem = page.locator(mark);
  const box = await art.boundingBox();
  const move = (x, y = 230) => page.mouse.move(box.x + (x * box.width) / 610, box.y + (y * box.height) / 520);
  assert.equal(await emblem.getAttribute("src"), "/mark.svg");
  assert.equal(await emblem.count(), 1);
  const still = await art.screenshot();
  // Decode real screenshots outside Home, without altering the product CSP.
  const inspector = await browser.newPage();
  for (const [l, r] of supports.slice(1, -1)) {
    await move((l + r) / 2);
    const active = await art.screenshot();
    const diff = await inspector.evaluate(
      async ([before, after, left, right]) => {
        async function read(raw) {
          const img = await createImageBitmap(
            new Blob([Uint8Array.from(atob(raw), (c) => c.charCodeAt(0))], { type: "image/png" }),
          );
          const canvas = document.createElement("canvas");
          canvas.width = img.width;
          canvas.height = img.height;
          const ctx = canvas.getContext("2d");
          ctx.drawImage(img, 0, 0);
          return ctx.getImageData(0, 0, img.width, img.height);
        }
        const a = await read(before),
          b = await read(after);
        const counts = [0, 0, 0];
        for (let i = 0; i < a.data.length; i += 4) {
          if (a.data[i] - b.data[i] < 90) continue;
          const x = (((i / 4) % a.width) * 610) / a.width;
          if (x < left - 2) counts[0]++;
          if (x > left + 2 && x < right - 2) counts[1]++;
          if (x > right + 2) counts[2]++;
        }
        return counts;
      },
      [still.toString("base64"), active.toString("base64"), l, r],
    );
    assert(diff[0] > 12 && diff[1] === 0 && diff[2] > 12, "Bad occlusion at " + l + " with counts " + diff);
  }
  await inspector.close();
  await move(225);
  await page.mouse.down();
  await page.mouse.up();
  await move(226);
  assert.equal(await page.getAttribute(reveal, "aria-pressed"), "false");
  await move(590);
  await move(421);
  const front = await emblem.boundingBox();
  await move(572);
  const end = await emblem.boundingBox();
  assert(end.width < front.width);
  assert(Math.abs(end.width / end.height - 32 / 30) < 0.002);
  await page.keyboard.press("Escape");
  await move(571);
  assert.equal(await emblem.evaluate((el) => el.style.opacity), "0");
  await move(590);
  await move(401);
  assert.equal(await emblem.evaluate((el) => el.style.opacity), "1");
  await page.mouse.wheel(0, 235);
  await page.waitForFunction(
    () => scrollY > 180 && document.querySelector("#explore").getAttribute("aria-pressed") === "false",
    null,
    { timeout: 3000 },
  );
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.mouse.move(8, 8);
  await page.locator(reveal).press("Space");
  await page.keyboard.press("Escape");
  await move(223);
  assert.equal(
    await page.getAttribute(reveal, "aria-pressed"),
    "true",
    "Mouse re-entry after keyboard dismissal",
  );
  await page.setViewportSize(phone);
  assert((await emblem.boundingBox()).width < front.width);
  console.log("PASS · actual pixels on both sides of each occluding post, side scale, Escape and resize");
}

async function touch(browser) {
  const p = await browser.newPage({
    viewport: phone,
    isMobile: true,
    hasTouch: true,
    reducedMotion: "reduce",
  });
  await p.goto(url);
  await p.locator(reveal).waitFor();
  const art = await p.locator("#art").boundingBox();
  const x = art.x + art.width / 2,
    y = art.y + art.height / 2;
  const cdp = await p.context().newCDPSession(p);
  const drag = async (dx, dy) => {
    const send = (type, i) =>
      cdp.send("Input.dispatchTouchEvent", {
        type,
        touchPoints: i === null ? [] : [{ x: x + dx * i, y: y + dy * i }],
      });
    await send("touchStart", 0);
    for (let i = 1; i <= 10; i++) await send("touchMove", i / 10);
    await send("touchEnd", null);
  };
  await p.touchscreen.tap(x, y);
  const start = await p.locator(mark).boundingBox();
  assert(start.y + start.height < y, "Finger covers the mark");
  await p.touchscreen.tap(x, art.y + 18);
  assert.equal(await p.getAttribute(reveal, "aria-pressed"), "false");
  // Reproduce WebKit's touch down / mouse click ordering using a real
  // emulated tap. Only the final compatibility event changes pointer type.
  await p.evaluate(() => {
    window.addEventListener(
      "click",
      (event) => Object.defineProperty(event, "pointerType", { value: "mouse" }),
      { capture: true, once: true },
    );
  });
  await p.touchscreen.tap(x, y);
  assert.equal(await p.locator(reveal).innerText(), "", "Tap added instructions");
  const lifted = await p.locator(mark).boundingBox();
  assert(lifted.y + lifted.height < y, "Mouse compatibility click lost the touch offset");
  await drag(117, 0);
  assert((await p.locator(mark).boundingBox()).x > start.x + 60);
  assert.equal(await p.getAttribute(reveal, "aria-pressed"), "true");
  assert.equal(await p.evaluate(() => scrollY), 0);
  await drag(0, -140);
  await p.waitForFunction(() => scrollY > 50);
  await p.close();
  console.log("PASS · touch reveal, deliberate drag and native vertical scrolling");
}

(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROMIUM });
  try {
    const p = await browser.newPage({ viewport: desktop, reducedMotion: "reduce" });
    await p.goto(url);
    await p.locator(reveal).waitFor();
    await projection(p);
    await crossPosts(p, browser);
    await touch(browser);
  } finally {
    await browser.close();
  }
})();
