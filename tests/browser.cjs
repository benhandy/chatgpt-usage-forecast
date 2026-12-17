// Optional end-to-end test. Run only against a local fictional demo.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const root = "http://127.0.0.1:" + (process.env.DEMO_PORT || 8765) + "/";
const dir = process.env.SHOTS;
(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROMIUM });
  try {
    const p = await browser.newPage({
      viewport: { width: 1440, height: 990 },
      reducedMotion: "reduce",
      permissions: ["clipboard-read", "clipboard-write"],
    });
    p.setDefaultTimeout(4500);
    const errors = [];
    p.on("pageerror", (e) => errors.push(e.message));
    p.on("request", (r) => {
      if (!r.url().startsWith(root)) errors.push(r.url());
    });
    const see = (selector, text) => p.locator(selector).filter({ hasText: text }).first().waitFor();
    const click = (selector) => p.locator(selector).click();
    const nav = (page) => click('nav a[href="#' + page + '"]');
    const model = async (action) => {
      await Promise.all([p.waitForResponse((r) => r.url() === root + "model"), action()]);
      await p.waitForFunction(
        () =>
          !document.querySelector("#brief").disabled ||
          document.querySelector("#banner").textContent.includes("Check"),
      );
    };
    const shot = async (name) => {
      await p.evaluate(() => document.fonts.ready);
      if (dir) await p.screenshot({ path: dir + "/" + name + ".png", fullPage: true });
    };
    const download = async (selector) => {
      const [d] = await Promise.all([p.waitForEvent("download"), click(selector)]);
      return fs.readFileSync(await d.path(), "utf8");
    };
    await p.goto(root);
    await see("#mode", "Local demo");
    await see("h1", "four days");
    await see("#delay", "7.20");
    await shot("overview");
    await click("#mode");
    await see("#contents", "Revised days");
    await click("#close");
    await p.focus("#svg");
    await p.keyboard.press("End");
    await see("#tip", "13,920");
    await p.keyboard.press("Home");
    await see("#tip", "250");
    await p.keyboard.press("Tab");
    await click("#table");
    assert.equal(await p.locator("#contents tbody tr").count(), 30);
    await p.keyboard.press("Escape");
    await click("#overview summary");
    await see("#math", "PROJECTED OVERAGE");
    await click("#overview summary");
    for (const i of [0, 1, 3, 2]) {
      await model(() => p.selectOption("#scenario", String(i)));
      await see("#metrics .metric:nth-child(2) strong", ["$0.00", "$86.40", "$115.20", "$148.80"][i]);
    }
    await click("#pin");
    await model(() => click("#latest"));
    await see("#delay", "9.60");
    await p.focus("#wait");
    await model(() => p.keyboard.press("ArrowRight"));
    await see("#result", "9.60");
    assert(await p.isDisabled("#apply"));
    await model(() => p.fill("#date", "2025-04-22"));
    await see("#result", "28.80");
    await see("#safe", "306.66");
    await shot("comparison");
    await model(() => p.selectOption("#scenario", "0"));
    await see("#comparison", "Restore");
    await model(() => click("#restore"));
    await see("#comparison", "Plan A");
    await model(() => click("#latest"));
    await click("#chooseB");
    await see("#contents", "360 credits/day");
    await click("#close");
    await click("#chooseA");
    await p.fill("#owner", "Alex Kim");
    await p.fill("#reviewDate", "2025-04-22");
    const saved = await download("#exportPlan");
    assert.equal(JSON.parse(saved).plan.path.length, 16);
    await click("#brief");
    await see("#text", "Alex Kim");
    await click("#copy");
    await see("#copy", "Copied");
    const md = await download("#download");
    assert.equal(md, await p.evaluate(() => navigator.clipboard.readText()));
    await click("#swap");
    await see("#dialogTitle", "Sync brief");
    await click("#swap");
    await see("#dialogTitle", "Weekly brief");
    await p.evaluate(() => {
      window.print = () => {
        document.body.dataset.printed = "yes";
      };
    });
    await click("#print");
    assert.equal(await p.getAttribute("body", "data-printed"), "yes");
    if (dir) await p.pdf({ path: dir + "/brief.pdf", format: "A4" });
    await click("#close");
    await click("#clear");
    await click("#save");
    await click("#close");
    await model(() => p.fill("#target", "-1"));
    await see("#banner", "Check");
    assert(await p.isDisabled("#save"));
    await model(() => click("#reset"));
    await model(() => p.fill("#floor", ""));
    await see("#banner", "minimum");
    await model(() => p.fill("#target", "385"));
    await model(() => click("#apply"));
    assert.equal(await p.inputValue("#target"), "400");
    await model(() => click("#reset"));
    await nav("drivers");
    await see("#drivers", "Sustained increase");
    await click("#drivers summary");
    await see("#drivers details", "Engineering");
    await shot("usage");
    await click("#drivers details a");
    await see("#owners", "Department budgets");
    await shot("owners");
    await click("#outbox");
    await see("#contents", "Alex Kim");
    await click("#close");
    for (const state of ["Acknowledged", "Snoozed", "Resolved", "Open"]) {
      await p.locator(".issue").filter({ hasText: "Engineering" }).getByRole("button").click();
      await see("#contents", "Alex Kim");
      assert(!(await p.innerText("#contents")).includes("Sam Ellis"));
      await click('[data-state="' + state + '"]');
      await p.locator(".issue").filter({ hasText: "Engineering" }).filter({ hasText: state }).waitFor();
    }
    await nav("tracking");
    const upload = (s) =>
      p.setInputFiles("#upload", {
        name: "test.json",
        mimeType: "application/json",
        buffer: Buffer.from(s),
      });
    await upload("{}");
    await see("#review", "Unable");
    await upload(JSON.stringify(JSON.parse(saved).plan));
    await see("#review", "No later");
    await upload(saved);
    await see("#review", "Alex Kim");
    await click("#later");
    await see("#review", "383.33");
    await shot("followup");
    await nav("ledger");
    await see("#ledger", "8.00");
    await shot("ledger");
    await nav("backtest");
    await see("#backtest", "1,080.68");
    await shot("backtest");
    await click(".brand");
    await click("#refresh");
    await see("#banner", "360/day");
    for (const width of [320, 390, 768, 1024, 1440]) {
      await p.setViewportSize({ width, height: 844 });
      for (const page of ["drivers", "owners", "ledger", "tracking", "backtest", "overview"]) {
        await nav(page);
        await p.locator("#" + page).waitFor();
        assert(
          await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
          "overflow " + width + " " + page,
        );
      }
      await p.evaluate(() => window.scrollTo(0, 0));
      await shot("screen-" + width);
      if (width === 390) {
        await model(() => click("#latest"));
        await model(() => click("#reset"));
        await p.focus("#wait");
        await model(() => p.keyboard.press("ArrowRight"));
        await see("#result", "7.20");
        await model(() => click("#reset"));
      }
    }
    await p.route(root + "load", async (route) => {
      const response = await route.fetch();
      const data = await response.json();
      const attack = '<img src="https://example.invalid/test" onerror="alert(1)">';
      data.change.teams[0][0] = attack;
      data.alerts[0].owner = attack;
      data.statement.rows[0][1] = attack;
      await route.fulfill({ response, json: data });
    });
    await p.reload();
    await see("#summary", "example.invalid");
    assert.equal(await p.locator("#summary img,#owners img,#ledger img").count(), 0);
    await p.route(root + "refresh", (r) =>
      r.fulfill({ status: 400, json: { error: "Missing credits" } }),
    );
    await click("#refresh");
    await see("#error", "Missing credits");
    assert(await p.isHidden("#workspace"));
    assert.deepEqual(errors, []);
    console.log(
      "PASS · controls, six views, mobile layouts, local-only requests, print, assignment, routing, drift, mismatch and stale refresh",
    );
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
