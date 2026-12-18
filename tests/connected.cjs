// Default-off Workspace. Only the dashboard's fictional local client runs.
const assert = require("node:assert/strict");
const { chromium } = require("playwright");
const host = "http://127.0.0.1:" + (process.env.DEMO_PORT || "8765");

async function check(browser, width) {
  const mobile = width === 320;
  const p = await browser.newPage({
    viewport: {width, height: mobile ? 640 : 900}, hasTouch: mobile, reducedMotion: "reduce",
  });
  p.setDefaultTimeout(10000);
  const errors = [], calls = [];
  p.on("pageerror", e => errors.push(e.message));
  await p.route("**/*", route => {
    const request = route.request();
    if (!request.url().startsWith(host + "/")) {
      errors.push("unexpected origin");
      return route.abort();
    }
    if (request.method() === "POST") {
      if (request.url() !== host + "/connected") errors.push("unexpected POST");
      calls.push(request.postDataJSON());
    }
    return route.continue();
  });
  // Exercise Copy without touching the operator's clipboard.
  await p.addInitScript(() => {
    window.copied = [];
    Object.defineProperty(navigator, "clipboard", {
      value: {writeText: async text => window.copied.push(text)},
    });
  });
  const press = selector => mobile ? p.tap(selector) : p.press(selector, "Enter");
  const text = (selector = "main") => p.innerText(selector);
  const fits = async () => assert.equal(await p.evaluate(() => document.documentElement.scrollWidth), width);
  const preview = async source => {
    await p.waitForSelector("#acceptAgent");
    assert.deepEqual(calls.at(-1), {op: "example", source});
    assert.equal(await p.inputValue("#agentCase"), source);
    assert.match(await text("#agentContext"), /Preview · Fictional example/);
    assert(await p.isVisible("h1:focus"));
    assert(await p.isHidden("#change"));
    await fits();
  };

  await p.goto(host + "/workspace");
  await press("#useAgent");
  assert.equal(await p.locator("[data-pairing], #pairCode, #pairAgent").count(), 0);
  assert.match(await text(), /Agent access is off/);
  assert.match(await text(), /check approved bills and usage.*estimate overage.*flag a mismatch/i);
  assert.match(await text(), /summaries only.*can’t approve a bill, pay it or schedule checks/);
  assert.match(await text(), /never contacts a provider or a model/i);
  await press("#agentSetup summary");
  assert.match(await text("#agentSetup"), /external host.*model.*Never put a pairing code/i);
  const commands = [
    "python3 -m connected demo",
    "python3 -m connected mcp --policy POLICY",
    "python3 dashboard.py --demo --reviews POLICY",
    "python3 -m connected pair --policy POLICY",
  ];
  assert.deepEqual(await p.locator("#agentSetup code").allTextContents(), commands);
  await fits();
  for (const button of await p.locator("#agentSetup button").all()) await button.click();
  assert.deepEqual(await p.evaluate(() => window.copied), commands);
  await p.keyboard.press("Escape");
  assert(await p.isVisible("#agentSetup:not([open]) summary:focus"));
  await p.keyboard.press("Escape");
  assert(await p.isVisible("#useAgent:focus"));
  await press("#useAgent");
  assert.deepEqual(calls, []);

  await press("#runAgent");
  await preview("april");
  assert.equal(p.url(), host + "/workspace");
  assert.match(await text("h1"), /\$115\.20\s+in estimated overage/);
  assert.match(await text("#agentReview"), /North \+ South.*13,920.*400 credits a day/s);
  await press("#readAgent");
  const proof = await text("#agentProof");
  assert.match(proof, /1,920 credits × \$0\.06 per credit ≈ \$115\.20/);
  assert.match(proof, /Projected · scenario.*Price · contract/s);
  await fits();
  assert.equal(calls.length, 1);
  await press("#acceptAgent");
  await p.waitForSelector("#change");
  assert.equal(p.url(), host + "/workspace#analysis");
  assert.equal(calls.length, 2);
  assert.equal(calls[1].op, "accept");
  assert.match(calls[1].token, /^[a-f0-9]{32}$/);
  assert(!(await p.content()).includes(calls[1].token));
  assert.match(await text("#agentContext"), /Analysis · Fictional example/);
  assert.equal(await text("#agentProof"), proof);
  await p.keyboard.press("Escape");
  assert(await p.isVisible("#readAgent:focus"));
  assert(await p.isHidden("#agentProof"));
  await p.emulateMedia({media: "print"});
  assert(await p.isVisible("#agentProof"));
  assert.match(await text(), /Overage · scenario/);
  assert.equal(await p.locator("main :is(button,select):visible").count(), 0);
  await p.emulateMedia({media: "screen"});
  assert(await p.isHidden("#agentProof"));
  await press("#readAgent");
  const accepted = await text();

  // The selector in an open analysis starts another preview. A different
  // month or invoice must never silently replace the accepted forecast.
  if (mobile) {
    await p.selectOption("#agentCase", "missing");
    await preview("missing");
    assert.match(await text(), /Forecast on hold.*Incomplete records/s);
    assert.doesNotMatch(await text(), /\$/);
    await p.selectOption("#agentCase", "bridge");
    await preview("bridge");
    assert.match(await text("h1"), /\$200\s+in new charges/);
    assert.deepEqual(await p.locator("#agentReview dd").allTextContents(), ["$34", "−$19", "$200", "$215"]);
    await p.selectOption("#agentCase", "conflict");
    await preview("conflict");
    assert.match(await text(), /No balance confirmed.*Disputed/s);
    assert.doesNotMatch(await text(), /\$/);
    await p.selectOption("#agentCase", "may");
  } else {
    await press("#change");
    await press("#useAgent");
    await p.selectOption("#agentCase", "may");
    assert.equal(calls.length, 2);
    await press("#runAgent");
  }
  await preview("may");
  assert.match(await text(), /May 14, 2025.*\$0\.00.*11,160.*Revision 2/s);
  assert.match(await text(), /Opening replaces this tab’s current analysis/);
  assert.equal(calls.filter(call => call.op === "accept").length, 1);
  if (mobile) {
    await press("#cancelAgent");
  } else {
    // Hold the second acceptance before it reaches the dashboard. Escape
    // must abort the request and restore the first analysis, including proof.
    let release;
    const hold = new Promise(resolve => { release = resolve; });
    await p.route(host + "/connected", async route => {
      await hold;
      await route.continue();
    }, {times: 1});
    const [request] = await Promise.all([p.waitForRequest(host + "/connected"), press("#acceptAgent")]);
    assert.equal(request.postDataJSON().op, "accept");
    await p.waitForSelector("#agentBusy");
    const aborted = p.waitForEvent("requestfailed", r => r === request);
    await p.keyboard.press("Escape");
    release();
    await aborted;
    assert.match(request.failure().errorText, /ABORTED/);
  }
  assert.equal(await text(), accepted);
  assert.equal(await p.inputValue("#agentCase"), "april");
  await p.reload();
  await p.waitForSelector("#useAgent");
  assert.doesNotMatch(await text(), /115\.20|Return to analysis/);
  assert.deepEqual(await p.context().storageState({indexedDB: true}), {cookies: [], origins: []});
  assert.deepEqual(errors, []);
  await p.close();
  console.log("PASS · connected previews, explicit acceptance, print and cancel at " + width + "px");
}

(async () => {
  const browser = await chromium.launch({executablePath: process.env.CHROMIUM});
  try {
    for (const width of [320, 1440]) await check(browser, width);
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
