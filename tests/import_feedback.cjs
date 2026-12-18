// Run against a disposable local demo. All documents and aliases are synthetic.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const base = "http://127.0.0.1:" + (process.env.DEMO_PORT || 8834);
const marker = "fictional-private-marker";
const sample = {
  schema: "spend-1",
  workspace: "Fictional-import",
  source: "example",
  revision: 1,
  recorded: "2024-12-01T00:00:00Z",
  start: "2024-11-01",
  end: "2024-12-01",
  currency: "CAD",
  rows: [
    {
      id: "one",
      account: "acct",
      provider: "Test",
      product: "Test",
      amount: "72",
    },
  ],
};

(async () => {
  const b = await chromium.launch({ executablePath: process.env.CHROMIUM });
  try {
    const p = await b.newPage({ reducedMotion: "reduce" });
    p.setDefaultTimeout(6000);
    const errors = [];
    let expire = false;
    p.on("pageerror", (e) => errors.push(e.message));
    p.on("console", (msg) => {
      if (msg.text().includes(marker)) errors.push("private console text");
    });
    await p.route("**/*", (route) => {
      const request = route.request();
      if (
        !request.url().startsWith(base + "/") ||
        request.url().includes(marker)
      ) {
        errors.push("unexpected URL");
        return route.abort();
      }
      if (
        expire &&
        request.method() === "POST" &&
        request.postDataJSON().op === "list"
      ) {
        expire = false;
        return route.fulfill({ status: 400, json: { error: marker } });
      }
      return route.continue();
    });
    if (process.env.AXE) await p.addInitScript({ path: process.env.AXE });
    const checkLayout = async (state) => {
      for (const width of [320, 390, 768, 1024, 1440, 1920]) {
        await p.setViewportSize({ width, height: 860 });
        assert(
          await p
            .locator("dialog")
            .evaluate((d) => d.scrollWidth <= d.clientWidth + 1),
          "dialog overflow " + width,
        );
        if (process.env.SHOTS && [320, 1440].includes(width))
          await p.screenshot({
            path: process.env.SHOTS + "/" + state + "-" + width + ".png",
          });
        if (process.env.AXE && [320, 1440].includes(width)) {
          const violations = await p.evaluate(async () =>
            (
              await axe.run(document, {
                runOnly: {
                  type: "tag",
                  values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"],
                },
              })
            ).violations.map((v) => [v.id, v.nodes[0].target]),
          );
          assert.deepEqual(violations, []);
        }
      }
    };
    // Keep Chromium chooser interception enabled between rapid retries.
    // Otherwise removing each one-shot listener may race the next Enter.
    p.on("filechooser", () => {});
    const choose = async (data, expected) => {
      const pick = p.locator("#pickFile:enabled");
      await pick.focus();
      const [chooser] = await Promise.all([
        p.waitForEvent("filechooser"),
        pick.press("Enter"),
      ]);
      await chooser.setFiles({
        name: marker + ".json",
        mimeType: "application/json",
        buffer: Buffer.from(data),
      });
      await p.locator("#preflight").getByText(expected).first().waitFor();
      assert.equal(await p.inputValue("#baseFile"), "");
      assert(!(await p.innerText("body")).includes(marker));
      assert(
        await p
          .locator(
            (await p.locator("#useFile").count())
              ? "#preflight h3"
              : "#pickFile",
          )
          .evaluate((el) => document.activeElement === el),
      );
    };
    await p.goto(base + "/demo");
    await p.locator("#brief:enabled").waitFor();
    const original = await p.innerText("main");
    await p.click("#import");
    await choose("", /empty/);
    await choose(Buffer.from([255]), /UTF-8/);
    await choose('{"' + marker + '":\n]', /line 2, column 1/);
    const bad = JSON.stringify({
      ...sample,
      rows: [{ ...sample.rows[0], [marker]: marker }],
    });
    await choose(bad, /Row 1.*unsupported/);
    await checkLayout("rejected");
    await p.keyboard.press("Escape");
    assert.equal(await p.innerText("main"), original);
    await p.click("#import");
    await choose(JSON.stringify(sample), /View spending analysis/);
    for (const phrase of [
      "Not supplied",
      "No statement",
      "Stale evidence",
      "Only USD",
      "Exploration only",
    ])
      await p
        .locator("#preflight")
        .getByText(phrase, { exact: false })
        .first()
        .waitFor();
    await checkLayout("preview");
    await p.locator("#preflight summary").click();
    await p.getByText("Records without an owner").waitFor();
    expire = true;
    await p.click("#useFile");
    await p.getByText(/preview may have expired/).waitFor();
    assert.equal(await p.innerText("main"), original);
    await choose(JSON.stringify(sample), /View spending analysis/);
    await p.click("#useFile");
    await p
      .locator("main")
      .getByText(/Fictional-import/)
      .first()
      .waitFor();
    const imported = await p.innerText("main");
    await p.click("#import");
    await choose(bad, /Row 1.*unsupported/);
    await p.keyboard.press("Escape");
    assert.equal(await p.innerText("main"), imported);
    await p.click("#import");
    await p.click("#original");
    await p.locator("dialog").waitFor({ state: "hidden" });
    assert.equal(await p.innerText("main"), original);
    assert.deepEqual(errors, []);
    console.log(
      "Baseline validation, stale preview, expired preview and private retry passed",
    );
  } finally {
    await b.close();
  }
})();
