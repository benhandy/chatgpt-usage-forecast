// Real browser, synthetic files, disposable loopback server only.
const assert = require("node:assert/strict");
const { chromium } = require("playwright");
const host = "http://127.0.0.1:" + (process.env.DEMO_PORT || 8765);
const csv = text => ({name:"hidden-marker.csv", mimeType:"text/csv", buffer:Buffer.from(text)});
const choices = csv("Line ID,Amount A,Amount B,Currency\nhidden-marker,28.145,28.145,KWD\nS2,17.099,19.098,KWD");
const dispute = csv("Line ID,Type,Amount,Currency\nS1,Service,45.00,USD\n,Total,45.01,USD");

(async () => {
  const browser = await chromium.launch({executablePath:process.env.CHROMIUM});
  try {
    const page = await browser.newPage({hasTouch:true, reducedMotion:"reduce", viewport:{width:320,height:640}});
    const errors = [];
    page.on("pageerror", error => errors.push(error.message));
    page.setDefaultTimeout(6000);
    await page.route("**/*", route => route.request().url().startsWith(host + "/") ? route.continue() : route.abort());
    const text = selector => page.innerText(selector);
    const seen = selector => page.waitForSelector(selector);
    await page.goto(host + "/workspace");
    await page.setInputFiles("#file", choices);
    await seen("#fileQuestion:focus");
    assert.match(await text("#answer0"), /Row 3 · 17\.099.*KWD 45\.244 or KWD 45,244/s);
    assert.match(await text("#answer1"), /Row 3 · 19\.098.*KWD 47\.243 or KWD 47,243/s);
    assert(await page.isHidden("#openBatch"));
    await page.keyboard.press("Tab");
    await seen("#answer0:focus");
    await page.keyboard.press("Enter");
    await seen("#undo0");
    assert.match(await text("#fileQuestion"), /28\.145/);
    assert.match(await text("#answer0"), /28 dinars and 145 fils/);
    assert.match(await text("#answer1"), /28,145 dinars/);
    await page.tap("#answer1");
    await seen("#openBatch");
    assert.equal(await text("h1 .amount"), "KWD 45,244");
    await page.tap("#undo0");
    await seen("#fileQuestion:focus");
    await page.tap("#answer0");
    await seen("#openBatch");
    assert.equal(await text("h1 .amount"), "KWD 45.244");
    assert.match(await text(".fileChoice"), /Amount A.*28 dinars/s);
    assert.doesNotMatch(await page.content(), /hidden-marker/);

    // Hold a real response until the person cancels a replacement. The
    // previous preview must survive intact, including its keyboard focus.
    const preview = await text("main");
    let release;
    const pause = new Promise(resolve => { release = resolve; });
    await page.route("**/opportunities", async route => {
      const response = await route.fetch();
      await pause;
      await route.fulfill({response});
    }, {times:1});
    const replace = async () => {
      const [picker] = await Promise.all([page.waitForEvent("filechooser"), page.press("#replace0","Enter")]);
      await picker.setFiles(dispute);
    };
    await replace();
    await seen("#stopBatch:focus");
    assert(await page.isHidden("#cancelBatch"));
    await page.keyboard.press("Escape");
    await seen("#replace0:focus");
    assert.equal(await text("main"), preview);
    release();
    await replace();
    await seen(".disputed");
    assert.match(await text("h1"), /\$0\.01\s+below the printed total/);
    assert.deepEqual(await page.locator(".statement dd").allTextContents(), ["$45.01","$45"]);
    assert.equal(await text("#openBatch"), "Open for review →");
    await page.locator("#readFiles > summary").click();
    assert.doesNotMatch(await text("#readFiles"), /KWD/);
    assert.match(await text("#readFiles"), /Earlier files · excluded/);
    await page.locator("#readFiles details summary").click();
    assert.match(await text("#readFiles"), /Undid/);
    assert.deepEqual(errors, []);
    console.log("PASS · row comparison, separate format choice, correction, interrupted replacement and signed difference");
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
