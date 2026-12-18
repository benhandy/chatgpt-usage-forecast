// Clean-start, deliberate example and file-replacement journeys on a disposable server.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const { execFileSync } = require("node:child_process");
const base = "http://127.0.0.1:" + (process.env.DEMO_PORT || 8765);
const screen = { width: 1440, height: 900 };
const sample = /Harbor|Atlas v4|Support triage|7,288|7,940|Demo data/i;
const privateData = /QuietOak|DuneCo|PineLabs|private-marker/i;

async function layout(page, state) {
  for (const [width, height] of [[320, 640], [390, 844], [768, 1024], [1280, 720], [1440, 900]]) {
    await page.setViewportSize({ width, height });
    await page.evaluate(() => document.fonts.ready);
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1),
      state + " overflows at " + width);
    if (state === "home") {
      const action = await page.locator("#intro .primary").boundingBox();
      assert(action.y >= 0 && action.y + action.height <= height, "Action below fold at " + width);
      const art = await page.locator("#art").boundingBox();
      assert(art.y + art.height / 2 < height, "Drawing below fold at " + width);
      assert((await page.locator("#example").boundingBox()).y >= height - 1);
    }
    if (process.env.SHOTS && [390, 1440].includes(width))
      await page.screenshot({ path: process.env.SHOTS + "/" + state + "-" + width + ".png" });
    if (process.env.AXE && [320, 1440].includes(width)) {
      const failures = await page.evaluate(async () =>
        (await axe.run(document, { runOnly: {
          type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"],
        }})).violations.map(v => [v.id, v.nodes[0].target, v.nodes[0].failureSummary]));
      assert.deepEqual(failures, [], state + " at " + width + " " + JSON.stringify(failures));
    }
  }
}

async function artwork(page) {
  const button = page.locator("#explore");
  const mark = page.locator("#art .emblem");
  const pressed = async value => {
    assert.equal(await button.getAttribute("aria-pressed"), String(value));
    assert.equal(await mark.evaluate(el => +getComputedStyle(el).opacity), Number(value),
      "With reduced motion the mark changes immediately");
  };
  await button.waitFor();
  await pressed(false);
  await button.press("Enter");
  await pressed(true);
  const start = await mark.boundingBox();
  await button.press("ArrowRight");
  assert((await mark.boundingBox()).x > start.x);
  await page.keyboard.press("Escape");
  await pressed(false);
  assert(await button.evaluate(el => el.matches(":focus-visible") && getComputedStyle(el).outlineStyle !== "none"));
  await button.press("Space");
  await pressed(true);
  await button.click();
  await pressed(false);
  await page.setViewportSize({ width: 390, height: 844 });
  await button.tap();
  await pressed(true);
  await button.tap();
  await pressed(false);
  await page.setViewportSize(screen);
}

async function motion(browser) {
  const p = await browser.newPage({ viewport: screen });
  await p.clock.install();
  await p.addInitScript(() => {
    window.framesDrawn = 0;
    const request = window.requestAnimationFrame;
    window.requestAnimationFrame = callback => request(t => {
      framesDrawn++;
      callback(t);
    });
  });
  await p.goto(base + "/home");
  await p.locator("#explore").waitFor();
  const opacity = () => p.locator("#art .emblem").evaluate(mark => +getComputedStyle(mark).opacity);
  assert.equal(await opacity(), 0);
  assert.equal(await p.locator("#explore").innerText(), "");
  assert.equal(await p.locator("#explore").getAttribute("aria-label"), "Explore the glass case");
  await p.hover("#explore");
  await p.mouse.move(1215, 398, { steps: 5 });
  await p.clock.runFor(1200);
  assert.equal(await opacity(), 1);
  assert.equal(await p.locator("#explore").innerText(), "", "Hover added instructions");
  const settled = await p.evaluate(() => framesDrawn);
  assert(settled > 0);
  await p.clock.runFor(500);
  assert.equal(await p.evaluate(() => framesDrawn), settled);
  await p.mouse.move(10, 10);
  await p.clock.runFor(1200);
  assert.equal(await opacity(), 0);
  const count = await p.evaluate(() => framesDrawn);
  await p.clock.runFor(500);
  assert.equal(await p.evaluate(() => framesDrawn), count, "The empty case is still animating");
  await p.close();
}

async function fallback(browser) {
  for (const javaScriptEnabled of [false, true]) {
    const p = await browser.newPage({ javaScriptEnabled, forcedColors: "active" });
    if (javaScriptEnabled)
      await p.addInitScript(() => { HTMLImageElement.prototype.decode = () => Promise.reject(new Error("Decoder unavailable")); });
    await p.goto(base + "/home");
    for (const layer of [".interior", ".glass"]) {
      assert(await p.locator("#art " + layer).isVisible());
      assert(await p.locator("#art " + layer).evaluate(img => img.naturalWidth > 0));
    }
    assert(await p.locator("#explore").isHidden());
    assert(await p.locator(".emblem").isHidden());
    assert.equal(await p.getAttribute("#intro .primary", "href"), "/workspace");
    await p.locator("#intro .primary").click();
    assert.equal(p.url(), base + "/workspace");
    await p.close();
  }
}

(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROMIUM });
  try {
    await fallback(browser);
    await motion(browser);
    const context = await browser.newContext({ viewport: screen, reducedMotion: "reduce", hasTouch: true });
    context.setDefaultTimeout(7000);
    const errors = [], requests = [];
    context.on("weberror", e => errors.push(e.error().message));
    context.on("console", msg => {
      if (privateData.test(msg.text())) errors.push("Private console output");
    });
    await context.route("**/*", route => {
      const req = route.request(), url = new URL(req.url());
      if (url.origin !== base || privateData.test(url.href) || req.postData()?.includes("private-marker.")) {
        errors.push("Unexpected URL or filename transmitted");
        return route.abort();
      }
      requests.push(req.method() + " " + url.pathname + url.search);
      return route.continue();
    });
    const neutral = () => {
      for (const request of requests.splice(0))
        assert.match(request, /^GET \/(home|workspace|inbox|mark\.svg|inter\.woff2|(home|inbox|decisions)\/[\w-]+\.(js|css|svg))$/);
    };
    const p = await context.newPage();
    if (process.env.AXE) await p.addInitScript({ path: process.env.AXE });
    // Catch even transient reads and insertions on arrival, refresh and Back.
    await context.addInitScript(() => {
      if (location.pathname !== "/home") return;
      window.exposures = [];
      for (const key of ["localStorage", "sessionStorage", "indexedDB"]) {
        const original = window[key];
        Object.defineProperty(window, key, { get() { exposures.push(key); return original; } });
      }
      new MutationObserver(changes => {
        for (const change of changes)
          for (const node of change.addedNodes)
            if (/[\d$]|Harbor|QuietOak|DuneCo|PineLabs|private-marker/i.test(node.textContent))
              exposures.push("Financial content");
      }).observe(document, { childList: true, subtree: true });
    });
    const cleanHome = async (page = p) => {
      await page.waitForSelector("#intro");
      assert.doesNotMatch(await page.innerText("body"), /[\d$]|Harbor/i);
      assert.doesNotMatch(await page.innerText("body"), privateData);
      assert.equal(await page.locator("form, input, table, [role=toolbar]").count(), 0);
      assert.deepEqual(await page.evaluate(() => exposures), []);
      for (const request of requests.splice(0))
        assert.match(request, /^GET \/(home|mark\.svg|inter\.woff2|home\/(home\.css|(geometry|trail|vitrine)\.js|(interior|glass)\.webp))$/);
    };
    const empty = async () => {
      await p.waitForSelector("#manual");
      assert.match(await p.title(), /Workspace/i);
      assert.doesNotMatch(await p.innerText("body"), sample);
      assert.doesNotMatch(await p.innerText("body"), privateData);
      assert.equal(await p.locator("#resume, #planPreview, #openAnalysis").count(), 0);
      neutral();
    };
    await p.goto(base + "/home");
    await cleanHome();
    await layout(p, "home");
    await artwork(p);
    await p.reload();
    await cleanHome();
    await p.getByRole("link", { name: "Workspace" }).press("Enter");
    await empty();
    await p.goBack();
    await cleanHome();
    await p.getByRole("link", { name: "See an example" }).click();
    await p.waitForURL(base + "/home#example");
    assert.match(await p.innerText("#example"), /fictional/i);
    await cleanHome();
    await p.getByRole("link", { name: "Try the example" }).click();
    await p.waitForSelector("#billBack");
    assert.match(await p.innerText("dialog"), /Fictional example/i);
    assert.match(await p.innerText("dialog"), /allowance/i);
    await p.click("#billBack");
    await p.click("#includedCost");
    await p.click("#seeTerms");
    await p.getByText("How the switch uses 373,000 units").click();
    assert.match(await p.innerText("dialog"), /2,750 extra calls.*5% of switched calls/);
    await p.keyboard.press("Escape");
    assert.match(await p.innerText("body"), /Harbor/i);
    await p.goto(base + "/demo#usage");
    await p.waitForSelector("#search");
    await p.goto(base + "/demo#allowance");
    await p.waitForSelector("#seeTerms");
    await p.click("#billBack");
    let releaseList;
    const delayedList = new Promise(resolve => { releaseList = resolve; });
    await p.route("**/opportunities", async route => {
      await delayedList;
      await route.continue();
    }, { times: 1 });
    await p.goto(base + "/home");
    const firstRead = p.waitForRequest("**/opportunities");
    await p.goto(base + "/demo", { waitUntil: "commit" });
    await firstRead;
    assert(await p.isDisabled("#import"));
    releaseList();
    await p.waitForSelector("#import:enabled");
    await p.goto(base + "/inbox#usage");
    await p.waitForSelector("#search");
    assert.match(await p.innerText("body"), /Harbor/i);
    requests.length = 0;
    await p.goto(base + "/workspace");
    await empty();
    await p.goto(base + "/inbox");
    await empty();
    await p.goto(base + "/workspace#usage");
    await empty();
    assert.match(await p.innerText("body"), /reopen/i);
    await p.click("header:visible .brand");
    await cleanHome();
    await p.getByRole("link", { name: "Start an analysis" }).click();
    await empty();
    await layout(p, "setup");
    neutral();
    console.log("PASS · data-free arrival, artwork, deliberate demo, legacy bookmarks and empty Workspace");

    const main = p.locator("main");
    const see = expression => main.getByText(expression).first().waitFor();
    const click = id => p.click("#" + id);
    const field = (name, value) => p.fill('#totals [name="' + name + '"]', value);
    const choose = async (raw, json = false) => {
      const [picker] = await Promise.all([p.waitForEvent("filechooser"), p.press("#choose", "Enter")]);
      await picker.setFiles({
        name: json ? "private-marker.json" : "private-marker.csv",
        mimeType: json ? "application/json" : "text/csv",
        buffer: Buffer.from(raw),
      });
    };
    p.on("filechooser", () => {});
    const open = async () => {
      await p.waitForSelector("#openAnalysis");
      assert.equal(await p.locator("#planPreview").count(), 0);
      await p.press("#openAnalysis", "Enter");
      await p.waitForSelector("#change");
      const text = await main.innerText();
      assert.doesNotMatch(text, sample);
      assert.doesNotMatch(text, /private-marker/);
      assert.doesNotMatch(p.url(), privateData);
      return text;
    };
    const header = "date,provider,amount,currency\n";
    const charges = amount => header + "2025-02-01,QuietOak,440,USD\n2025-02-28,DuneCo," + amount + ",USD\n";
    await click("manual");
    await field("start", "2025-02-01");
    await field("end", "2025-02-28");
    await field("currency", "USD");
    await field("total", "840");
    await field("budget", "900");
    await layout(p, "manual");
    await click("check");
    await p.waitForSelector("#openAnalysis");
    await layout(p, "review");
    assert.match(await p.innerText("h1"), /\$60\s+under budget/);
    await p.press("#showMath", "Enter");
    for (const term of ["$900", "$840", "$60"]) assert((await p.innerText("#proof")).includes(term));
    await p.press("#showMath", "Space");
    assert(await p.isHidden("#proof"));
    assert.match(await open(), /\$60\s+under budget/);
    await click("edit");
    assert.equal(await p.inputValue("#totals [name=total]"), "840");
    await field("budget", "");
    await click("check");
    const total = await open();
    assert.match(total, /\$840/);
    assert.doesNotMatch(total, /\$60|\$900|under budget|over budget|on budget/i);
    await click("edit");
    assert.equal(await p.inputValue("#totals [name=budget]"), "");
    await click("check");
    assert.equal(await open(), total);
    for (const [second, sum] of [[400, 840], [410, 850]]) {
      await click("change");
      await choose(charges(second));
      const result = await open();
      for (const value of ["QuietOak", "DuneCo", "$440", "$" + second, "$" + sum])
        assert(result.includes(value), value + " missing from " + result);
      assert.doesNotMatch(result, /\$900|under budget|over budget|on budget/i);
    }
    await layout(p, "charges");
    const before = await main.innerText();
    assert(requests.every(r => r === "POST /intake"), "Unexpected analysis request");
    const [demo] = await Promise.all([p.waitForEvent("popup"), click("sample")]);
    await demo.waitForSelector("#includedCost");
    assert.match(await demo.innerText("body"), /Harbor/i);
    assert.doesNotMatch(await demo.innerText("body"), privateData);
    assert.equal(await demo.evaluate(() => window.opener), null);
    await demo.close();
    assert.equal(await main.innerText(), before);
    await click("change");
    await choose(charges(410).replace("410,USD", "410,EUR"));
    await see(/currencies/);
    assert.doesNotMatch(await main.innerText(), /QuietOak|DuneCo|private-marker|\$850|Harbor/);
    await click("resume");
    assert.equal(await main.innerText(), before);
    requests.length = 0;
    const [home] = await Promise.all([p.waitForEvent("popup"), p.click("header:visible .brand")]);
    await cleanHome(home);
    await home.close();
    assert.equal(await main.innerText(), before);
    await p.reload();
    await empty();
    assert.match(await main.innerText(), /reopen/i);
    console.log("PASS · manual comparison, missing budget, changed charges, example and failed replacement");

    const [template] = await Promise.all([p.waitForEvent("download"), p.click("a[download]")]);
    const raw = fs.readFileSync(await template.path());
    assert.deepEqual(raw, fs.readFileSync("web/inbox/charges.csv"));
    // Complete an earlier check only after its replacement has opened.
    let finish;
    const hold = new Promise(resolve => { finish = resolve; });
    await p.route("**/intake", async route => {
      await hold;
      await route.continue();
    }, { times: 1 });
    const [old] = await Promise.all([p.waitForRequest("**/intake"), choose(charges(420))]);
    await choose(raw);
    const actual = await open();
    finish();
    await (await old.response()).finished();
    await p.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
    assert.equal(await main.innerText(), actual);
    for (const entry of ["$247.75", "$152.75", "Provider A", "Provider B"]) assert(actual.includes(entry));
    await click("change");
    for (const [bad, hint] of [
      ["", /empty/i],
      [Buffer.from([255]), /UTF-8/],
      [charges(400).replace("provider", "cost"), /ambiguous/i],
      [charges(400).replace("440", "negative"), /decimal/i],
      ["date,credits\n2024-01-01,3\n2024-01-03,2", /missing or duplicate/],
    ]) {
      await choose(bad);
      await see(hint);
      assert.equal(await p.locator("#openAnalysis").count(), 0);
      assert.doesNotMatch(await main.innerText(), sample);
      assert.doesNotMatch(await main.innerText(), privateData);
    }
    await choose("when,seller,amount,currency\n2024-07-14,OakTree,6.125,EUR\n2024-07-15,Fern,4,EUR");
    await p.selectOption("#match [name=date]", "0");
    await p.selectOption("#match [name=provider]", "1");
    await layout(p, "mapping");
    await p.click("#match button[type=submit]");
    const mapped = await open();
    for (const term of ["OakTree", "Fern", "EUR", "10.125", "6.125"]) assert(mapped.includes(term));
    assert.doesNotMatch(mapped, /\$|Provider A/);
    await click("change");
    await choose(fs.readFileSync("examples/daily-credits.csv"));
    const credits = await open();
    assert.match(credits, /5,685/);
    assert.match(credits, /credits/i);
    assert.doesNotMatch(credits, /\$|USD|EUR|OakTree/);
    await click("clear");
    await click("keep");
    assert.match(await main.innerText(), /5,685/);
    await click("clear");
    await click("confirmClear");
    requests.length = 0;
    await empty();
    console.log("PASS · template round trip, rejected files, header matching, credits and clear");

    await click("manual");
    await field("start", "2024-02-29");
    await field("end", "2024-02-29");
    await field("currency", "GBP");
    await field("total", "0");
    await field("budget", "0");
    await click("check");
    assert.match(await open(), /on budget/);
    await click("edit");
    await field("total", "1.001");
    await click("addProvider");
    await field("alias", "Juniper");
    await field("amount", "2");
    await click("check");
    await see(/exceeds the total/);
    await field("amount", "1");
    await click("check");
    const split = await open();
    assert.match(split, /GBP 1\.001\s+over budget/);
    assert.match(split, /Unallocated \(no provider\)\s+GBP 0\.001/);
    await click("change");
    const large = "2024-11-14,Sage,999999999999999.999999999999,GBP\n";
    await choose(header + large + large.replace("Sage", "Pine"));
    assert.match(await open(), /1,999,999,999,999,999\.999999999998/);
    await layout(p, "large");
    await click("clear");
    await click("confirmClear");
    console.log("PASS · out-of-order response, zero budget, allocations and exact decimals");

    // Keep only one independent contract and give it distinct inputs. Neither
    // rendered results nor exports can pass by accidentally using the demo.
    const data = JSON.parse(execFileSync("python3", ["-m", "evidence.follow", "baseline", "--strict"]));
    data.budget = 1000000000;
    const [row] = data.evidence.rows;
    Object.assign(data.evidence, { workspace: "PineLabs", statement: "1200", rows: [row] });
    Object.assign(row, { workflow: "Pine intake", model: "Lime" });
    data.terms = { triage: data.terms.triage };
    Object.assign(data.terms.triage.evaluation, { workflow: row.workflow, baseline: row.model, candidate: "Orange" });
    Object.assign(data.terms.triage.evaluation.validation, { workflow: row.workflow, baseline: row.model, candidate: "Orange" });
    const file = JSON.stringify(data);
    const expireNext = () => p.route("**/opportunities", route =>
      route.fulfill({ status: 400, json: { expired: true } }), { times: 1 });
    const disputed = { ...data.evidence, start: "2023-06-01", end: "2023-07-01",
      recorded: "2023-07-01T00:00:00Z", statement: "1250" };
    await choose(JSON.stringify(disputed), true);
    await see(/Stale evidence/);
    await see(/differ from the statement/);
    await click("useFile");
    await see(/More evidence needed/);
    assert.equal(await p.locator("#planPreview").count(), 0);
    await click("import");
    await click("replaceSource");
    await choose(file, true);
    await p.waitForSelector("#useFile");
    await expireNext();
    await click("useFile");
    await see(/expired/i);
    assert.doesNotMatch(await main.innerText(), sample);
    await click("cancel");
    await choose(file, true);
    const [opening] = await Promise.all([
      p.waitForRequest(req => req.method() === "POST" && req.postDataJSON().op === "list"),
      click("useFile"),
    ]);
    const token = opening.postDataJSON().upload;
    assert(token);
    await p.waitForSelector("#planPreview");
    assert.equal(await p.getAttribute("#analysisHeader .brand", "target"), "_blank");
    const bill = await main.innerText();
    for (const term of ["PineLabs", "$1,200", "$708", "$492"]) assert(bill.toLowerCase().includes(term.toLowerCase()), term + " missing in " + bill);
    assert.doesNotMatch(bill, sample);
    assert(!p.url().includes(token));
    await click("brief");
    for (const id of ["csv", "json"]) {
      const [download] = await Promise.all([p.waitForEvent("download"), click(id)]);
      const report = fs.readFileSync(await download.path(), "utf8");
      assert.doesNotMatch(report, /Pine intake|PineLabs|Lime/);
      assert.match(report, /Record 1/);
      assert.match(report, /492000000/);
      assert.match(report, /1200000000/);
      assert.doesNotMatch(report, sample);
      assert(!report.includes(token));
      assert.doesNotMatch(report, /private-marker|QuietOak|DuneCo/);
    }
    await p.keyboard.press("Escape");
    await p.click('nav a[href="#usage"]');
    await p.waitForSelector("#search");
    assert.match(await main.innerText(), /PineLabs/i);
    await p.goBack();
    await p.waitForSelector("#planPreview");
    await expireNext();
    await click("planPreview");
    await see(/session ended|expired/i);
    requests.length = 0;
    await empty();
    assert.doesNotMatch(await p.innerText("body"), /\$708|Pine intake/);
    assert.deepEqual(await context.storageState({ indexedDB: true }), { cookies: [], origins: [] });
    assert.deepEqual(await p.evaluate(() => Object.keys(sessionStorage)), []);
    // Back can revisit demo hashes in this same document. A refresh must
    // never substitute the example for an upload.
    await p.clock.install();
    await p.goto(base + "/demo");
    await p.click('nav a[href="#usage"]');
    await p.waitForSelector("#search");
    await click("import");
    await click("replaceSource");
    await choose(file, true);
    await p.waitForSelector("#useFile");
    await p.clock.fastForward(3300_000);
    await click("useFile");
    await p.waitForSelector("#planPreview");
    await p.goBack();
    await p.waitForURL(base + "/workspace#analysis");
    await p.waitForSelector("#planPreview");
    assert.match(await main.innerText(), /PineLabs/i);
    await p.clock.fastForward(301_000);
    await see(/session ended/i);
    await p.reload();
    requests.length = 0;
    await empty();
    assert.deepEqual(errors, []);
    console.log("PASS · preview expiry, isolated repricing, exports, Back and active expiry");
  } finally {
    await browser.close();
  }
})().catch(e => {
  console.error(e);
  process.exitCode = 1;
});
