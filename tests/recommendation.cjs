// An independent workflow target, a stricter sensitivity and the review boundary.
const { chromium } = require("playwright");
const { execFileSync } = require("node:child_process");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const host = "http://127.0.0.1:" + (process.env.DEMO_PORT || 8765);
const fixture = JSON.parse(execFileSync("python3", ["-m", "evidence.follow", "baseline", "--strict"]));

(async () => {
  const browser = await chromium.launch({executablePath: process.env.CHROMIUM});
  try {
    const p = await browser.newPage({viewport: {width: 390, height: 844}, hasTouch: true});
    p.setDefaultTimeout(6000);
    const errors = [], calls = [];
    p.on("pageerror", e => errors.push(e.message));
    await p.route("**/*", async route => {
      const r = route.request();
      if (!r.url().startsWith(host + "/")) return route.abort();
      if (r.method() === "POST") calls.push(r.postDataJSON().op);
      return route.continue();
    });
    const upload = async data => {
      await p.goto(host+"/workspace");
      await p.setInputFiles("#file", {name:"synthetic.json", mimeType:"application/json",
        buffer:Buffer.from(JSON.stringify(data))});
      await p.click("#useFile");
      await p.waitForSelector(".trialResult");
    };
    const step = async value => {
      await p.waitForFunction(v => document.querySelector("[data-step]")?.value === v, String(value));
      await p.waitForSelector(".trialResult");
    };
    const budget = async amount => {
      await p.click("#editGoal");
      await p.fill("#budget", String(amount));
      await p.click("#applyGoal");
      await p.waitForSelector("#applyGoal", {state:"detached"});
    };
    const trial = () => p.innerText(".trial");
    const open = async name => {
      const row = p.locator(".workLine").filter({hasText:name});
      if (await row.getAttribute("aria-expanded") !== "true") await row.click();
      await p.waitForSelector(".trialResult");
    };
    await upload(fixture);
    await step(100);
    assert.match(await trial(), /148 over/);
    await budget(7640);
    await step(68);
    assert.match(await trial(), /2\.56 under/);
    assert.match(await trial(), /3\.36 over/);
    assert.match(await trial(), /98\.08 over/);
    const priceCalls = () => calls.filter(op=>["trial","advice"].includes(op)).length;
    const requests = priceCalls();
    await p.tap('[data-route="100"]');
    assert.match(await trial(), /2,560 more/);
    assert.match(await trial(), /189\.44/);
    await p.tap("[data-reset]");
    await step(68);
    await p.locator("[data-range]").press("ArrowLeft");
    await step(67);
    await p.click("[data-reset]");
    await step(68);
    assert.equal(priceCalls(), requests, "manual previews should use the local curve");
    let resume, blocked;
    const gate = new Promise(resolve => { resume = resolve; });
    const waiting = new Promise(resolve => { blocked = resolve; });
    await p.route("**/opportunities", async route => {
      const body = route.request().postDataJSON();
      if (body.op === "advice" && body.preference.slow) {
        blocked();
        await gate;
      }
      await route.fallback();
    });
    await p.locator("#slowAdoption").press("Space");
    await waiting;
    assert.equal(await p.isEnabled("[data-select]"), false, "old choice must retire before repricing");
    resume();
    await step(91);
    assert.match(await trial(), /68%/);
    assert.match(await trial(), /2\.56 under/);
    await p.click(".trial .note summary");
    assert.match(await p.innerText(".trial .note p"), /761.28 at 91% or .897.44 at 68%/);
    await p.click("[data-select]");
    await p.waitForSelector("#planApprove");
    assert.match(await p.innerText("dialog"), /91%[\s\S]*7,501\.28[\s\S]*7,280/);
    const released = p.waitForResponse(r => r.request().method() === "POST" &&
      r.request().postDataJSON().op === "discard-quote");
    await p.keyboard.press("Escape");
    assert.ok((await released).ok());
    await p.click("#brief");
    const saved = p.waitForEvent("download");
    await p.click("#json");
    const packet = JSON.parse(fs.readFileSync(await (await saved).path(), "utf8"));
    const privateLabels = /ops-support|Support triage|acct-triage|synthetic-import|Atlas v4|Swift v2|svc-inbox/i;
    assert.doesNotMatch(JSON.stringify(packet), privateLabels);
    assert.doesNotMatch(await p.innerText("#paper"), privateLabels);
    const csv = p.waitForEvent("download");
    await p.click("#csv");
    const lines = fs.readFileSync(await (await csv).path(), "utf8");
    assert.doesNotMatch(lines, privateLabels);
    assert.match(lines, /"fit","route","91","7501280000","7637440000"/);
    assert.equal(packet.intervention.percent, 91);
    assert.equal(packet.view.recommendation.choice.slowBill, 7637440000);
    assert.equal(packet.view.recommendation.slow, true);
    await p.keyboard.press("Escape");
    await p.click("#backReview");
    await step(91);
    await p.click("#slowAdoption");
    await step(68);
    await budget(7940);
    await open("Support triage");
    await step(0);
    await p.selectOption("#rollGoal", "savings");
    await step(100);

    const incomplete = structuredClone(fixture);
    delete incomplete.terms.triage.evaluation.validation;
    await upload(incomplete);
    assert.doesNotMatch(await p.innerText("#seeBest"), /Support triage/);
    await open("Support triage");
    await step(0);
    assert.match(await trial(), /independent/i);
    await p.click('[data-route="10"]');
    assert.match(await trial(), /40\.80 more/);
    assert.ok(!await p.isVisible("[data-select]"));
    await p.click(".trial .note summary");
    assert.doesNotMatch(await p.innerText(".trial .note p"), /Atlas|Swift|triage|ops-|synthetic.json/i);
    const delayed = structuredClone(fixture);
    delayed.terms.triage.activationDays = 1;
    delayed.budget = 7760000000;
    await upload(delayed);
    await open("Support triage");
    await p.click("#slowAdoption");
    await step(95);
    await p.click(".trial .note summary");
    assert.match(await p.innerText(".trial .note p"), /71% during active days[\s\S]*2 of 3 days active/);
    const disputed = structuredClone(fixture);
    disputed.evidence.statement = "8150";
    disputed.budget = 7990000000;
    await p.goto(host+"/workspace");
    await p.setInputFiles("#file", {name:"disputed.json", mimeType:"application/json",
      buffer:Buffer.from(JSON.stringify(disputed))});
    await p.click("#useFile");
    await open("Support triage");
    assert.doesNotMatch(await trial(), /already|under budget/);
    assert.match(await trial(), /statement/i);
    assert.deepEqual(errors, []);
    assert.ok(!calls.some(op => /approve/.test(op)));
    console.log("PASS · minimum change, slowdown, local comparison, scope, budget override and rejection");
  } finally {
    await browser.close();
  }
})().catch(error => {console.error(error); process.exitCode=1;});
