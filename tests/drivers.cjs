// The bill leader, movement leader and supported action are distinct questions.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const base = "http://127.0.0.1:" + (process.env.DEMO_PORT || 8765);
const example = name => fs.readFileSync(`examples/periods/${name}.csv`, "utf8");
const header = "date,provider,amount,currency\n";

(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROMIUM });
  try {
    const p = await browser.newPage({ viewport: { width: 390, height: 844 } });
    p.setDefaultTimeout(5000);
    const errors = [];
    p.on("pageerror", e => errors.push(e.message));
    await p.addInitScript(() => {
      window.notes = [];
      Object.defineProperty(navigator, "clipboard", { value: {
        async writeText(text) { window.notes.push(text); },
      } });
    });
    const load = (id, raw) => p.setInputFiles(id, {
      name: "private.csv", mimeType: "text/csv", buffer: Buffer.from(raw),
    });
    async function open(raw) {
      await p.goto(base + "/workspace");
      await load("#file", raw);
      await p.click("#openAnalysis");
      await p.waitForSelector("#change");
    }
    async function pair(raw) {
      await load("#refFile", raw);
      await p.check("#sameScope");
      await p.click("#agree");
      await p.waitForSelector("#dropRef");
    }
    async function budget(value) {
      await p.click("#compareBudget");
      await p.fill("#limit", value);
      await p.press("#limit", "Enter");
      await p.waitForSelector("#compareBudget");
    }
    const text = (selector = "main") => p.innerText(selector);
    await open(example("current"));
    assert.match(await text(), /North led South by \$3\.90/);
    assert.match(await text("#inspect"), /South.*Feb 3/);
    await pair(example("earlier"));
    assert.match(await text("h1"), /up \$80/);
    assert.match(await text(), /North cost the most/);
    assert.match(await text(), /South rose \$100.*fell \$20/);
    await p.click("#inspect");
    assert.match(await text("#dates0"), /Jan 27.*\$100.*Feb 3.*\$189\.75.*\+\$89\.75.*\+\$10\.25/s);
    await p.keyboard.press("Escape");
    assert.equal(await p.evaluate(() => document.activeElement.id), "inspect");
    await p.click("#showMath");
    assert.match(await text("#proof"), /\$522 \+ \$100 − \$20 = \$602/);
    assert.match(await text("#proof"), /15\.3% above the earlier total/);
    await p.click("#provider0");
    const detail = await text("#dates0");
    for (const [limit, verdict] of [["580", "$22 over"], ["625", "$23 under"], ["602", "On budget"]]) {
      await budget(limit);
      assert.ok((await text(".lead")).includes(verdict));
      assert.equal(await text("#dates0"), detail);
      assert.match(await text("#proof"), /Net change \+\$80/);
    }
    await p.click("#change");
    await load("#file", example("current").replace("USD", "GBP"));
    await p.waitForSelector("#hint:visible");
    await p.click("#resume");
    assert.equal(await text("#dates0"), detail);
    assert.match(await text("#proof"), /Net change \+\$80/);
    console.log("PASS · one-step matched evidence, signed offsets and reversible budget edits");

    await p.click("#ownerNote summary");
    await p.waitForFunction(() => document.querySelector("#noteText").value);
    const note = await p.inputValue("#noteText");
    assert.doesNotMatch(note, /North|Harbor|South|private/);
    assert.match(note, /2026-02-03.*189\.75.*100.*2026-01-27/);
    await p.check("#includeAlias");
    assert.match(await p.inputValue("#noteText"), /South/);
    assert.deepEqual(await p.evaluate(() => notes), []);
    await p.uncheck("#includeAlias");
    await p.click("#copyNote");
    assert.deepEqual(await p.evaluate(() => notes), [note]);
    await p.click("#dropRef");
    assert.equal(await p.inputValue("#noteText"), "");
    await p.evaluate(() => { navigator.clipboard.writeText = async () => { throw Error(); }; });
    await p.click("#ownerNote summary");
    await p.click("#copyNote");
    assert.match(await text("#copyStatus"), /Select Copy/);
    assert.equal(await p.evaluate(() => document.activeElement.id), "noteText");
    await open(example("incomplete"));
    await budget("400");
    assert.match(await text(), /33\.75 below.*unknown/);
    assert.equal(await p.locator("#pickRef").count(), 0);
    await p.click("#ownerNote summary");
    await p.waitForFunction(() => document.querySelector("#noteText").value.includes("Incomplete"));
    assert.match(await p.inputValue("#noteText"), /Feb 10.*12.*unknown/);
    console.log("PASS · preview-only notes, optional names, denied clipboard and incomplete periods");

    const bill = (date, a, b) => header + `${date},East,${a},USD\n${date},West,${b},USD`;
    const many = header + Array.from({ length: 8 }, (_, i) =>
      `2025-02-03,Vendor${i},${i + 1},USD`).join("\n");
    await p.goto(base + "/workspace");
    await load("#file", many);
    await p.click("#more");
    await p.click("#provider5");
    await budget("20");
    assert.ok(await p.isVisible("#dates5"));
    await p.click("#openAnalysis");
    assert.ok(await p.isVisible("#dates5"));
    await p.click("#change");
    await p.click("#resume");
    assert.ok(await p.isVisible("#dates5"));
    await p.click("#more");
    await budget("19");
    assert.ok(await p.isHidden("#remaining"));
    await open(bill("2025-01-08", "10431.44", 5000));
    await pair(bill("2025-01-01", "9862.76", 4900));
    for (const width of [320, 360, 851, 1440]) {
      await p.setViewportSize({ width, height: 840 });
      const splits = await p.locator(".ledger .columns > span:not(:first-child)").evaluateAll(cells =>
        cells.filter(cell => {
          const value = cell.lastChild;
          if (value.nodeType !== Node.TEXT_NODE) return false;
          const range = document.createRange();
          range.selectNodeContents(value);
          return range.getClientRects().length > 1;
        }).map(cell => cell.textContent));
      assert.deepEqual(splits, [], "Split money at " + width);
    }
    console.log("PASS · expanded long tails and legible amounts at narrow layout thresholds");
    for (const [a, b, total, movement] of [
      [10, 30, "unchanged", /East rose \$10.*West fell \$10/],
      [10, 40, "down $10", /West fell \$20.*East rose \$10/],
      [20, 20, "unchanged", /did not change/],
    ]) {
      await open(bill("2025-01-08", 20, 20));
      await pair(bill("2025-01-01", a, b));
      assert.ok((await text("h1")).includes(total));
      assert.match(await text(), /tie at \$20/);
      assert.match(await text(), movement);
    }
    await open(bill("2025-01-08", "20.000000000001", 20));
    await pair(bill("2025-01-01", 20, 20));
    assert.match(await text(), /up \$0\.000000000001/);
    await open(bill("2025-01-08", 0, 0));
    await budget("0");
    assert.doesNotMatch(await text(), /NaN|Infinity|%/);
    await open("date,credits\n2025-01-01,4.5\n2025-01-02,4.5");
    assert.match(await text(), /2 days tied at 4\.50 credits.*Jan 1/);
    assert.doesNotMatch(await text(), /USD|\$/);
    assert.deepEqual(errors, []);
    console.log("PASS · offsetting movements, declining bills, ties, fine precision and usage peaks");
  } finally {
    await browser.close();
  }
})().catch(e => { console.error(e); process.exitCode = 1; });
