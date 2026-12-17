// The rollout comparison is a local preview. Only changing plans or settings reprices it.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const base = "http://127.0.0.1:" + (process.env.DEMO_PORT || 8765);
const out = process.env.SHOTS;

(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROMIUM });
  const errors = [];
  async function open(options) {
    const p = await browser.newPage({ reducedMotion: "reduce", ...options });
    p.setDefaultTimeout(6500);
    p.on("pageerror", (e) => errors.push(e.message));
    await p.route("**/*", (r) => {
      const url = r.request().url();
      if (url.startsWith(base + "/") || /^(data|blob):/.test(url))
        return r.continue();
      errors.push(url);
      return r.abort();
    });
    await p.goto(base + "/inbox");
    await p.waitForSelector("#planPreview");
    await p.evaluate(() => document.fonts.ready);
    const estimate = p.locator(".estimate");
    const rollout = estimate.locator(".rollout");
    const plan = rollout.locator('button[data-rollout="plan"]');
    const slow = rollout.locator('button[data-rollout="slow"]');
    const shown = async (bill, pinned = plan) => {
      // Both headings reserve space, but only one may be visible and exposed.
      const heading = rollout.getByRole("heading");
      await heading.filter({ hasText: bill }).waitFor();
      assert.equal(await heading.count(), 1);
      for (const button of [plan, slow])
        assert.equal(await button.getAttribute("aria-pressed"), String(button === pinned));
    };
    await shown("$7,288");
    assert.match(await plan.innerText(), /\$12\s+under/i);
    assert.match(await slow.innerText(), /\$181\s+over/i);
    const storage = () => p.evaluate(() => [{ ...localStorage }, { ...sessionStorage }]);
    const before = await storage();
    const requests = [];
    p.on("request", (r) => requests.push(r.url()));
    const unchanged = async () => {
      assert.deepEqual(requests, []);
      assert.deepEqual(await storage(), before);
    };
    return { p, estimate, plan, slow, shown, unchanged };
  }

  try {
    const { p, estimate, plan, slow, shown, unchanged } = await open({
      viewport: { width: 1440, height: 960 },
    });
    const axis = estimate.locator(".budgetAxis");
    const point = axis.locator(".budgetPoint");
    const layout = () => Promise.all([estimate, axis, plan, slow].map((el) => el.boundingBox()));
    const initial = await layout();
    const offset = async () => {
      const tick = await axis.evaluate((el) => parseFloat(getComputedStyle(el, "::before").left));
      assert(Math.abs(tick - initial[1].width / 2) < 1, "Target tick must stay centered");
      const box = await point.boundingBox();
      return box.x + box.width / 2 - initial[1].x - tick;
    };
    assert((await offset()) < 0);
    await slow.hover();
    await shown("$7,481");
    assert.match(await estimate.locator(".readout").innerText(), /\$193\s+more/i);
    assert.deepEqual(await layout(), initial);
    assert((await offset()) > 0);
    assert.equal(await point.evaluate((el) => el.getAnimations().length), 0);
    await p.keyboard.press("Escape");
    await shown("$7,288");
    await plan.hover();
    await slow.hover();
    await shown("$7,481");
    await p.mouse.move(0, 0);
    await shown("$7,288");
    await plan.focus();
    await p.keyboard.press("Tab");
    await shown("$7,481");
    await plan.hover();
    await shown("$7,288");
    await p.mouse.move(0, 0);
    await shown("$7,481");
    await p.emulateMedia({ forcedColors: "active" });
    assert.equal(await point.evaluate((e) => getComputedStyle(e).forcedColorAdjust), "none");
    assert.match(await slow.locator("strong").evaluate((e) => getComputedStyle(e).textDecorationLine), /underline/);
    await p.emulateMedia({ forcedColors: "none" });
    await p.keyboard.press("Escape");
    await shown("$7,288");
    await p.keyboard.press("Space");
    await shown("$7,481", slow);
    await p.keyboard.press("Shift+Tab");
    await shown("$7,288", slow);
    await p.keyboard.press("Shift+Tab");
    await shown("$7,481", slow);

    await p.emulateMedia({ reducedMotion: "no-preference" });
    for (const button of [plan, slow, plan, slow]) await button.click();
    await p.mouse.move(0, 0);
    await shown("$7,481", slow);
    await point.evaluate((el) => Promise.all(el.getAnimations().map((a) => a.finished)));
    assert((await offset()) > 0);
    assert.deepEqual(await layout(), initial);
    if (out) await estimate.screenshot({ path: out + "/slow.png" });
    await unchanged();

    await p.emulateMedia({ media: "print" });
    for (const name of ["$7,288", "$7,481"])
      assert(await estimate.getByRole("heading", { name }).isVisible());
    assert(await axis.isHidden());
    await p.emulateMedia({ media: "screen" });
    await shown("$7,481", slow);

    // The slower rollout stays pinned while the actual offer and export stay on plan.
    await p.click("#planPreview");
    await p.waitForSelector("#planApprove");
    assert.match(await p.innerText("dialog"), /\$652 net reduction · \$12 under target/);
    await p.click("#discard");
    await p.click("#brief");
    await p.emulateMedia({ media: "print" });
    assert(await p.isVisible("#paper"));
    assert.match(await p.innerText("#paper .summary"), /\$7,288/);
    assert.match(await p.innerText("#paper"), /\$7,481/);
    assert(await estimate.isHidden());
    await p.emulateMedia({ media: "screen" });
    const [file] = await Promise.all([p.waitForEvent("download"), p.click("#json")]);
    const { selection } = JSON.parse(fs.readFileSync(await file.path(), "utf8"));
    assert.equal(selection.strategy, "fewest");
    assert.equal(selection.plan.bill, 7288000000);
    await p.click("#close");
    await shown("$7,481", slow);

    await p.click("#stress");
    await p.click("#step");
    await shown("$7,164");
    await slow.click();
    await shown("$7,393", slow);
    await p.click("#editGoal");
    await p.click("#resetGoal");
    await shown("$7,288");
    await slow.click();
    await p.click("#editGoal");
    await p.fill("#reserve", "12");
    await p.click("#applyGoal");
    await shown("$7,288");
    assert.match(await plan.innerText(), /on target/i);
    assert.match(await slow.innerText(), /\$193\s+over/i);
    assert(Math.abs(await offset()) < 1);
    await p.click("#editGoal");
    await p.fill("#reserve", "0");
    await p.fill("#budget", "1234.000001");
    await p.click("#applyGoal");
    await p.setViewportSize({ width: 320, height: 760 });
    await shown("$7,079");
    for (const b of [plan, slow]) {
      assert(await b.locator("strong").evaluate((el) => {
        const range = document.createRange();
        range.setStart(el.firstChild, 0);
        range.setEnd(el.firstChild, el.innerText.indexOf(" "));
        return range.getClientRects().length === 1 && el.scrollWidth <= el.clientWidth;
      }), "Never split the digits of a gap across lines");
    }
    await p.click("#editGoal");
    await p.fill("#budget", "1.000001");
    await p.click("#applyGoal");
    await p.click("#stress");
    const amounts = p.locator(".compareStats b.longMoney");
    assert((await amounts.count()) > 0);
    assert(await amounts.evaluateAll((cells) => cells.every(el =>
      el.scrollWidth <= el.clientWidth && getComputedStyle(el).overflowWrap === "normal"
    )));
    await p.keyboard.press("Escape");
    await p.click("#editGoal");
    await p.fill("#budget", "7940");
    await p.click("#applyGoal");
    await estimate.getByText("Matches the $7,940").waitFor();
    assert.equal(await estimate.locator(".rollout").count(), 0);

    const phone = await open({
      viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true,
    });
    // Both verdicts must fit before scrolling, including the slower case.
    for (const [width, height] of [[320, 760], [390, 844]]) {
      await phone.p.setViewportSize({width, height});
      const risk = await phone.slow.boundingBox();
      assert(risk.y + risk.height <= height, "Downside below the viewport");
    }
    const second = await phone.p.locator('[data-proof="extract"] .task').boundingBox();
    assert(second.y + second.height <= 844, "Second action below the viewport");
    const action = await phone.p.locator('#planPreview').boundingBox();
    assert(action.y + action.height <= 844, "Review below the viewport");
    const height = (await phone.estimate.boundingBox()).height;
    await phone.slow.tap();
    await phone.shown("$7,481", phone.slow);
    assert.equal((await phone.estimate.boundingBox()).height, height);
    await phone.plan.tap();
    await phone.shown("$7,288");
    await phone.slow.evaluate((el) => el.scrollIntoView({ block: "center" }));
    if (out) await phone.p.screenshot({ path: out + "/touch.png" });
    // A native drag starting on the other option must scroll without committing it.
    const cdp = await phone.p.context().newCDPSession(phone.p);
    const box = await phone.slow.boundingBox();
    const start = await phone.p.evaluate(() => scrollY);
    const x = box.x + box.width / 2, y = box.y + box.height / 2;
    const touch = (type, dy) =>
      cdp.send("Input.dispatchTouchEvent", {
        type, touchPoints: dy == null ? [] : [{ x, y: y + dy }],
      });
    await touch("touchStart", 0);
    await touch("touchMove", 40);
    await touch("touchMove", 100);
    await touch("touchEnd");
    await phone.p.waitForFunction((y) => scrollY < y - 10, start);
    await phone.shown("$7,288");
    await phone.unchanged();
    assert.deepEqual(errors, []);
    console.log("PASS · rollout preview, pinning, budget line, print, export, reset and touch");
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
