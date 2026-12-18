// Local, generated data. Keep the ledger tied to real billing and review paths.
const { chromium } = require("playwright");
const { execFileSync } = require("node:child_process");
const assert = require("node:assert/strict");
const origin = "http://127.0.0.1:" + (process.env.DEMO_PORT || 8765);

(async()=>{
  const b = await chromium.launch({executablePath:process.env.CHROMIUM});
  try {
    const p = await b.newPage({viewport:{width:390,height:844},hasTouch:true});
    p.setDefaultTimeout(6500);
    const errors=[];
    p.on("pageerror",e=>errors.push(e.message));
    await p.route("**/*", route=>route.request().url().startsWith(origin+"/") ? route.continue() : route.abort());
    const source = JSON.parse(execFileSync("python3",["-m","evidence.follow","baseline","--strict"]));
    const payload = (value, type="json")=>({
      name:"private-name."+type, mimeType:type==="csv"?"text/csv":"application/json",
      buffer:Buffer.from(type==="csv"?value:JSON.stringify(value)),
    });
    const click=id=>p.locator("#"+id).click();
    const file = (id,...args)=>p.setInputFiles("#"+id,payload(...args));
    const start=async()=>{
      await p.goto(origin+"/workspace");
      await p.waitForSelector("#choose");
    };
    const text=sel=>p.locator(sel).innerText();
    const day = (stamp,offset)=>new Date(Date.parse(stamp)+offset*86400000).toISOString().slice(0,10);
    const {start:first, rows} = source.evidence;
    const csv = ["date,provider,amount,currency",...rows.map((r,i)=>
      [day(first,i%3),r.provider,r.amount,"USD"].join(","))].join("\n");
    const earlier = structuredClone(source.evidence);
    for (const key of ["start","end"]) earlier[key]=day(earlier[key],-7);
    earlier.rows.find(r=>r.id==="contract").amount="960";
    earlier.rows.find(r=>r.id==="digest").amount="720";
    earlier.statement="7580";
    await start();
    await file("file",csv,"csv");
    await click("openAnalysis");
    await click("compareBudget");
    await p.fill("#limit","7400");
    await click("applyBudget");
    await click("addWork");
    await file("workflowFile",earlier);
    await p.getByText(/Match the charge dates/).waitFor();
    await file("workflowFile",source);
    await click("confirmScope");
    await p.route("**/work.js",async route=>{
      await new Promise(resolve=>setTimeout(resolve,230));
      await route.continue();
    });
    await click("applyDetails");
    await p.waitForSelector(".trialResult");
    await p.waitForSelector(".recorded h1:focus");
    assert.match(await text(".recorded"),/7,940[\s\S]*7,400/);
    await click("earlierWork");
    await file("workflowFile",earlier);
    await click("confirmScope");
    await click("applyDetails");
    assert.match(await text(".movement summary"),/\+\$360.*\+\$480.*−\$120/);
    await click("earlierWork");
    await file("workflowFile",source);
    await p.getByText(/non-overlapping/).waitFor();
    await p.keyboard.press("Escape");
    assert.match(await text(".movement summary"),/7,580/);
    await click("byModel");
    assert.match(await text("#work"),/5,840/);
    await p.selectOption("#scopeWork","Anthropic");
    assert.match(await text("#work"),/1,030/);
    await p.selectOption("#scopeWork","");
    await click("byWork");
    await click("seeBest");
    await p.tap('[data-route="10"]');
    assert.match(await text(".scenario"),/40.80 more[\s\S]*1,240.80/);
    await p.click(".trial .note summary");
    const note=await text(".trial .note p");
    assert.doesNotMatch(note,/Atlas|Swift|triage|ops-|private-name/i);
    assert.match(note,/7,980.80/);
    await p.selectOption("[data-step]","17");
    assert.match(await text(".scenario"),/0.64 less/);
    await p.click("[data-select]");
    await p.waitForSelector("#planApprove");
    assert.match(await text("dialog"),/0.64[\s\S]*1,360/);
    await p.keyboard.press("Escape");
    await click("backReview");
    await p.waitForSelector(".trialResult");
    assert.match(await text(".movement summary"),/7,580/);
    await click("replaceWork");
    await file("workflowFile",source);
    await p.getByText(/Supply a newer revision/).waitFor();
    const newer = structuredClone(source);
    newer.evidence.revision++;
    await file("workflowFile",newer);
    await click("confirmScope");
    await click("applyDetails");
    await p.waitForSelector(".trialResult");
    assert.match(await text(".movement summary"),/7,580/);
    assert.match(await text(".recorded"),/7,400/);
    await click("detachWork");
    assert.match(await text("#showMath"),/540/);
    assert.equal(await p.locator("#work").count(),0);

    await start();
    source.terms.triage.evaluation.pairs[1].candidate=false;
    await file("file",source);
    await p.waitForSelector("#useFile");
    assert.match(await text("main"),/Research synthesis/);
    assert.doesNotMatch(await text("main"),/Check Support triage first/);
    await click("useFile");
    await p.locator(".workLine").filter({hasText:"Support triage"}).click();
    await p.waitForSelector(".trialResult");
    assert.match(await text(".trial"),/1 new failure[\s\S]*Legacy screening passed/);
    assert.equal(await p.locator("[data-select]").isVisible(),false);
    await p.focus('[data-route="10"]');
    await p.keyboard.press("Escape");
    assert.match(await text(".workLine:focus"),/Support triage/);
    assert.deepEqual(errors,[]);
    console.log("PASS · attachment races, matched bridge, scope, redacted note, exact review and blocked loss");
  } finally {await b.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
