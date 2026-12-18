const { chromium } = require("playwright"),
  assert = require("node:assert/strict"),
  fs = require("node:fs"),
  { execFileSync } = require("node:child_process");
(async () => {
  const out = process.env.SHOTS,
    base = "http://127.0.0.1:" + (process.env.DEMO_PORT || 8791),
    url = base + "/demo";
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
                values: [
                  "wcag2a",
                  "wcag2aa",
                  "wcag21a",
                  "wcag21aa",
                  "wcag22aa",
                ],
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
    const click = (name) =>
      p.getByRole("button", { name, exact: true }).click();
    const see = (text) => p.getByText(text, { exact: false }).first().waitFor();
    const snap = async (name) => {
      const [file] = await Promise.all([
        p.waitForEvent("download"),
        click(name),
      ]);
      return fs.readFileSync(await file.path(), "utf8");
    };
    await p.goto(url);
    await p.click("#stress");
    await p.click("#largest");
    await p.click('a[href*="row=triage"]');
    await see("Support triage");
    await view("opportunities");
    await p.focus("#preview");
    await p.keyboard.press("Enter");
    await see("$608 service");
    await view("preview");
    await click("Cancel");
    await click("Preview impact");
    await click("Approve simulation");
    await see("8,000 would route");
    const receipt = JSON.parse(await snap("Export rule"));
    assert.equal(receipt.replay.net, 492000000);
    assert.equal(receipt.replay.protected, 2000);
    await view("receipt");
    await click("Pause rule");
    await see("paused");
    await click("Audit trail");
    await p.keyboard.press("Escape");
    await click("Roll back");
    await click("View evidence");
    await see("10,000 / 10,000");
    await view("evidence");
    await p.click("#close");
    await p.click('[data-row="research"]');
    await see("Setup adds $140");
    assert.equal(await p.locator("#preview").count(), 0);
    await view("allowance");
    await p.click('[data-row="contract"]');
    await see("Critical failure");
    await p.click('[data-row="workspace"]');
    await see("Admin Console");
    await p.click('[data-row="shared"]');
    await see("Organization settings");
    await p.click('[data-row="extract"]');
    await click("Preview impact");
    await see("1,500 would skip");
    await p.keyboard.press("Escape");
    await p.click('[data-row="digest"]');
    await see("1,200 calls marked as duplicates");
    await click("Brief & export ↗");
    await view("finance");
    const evidence = JSON.parse(await snap("Evidence JSON"));
    const cli = JSON.parse(execFileSync("python3", ["-m", "opportunities"]));
    assert.deepEqual(evidence.view, cli);
    assert.ok(!evidence.view.rows.some((r) => "actor" in r));
    const csv = await snap("Save CSV");
    assert.equal(csv.split("\r\n").length, 8);
    assert.ok(csv.includes('"492000000"'));
    await p.evaluate(() => {
      window.print = () => (window.printed = true);
    });
    await click("Print / PDF");
    assert.ok(await p.evaluate(() => window.printed));
    await p.pdf({
      path: out + "/executive.pdf",
      format: "Letter",
      margin: { top: "16mm", bottom: "16mm", left: "16mm", right: "16mm" },
    });
    execFileSync(process.env.PDF_PYTHON || "python3", [
      "-c",
      `from pypdf import PdfReader
import sys
p=PdfReader(sys.argv[1]).pages
assert len(p)==1,len(p)
t=p[0].extract_text()
for item in ('$861','$7,940','$7,300','$7,079','$492','310','setup','realized'):
    assert item in t,(item,t[:450])`,
      out + "/executive.pdf",
    ]);
    await p.click("#close");

    const nav = async (name) =>
      p.getByRole("link", { name, exact: true }).click();
    await nav("Explore");
    await view("usage");
    assert.match(
      await p.locator("#results tbody tr").first().innerText(),
      /Research synthesis/,
    );
    await p.selectOption("#ranking", { label: "Native usage" });
    await view("native");
    await p.selectOption("#ranking", { label: "Spend" });
    await click("Show account aliases");
    await see("p-72");
    await view("actors");
    await click("Brief & export ↗");
    assert.ok(!(await snap("Evidence JSON")).includes("p-72"));
    await p.keyboard.press("Escape");
    await click("Hide account aliases");
    assert.ok(!(await p.innerText("#results")).includes("p-72"));
    await p.click("#filters");
    for (const [field, value] of Object.entries({
      provider: "OpenAI",
      product: "API",
      team: "Research",
      actor_type: "person",
      model: "Atlas v4",
      workflow: "Research synthesis",
      unit: "tokens",
      group: "Team",
    })) {
      await p.selectOption("#" + field, { label: value });
    }
    assert.equal(await p.locator("#results tbody tr").count(), 1);
    await p.click("[data-drill]");
    await see("65,000");
    await p.keyboard.press("Escape");
    await p.fill("#from", "2025-06-15");
    await p.fill("#until", "2025-06-18");
    await see("No complete records");
    await click("Reset filters");
    await p.selectOption("#ranking", { label: "Native usage" });
    await p.selectOption("#group", { label: "Model" });
    await p.getByRole("button", { name: "3 records" }).click();
    await p.click('[data-index="0"]');
    await see("Workflow evidence");
    await p.keyboard.press("Escape");
    await nav("Reviews");
    await click("Start review");
    await view("owners");
    await click("Resolve review");
    await click("Reopen review");
    await p.selectOption("#ownerRow", "1");
    await see("ops-finance");
    await click("View evidence");
    await p.keyboard.press("Escape");
    await nav("View workflow →");
    await p.waitForSelector("#preview");
    await nav("Owner review →");
    await p.goBack();
    await p.waitForSelector("#preview");
    await nav("Risk study");
    await see("$12,019.70");
    await view("risk");
    const report = JSON.parse(await snap("Export study JSON"));
    assert.equal(report.seeds.length, 20);
    const testCase = async (seed, month) => {
      const row = JSON.parse(await snap("Export case JSON")).row;
      assert.equal(row.seed, seed);
      assert.equal(row.month, month);
    };
    await testCase(73102, 9);
    await click("Largest gain");
    await testCase(814512, 10);
    await click("Largest loss");
    await testCase(814520, 3);
    await p.selectOption("#risk-policy", "Incumbent");
    await view("loss");
    await p.selectOption("#risk-company", "0");
    await p.selectOption("#risk-month", "1");
    await p.selectOption("#risk-seed", "814501");
    await testCase(814501, 1);
    await click("Fieldwork miss");
    await testCase(73102, 9);
    for (const s of await p.locator("summary").all()) await s.click();
    await view("diagnostic");
    await nav("Overview");
    await nav("All workflow decisions →");
    await p.waitForSelector("#preview");
    await p.route("**/opportunities", (route) =>
      route.fulfill({ status: 400, json: {} }),
    );
    await click("Preview impact");
    await see("Evidence unavailable");
    await p.reload();
    await see("Cannot load");
    await view("unavailable");
    await p.unroute("**/opportunities");
    await nav("reload the inbox");
    await p.waitForSelector("#planPreview");
    // Inject a hostile display value after input validation to check export defense
    // in depth, plus a known model named exactly like an unidentified row ID.
    const sample = {
      ...cli,
      simulated: false,
      rows: Array.from({ length: 105 }, (_, i) => ({
        ...cli.rows[0],
        id: i === 0 ? "Atlas" : "r" + i,
        model: i === 0 ? null : "Atlas",
        reasons: i === 0 ? ["=SUM(1,1)"] : [],
        workflow: i === 0 ? "=PRIVATE(1,1)" : "Example " + i,
        team: "Support",
        unit: "Tokens",
      })),
    };
    await p.route("**/opportunities", (route) => {
      const op = route.request().postDataJSON().op;
      if (op === "list") return route.fulfill({ json: sample });
      if (op === "advice") return route.fulfill({json:{decisions:[], limited:true}});
      if (op === "state")
        return route.fulfill({
          json: { receipt: null, status: "none", history: [], version: 0 },
        });
      if (op === "archive") return route.fulfill({ json: { saved: null } });
      if (op === "overview")
        return route.fulfill({
          json: {
            plans: { fewest: null },
            status: "limited",
            initial: { status: "none", conflicts: [], history: [] },
          },
        });
      if (op === "show" || op === "choice")
        return route.fulfill({
          json: {
            status: "quiet",
            owner: "Test",
            signals: [],
            message: "Local",
            metrics: {},
          },
        });
      return route.abort();
    });
    await p.reload();
    await see("Search limit reached");
    assert.equal(await p.locator("#planPreview, #startGuide").count(), 0);
    await click("Brief & export ↗");
    const safe = await snap("Save CSV");
    assert.ok(safe.includes("'=SUM(1,1)"));
    assert.ok(!safe.includes("=PRIVATE(1,1)"));
    await p.keyboard.press("Escape");
    await nav("All workflow decisions →");
    await p.getByRole("link", { name: "Next", exact: true }).click();
    await p.getByRole("link", { name: "Previous", exact: true }).click();
    await nav("Explore");
    await click("Next");
    await see("Showing 26–50 of 105 groups");
    assert.equal(
      await p.evaluate(() => document.activeElement.id),
      "rankSummary",
    );
    assert((await p.locator("#rankSummary").boundingBox()).y < 100);
    await click("Previous");
    await see("Showing 1–25 of 105 groups");
    await p.selectOption("#group", { label: "Team" });
    await p.selectOption("#ranking", { label: "Native usage" });
    assert.equal(await p.locator("#results tbody tr").count(), 2);
    await p.getByRole("button", { name: /104 records/ }).click();
    await click("Next");
    assert.equal(
      await p.evaluate(() => document.activeElement.dataset.index),
      "25",
    );
    await click("Previous");
    assert.equal(
      await p.evaluate(() => document.activeElement.dataset.index),
      "0",
    );
    await p.keyboard.press("Escape");
    await p.getByRole("button", { name: /View evidence/ }).click();
    await nav("Inspect decision →");
    await p.waitForSelector('[data-row="Atlas"][aria-pressed="true"]');
    assert.ok(!p.url().includes("Atlas"));
    await nav("Reviews");
    await p.fill("#lookup", "r104");
    await p.selectOption("#ownerRow", "104");
    await p.waitForURL(/#owners[?]row=.+-104$/);
    assert.ok(!p.url().includes("r104"));
    await p.unroute("**/opportunities");
    console.log("WCAG issues", JSON.stringify(checks).slice(0, 1200));
    assert.deepEqual(errors, []);
    assert.equal(checks.length, 0);
    console.log(
      "PASS · offline inbox, blocked plans, receipt, owner, risk, pseudonyms, finance, keyboard, PDF, responsive, accessibility",
    );
  } finally {
    await b.close();
  }
})().catch((e) => {
  console.error(String(e).slice(0, 640), e.stack.split("\n").slice(-3));
  process.exitCode = 1;
});
