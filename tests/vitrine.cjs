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
  const plate = page.locator(".glass");
  const emblem = page.locator(mark);
  const box = await plate.boundingBox();
  const move = (x, y = 230) => page.mouse.move(box.x + (x * box.width) / 610, box.y + (y * box.height) / 520);
  assert.equal(await emblem.getAttribute("src"), "/mark.svg");
  assert.equal(await emblem.count(), 1);
  const still = await page.screenshot({ clip: box });
  const inspector = await browser.newPage();
  // At a known timestamp put the second echo inside each post. Inspect
  // real screenshot pixels, excluding the head which must remain in front.
  for (const [l, r] of supports) {
    await page.mouse.move(8, 8);
    await page.clock.runFor(600);
    await move(Math.max(1, l - 72));
    const center = (l + r) / 2;
    await move(center + (53 * 610) / box.width);
    await page.clock.runFor(32);
    const echo = await page.locator(".echo").nth(1).boundingBox();
    assert(Math.abs(echo.x + echo.width / 2 - box.x - (center * box.width) / 610) < 1);
    const active = await page.screenshot({ clip: box });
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
          if (a.data[i] - b.data[i] < 48) continue;
          const x = (((i / 4) % a.width) * 610) / a.width;
          if (x < left - 2) counts[0]++;
          if (x > left + 2 && x < right - 2) counts[1]++;
          if (x > right + 2 && x < right + 24) counts[2]++;
        }
        return counts;
      },
      [still.toString("base64"), active.toString("base64"), l, r],
    );
    assert(diff[0] > 12 && diff[1] === 0 && diff[2] > 12, "Bad occlusion at " + l + " with counts " + diff);
  }
  await inspector.close();
  for (const [x, y] of [
    [240, 25],
    [605, 210],
    [233, 480],
    [300, 222],
    [10, 230],
  ]) {
    await move(x, y);
    const head = await emblem.boundingBox();
    assert(Math.abs(head.x + head.width / 2 - box.x - (x * box.width) / 610) < 0.5);
    assert(Math.abs(head.y + head.height / 2 - box.y - (y * box.height) / 520) < 0.5);
    assert.equal(head.width, 24);
    assert.equal(await page.locator(reveal).evaluate((el) => getComputedStyle(el).cursor), "none");
  }
  const mode = () => page.getAttribute("#art", "data-mode");
  const empty = () =>
    page.locator(".echo").evaluateAll((els) => els.every((el) => +getComputedStyle(el).opacity === 0));
  await page.keyboard.press("Escape");
  await move(225);
  assert.equal(await mode(), null);
  assert(await empty());
  assert.notEqual(await page.locator(reveal).evaluate((el) => getComputedStyle(el).cursor), "none");
  await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
  assert.equal(await mode(), "mouse");
  await page.keyboard.press("ArrowRight");
  assert.equal(await mode(), "still");
  await page.keyboard.press("Escape");
  await move(370);
  assert.equal(await mode(), null, "Escape after keyboard exploration must keep the native pointer");
  await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
  await move(380);
  await page.clock.runFor(20);
  assert(!(await empty()));
  await page.mouse.move(10, 10);
  assert.equal(await mode(), null);
  assert(!(await empty()), "Tail should fade after leaving");
  await move(100);
  await page.clock.runFor(20);
  assert(await empty(), "Reentry connected two separate sweeps");
  await page.keyboard.press("Tab");
  assert.equal(await mode(), null);
  await page.close();
  console.log("PASS · five occluding posts, exact head, paper, dismissal, reentry and keyboard");
}

const painted = (page) =>
  page.evaluate(() => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))));

async function resizing(browser) {
  const page = await browser.newPage({ viewport: desktop });
  page.setDefaultTimeout(4000);
  await page.goto(url);
  await page.locator(reveal).waitFor();
  const mode = () => page.getAttribute("#art", "data-mode");
  const box = await page.locator(".glass").boundingBox();
  const move = (x) => page.mouse.move(box.x + (x * box.width) / 610, box.y + box.height / 2);
  await move(225);
  await move(585);
  await page.waitForFunction(() => +document.querySelector(".echo").style.opacity > 0);
  await page.mouse.move(8, 8);
  await page.waitForFunction(
    () => !Array.from(document.querySelectorAll(".echo")).some((el) => +el.style.opacity),
  );
  for (const width of [390, 320, 780, 781]) {
    await page.setViewportSize({ width, height: 850 });
    await painted(page);
    assert.equal(await mode(), null);
    assert(
      await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
      "Stale ink at " + width,
    );
    if (width === 780) {
      await page.mouse.move(350, 624);
      await page.mouse.move(720, 624);
      await painted(page);
      assert.equal(await mode(), "mouse");
    }
  }
  await page.setViewportSize(desktop);
  await painted(page);
  await move(225);
  await page.evaluate(() => window.scrollTo(0, 230));
  await painted(page);
  await page.waitForFunction(() => !document.querySelector("#art").dataset.mode, null, {
    polling: 20,
    timeout: 2000,
  });
  for (const selector of ["h1", ".primary", "#example a", "footer a", "header nav a"]) {
    const el = page.locator(selector).first();
    await el.hover();
    assert.equal(await mode(), null);
    assert.notEqual(await el.evaluate((node) => getComputedStyle(node).cursor), "none");
  }
  await page.close();
  console.log("PASS · native UI, scrolling, layout changes during and after a sweep");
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
  // emulated tap, including blur between pointerup and the click.
  await p.locator(reveal).focus();
  await p.evaluate(() => {
    window.addEventListener("pointerup", () => document.activeElement.blur(), { once: true });
    window.addEventListener(
      "click",
      (event) => Object.defineProperty(event, "pointerType", { value: "mouse" }),
      { capture: true, once: true },
    );
  });
  await p.touchscreen.tap(270, y);
  assert.equal(await p.locator(reveal).innerText(), "", "Tap added instructions");
  const lifted = await p.locator(mark).boundingBox();
  assert(Math.abs(lifted.x + lifted.width / 2 - 270) < 4, "Blur lost the tap position");
  assert(lifted.y + lifted.height < y, "Mouse compatibility click lost the touch offset");
  await p.emulateMedia({ reducedMotion: "no-preference" });
  // Wait for the media change handler before starting another gesture.
  await p.waitForFunction(() => !document.querySelector("#art").dataset.mode);
  await drag(117, 0);
  assert.equal(await p.getAttribute(reveal, "aria-pressed"), "false");
  const visible = await p
    .locator(".echo")
    .evaluateAll((els) => els.filter((el) => +el.style.opacity > 0).length);
  assert(visible > 0 && visible <= 6, "Short touch trail");
  await p.waitForFunction(
    () => !Array.from(document.querySelectorAll(".echo")).some((el) => +el.style.opacity),
  );
  assert.equal(await p.evaluate(() => scrollY), 0);
  await drag(0, -140);
  await p.waitForFunction(() => scrollY > 50);
  await p.close();
  console.log("PASS · touch reveal, deliberate drag and native vertical scrolling");
}

async function recover(browser) {
  const noStyle = await browser.newPage();
  await noStyle.route("**/home/home.css", (route) => route.abort());
  await noStyle.goto(url);
  await noStyle.evaluate(() => Promise.all(Array.from(document.images, (image) => image.decode())));
  assert(await noStyle.locator(reveal).isHidden());
  assert.equal(await noStyle.locator(".echo").count(), 0);
  await noStyle.close();
  for (const failure of ["add", "draw"]) {
    const p = await browser.newPage({ viewport: desktop });
    // Exercise both an exception on input and one inside a scheduled frame.
    await p.route("**/home/trail.js", (route) =>
      route.fulfill({
        contentType: "text/javascript",
        body: `export const marks = 2;
             export class Trail {
               reset() {}
               add() {}
               draw() {}
               ${failure}() { throw Error("Test failure in ${failure}"); }
             }`,
      }),
    );
    await p.goto(url);
    await p.locator(reveal).waitFor();
    const error = p.waitForEvent("pageerror");
    await p.mouse.move(902, 355);
    assert.match((await error).message, /Test failure/);
    assert(await p.locator(reveal).isHidden());
    assert(await p.locator(mark).isHidden());
    assert.notEqual(
      await p.evaluate(() => getComputedStyle(document.elementFromPoint(902, 355)).cursor),
      "none",
    );
    assert(await p.locator(".glass").isVisible());
    await p.locator(".primary").first().click();
    assert(p.url().endsWith("/workspace"));
    await p.close();
  }
  console.log("PASS · native cursor and navigation survive input and animation failures");
}

async function delayedFont(browser) {
  const p = await browser.newPage({ viewport: { width: 390, height: 920 } });
  p.setDefaultTimeout(4000);
  let resume;
  const delayed = new Promise((resolve) => {
    resume = resolve;
  });
  await p.route("**/inter.woff2", async (route) => {
    await delayed;
    await route.continue();
  });
  await p.goto(url, { waitUntil: "domcontentloaded" });
  await p.locator(reveal).waitFor();
  await p.mouse.move(195, 635);
  assert.equal(await p.getAttribute("#art", "data-mode"), "mouse");
  resume();
  await p.evaluate(() => document.fonts.ready);
  await p.waitForFunction(() => !document.querySelector("#art").dataset.mode);
  await p.mouse.move(196, 635);
  const head = await p.locator(mark).boundingBox();
  assert(Math.abs(head.y + head.height / 2 - 635) < 0.5);
  await p.close();
  console.log("PASS · delayed local font releases the pointer and refreshes its origin");
}

async function inputs(browser) {
  const p = await browser.newPage({ viewport: desktop });
  p.setDefaultTimeout(4000);
  await p.goto(url);
  await p.locator(reveal).waitFor();
  await p.evaluate(() => {
    // Chromium may deliver a single event with earlier samples from the headline.
    window.addEventListener(
      "pointermove",
      (e) => {
        Object.defineProperty(e, "getCoalescedEvents", {
          value: () => [{ clientX: 430, clientY: 342, timeStamp: e.timeStamp - 10 }],
        });
      },
      { once: true, capture: true },
    );
  });
  await p.mouse.move(690, 342);
  await painted(p);
  assert(await p.locator(".echo").evaluateAll((els) => els.every((el) => !+el.style.opacity)));
  const cdp = await p.context().newCDPSession(p);
  await p.mouse.move(990, 450);
  const native = async () => {
    await p.waitForFunction(() => !document.querySelector("#art").dataset.mode);
    assert.notEqual(await p.locator(reveal).evaluate((el) => getComputedStyle(el).cursor), "none");
  };
  await cdp.send("Input.dispatchMouseEvent", { type: "mouseMoved", x: 1120, y: 450, pointerType: "pen" });
  await native();
  await p.mouse.move(950, 450);
  assert.equal(await p.getAttribute("#art", "data-mode"), "mouse");
  await cdp.send("Emulation.setPageScaleFactor", { pageScaleFactor: 2 });
  await native();
  await p.close();
  console.log("PASS · coalesced input from text, switching to pen and pinch zoom");
}

async function preferences(browser) {
  for (const media of [{ reducedMotion: "reduce" }, { forcedColors: "active" }]) {
    const p = await browser.newPage({ viewport: desktop });
    await p.goto(url);
    await p.locator(reveal).waitFor();
    await p.mouse.move(784, 247);
    await p.mouse.move(1135, 397, { steps: 6 });
    await p.waitForFunction(() => document.querySelector("#art").dataset.mode === "mouse");
    await p.emulateMedia(media);
    await p.waitForFunction(() => !document.querySelector("#art").dataset.mode);
    await p.mouse.move(892, 407);
    assert.notEqual(await p.locator(reveal).evaluate((el) => getComputedStyle(el).cursor), "none");
    assert(await p.locator(".echo").evaluateAll((els) => els.every((el) => +el.style.opacity === 0)));
    await p.locator(reveal).press("Enter");
    assert.equal(await p.getAttribute("#art", "data-mode"), "still");
    await p.keyboard.press("Escape");
    await p.close();
  }
  console.log("PASS · live reduced motion and forced colors keep native input and keyboard exploration");
}

(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROMIUM });
  try {
    const p = await browser.newPage({ viewport: desktop });
    await p.clock.install({ time: 10000 });
    await p.goto(url);
    await p.locator(reveal).waitFor();
    await p.clock.pauseAt(20000);
    await projection(p);
    await crossPosts(p, browser);
    await resizing(browser);
    await touch(browser);
    await inputs(browser);
    await delayedFont(browser);
    await preferences(browser);
    await recover(browser);
  } finally {
    await browser.close();
  }
})();
