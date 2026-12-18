// Rehearse Harbor's bill in the same document used for a real plan review.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const { execFileSync } = require("node:child_process");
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
    await p.goto(base + "/demo");
    assert(await p.isDisabled("#import"));
    assert(await p.isDisabled("#brief"));
    await p.getByRole("link", { name: "Retry" }).click();
    await p.waitForSelector("#planPreview");
    await p.evaluate(() => document.fonts.ready);
    assert.match(await p.innerText(".recorded"), /Source gateway-1 · 30\/30 days · \$310 unassigned/);
    assert.match(await p.innerText(".mast"), /No savings verified/);
    assert.match(await p.innerText("#includedCost"), /Research synthesis at \$3,200/);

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
    assert.match(await p.innerText("dialog"), /Research synthesis[\s\S]*from Atlas v4 to Swift v2/);
    await p.keyboard.press("Escape");
    assert(await p.isVisible("#includedCost:focus"));
    await shown(slow);
    const math = p.locator(".calculation summary");
    await math.press("Enter");
    const columns = p.locator(".rolloutMath tbody").first();
    assert.deepEqual(await columns.locator("tr").evaluateAll((rows) =>
      rows.map(row => [...row.querySelectorAll("td")].map(cell => cell.innerText))), [
      ["$7,940", "$7,940"], ["$772", "$579"], ["$120", "$120"],
      ["$652", "$459"], ["$7,288", "$7,481"], ["$12 under", "$181 over"],
    ]);
    await math.press("Space");
    await shown(slow);
    await p.emulateMedia({ media: "print" });
    assert(await explain.isHidden());
    await facts(p.locator("main"), "$7,288", "$7,481", "$193", "$148", "$45");
    await p.emulateMedia({ media: "screen", reducedMotion: "no-preference" });
    assert.deepEqual(errors, []);
    p.off("request", unexpected);
    assert.match(await p.innerText("#planPreview"), /Review full plan/);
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
    // Uploaded contracts must distinguish recorded costs, the selected action
    // and a switch that only adds setup inside a paid allowance.
    const sample = JSON.parse(execFileSync("python3", ["-m", "evidence.follow", "baseline", "--strict"]));
    const upload = async () => {
      await p.click("#import");
      await p.setInputFiles("#baseFile", {
        name: "synthetic.json", mimeType: "application/json",
        buffer: Buffer.from(JSON.stringify(sample)),
      });
      await p.waitForSelector("#useFile");
      assert.match(await p.innerText("#preflight h3"), /Preview .* recorded/);
      await p.click("#useFile");
      await p.waitForSelector("dialog", { state: "hidden" });
    };
    await upload();
    assert.match(await p.innerText("h1"), /\$7,940 Recorded bill/);
    assert.match(await p.innerText("#includedCost"), /Research synthesis.*\$3,200/);
    const first = p.locator(".proposalLine").first();
    assert.match(await first.innerText(), /Owner ops-support.*600\/600.*fallback delays/);
    assert.match(await p.innerText("[data-proof=extract]"), /ops-finance.*verify duplicate IDs/);
    await first.press("Enter");
    assert.match(await p.innerText("dialog"), /Selected plan[\s\S]*\$492[\s\S]*75%[\s\S]*\$344/);
    await p.keyboard.press("Escape");
    assert(await first.evaluate(el => el === document.activeElement));
    await p.click("#editGoal");
    await p.fill("#ceiling", "0");
    await p.click("#applyGoal");
    await p.waitForSelector("dialog", { state: "hidden" });
    assert.equal(await p.locator(".proposalLine, #planPreview, #stress").count(), 0);
    assert.match(await p.innerText(".decision"), /fit the allowance.*\$140/);
    sample.budget = null;
    await upload();
    assert.match(await p.innerText(".decision"), /Optional simulation[\s\S]*ops-support/);
    assert.equal(await p.locator("#planPreview").count(), 0);
    const row = sample.evidence.rows.find(w => w.id === "research");
    delete row.owner;
    sample.evidence.rows = [row];
    sample.evidence.statement = row.amount;
    sample.terms = { research: sample.terms.research };
    await upload();
    assert.match(await p.innerText(".panel"), /No verified workflow and owner/);
    await p.click("[data-proof=research]");
    assert.match(await p.innerText("dialog"), /No owner/);
    await p.keyboard.press("Escape");
    // A partial or disputed statement is still inspectable, without a budget verdict.
    await p.setViewportSize({ width: 320, height: 760 });
    const evidence = {
      schema: "spend-1", workspace: "Pine", source: "charges-2", revision: 2, currency: "USD",
      start: "2025-06-01", end: "2025-07-01", recorded: "2025-07-01T00:00:00Z",
      rows: [{ id: "one", provider: "OpenAI", product: "API", account: "pine",
        amount: "1200" }],
    };
    for (const [statement, issue] of [
      ["1199.999999999999", "$0.000000000001 below recorded charges"],
      [null, "No statement supplied"],
      ["1200", "29/30 days"],
    ]) {
      if (statement === "1200") evidence.rows[0].start = "2025-06-02";
      await p.click("#import");
      await p.setInputFiles("#baseFile", {
        name: "synthetic.json", mimeType: "application/json",
        buffer: Buffer.from(JSON.stringify({
          evidence: { ...evidence, statement }, terms: {}, budget: 1000000000,
        })),
      });
      await p.click("#useFile");
      await p.waitForSelector("dialog", { state: "hidden" });
      const record = await p.innerText(".recorded");
      for (const item of ["charges-2", "$1,200 unassigned", issue, "Budget comparison withheld"])
        assert(record.includes(item), record);
      if (statement === "1200") assert.match(record, /cost is unknown/);
      assert.doesNotMatch(record, /over budget|under budget|on budget/);
      assert.equal(await p.locator("#planPreview").count(), 0);
      assert(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
      await p.click("#brief");
      await p.emulateMedia({ media: "print" });
      assert.equal(await p.innerText("#paper h2"), "Budget comparison withheld");
      assert((await p.innerText("#paper")).includes(issue));
      await p.emulateMedia({ media: "screen" });
      const download = async (id) => {
        const [file] = await Promise.all([p.waitForEvent("download"), p.click(id)]);
        return fs.readFileSync(await file.path(), "utf8");
      };
      const csv = await download("#csv");
      assert(csv.includes(issue) && csv.includes('"unavailable","none"'));
      const { view, selection } = JSON.parse(await download("#json"));
      assert.equal(selection.plan, null);
      assert.equal(view.coverage.represented, statement === "1200" ? 29 : 30);
      assert.equal(view.totals.statement_delta,
        statement == null ? null : statement === "1200" ? "0" : "-0.000000000001");
      await p.click("#close");
    }
    assert.deepEqual(errors, []);
    console.log("PASS · bill playback, takeover, itemized effects, evidence, print, exports and navigation");
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
