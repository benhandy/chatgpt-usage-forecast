// Rehearse Harbor's bill in the same document used for a real plan review.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const base = "http://127.0.0.1:" + (process.env.DEMO_PORT || 8765);

(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROMIUM });
  try {
    const p = await browser.newPage({ viewport: { width: 1280, height: 960 } });
    p.setDefaultTimeout(6500);
    const errors = [];
    p.on("pageerror", (e) => errors.push(e.message));
    await p.route("**/*", (route) => {
      const url = route.request().url();
      if (url.startsWith(base + "/") || /^(data|blob):/.test(url)) return route.continue();
      errors.push(url);
      return route.abort();
    });
    // The recovery link works even if a module never reaches the browser.
    await p.route("**/inbox/app.js", (route) => route.abort(), { times: 1 });
    await p.goto(base + "/inbox");
    assert(await p.isDisabled("#import"));
    assert(await p.isDisabled("#brief"));
    await p.getByRole("link", { name: "Retry" }).click();
    await p.waitForSelector("#planPreview");
    await p.evaluate(() => document.fonts.ready);

    // The downside strategy can prefer no action even when another plan fits.
    const notice = await p.evaluate(async () => {
      const { planNotice } = await import("/inbox/plan.js");
      return planNotice({ result: { status: "ok" }, settings: { budget: 7900000000, reserve: 0 },
        v: { amount: 7940000000 }, plan: { items: [], headroom: -40000000 } });
    });
    assert.match(notice, /still leaves a gap/);
    assert.doesNotMatch(notice, /No changes needed/);

    const mismatch = await p.evaluate(async () => {
      const { quality } = await import("/inbox/common.js");
      return quality({ model: "Untested", candidate: "New model", quality: {
        reasons: ["Model or workflow mismatch"], count: 100, passed: 99, base: 100,
      } });
    });
    assert.match(mismatch, /Model or workflow mismatch/);
    assert.doesNotMatch(mismatch, /Untested|100\/100/);

    // Catch even transient writes that an after-the-fact snapshot would miss.
    const cdp = await p.context().newCDPSession(p);
    await cdp.send("DOMStorage.enable");
    for (const event of ["ItemAdded", "ItemRemoved", "ItemUpdated", "ItemsCleared"])
      cdp.on("DOMStorage.domStorage" + event, () => errors.push("Storage " + event));
    const unexpected = (r) => errors.push(r.method() + " " + r.url());
    p.on("request", unexpected);
    const explain = p.locator("#explainRollout");
    const playing = p.locator("#explainRollout[data-playing]");
    const plan = p.locator('button[data-rollout="plan"]');
    const slow = p.locator('button[data-rollout="slow"]');
    const play = async () => {
      await explain.click();
      await playing.waitFor({ timeout: 900 });
    };
    const stopped = () => playing.waitFor({ state: "detached", timeout: 900 });
    const facts = async (where, ...values) => {
      const text = await where.innerText();
      const numbers = text.match(/\$?\d+(?:,\d{3})*(?:\.\d+)?/g) || [];
      for (const value of values) assert(numbers.includes(value), value + " missing in " + text);
    };
    const shown = async (visible, held = visible) => {
      const downside = visible === slow;
      await p.getByRole("heading", { name: downside ? "$7,481" : "$7,288" }).waitFor();
      for (const button of [plan, slow])
        assert.equal(await button.getAttribute("aria-pressed"), String(button === held));
      await facts(p.locator("[data-proof=triage]"),
        ...(downside ? ["6,000", "$344", "$148"] : ["8,000", "$492"]));
      await facts(p.locator("[data-proof=extract]"),
        ...(downside ? ["1,125", "$115", "$45"] : ["1,500", "$160"]));
    };

    // Include shifts during user input, even those excluded from conventional CLS.
    const shifts = await p.evaluateHandle(() => {
      const values = [];
      const observer = new PerformanceObserver((list) => values.push(...list.getEntries()));
      observer.observe({ type: "layout-shift" });
      return () => {
        values.push(...observer.takeRecords());
        observer.disconnect();
        return values.map((v) => v.value);
      };
    });
    await stopped();
    await shown(plan);
    // A layout change can fire pointerenter without the mouse moving.
    await slow.dispatchEvent("pointerenter", { pointerType: "mouse" });
    await shown(plan);
    await slow.hover();
    await shown(slow, plan);
    await p.mouse.move(0, 0);
    await shown(plan);
    const start = Date.now();
    await play();
    await playing.waitFor({ state: "detached", timeout: 5800 });
    assert(Date.now() - start >= 2900, "Full explanation ended early");
    await shown(slow);
    assert.deepEqual(await shifts.evaluate((finish) => finish()), [], "Bill shifted during inspection");
    await play();
    await explain.click();
    await stopped();
    await shown(slow);

    await plan.click();
    for (const interrupt of [
      () => p.keyboard.press("Escape"),
      () => p.setViewportSize({ width: 768, height: 960 }),
      () => plan.hover(),
    ]) {
      await play();
      await interrupt();
      await stopped();
      await p.mouse.move(0, 0);
      await shown(plan);
    }
    await play();
    await slow.press("Space");
    await stopped();
    await shown(slow);
    await plan.click();
    await p.emulateMedia({ reducedMotion: "reduce" });
    await explain.press("Enter");
    await stopped();
    await shown(slow);
    await p.click("#includedCost");
    await facts(p.locator("dialog[open]"), "$3,200", "$140", "900,000");
    await p.keyboard.press("Escape");
    assert(await p.isVisible("#includedCost:focus"));
    await shown(slow);
    await p.emulateMedia({ media: "print" });
    assert(await explain.isHidden());
    await facts(p.locator("main"), "$7,288", "$7,481", "$193", "$148", "$45");
    await p.emulateMedia({ media: "screen", reducedMotion: "no-preference" });
    assert.deepEqual(errors, []);
    p.off("request", unexpected);
    await p.click("#planPreview");
    await p.waitForSelector("#planApprove");
    await facts(p.locator("dialog[open]"), "$652", "$12", "8,000", "1,500");
    await p.click("#discard");

    // Run every pending callback past the old film's end on the new Overview.
    await p.clock.install();
    await plan.click();
    await play();
    await p.click('nav a[href="#usage"]');
    await p.waitForSelector("#search");
    await p.click('nav a[href="#opportunities"]');
    await p.waitForSelector("#planPreview");
    await p.clock.runFor(6000);
    await stopped();
    await shown(plan);
    assert.deepEqual(errors, []);
    console.log("PASS · bill playback, takeover, itemized effects, evidence, print and navigation");
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
