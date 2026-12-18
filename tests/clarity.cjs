// Exercise the same screens that a first-time operator sees. No privileged APIs.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const base = "http://127.0.0.1:" + (process.env.DEMO_PORT || 8765);
const out = process.env.SHOTS;

(async () => {
  const browser = await chromium.launch({
    executablePath: process.env.CHROMIUM,
  });
  try {
    const p = await browser.newPage({
      viewport: { width: 1440, height: 960 },
      reducedMotion: "reduce",
      hasTouch: true,
    });
    const errors = [];
    p.setDefaultTimeout(9000);
    p.on("pageerror", (e) => errors.push(e.message));
    await p.route("**/*", (route) => {
      const url = route.request().url();
      if (url.startsWith(base + "/") || /^(data|blob):/.test(url))
        return route.continue();
      errors.push(url);
      return route.abort();
    });
    if (process.env.AXE) await p.addInitScript({ path: process.env.AXE });
    const press = (id) => p.locator("#" + id).press("Enter");
    const see = (selector, text) =>
      p.locator(selector).getByText(text, { exact: false }).first().waitFor();
    const shot = async (name) => {
      for (const width of [320, 390, 768, 1024, 1440, 1920]) {
        await p.setViewportSize({ width, height: 960 });
        await p.evaluate(() => document.fonts.ready);
        const wide = await p.evaluate(() =>
          [
            document.documentElement,
            ...document.querySelectorAll("dialog[open]"),
          ].some((el) => el.scrollWidth > el.clientWidth + 1),
        );
        assert(!wide, name + " overflows " + width);
        if ([390, 768, 1440].includes(width))
          await p.screenshot({
            path:
              out + "/" + name + (width === 1440 ? "" : "-" + width) + ".png",
            fullPage: !(await p.isVisible("dialog")),
          });
        if (process.env.AXE && [320, 1440].includes(width)) {
          const problems = await p.evaluate(async () =>
            (
              await axe.run(document, {
                runOnly: {
                  type: "tag",
                  values: [
                    "wcag2a",
                    "wcag2aa",
                    "wcag21a",
                    "wcag21aa",
                    "wcag22aa",
                  ],
                },
              })
            ).violations.map((v) => [v.id, v.nodes[0].target]),
          );
          assert.deepEqual(
            problems,
            [],
            name + " at " + width + " " + JSON.stringify(problems),
          );
        }
      }
      await p.setViewportSize({ width: 1440, height: 960 });
      console.log("Passed", name, "at six widths");
    };
    await p.goto(base + "/demo");
    await see("main", "$7,288");
    const boundary = await p.evaluate(async () => {
      const { currency } = await import("/inbox/common.js");
      const usd = currency("USD");
      const bill = BigInt(Number.MAX_SAFE_INTEGER) + 56000000n;
      return [usd(bill), usd(-bill), usd(1n), usd(0), usd(null)];
    });
    assert.deepEqual(boundary, [
      "$9,007,199,310.740991", "−$9,007,199,310.740991", "$0.000001", "$0", "—",
    ]);
    await see(".mast", "June 2025");
    await see(".mast", "Closed period");
    await see(".riskNote", "$181");
    await see('[data-proof="triage"]', "−$492");
    await see('[data-proof="extract"]', "−$160");
    await p.click('[data-rollout="slow"]');
    await see('[data-proof="triage"]', "−$344");
    await see('[data-proof="extract"]', "−$115");
    await p.click('[data-rollout="plan"]');
    await p.click('[data-proof="triage"]');
    await see("dialog", "99/100 quality checks passed");
    await see("dialog", "No critical failures flagged in these pairs.");
    await see("dialog", "on Swift v2 vs 100/100 on Atlas v4");
    await see("dialog", "missed 1 check");
    await see("dialog", "6,000 switched · 300 fallbacks");
    await see("dialog", "2,000 protected calls");
    await p.keyboard.press("Escape");
    await p.click('[data-proof="extract"]');
    await see("dialog", "Check 1,500 duplicates");
    await see("dialog", "1,125 duplicates skipped");
    await see("dialog", "1,000 protected calls");
    assert(!(await p.getByText("99/100 quality checks passed").isVisible()));
    await p.getByText("Model checks · outside the selected plan").click();
    await see("dialog", "99/100 quality checks passed");
    await see("dialog", "$160 estimated reduction");
    await see("dialog", "$115 net reduction after setup");
    await see("dialog", "$245 estimated reduction");
    await p.getByText("Compare prices and assumptions").click();
    await see("dialog", "$245");
    await p.keyboard.press("Escape");
    assert(
      await p
        .locator('[data-proof="extract"]')
        .evaluate((b) => b === document.activeElement),
    );
    await press("startGuide");
    await see("#walkthrough", "1 / 5");
    await shot("walkthrough");
    await press("guideNext");
    await see("#walkthrough", "2 / 5");
    await see("#detail", "Setup adds $140");
    await press("guideNext");
    await p.waitForSelector("#step");
    assert.equal(await p.locator("dialog .alternative").count(), 4);
    await see("dialog", "$54.28");
    await see("dialog", "Add Daily digest");
    const extra = p.locator(".alternative").filter({has: p.locator("#step")});
    await extra.locator("summary").click();
    for (const detail of ["ops-growth", "skip 1,200 duplicates", "2,000 protected", "1,000 protected"])
      assert((await extra.innerText()).includes(detail), detail);
    // Hold the selected plan's receipt lookup. A fast Enter must never land
    // on the old step, which is replaced when that lookup finishes.
    let release, held = false;
    const pending = new Promise((resolve) => { release = resolve; });
    await p.route("**/opportunities", async (route) => {
      if (route.request().postDataJSON()?.op === "bundle-state") {
        held = true;
        await pending;
      }
      await route.fallback();
    }, { times: 1 });
    await press("step");
    await see("main", "$7,164");
    try {
      assert.equal(await p.locator("#guideNext").count(), 0, "stale walkthrough control");
    } finally {
      release();
    }
    await see("#walkthrough", "3 / 5");
    assert(held, "exercised the pending receipt lookup");
    await see("main", "$93");
    await p.locator("dialog").waitFor({ state: "hidden" });
    await press("guideNext");
    await see("#walkthrough", "4 / 5");
    await press("planPreview");
    await see("dialog", "$776 net reduction");
    await see("dialog", "No provider settings");
    await press("planApprove");
    await see("#bundle", "Simulation approved");
    await see("#bundle", "No live traffic changed");
    const [file] = await Promise.all([
      p.waitForEvent("download"),
      press("exportPlan"),
    ]);
    const rec = JSON.parse(fs.readFileSync(await file.path(), "utf8"));
    assert.equal(rec.spec.strategy, "step");
    assert.equal(rec.spec.plan.fee, 140000000);
    assert.equal(rec.spec.plan.bill, 7164000000);
    assert.equal(rec.rules.length, 3);
    await shot("approved");
    await press("planRollback");
    await see("#bundle", "Plan rolled back");
    await press("guideNext");
    await see("#walkthrough", "5 / 5");
    await see("#billResult", "July 2025");
    await see("#billResult", "$776 over plan");
    await p.selectOption("#billScenario", "disputed");
    await see("#billResult", "Comparison withheld");
    await shot("disputed");
    await p.selectOption("#billScenario", "demand");
    await see("#billResult .outcomeComparison", "Requests changed");
    await press("guideNext");
    assert(!(await p.isVisible("#walkthrough")));
    await p.click('a[href="#opportunities"]');
    await see("main", "$7,164");
    await press("startGuide");
    await p.click("#walkthrough summary");
    await press("restartGuide");
    await see("#walkthrough", "1 / 5");
    await p.click("#walkthrough summary");
    await press("resetGuide");
    await see(".estimate", "$7,288");
    await press("guideExit");
    await p.waitForSelector("#planLog");
    await p.click('nav a[href="#usage"]');
    await p.fill("#search", "triage");
    await p.click("[data-drill]");
    await p.click('dialog a[href*="row="]');
    await p.waitForSelector("#detail");
    await see("main", "Return to Explore");
    await see('[data-row="extract"]', "Plan · $160");
    await p.goBack();
    await p.waitForSelector("#search");
    assert.equal(await p.inputValue("#search"), "triage");
    await p.goForward();
    await p.waitForSelector("#detail");
    await p.click('nav a[href="#opportunities"]');
    await p.setViewportSize({ width: 390, height: 844 });
    // An internally scrollable table can pass a page-width assertion while
    // a sticky description hides every dollar. Hit-test each visible result.
    const readable = async (scope) => {
      const table = p.locator(scope + " .scroll table").first();
      assert.equal(await table.locator("tbody tr").count(), 4);
      assert(
        await table.evaluate(
          (el) =>
            el.parentElement.scrollWidth <= el.parentElement.clientWidth + 1,
        ),
      );
      for (const cell of await table
        .locator("tbody td:not(:first-child)")
        .all()) {
        assert(
          await cell.evaluate((el) => {
            el.scrollIntoView({ block: "center" });
            const r = el.getBoundingClientRect();
            // A visible cell can still strand the last digit on another line.
            const amount = el.firstChild;
            const range = document.createRange();
            range.setStart(amount, 0);
            range.setEnd(amount, amount.textContent.split(" ")[0].length);
            if (range.getClientRects().length !== 1) return false;
            const front = document.elementFromPoint(
              r.right - 6,
              r.top + r.height / 2,
            );
            return (
              r.width > 0 &&
              r.left >= 0 &&
              r.right <= innerWidth &&
              el.contains(front)
            );
          }),
          "Exposed value: " + (await cell.innerText()),
        );
      }
    };
    for (const width of [320, 390, 768, 1024, 1440]) {
      await p.setViewportSize({ width, height: 844 });
      await p.tap(".calculation summary");
      await readable(".calculation");
      const math = p.locator(".rolloutMath");
      assert.equal(await math.locator("tbody tr").count(), 9);
      assert.deepEqual(await math.locator("tbody tr").last().locator("td").allTextContents(), ["$160", "$115"]);
      assert(await math.evaluate((t) => t.scrollWidth <= t.parentElement.clientWidth + 1));
      const bills = await math.locator("tbody tr").nth(4).locator("td").allTextContents();
      assert.deepEqual(bills, ["$7,288", "$7,481"]);
      await p.tap(".calculation summary");
      await p.tap("#stress");
      const first = p.locator(".alternative").first();
      await first.locator("summary").tap();
      await readable(".alternative");
      await see(".alternative:first-child table", "$459");
      await see(".alternative:first-child table", "$181 over target");
      if (width <= 390) {
        assert((await p.locator("#close").boundingBox()).y >= 0);
        await first
          .locator("table")
          .evaluate((el) => el.scrollIntoView({ block: "center" }));
        await p.screenshot({ path: out + "/expanded-risk-" + width + ".png" });
      }
      await p.tap("#close");
    }
    await p.setViewportSize({ width: 390, height: 844 });
    await p.tap("#editGoal");
    await p.fill("#budget", "7940");
    await p.tap("#applyGoal");
    await see("main", "No changes needed");
    await see(".mast", "$640 over budget");
    await see(".estimate", "Matches the $7,940");
    await p.tap("#editGoal");
    await p.fill("#reserve", "8000");
    await p.tap("#applyGoal");
    await see("main", "Reserve exceeds");
    await see("main", "No eligible plan");
    await p.tap("#editGoal");
    await p.tap("#resetGoal");
    await see("main", "$7,288");
    await p.tap("#startGuide");
    await p.tap("#guideExit");
    assert(!(await p.isVisible("#walkthrough")));
    await p.setViewportSize({ width: 1440, height: 960 });
    await p.evaluate(() => {
      document.documentElement.style.zoom = "2";
    });
    await p.click("#stress");
    assert(await p.isVisible("#step"));
    assert(
      await p.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth + 1,
      ),
    );
    await p.keyboard.press("Escape");
    assert.deepEqual(errors, []);
    console.log(
      "PASS · keyboard, guide, selected scope, approvals, rollbacks, invoice, history, touch, 2× CSS zoom and exact targets",
    );
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
