const { chromium } = require("playwright"),
  assert = require("node:assert/strict"),
  fs = require("node:fs"),
  { execFileSync } = require("node:child_process");
(async () => {
  const out = process.env.SHOTS,
    base = "http://127.0.0.1:" + (process.env.DEMO_PORT || 8790),
    url = base + "/lab";
  const b = await chromium.launch({ executablePath: process.env.CHROMIUM });
  try {
    const p = await b.newPage({
      viewport: { width: 1440, height: 960 },
      reducedMotion: "reduce",
    });
    p.setDefaultTimeout(5000);
    const errors = [],
      checks = [];
    p.on("pageerror", (e) => errors.push(String(e)));
    await p.route("**/*", (route) => {
      const u = route.request().url();
      if (
        u.startsWith(base + "/") ||
        u.startsWith("blob:") ||
        u.startsWith("data:")
      )
        return route.continue();
      errors.push(u);
      return route.abort();
    });
    if (process.env.AXE) await p.addInitScript({ path: process.env.AXE });
    const view = async (name) => {
      await p.waitForTimeout(90);
      if (process.env.AXE) {
        const failures = await p.evaluate(async () =>
          (
            await axe.run(document, {
              runOnly: {
                type: "tag",
                values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"],
              },
            })
          ).violations.map((v) => [
            v.id,
            v.nodes.length,
            v.nodes[0].target,
            v.nodes[0].failureSummary,
          ]),
        );
        if (failures.length) checks.push([name, failures]);
      }
      for (const width of [1440, 1024, 768, 390, 320]) {
        await p.setViewportSize({ width, height: 920 });
        await p.waitForTimeout(45);
        const extra = await p.evaluate(
          () => document.documentElement.scrollWidth - innerWidth,
        );
        if (extra > 1) errors.push([name, width, extra]);
        if ([1440, 390, 768].includes(width))
          await p.screenshot({
            path:
              out + "/" + name + (width === 1440 ? "" : "-" + width) + ".png",
            fullPage: true,
          });
      }
      await p.setViewportSize({ width: 1440, height: 960 });
      console.log(name, await p.innerText("h1"), errors, checks.length);
    };
    const download = async (id) => {
      const [file] = await Promise.all([
        p.waitForEvent("download"),
        p.click(id),
      ]);
      return JSON.parse(fs.readFileSync(await file.path()));
    };
    const select = async (id, n) => {
      await p.selectOption(id, String(n));
      await p.waitForFunction(
        ([id, n]) => document.querySelector(id)?.value === String(n),
        [id, n],
      );
      await p.waitForSelector("h1");
    };
    const price = async (fn) => {
      const old = await p.$("#delay");
      await fn();
      await old.waitForElementState("hidden");
      await p.waitForSelector("#delta h2");
    };
    const since = async (label, fn) => {
      const then = Date.now();
      await fn();
      console.log(label, Date.now() - then, "ms");
    };
    await since("First page incl. scripts", async () => {
      await p.goto(url);
      await p.waitForSelector("#metric");
    });
    await view("year");
    assert.equal((await download("#download")).rows.length, 72);
    for (let i = 1; i < 7; i++) await select("#metric", i);
    await select("#filter", 2);
    assert.equal(await p.locator(".matrix a").count(), 12);
    for (const n of [1, 2, 0]) await select("#sort", n);
    await p.click("#exact");
    await p.waitForSelector("dialog[open]");
    await p.keyboard.press("Escape");
    await select("#seed", 1);
    await p.goBack();
    await p.waitForSelector('#seed option[value="2"]:checked', {
      state: "attached",
    });
    await p.click(".brand");
    await p.waitForSelector(".matrix");
    await p.click("details summary");
    await since("Warm case", async () => {
      await p.locator(".matrix a").first().click();
      await p.waitForSelector("#delay");
    });
    await since("Warm year", async () => {
      await p.goBack();
      await p.waitForSelector(".matrix");
    });
    await p.goto(url + "#case?seed=73106&company=1&month=2");
    await p.waitForSelector("#scrub");
    assert.match(await p.innerText("h1"), /140 lost/);
    const data = (await download("#export")).case;
    const cli = JSON.parse(
      execFileSync("python3", ["stress.py", "case", "73106", "1", "2"]),
    );
    for (const k of Object.keys(cli)) assert.deepEqual(data[k], cli[k], k);
    await view("replay");
    await p.click("main details summary");
    await p.click("main details summary");
    await p.click("#end");
    await p.focus("#scrub");
    await p.keyboard.press("ArrowLeft");
    assert.equal(await p.inputValue("#scrub"), "27");
    await p.click("#jump");
    await p.click("#daily");
    await p.click("#close");
    await p.click("#inspect");
    await p.waitForSelector("dialog[open]");
    await view("evidence");
    for (const x of await p.locator("dialog summary").all()) await x.click();
    await p.click("#close");
    for (const key of Object.keys(data.alternatives))
      if (key !== (await p.inputValue("#plan")))
        await price(() => p.selectOption("#plan", key));
    for (const i of [0, 1, 3, 7])
      await price(() => p.click('[data-lag="' + i + '"]'));
    await price(() => p.check("#later"));
    await p.focus("#delay");
    await price(() => p.keyboard.press("ArrowLeft"));
    assert.equal(await p.evaluate(() => document.activeElement.id), "delay");
    await p.click("#editButton");
    await p.click("#add");
    await p.locator(".shock button").last().click();
    await p.click("#add");
    await p.locator(".shock select").last().selectOption({ label: "Retries" });
    for (const [i, v] of [9, 7, 270].entries())
      await p.locator(".shock").last().locator("input").nth(i).fill(String(v));
    for (const [k, v] of Object.entries({
      floor: 96,
      rollout: 55,
      fee: 60,
      demand: 110,
      budget: 60,
      approval: 2,
      lag: 0,
      day: 10,
    }))
      await p.fill("#" + k + "Input", String(v));
    await view("editor");
    await p.click("#edit .black");
    await p.waitForSelector("text=Edited scenario");
    await p.click("#editButton");
    await p.click("#original");
    await p.waitForSelector("text=Seed 73106");
    await p.click("#pin");
    const payload = p.waitForResponse(
      (r) =>
        r.url() === base + "/stress" &&
        r.request().postDataJSON().op === "begin",
    );
    await p.click('nav a[href="#blind"]');
    await p.waitForSelector("#choice");
    const response = await payload,
      info = await response.json();
    for (const k of [
      "seed",
      "truth",
      "pick",
      "events",
      "paths",
      "updates",
      "timing",
      "alternatives",
      "best",
      "switches",
    ])
      assert(!(k in info));
    assert(!p.url().includes(info.token));
    assert.equal(await p.locator("#tools button").count(), 0);
    assert.match(response.headers()["cache-control"] || "", /no-store/);
    await view("blind");
    await p.selectOption("#choice", info.options.at(-1).key);
    await p.selectOption("#wait", "3");
    await p.click("#decision button");
    await p.waitForSelector("#delay");
    const frozen = await p.innerText("h1");
    await view("reveal");
    await price(() => p.click('[data-lag="7"]'));
    assert.equal(await p.innerText("h1"), frozen);
    await price(() => p.click("#restore"));
    assert.equal(await p.inputValue("#delay"), "3");
    await p.reload();
    await p.waitForSelector("#delay");
    assert.equal(await p.innerText("h1"), frozen);
    await p.click("#pin");
    await p.click('nav a[href="#compare"]');
    await p.waitForSelector("#open1");
    await view("compare");
    await p.click("#open0");
    await p.waitForSelector("#delay");
    await p.goBack();
    await p.click("#remove1");
    await p.click("#remove0");
    await p.click('nav a[href="#study"]');
    await p.waitForSelector("#horizon");
    await view("study");
    const report = JSON.parse(
      fs.readFileSync("private/stress/full/report.json"),
    ).body;
    const exported = await download("#json");
    assert.deepEqual(exported.summary, report.summary);
    assert.deepEqual(exported.paired, report.paired);
    await p.evaluate(() => {
      window.print = () => {
        window.printed = true;
      };
    });
    await p.click("#print");
    assert(await p.evaluate(() => window.printed));
    await p.pdf({ path: out + "/executive.pdf", format: "A4" });
    const pdf = execFileSync(process.env.PDF_PYTHON || "python3", [
      "-c",
      "import sys, pypdf; pages=pypdf.PdfReader(sys.argv[1]).pages; assert len(pages)==1; print(pages[0].extract_text())",
      out + "/executive.pdf",
    ]).toString();
    for (const k of ["None", "Incumbent", "Confirmation", "Threshold"]) {
      const usd = (report.summary.policies[k].cost / 100).toLocaleString(
        "en-US",
        { minimumFractionDigits: 2 },
      );
      assert(pdf.includes(usd), usd);
    }
    for (const i of [0, 1, 2, 3]) await select("#horizon", i);
    await p.selectOption("#unit", { index: 1 });
    await p.selectOption("#unit", { index: 0 });
    for (const x of await p.locator("#details summary").all()) await x.click();
    for (const a of await p
      .locator(".studyLinks a, #details tbody a[href^='#case']")
      .all()) {
      await a.click();
      await p.waitForSelector("#scrub");
      const c = (await download("#export")).case;
      const row = report.rows.find(
        (r) =>
          r.company === c.company && r.month === c.month && r.seed === c.seed,
      );
      assert.equal(c.paths.none.horizon - c.paths.engine.horizon, row.benefit);
      assert.equal(c.paths.engine.horizon - c.alternatives[c.best], row.regret);
      assert.equal(c.timing[3], row.delay["3"]);
      if (c.seed === 73120 && c.month === 12) {
        await price(() => p.click('[data-lag="3"]'));
        await p.waitForTimeout(125);
        await p.screenshot({ path: out + "/waiting.png", fullPage: true });
      }
      await p.goBack();
      await p.waitForSelector("#horizon");
    }
    await p.goto(url + "#case?seed=2&company=12&month=1");
    await p.waitForSelector("#error:not([hidden])");
    await p.click(".brand");
    await p.waitForSelector("#metric");
    console.log("WCAG issues", JSON.stringify(checks).slice(0, 1600));
    assert.deepEqual(errors, []);
    assert.equal(checks.length, 0);
    console.log(
      "PASS · loopback only, keyboard, responsive 320/390/768/1024/1440, reduced motion, browser/CLI, annual, blind, editor, comparisons, study and PDF",
      process.env.AXE ? "with axe" : "without axe",
    );
  } finally {
    await b.close();
  }
})().catch((e) => {
  console.error(String(e).slice(0, 700), e.stack.split("\n").slice(-3));
  process.exitCode = 1;
});
