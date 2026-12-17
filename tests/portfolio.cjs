const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const { execFileSync } = require("node:child_process");
(async () => {
  const base = "http://127.0.0.1:" + (process.env.DEMO_PORT || 8834),
    url = base + "/inbox",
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
                  values: ["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"],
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
    await p.goto(url);
    await see("$7,288");
    await shot("overview");
    await click("largest");
    await see("$7,079");
    await click("downside");
    await see("$54.28");
    await click("alternative");
    await see("$7,203");
    await click("fewest");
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
    await see("Shadow active");
    await shot("receipt");
    const receipt = JSON.parse(await download("exportPlan"));
    assert.equal(
      receipt.rules.find((r) => r.id === "extract").receipt.spec.action,
      "clean",
    );
    assert.equal(receipt.spec.plan.net, 652000000);
    await click("planPause");
    await see("Shadow paused");
    await click("planRollback");
    await p.waitForSelector("#planPreview");
    assert.deepEqual(errors, []);
  } finally {
    await b.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
