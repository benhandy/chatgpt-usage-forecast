// Synthetic files only. A second charge file must never take ownership of the bill.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const base = "http://127.0.0.1:" + (process.env.DEMO_PORT || 8765);
const header = "date,provider,amount,currency\n";
const current = header + "2025-05-08,Pine,31,USD\n2025-05-09,Elm,12,USD";
const earlier = header + "2025-05-01,Pine,10,USD\n2025-05-02,Ash,5,USD";
const mapped = "provider,date,currency,fee\nPine,2025-05-01,USD,10\nAsh,2025-05-02,USD,5";
const credits = "date,credits\n2025-05-01,18";
const sparse = earlier.replace("05-02", "05-03");

(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROMIUM });
  try {
    const p = await browser.newPage({ reducedMotion: "reduce" });
    p.setDefaultTimeout(5000);
    const errors = [], posts = [], imports = [];
    p.on("pageerror", e => errors.push(e.message));
    p.on("request", r => {
      const url = new URL(r.url());
      if (url.origin !== base || url.search || /Pine|Ash/.test(r.url()) ||
          /private-source/.test(r.url() + r.postData())) errors.push(r.url());
      if (r.method() === "GET") return;
      if (r.method() !== "POST" || url.pathname !== "/intake") errors.push(r.url());
      else posts.push(r.postDataJSON());
    });
    const press = id => p.press("#" + id, "Enter");
    const visible = id => p.waitForSelector("#" + id);
    const main = () => p.innerText("main");
    const choose = (raw, id = "refFile") => {
      imports.push({ kind: "csv", raw, details: true });
      return p.setInputFiles("#" + id, {
        name: "private-source-" + id + ".csv", mimeType: "text/csv", buffer: Buffer.from(raw),
      });
    };
    const open = async raw => {
      if (raw) await choose(raw, "file");
      await visible("openAnalysis");
      assert.equal(await p.locator("#pickRef").count(), 0);
      await press("openAnalysis");
      await visible("change");
    };
    let confirmations = 0;
    const agree = async () => {
      await visible("sameScope");
      assert(!await p.isChecked("#sameScope"));
      await p.check("#sameScope");
      confirmations++;
      await press("agree");
    };
    const budget = async (amount, release) => {
      await press("compareBudget");
      assert(await p.isHidden("#pickRef"));
      await p.fill("#limit", amount);
      if (release) await release();
      assert.equal(await p.inputValue("#limit"), amount);
      await press("applyBudget");
      await visible("compareBudget");
    };

    await p.clock.install();
    await p.goto(base + "/workspace");
    await open(current);
    await budget("50");
    const original = await main();
    await choose(mapped);
    await visible("refColumns");
    assert.equal(await p.inputValue("#refColumns [name=provider]"), "0");
    await p.selectOption("#refColumns [name=amount]", "3");
    imports.push({ ...imports.at(-1), mapping: { date: "1", provider: "0", amount: "3", currency: "2" } });
    await p.click("#refColumns button");
    await visible("sameScope");
    assert(await p.isDisabled("#compareBudget"));
    await press("agree");
    assert(await p.isVisible("#sameScope:invalid"));
    assert(!posts.some(r => r.kind === "period"));
    await agree();
    await visible("dropRef");
    const comparison = await main();

    for (const [raw, message, confirm] of [
      [credits, /credits/i],
      [sparse, /missing days/i],
      [earlier.replace("2025", "2999"), /completed days/i],
      [earlier.replace("USD", "EUR"), /different currencies/i],
      [earlier.replaceAll("USD", "EUR"), /same currency/i, true],
      [current, /overlap/i, true],
      [earlier.split("\n").slice(0, 2).join("\n"), /same number/i, true],
    ]) {
      await choose(raw);
      if (confirm) await agree();
      await visible("refError");
      assert.match(await p.innerText("#refError"), message);
      await press("cancelRef");
      assert.equal(await main(), comparison);
    }
    await p.setInputFiles("#refFile", {
      name: "private-source.json", mimeType: "application/json", buffer: Buffer.from("{}"),
    });
    await visible("refError");
    assert.match(await p.innerText("#refError"), /charge CSV/i);
    await choose(earlier.replace("10", "17"));
    await visible("sameScope");
    await p.keyboard.press("Escape");
    assert.equal(await main(), comparison);
    await press("dropRef");
    assert.equal(await main(), original);
    console.log("PASS · mapping, explicit scope, incompatible periods, recovery and removal");

    // Deliver a real response after its editor has been canceled or replaced.
    async function delayedPeriod() {
      await choose(earlier);
      await visible("sameScope");
      let release;
      const hold = new Promise(resolve => { release = resolve; });
      await p.route("**/intake", async route => { await hold; await route.continue(); }, { times: 1 });
      const [pending] = await Promise.all([p.waitForRequest("**/intake"), agree()]);
      assert.equal(pending.postDataJSON().kind, "period");
      return async () => {
        release();
        const reply = await pending.response();
        assert.ok((await reply.json()).rows);
        await p.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
      };
    }
    const canceled = await delayedPeriod();
    await press("cancelRef");
    await budget("60", canceled);
    assert.equal(await p.locator("#dropRef").count(), 0);

    const stale = await delayedPeriod();
    await press("change");
    await open(current.replace("31", "33"));
    const replacement = await main();
    await stale();
    assert.equal(await main(), replacement);
    assert.equal(await p.locator("#dropRef").count(), 0);

    await p.clock.fastForward(3500_000);
    await choose(earlier);
    await agree();
    await visible("dropRef");
    const expired = await delayedPeriod();
    await p.clock.fastForward(101_000);
    await visible("manual");
    await expired();
    assert.doesNotMatch(await main(), /Pine|Ash|Elm/);
    assert.equal(await p.locator("#resume, #dropRef").count(), 0);
    for (const raw of [sparse, credits]) {
      await open(raw);
      assert.equal(await p.locator("#pickRef").count(), 0);
      await press("change");
    }
    await press("manual");
    const figures = { start: "2025-05-08", end: "2025-05-09", currency: "USD", total: "43" };
    for (const [field, value] of Object.entries(figures)) await p.fill(`#totals [name=${field}]`, value);
    await press("check");
    await open();
    assert.equal(await p.locator("#pickRef").count(), 0);

    assert.deepEqual(posts.filter(r => r.kind === "csv"), imports);
    assert.deepEqual(posts.filter(r => r.kind !== "csv" && r.kind !== "period"), [
      { kind: "compare", total: "43", budget: "50" },
      { kind: "compare", total: "43", budget: "60" },
      { kind: "manual", ...figures, budget: "", providers: [] },
    ]);
    const periods = posts.filter(r => r.kind === "period");
    assert.equal(periods.length, confirmations);
    assert.equal(periods.at(-1).current.total, "45");
    for (const r of periods) {
      assert.deepEqual(Object.keys(r).sort(), ["current", "earlier", "kind", "sameScope"]);
      assert.equal(r.sameScope, true);
      for (const summary of [r.current, r.earlier])
        assert.deepEqual(Object.keys(summary).sort(), ["currency", "days", "end", "providers", "start", "total"]);
    }
    assert.deepEqual(await p.context().storageState({ indexedDB: true }), { cookies: [], origins: [] });
    assert.deepEqual(errors, []);
    console.log("PASS · canceled and superseded replies, expiry and summary-only comparisons");
  } finally {
    await browser.close();
  }
})().catch(e => { console.error(e); process.exitCode = 1; });
