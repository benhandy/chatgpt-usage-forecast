// Exercise the saved-decision path on verify.sh's disposable demo server.
const { chromium } = require("playwright");
const { execFileSync } = require("node:child_process");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const host = "http://127.0.0.1:" + process.env.DEMO_PORT;

(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROMIUM });
  try {
    const p = await browser.newPage({
      viewport: { width: 390, height: 844 }, hasTouch: true, reducedMotion: "reduce",
    });
    p.setDefaultTimeout(6500);
    const errors = [], writes = [];
    p.on("pageerror", e => errors.push(e.message));
    await p.route("**/*", route => {
      const r = route.request();
      if (!r.url().startsWith(host + "/")) return route.abort();
      if (r.method() === "POST") {
        const { op } = r.postDataJSON();
        if (/approve|pause|rollback/.test(op)) writes.push(op);
      }
      return route.continue();
    });
    const download = async selector => {
      const [file] = await Promise.all([p.waitForEvent("download"), p.click(selector)]);
      return JSON.parse(fs.readFileSync(await file.path(), "utf8"));
    };
    const upload = (selector, data) => p.setInputFiles(selector, {
      name: "private-file.json", mimeType: "application/json",
      buffer: Buffer.from(JSON.stringify(data)),
    });
    const source = JSON.parse(execFileSync("python3", ["-m", "evidence.follow", "baseline", "--strict"]));
    source.evidence.workspace = "Fictional-" + Date.now();
    await p.goto(host + "/workspace");
    await upload("#file", source);
    await p.click("#useFile");
    await p.waitForSelector(".trialResult");
    await p.click("#editGoal");
    await p.fill("#budget", "7640");
    await p.click("#applyGoal");
    await p.waitForFunction(() => document.querySelector("[data-step]")?.value === "68");
    await p.click("[data-select]");
    await p.waitForSelector("#planApprove");
    assert.match(await p.innerText("dialog"), /68%/);
    assert.deepEqual(writes, []);
    await p.click("#planApprove");
    await p.waitForSelector(".billLink");
    const { digest } = await download("#exportPlan");
    assert.match(digest, /^[a-f0-9]{64}$/);
    const bills = JSON.parse(execFileSync("python3", ["-c", `
import json, sys
from evidence.outcome_examples import invoice
print(json.dumps({key: invoice(key, sys.argv[1]) for key in sys.argv[2:]}))
`, digest, "match", "partial", "demand", "unknown", "critical-dispute", "latency"],
      { maxBuffer: 4_000_000 }));
    for (const bill of Object.values(bills)) bill.evidence.workspace = source.evidence.workspace;

    await p.goto(host + "/workspace");
    await upload("#file", source);
    await p.click("#openSaved");
    await p.waitForSelector("#billFile");
    await p.click("#billHelp summary");
    const template = await download("#billTemplate");
    assert.equal(template.receipt, digest);
    assert.equal(template.observations[0].switched, null);
    await p.click("#billHelp summary");
    const accept = async () => {
      await p.click("#billApply");
      await p.waitForSelector(".outcome h2:focus");
      return p.innerText(".outcome");
    };
    await upload("#billFile", bills.match);
    await p.waitForSelector("#billApply");
    assert.match(await p.innerText("#billPreview"), /897\.44[\s\S]*68%/);
    assert.equal(await p.locator(".outcome").count(), 0);
    const hold = await accept();
    assert.match(hold, /Fictional invoice[\s\S]*Approved plan[\s\S]*Hold at 68%/);
    assert.match(hold, /600 fresh paired checks[\s\S]*897\.44 billed[\s\S]*302\.56/);

    // Editing during a pending response invalidates that prospective goal.
    await p.locator("#nextGoal summary").press("Enter");
    await p.fill("#nextBudget", "7500.0000001");
    await p.click("#nextApply");
    assert.ok(await p.isVisible('#nextBudget[aria-invalid="true"]:focus'));
    let release;
    const gate = new Promise(resolve => { release = resolve; });
    await p.route("**/opportunities", async route => {
      await gate;
      await route.fallback();
    }, { times: 1 });
    await p.fill("#nextBudget", "7500");
    const pending = p.waitForRequest("**/opportunities");
    await p.click("#nextApply");
    const request = await pending;
    await p.fill("#nextBudget", "7510");
    release();
    await (await request.response()).finished();
    await p.locator("#nextBudget").press("Escape");
    assert.equal(await p.innerText(".outcome"), hold);
    assert.ok(await p.isVisible("#nextGoal summary:focus"));

    await p.tap("#nextGoal summary");
    assert.equal(Number(await p.inputValue("#nextBudget")), 7640);
    await p.fill("#nextBudget", "7500");
    await p.click("#nextApply");
    await p.waitForSelector("#nextRestore");
    assert.match(await p.innerText(".outcome h2"), /Expand to 75%/);
    assert.match(await p.innerText(".outcomeForecast"), /7,537\.44.*7,496[\s\S]*560.*41\.44/);
    await p.click("#outcomeWhy summary");
    assert.match(await p.innerText("#outcomeWhy"), /5,440[\s\S]*272[\s\S]*74%\s+\$7,501\.92/);
    await p.click("#ownerPreview summary");
    const note = await p.innerText(".outcomeNote");
    assert.match(note, /68% to 75%[\s\S]*No traffic changed/);
    // Keep the actual system clipboard untouched.
    await p.evaluate(() => {
      Object.defineProperty(navigator, "clipboard", {
        value: { writeText: async value => { window.copied = value; } },
      });
    });
    await p.click("[data-copy-note]");
    assert.equal(await p.evaluate(() => window.copied), note);
    await p.setViewportSize({ width: 320, height: 760 });
    assert.ok(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
    const packet = await download("#billExport");
    const { actual, variance, verifiedSavings, outcome } = packet.comparison;
    const [record] = outcome.records;
    assert.equal(packet.schema, "comparison-2");
    assert.deepEqual([actual, variance, verifiedSavings], [897440000, 0, null]);
    assert.deepEqual([outcome.originalTarget, outcome.budget], [7640000000, 7500000000]);
    assert.deepEqual([record.plannedPercent, record.percent, record.future.percent], [68, 68, 75]);
    assert.equal(record.estimated, 302560000);
    assert.equal(record.note, note);
    await p.emulateMedia({ media: "print" });
    const printed = await p.innerText("body");
    assert.ok(printed.includes(note));
    const shared = printed + JSON.stringify(packet);
    assert.doesNotMatch(shared, /private-file|triage|acct-|Atlas|Swift|synthetic-import|post-\d|sim-event/i);
    assert.ok(!shared.includes(digest) && !shared.includes(source.evidence.workspace));
    await p.emulateMedia({ media: "screen" });

    // History, cancellation and rejected replacements must preserve the last accepted result.
    await p.click(".billTop a");
    await p.waitForSelector(".recorded");
    await p.goBack();
    await p.waitForSelector("#outcomeWhy[open]");
    assert.equal(await p.innerText(".outcomeNote"), note);
    await p.click("#billUpload summary");
    await upload("#billFile", bills.partial);
    await p.click("#billDismiss");
    assert.ok(await p.isVisible("#billFile:focus"));
    await upload("#billFile", { schema: "follow-2" });
    await p.waitForSelector("#billError:not(:empty)");
    assert.equal(await p.innerText(".outcomeNote"), note);
    await p.click("#nextRestore");
    await p.waitForSelector("#nextRestore", { state: "detached" });
    assert.match(await p.innerText(".outcome h2"), /Hold at 68%/);

    for (const [name, verdict, evidence] of [
      ["partial", /998\.08 billed[\s\S]*100\.64 over plan/, /201\.92[\s\S]*7,738\.08.*98\.08 over/],
      ["critical-dispute", /Recommend rollback/, /critical failure.*unchanged pass count[\s\S]*Disputed/],
      ["latency", /Pause expansion/, /520 ms.*450 ms/],
      ["demand", /Rollout unconfirmed/, /600 billed[\s\S]*5,000.*600[\s\S]*Estimated net saving\s+Unavailable/],
      ["unknown", /Rollout unconfirmed/, /No fresh quality[\s\S]*Estimated net saving\s+Unavailable/],
    ]) {
      if (!(await p.isVisible("#billFile"))) await p.click("#billUpload summary");
      await upload("#billFile", bills[name]);
      if (name === "critical-dispute") {
        await p.waitForSelector("#billPreview h2:focus");
        assert.match(await p.innerText("#billPreview"), /critical failure[\s\S]*disputed/i);
        await p.keyboard.press("Tab");
        assert.ok(await p.isVisible("#billApply:focus"));
      }
      const result = await accept();
      assert.match(result, verdict);
      assert.match(result, evidence);
      assert.ok(!await p.isVisible("#nextGoal"));
    }

    await p.goto(host + "/workspace");
    await upload("#file", bills.match);
    await p.getByText(/Invoice ready/).waitFor();
    const wrong = structuredClone(source);
    wrong.evidence.workspace += "-other";
    await upload("#file", wrong);
    await p.getByText(/No matching approval/).waitFor();
    assert.ok(!await p.isVisible("#openSaved"));
    await upload("#file", source);
    await p.click("#openSaved");
    assert.equal(await accept(), hold);
    assert.deepEqual(writes, ["bundle-approve"]);
    assert.deepEqual(errors, []);
    console.log("PASS · saved rollout, prospective goal, redacted evidence, recovery and quality gates");
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
