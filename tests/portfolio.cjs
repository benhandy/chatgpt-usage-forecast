const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const { execFileSync } = require("node:child_process");
(async () => {
  const base = "http://127.0.0.1:" + (process.env.DEMO_PORT || 8834),
    url = base + "/demo",
    out = process.env.SHOTS;
  const b = await chromium.launch({ executablePath: process.env.CHROMIUM });
  try {
    const p = await b.newPage({
      viewport: { width: 1440, height: 960 },
      reducedMotion: "reduce",
    });
    const errors = [];
    p.on("pageerror", (e) => errors.push(e.message));
    await p.route("**/*", (r) => {
      const u = r.request().url();
      if (u.startsWith(base + "/") || /^(data|blob):/.test(u))
        return r.continue();
      errors.push(u);
      return r.abort();
    });
    if (process.env.AXE) await p.addInitScript({ path: process.env.AXE });
    p.setDefaultTimeout(6500);
    const click = (s) => p.click("#" + s);
    const see = (s) => p.getByText(s, { exact: false }).first().waitFor();
    const shot = async (name) => {
      for (const width of [1440, 1024, 768, 390, 320]) {
        await p.setViewportSize({ width, height: 960 });
        await p.waitForTimeout(40);
        assert.equal(
          await p.evaluate(
            () => document.documentElement.scrollWidth > innerWidth + 1,
          ),
          false,
          name + " overflow " + width,
        );
        if ([1440, 390, 768].includes(width))
          await p.screenshot({
            path:
              out + "/" + name + (width === 1440 ? "" : "-" + width) + ".png",
            fullPage: !(await p.isVisible("dialog")),
          });
        if (process.env.AXE && [1440, 320].includes(width)) {
          const bad = await p.evaluate(async () =>
            (
              await axe.run(document, {
                runOnly: {
                  type: "tag",
                  values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"],
                },
              })
            ).violations.map((v) => [
              v.id,
              v.nodes[0].target,
              v.nodes[0].failureSummary,
            ]),
          );
          if (bad.length) errors.push([name, width, bad]);
        }
      }
      await p.setViewportSize({ width: 1440, height: 960 });
      console.log(name, JSON.stringify(errors).slice(0, 450));
    };
    const download = async (id) => {
      const [file] = await Promise.all([p.waitForEvent("download"), click(id)]);
      return fs.readFileSync(await file.path(), "utf8");
    };
    const choose = async (id) => {
      await click("stress");
      if (!(await p.isVisible("#" + id)))
        await p
          .locator("details")
          .filter({ has: p.locator("#" + id) })
          .locator("summary")
          .click();
      await click(id);
    };
    await p.goto(url);
    await see("$7,288");
    await shot("overview");
    await choose("largest");
    await see("$7,079");
    await choose("downside");
    await see("$54.28");
    await choose("alternative");
    await see("$7,203");
    await choose("fewest");
    await see("$7,288");
    await click("editGoal");
    await p.fill("#ceiling", "119");
    await click("applyGoal");
    await see("No eligible plan");
    await click("editGoal");
    await click("resetGoal");
    await see("$7,288");
    await click("planPreview");
    await see("1,500");
    await shot("preview");
    await click("planApprove");
    await see("Simulation approved");
    await shot("receipt");
    const receipt = JSON.parse(await download("exportPlan"));
    assert.equal(
      receipt.rules.find((r) => r.id === "extract").receipt.spec.action,
      "clean",
    );
    assert.equal(receipt.spec.plan.net, 652000000);
    await click("planPause");
    await see("Simulation paused");
    await click("planRollback");
    await p.waitForSelector("#planPreview");
    await see("Plan rolled back");
    await click("planLog");
    await see("rollback");
    await click("close");
    const go = (hash) => p.click('a[href="#' + hash + '"]');
    const file = (id, buffer) =>
      p.setInputFiles("#" + id, {
        name: "case.json",
        mimeType: "application/json",
        buffer: Buffer.from(buffer),
      });
    const fixture = (name) =>
      execFileSync("python3", ["-m", "evidence.follow", name, ...(name === "baseline" ? ["--strict"] : [])]);
    // Inspect either change from the same review, without approving the plan.
    await click("planPreview");
    const triageOnly = p.locator('[data-member="triage"]');
    const extractOnly = p.locator('[data-member="extract"]');
    await triageOnly.press("Enter");
    await see("Review one change");
    assert.match(await p.innerText("dialog"), /\$7,448.*\$148 over target/);
    await see("lowest-cost option");
    await click("backToPlan");
    assert.ok(await triageOnly.evaluate((el) => el === document.activeElement));
    // A failed reprice cannot silently offer a standalone or cached approval.
    await p.route("**/opportunities", (r) => r.fulfill({ status: 400, json: {} }), { times: 1 });
    await extractOnly.press("Enter");
    await see("This review is unavailable");
    assert.equal(await p.locator("#memberApprove").count(), 0);
    await extractOnly.press("Enter");
    await see("$7,780");
    const single = await p.innerText("dialog");
    assert.match(single, /\$480 over target/);
    assert.match(single, /\$492 more than the combined plan of \$7,288/);
    assert.match(single, /\$160 after setup/);
    assert.match(single, /Separate alternative.*\$245 after \$120 setup/);
    assert.equal(await p.locator("#planApprove").count(), 0);
    await shot("single-change");
    await p.getByRole("link", { name: "Explore that alternative →" }).click();
    await click("preview");
    await see("$245 net benefit");
    await click("cancel");
    await go("opportunities");
    await click("planPreview");
    await extractOnly.click();
    await p.locator("#memberApprove").press("Enter");
    await see("0 would route · 1,500 would skip");
    const standalone = JSON.parse(await download("exportRule"));
    assert.equal(standalone.spec.action, "clean");
    assert.equal(standalone.replay.net, 160000000);
    assert.equal(standalone.portfolio, undefined);
    await p.locator('#detail a[href^="#owners"]').click();
    await see("$560");
    await p.goBack();
    // Hold the pause in flight to reproduce a slow response deterministically.
    let releasePause;
    const paused = new Promise(resolve => { releasePause = resolve; });
    const holdPause = async route => {
      if (route.request().postDataJSON()?.op === "pause") await paused;
      await route.fallback();
    };
    await p.route("**/opportunities", holdPause);
    try {
      await click("pause");
      assert(await p.locator("#pause").isDisabled());
      assert(await p.locator("#rollback").isDisabled());
    } finally {
      releasePause();
    }
    await p.locator("#detail").getByText("Simulation paused").waitFor();
    await p.unroute("**/opportunities", holdPause);
    await click("rollback");
    await see("Simulation rolled back");
    await go("opportunities");
    await p.waitForSelector("#planPreview");
    await go("owners");
    await go("archive");
    await see("Read-only");
    await see("$492 over plan");
    await click("brief");
    assert.equal(
      JSON.parse(await download("json")).selection.approval,
      receipt.digest,
    );
    await click("close");
    await go("opportunities");
    await click("editGoal");
    await p.fill("#budget", "7000");
    await click("applyGoal");
    await see("Closest achievable");
    await click("brief");
    assert.match(await download("csv"), /No fit · Closest achievable/);
    await click("close");
    await click("editGoal");
    await p.fill("#budget", "7300");
    await p.fill("#reserve", "12.0000001");
    await click("applyGoal");
    await see("six decimal places");
    await p.fill("#reserve", "12.000001");
    await shot("limits");
    await click("applyGoal");
    await see("$7,203");
    await click("brief");
    await see("Target $7,287.999999");
    const reserveCSV = (await download("csv")).split("\r\n");
    const headers = reserveCSV[0].split('","');
    const planFields = reserveCSV[1].split('","');
    assert.equal(planFields[headers.indexOf("target_micros")], "7287999999");
    assert.equal(planFields[headers.indexOf("reserve_micros")], "12000001");
    assert.equal(
      planFields[headers.indexOf("planning_budget_micros")],
      "7300000000",
    );
    await click("close");
    await click("editGoal");
    await p.check('[value="triage"]');
    await click("applyGoal");
    await see("No eligible plan");
    await click("editGoal");
    await click("resetGoal");
    await p.click('[data-proof="extract"]');
    await see("Workflow evidence");
    await p.keyboard.press("Escape");
    await click("stress");
    await see("$54.28");
    await shot("compare");
    await click("close");
    await click("planPreview");
    await click("discard");
    await p.focus("#planPreview");
    await p.keyboard.press("Enter");
    await see("Approve simulation");
    await p.focus("#planApprove");
    await p.keyboard.press("Enter");
    await see("Simulation approved");
    await choose("largest");
    await click("restorePlan");
    await see("$7,288");
    await click("planRollback");
    await see("Plan rolled back");
    await go("follow");
    await see("$492 over plan");
    await shot("invoice");
    const saved = JSON.parse(await download("billExport"));
    assert.equal(saved.comparison.variance, 652000000);
    assert.equal(saved.comparison.verifiedSavings, null);
    await click("brief");
    await shot("finance");
    const evidence = JSON.parse(await download("json"));
    assert.equal(evidence.selection.plan.bill, 7288000000);
    assert.deepEqual(evidence.follow, saved.comparison);
    assert.equal(
      evidence.selection.plan.items.find((x) => x.id === "extract").action,
      "clean",
    );
    const csv = await download("csv");
    assert.match(csv, /Invoice extraction[^\n]+?"clean"/);
    assert.ok(!csv.includes("p-72"));
    assert(
      csv.includes(
        '"demo","simulation","fictional","comparable","comparable","unverified"',
      ),
    );
    assert(csv.includes('"outside selection","comparable","unverified"'));
    await p.pdf({
      path: out + "/finance.pdf",
      format: "Letter",
      margin: { top: "12mm", bottom: "12mm", left: "16mm", right: "16mm" },
    });
    execFileSync(process.env.PDF_PYTHON || "python3", [
      "-c",
      `from pypdf import PdfReader
import sys
pages=PdfReader(sys.argv[1]).pages
assert len(pages)==1
t=pages[0].extract_text()
for word in ('$1,920','$1,268','$652','$7,288','Remove duplicates','realized'):
 assert word in t,(word,t[:320])`,
      out + "/finance.pdf",
    ]);
    await click("close");
    for (const scenario of [
      "demand",
      "disputed",
      "owner",
      "stale",
      "matched",
    ]) {
      const done = p.waitForResponse(
        (r) =>
          r.url().endsWith("/opportunities") &&
          r.request().postDataJSON().scenario === scenario,
      );
      await p.selectOption("#billScenario", scenario);
      await done;
      await p.waitForFunction(
        () => document.querySelector("#billProgress").textContent === "",
      );
      const check = JSON.parse(await download("billExport")).comparison;
      assert.equal(check.scenario, scenario);
      if (["disputed", "owner", "stale"].includes(scenario))
        assert.equal(check.variance, null);
      if (scenario === "demand") await shot("demand");
      if (scenario === "disputed") {
        await click("brief");
        const disputed = await download("csv");
        assert(disputed.includes('"withheld","withheld","unverified"'));
        assert(!disputed.includes('"comparable","unverified"'));
        await click("close");
      }
    }
    await p.locator("#billResult summary").first().click();
    await click("billReset");
    await p.click("#billUpload summary");
    await file("billFile", fixture("demo"));
    await click("billDismiss");
    await file("billFile", fixture("demo"));
    await click("billApply");
    await see("$492 over plan");
    await p.click("#billUpload summary");
    await file("billFile", '{"private":"never-print"}');
    await see("Comparison unchanged");
    await see("$492 over plan");
    assert.ok(!(await p.innerText("body")).includes("never-print"));
    await p.click("#invoiceProof > summary");
    await p.locator("#billResult a").first().click();
    await p.selectOption("#ownerRow", "1");
    await see("$560");
    await p.selectOption("#scope", { index: 1 });
    await see("$475");
    await go("follow");
    await p.click("#invoiceProof > summary");
    await p.locator('#billResult a[href*="extract"]').click();
    await see("$560");
    await p.selectOption("#scope", { index: 1 });
    await see("$475");
    await p.selectOption("#scope", { index: 0 });
    await see("$560");
    await go("usage");
    await click("filters");
    await p.selectOption("#team", "Research");
    await p.fill("#search", "research");
    await p.click('[data-clear="search"]');
    await p.click("[data-drill]");
    await p.click('dialog a[href*="row="]');
    await p.waitForSelector("#detail h2");
    await p.goBack();
    await p.waitForSelector("[data-drill]:focus");
    assert.equal(await p.inputValue("#team"), "Research");
    await click("clear");
    await click("filters");
    await click("import");
    await file("baseFile", '{"private":"never-print"}');
    await see("File rejected");
    await file("baseFile", fixture("baseline"));
    await see("View spending analysis");
    await shot("preflight");
    await click("useFile");
    await see("Local import");
    await go("usage");
    await click("actors");
    await see("Hide account aliases");
    await p.fill("#search", "Invoice extraction");
    await p.click("[data-drill]");
    await p.click('dialog a[href*="row="]');
    await p.waitForSelector('[data-row="extract"][aria-pressed="true"]');
    assert.ok(!p.url().includes("extract") && !p.url().includes("--1"));
    await p.evaluate(() => (location.hash = "opportunities?row=invalid-0"));
    await see("Workflow unavailable");
    await go("opportunities");
    await go("follow");
    await file("billFile", fixture("later"));
    await click("billApply");
    await see("$492 over plan");
    await click("import");
    await click("original");
    await see("Demo data");
    await p.reload();
    await see("$7,288");
    console.log(
      "PASS · selection, rollback, archive, infeasibility, brief, owner costs, imports and five follow-ups",
    );
    assert.deepEqual(errors, []);
  } finally {
    await b.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
