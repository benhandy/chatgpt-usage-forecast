// Run against an isolated demo. Tests archive and restart fictional runs.
const { chromium } = require("playwright");
const assert = require("node:assert/strict"),
  fs = require("node:fs");
const root = "http://127.0.0.1:" + (process.env.DEMO_PORT || 8765) + "/";
const dir = process.env.SHOTS;
(async () => {
  const browser = await chromium.launch({
    executablePath: process.env.CHROMIUM,
  });
  try {
    const p = await browser.newPage({
      viewport: { width: 1440, height: 990 },
      reducedMotion: "reduce",
    });
    const errors = [],
      violations = [];
    p.on("pageerror", (e) => errors.push(String(e)));
    p.on("request", (r) => {
      if (!r.url().startsWith(root)) errors.push(r.url());
    });
    p.setDefaultTimeout(3200);
    if (process.env.AXE) await p.addInitScript({ path: process.env.AXE });
    const see = (sel, t) =>
      p.locator(sel).filter({ hasText: t }).first().waitFor();
    const click = (s) => p.click(s),
      nav = async (k) => {
        await click('nav a[href="#' + k + '"]');
        await p.waitForSelector('a[aria-current][href="#' + k + '"]');
      };
    const choose = (k, v) => p.selectOption(k, v);
    const shot = async (file) => {
      await p.evaluate(() => document.fonts.ready);
      if (dir)
        await p.screenshot({ path: dir + "/" + file + ".png", fullPage: true });
    };
    const audit = async (id) => {
      if (!process.env.AXE) return;
      const v = await p.evaluate(async () =>
        (
          await axe.run(document, {
            runOnly: {
              type: "tag",
              values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"],
            },
          })
        ).violations.map((v) => [
          v.id,
          v.nodes.slice(0, 3).map((n) => n.target),
        ]),
      );
      if (v.length) violations.push([id, v]);
    };
    const download = async (sel) => {
      const [d] = await Promise.all([p.waitForEvent("download"), click(sel)]);
      return fs.readFileSync(await d.path(), "utf8");
    };
    const action = async (fn) => {
      const [r] = await Promise.all([
        p.waitForResponse(
          (r) =>
            r.url() === root + "replay" &&
            r.request().postDataJSON().op !== "status",
        ),
        fn(),
      ]);
      assert.equal(r.status(), 200);
      await p.waitForFunction(() => !document.querySelector("#actions")?.inert);
    };
    const restart = async () => {
      await click("#more");
      await action(() => click("#restart"));
      await p.waitForSelector("#goal");
    };
    await p.goto(root);
    await click("#june");
    await see("h1", "tomorrow");
    await restart();
    await see("#result", "2,400");
    await shot("overview");
    await click("#sensitivityOpen");
    await see("#cases", "480");
    await shot("demand");
    await audit("demand");
    await p.fill("#high", "130");
    await action(() => click("#sensitivity button"));
    await see("#cases", "130%");
    await action(() => click("#use2"));
    await see("#caption", "130%");
    await action(() => click("#reset"));
    await action(() => click('[data-day="22"]'));
    await click("#below summary");
    await action(() => click("#reset"));
    await click("#daily");
    assert.equal(await p.locator("dialog tbody tr").count(), 30);
    await p.keyboard.press("Escape");
    await click("#below summary");
    await see("#below", "ties to even");
    await click("#pin");
    await p.focus("#start");
    await action(() => p.keyboard.press("ArrowRight"));
    await see("#numbers", "12,240");
    await click("#pin");
    await see("dialog", "12,240");
    await shot("comparison");
    await click("#restore");
    await action(() => click('[data-day="24"]'));
    await see("#numbers", "12,720");
    await action(() => p.fill("#goal", "14000"));
    await click("#pin");
    await see("dialog", "Restore");
    await click("#clear");
    await action(() => click("#reset"));
    await action(() => p.fill("#goal", "14000"));
    await see("#result", "1,200");
    await p.fill("#goal", "-1");
    await see("#result", "Check");
    await action(() => click("#reset"));
    await action(() => click("[data-key=Swift]"));
    await see("#result", "1,200");
    await action(() => click("[data-key=skip]"));
    await see("#result", "2,400 over");
    await click("#advanced summary");
    await action(() => choose("#protect", "Triage"));
    assert(await p.isDisabled("[data-key=Swift]"));
    await action(() => p.fill("#rollout", "50"));
    await action(() => p.fill("#demand", "125"));
    await action(() => click("#reset"));
    await click("#advanced summary");
    const t = Date.now();
    await action(() =>
      p.evaluate(() => {
        const slider = document.querySelector("#start");
        for (let i = 0; i < 50; i++) {
          slider.value = 21 + (i % 10);
          slider.dispatchEvent(new Event("input"));
        }
      }),
    );
    await see("#when", "30");
    console.log("50 slider events to final amount (ms)", Date.now() - t);
    await action(() => click("#reset"));
    await click("#breakdown");
    await see("dialog", "Best fit");
    await shot("optimizer");
    await audit("rank");
    await click("#quality");
    await see("dialog", "Critical failure");
    await click("dialog details:last-child summary >> nth=1");
    await audit("evidence");
    await click("#return");
    await action(() => click("#pick0"));
    await click("#summary a");
    await see("h1", "Lower");
    await shot("usage");
    await click("main details:first-of-type summary");
    await click("details.notice summary");
    await click("#trace0");
    await see("#groups", "Retrieval");
    await p.fill("#query", "");
    for (let i = 0; i < 7; i++) await choose("#pivot", { index: i });
    await choose("#scope", "Gemini");
    await choose("#sort", "Name");
    await choose("#sort", "June spend");
    await p.fill("#query", "missing");
    await see("#groups", "No matching");
    await p.fill("#query", "Service");
    await click("#drill0");
    await see("dialog", "Rate");
    await click("#close");
    const evidence = JSON.parse(await download("#export"));
    assert(
      evidence.records.length &&
        evidence.records.every((r) => r.provider === "Gemini"),
    );
    await p.goBack();
    await see("#result", "2,400");
    await p.goForward();
    assert.equal(await p.inputValue("#query"), "Service");
    await p.fill("#query", "");
    await choose("#scope", "All");
    await nav("owners");
    await click("#alert0");
    assert(!(await p.innerText("dialog")).includes("Sam Ellis"));
    await click("#close");
    await p.fill("#product", "40");
    await p.fill("#service", "60");
    await p.fill("#effective", "8");
    await click("#allocation button");
    await see("dialog", "546");
    await click("#close");
    await choose("#weights", "Measured");
    await click("#allocation button");
    await action(() => click("#apply"));
    await action(() => click("#undo"));
    await click("#edit");
    await p.fill("#bound3", "9000");
    await p.fill("#bound5", "40");
    await click("#limits button");
    await see("#preview", "2025-06-01");
    await action(() => click("#apply"));
    await see("main", "2 recorded");
    await click("main summary");
    await shot("owners");
    await nav("overview");
    await click("#find");
    await action(() => click("#pick0"));
    await click("#save");
    await choose("#context", "Incident");
    await choose("#person", "Sam Ellis");
    await choose("#person", "Alex Kim");
    await action(() => click("#assign button"));
    await see("main", "Decision 1");
    const transition = async (s, reason) => {
      await click(s);
      await p.fill("#reason", reason);
      await action(() => click("#change button"));
    };
    await transition("#move0-0", "<img src=x onerror=alert(1)>");
    await click("main summary >> nth=1");
    assert.equal(await p.locator("main img").count(), 0);
    const stage = async (index) => action(() => choose("#stage", { index }));
    await stage(1);
    await see("main", "105");
    await see("main", "11,385");
    await transition("#move0-0", "Investigate reply volume");
    await see("main", "Largest variance · Customer replies");
    await shot("review");
    await audit("review");
    await p.reload();
    await see("main", "11,385");
    await p.setViewportSize({ width: 320, height: 800 });
    assert(
      await p.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    );
    await p.setViewportSize({ width: 1440, height: 990 });
    await click("#brief0");
    await click("#Owner");
    const md = await download("#md");
    assert(!md.includes("Sam Ellis") && !md.includes("11,385"));
    await click("#Engineering");
    await see("#paper", "inbox-v3");
    await click("#Finance");
    await see("#paper", "11,385");
    await audit("brief");
    await p.evaluate(() => {
      window.print = () => {
        window.didPrint = true;
      };
    });
    await click("#print");
    assert(await p.evaluate(() => window.didPrint));
    if (dir) await p.pdf({ path: dir + "/executive.pdf", format: "A4" });
    await click("#close");
    await nav("overview");
    await see("#caption", "205");
    await stage(2);
    await see("main", "2,250");
    await transition("#move0-0", "Reviewed variance");
    await stage(3);
    await see("h1", "12,120");
    await shot("invoice");
    await audit("invoice");
    await p.setViewportSize({ width: 390, height: 844 });
    await shot("invoice-mobile");
    await p.setViewportSize({ width: 1440, height: 990 });
    await action(() => choose("#variant", "Exceptions"));
    await see("main", "12,128");
    await choose("#variant", "Conflict");
    await see("#conflict", "Conflicting");
    await action(() => choose("#variant", "Standard"));
    await stage(0);
    await see("#toolbar", "Read only");
    await restart();
    await nav("overview");
    await click("#save");
    await action(() => click("#assign button"));
    await transition("#move0-1", "Dismissed");
    await restart();
    for (const [name, t] of [
      ["Healthy", "On track"],
      ["Incomplete", "paused"],
      ["Stale", "paused"],
      ["Tight budget", "1,000"],
      ["Corrected", "tomorrow"],
      ["Quality failure", "1,200"],
    ]) {
      await action(() => choose("#case", name));
      if (name === "Corrected") await see("#toolbar", "revised");
      else await see("h1", t);
      if (t === "paused") {
        assert.equal(await p.locator("#save").count(), 0);
        await action(() => click("#recover"));
      }
    }
    await action(() => choose("#case", "June"));
    const upload = (source) =>
      p.setInputFiles("#file", {
        name: "test.json",
        mimeType: "application/json",
        buffer: Buffer.from(JSON.stringify(source)),
      });
    await click("#more");
    await click("#import");
    const src = JSON.parse(await download("#example"));
    await upload({});
    await see("#problem", "Expected");
    await upload(src);
    await click("#cancel");
    await click("#more");
    await click("#import");
    await upload(src);
    await action(() => click("#confirm"));
    await p.waitForSelector("#stage:disabled");
    await action(() => choose("#case", "June"));
    for (const width of [320, 390, 768, 1024, 1440]) {
      await p.setViewportSize({ width, height: 844 });
      for (const key of ["usage", "owners", "plans", "invoices", "overview"]) {
        await nav(key);
        assert(
          await p.evaluate(
            () => document.documentElement.scrollWidth <= innerWidth,
          ),
          "overflow " + width + " " + key,
        );
        if (width === 1440) await audit(key);
      }
      if (width === 390) {
        await shot("mobile");
        await p.focus("#start");
        await action(() => p.keyboard.press("ArrowRight"));
        await see("#mobile", "240");
        await action(() => click("#reset"));
      }
    }
    const peer = await browser.newPage();
    await peer.goto(root + "june");
    await peer.click("#more");
    await peer.click("#restart");
    await peer.waitForSelector("dialog", { state: "hidden" });
    await p.evaluate(() => window.dispatchEvent(new Event("focus")));
    await click("#reload");
    await see("h1", "tomorrow");
    await peer.close();
    console.log(
      "Browser errors",
      errors,
      "axe violations",
      JSON.stringify(violations),
    );
    assert.deepEqual(errors, []);
    assert.deepEqual(violations, []);
    console.log(
      "PASS · optimizer, manual plans, keyboard, charts, evidence, ownership, replay, billing, import and responsive layouts",
    );
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
