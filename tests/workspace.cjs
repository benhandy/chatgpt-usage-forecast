// Synthetic imports only. Each request may lose ownership of its view while pending.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const base = "http://127.0.0.1:" + (process.env.DEMO_PORT || "8765");
const template = fs.readFileSync("web/inbox/charges.csv", "utf8");
const header = "date,provider,amount,currency\n";
const sparse = header + "2025-04-05,Ridge,440,USD\n2025-04-10,Peak,400,USD";
const tied = sparse.replace("440", "400");

(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROMIUM });
  try {
    const p = await browser.newPage({ reducedMotion: "reduce" });
    p.setDefaultTimeout(5000);
    const errors = [], comparisons = [];
    p.on("pageerror", e => errors.push(e.message));
    p.on("request", r => {
      if (new URL(r.url()).origin !== base || /Ridge|secret-file/.test(r.url())) errors.push("unexpected URL");
      if (r.url() === base + "/intake" && r.method() === "POST") {
        const data = r.postDataJSON();
        if (data.kind === "compare") comparisons.push(data);
      }
    });
    const press = id => p.press("#" + id, "Enter");
    const visible = id => p.waitForSelector("#" + id);
    const text = () => p.innerText("main");
    const choose = raw => p.setInputFiles("#file", {
      name: "secret-file.csv", buffer: Buffer.from(raw), mimeType: "text/csv",
    });
    const budget = async value => {
      await press("compareBudget");
      assert(await p.isVisible("#limit:focus"));
      await p.fill("#limit", value);
      await press("applyBudget");
      await visible("compareBudget");
    };
    const replace = async raw => {
      await press("change");
      await choose(raw);
      await visible("openAnalysis");
    };
    await p.goto(base + "/workspace");
    await choose(template);
    await visible("openAnalysis");
    assert.match(await text(), /247\.75/);
    await budget("250");
    assert.match(await text(), /2\.25/);
    assert.deepEqual(comparisons, [{ kind: "compare", total: "247.75", budget: "250" }]);
    assert(!p.url().includes("#analysis"));
    const requests = comparisons.length;
    await p.press("#showMath", "Enter");
    const proof = await p.innerText("#proof");
    for (const value of ["$152.75", "$95", "$247.75", "$250", "$2.25"]) assert(proof.includes(value));
    assert.equal(comparisons.length, requests);
    await press("openAnalysis");
    await visible("change");
    assert.match(await text(), /2\.25/);
    await budget("0");
    assert.match(await text(), /over|more/);
    await budget("247.750000000001");
    assert.match(await text(), /0\.000000000001/);
    await press("compareBudget");
    await p.fill("#limit", "bad");
    await press("applyBudget");
    await p.waitForSelector("#hint:visible");
    await press("cancelBudget");
    assert.match(await text(), /0\.000000000001/);
    await press("compareBudget");
    await press("removeBudget");
    await visible("compareBudget");
    assert.doesNotMatch(await text(), /0\.000000000001/);
    await replace(template.replace("120.50", "120.51"));
    await budget("250");
    assert.match(await text(), /2\.24/);
    await press("openAnalysis");
    assert.match(await text(), /152\.76/);
    const many = header + Array.from({ length: 7 }, (_, i) =>
      `2025-03-03,Vendor${i},${i + 1},USD`).join("\n");
    await replace(many);
    assert.doesNotMatch(await p.title(), /2025|Mar|Vendor|secret-file/);
    assert(await p.isHidden("#remaining"));
    await p.emulateMedia({ media: "print" });
    for (let i = 0; i < 7; i++) assert((await text()).includes("Vendor" + i));
    assert(await p.isVisible("#proof"));
    await p.emulateMedia({ media: "screen" });
    assert(await p.isHidden("#remaining"));
    await press("more");
    await budget("28");
    assert(await p.isVisible("#remaining"));
    await press("resume");
    await replace(sparse);
    assert.doesNotMatch(await text(), /2\.24|250/);
    await budget("900");
    assert.match(await text(), /\$60/);
    assert.match(await text(), /2 of 6/);
    assert.doesNotMatch(await p.innerText("h1"), /under|less|surplus|saved/i);
    await press("openAnalysis");
    assert.match(await text(), /2 of 6/);
    await p.click("#showMath");
    assert.match(await p.innerText("#proof"), /Dates to check.*Apr 6.*9, 2025/);
    await replace(tied);
    assert.match(await text(), /tie|each|equal/i);
    await press("resume");
    assert.match(await text(), /\$60/);
    console.log("PASS · exact optional budgets, proof, cents, ties, scope and recovery");

    // Hold a response while its panel is abandoned. Reusing an ID must not
    // transfer ownership to the next result.
    let release;
    const paused = new Promise(resolve => { release = resolve; });
    await p.route("**/intake", async route => { await paused; await route.continue(); }, { times: 1 });
    await press("compareBudget");
    await p.fill("#limit", "1800");
    const [pending] = await Promise.all([p.waitForRequest("**/intake"), press("applyBudget")]);
    await p.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
    assert(await p.isVisible("#cancelBudget:focus"));
    await p.keyboard.press("Escape");
    assert(await p.isVisible("#compareBudget:focus"));
    await replace(template);
    await press("openAnalysis");
    release();
    await (await pending.response()).finished();
    await p.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
    assert.match(await text(), /247\.75/);
    assert.doesNotMatch(await text(), /960|1,800|Ridge/);
    await press("change");
    await choose(sparse.replace("400,USD", "400,CAD"));
    await p.waitForSelector("#hint:focus");
    assert.match(await p.innerText("#hint"), /Row 2 .*line 3 including the header/);
    await p.keyboard.press("Tab");
    assert(await p.isVisible("#choose:focus"));
    await press("resume");
    assert.match(await text(), /247\.75/);
    await replace("date,credits\n2025-01-01,1.5");
    assert.equal(await p.locator("#compareBudget").count(), 0);
    await press("openAnalysis");
    assert.equal(await p.locator("#compareBudget").count(), 0);
    assert.deepEqual(await p.context().storageState({indexedDB:true}), {cookies:[],origins:[]});
    await p.clock.install();
    await p.goto(base + "/workspace");
    await choose(template);
    await press("openAnalysis");
    await p.clock.fastForward(3500_000);
    await budget("200");
    await p.clock.fastForward(101_000);
    await visible("manual");
    assert.doesNotMatch(await text(), /247.75|47.75/);
    await press("manual");
    for (const [name,value] of Object.entries({
      start:"2025-02-01", end:"2025-02-02", currency:"USD", total:"123456789012345.1234567890123",
    })) await p.fill("#totals [name=" + name + "]", value);
    await press("check");
    await p.waitForSelector("#hint:visible");
    assert.match(await text(), /decimal/);
    assert.equal(await p.inputValue("[name=total]"), "123456789012345.1234567890123");
    assert.deepEqual(errors, []);
    console.log("PASS · abandoned comparison, safe retry focus and credit boundaries");
  } finally {
    await browser.close();
  }
})().catch(e => { console.error(e); process.exitCode = 1; });
