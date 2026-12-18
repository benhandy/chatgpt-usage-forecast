// No operator state. The suite runs in verify.sh's disposable archive.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const host = "http://127.0.0.1:" + process.env.DEMO_PORT;
const file = (data, ext="csv") => ({
  name:"private-contact." + ext, mimeType:"text/plain", buffer:Buffer.from(data),
});
const bill = file(`Service date,Vendor,Project,Line ID,Type,Cost,Currency,Email
2026-11-01,Violet,Search,L1,Service,6740,USD,private-contact@example.invalid
2026-11-02,Violet,Support,L2,Service,1200,USD,
,,,,Subtotal,7940,USD,
2026-11-30,Violet,,L3,Credit,-100,USD,
2026-11-30,Violet,,L4,Tax,40,USD,
,,,,Total,7880,USD,`);
const log = file("Deployment ID,Project,Model,New model,Effective at,Status,Target percent\nrel-1,Support,Atlas,Swift,2026-11-02T12:20:00Z,Deployed,68");
const usage = file("Date\tProject\tModel\tRequests\tTokens\n2026-11-02\tSupport\tAtlas\t10000\t870000","tsv");
const two = file("Line ID,List Cost,Billed Cost,Currency,Private\na,8300,7940,USD,private-contact");

(async () => {
  const b = await chromium.launch({executablePath:process.env.CHROMIUM});
  try {
    const p = await b.newPage({viewport:{width:390,height:844},hasTouch:true,reducedMotion:"reduce"});
    const errors = [], calls = [];
    p.setDefaultTimeout(6000);
    p.on("pageerror", e => errors.push(e.message));
    await p.route("**/*", route => {
      const r = route.request();
      if (!r.url().startsWith(host + "/")) return route.abort();
      if (r.method() === "POST") calls.push(r.postDataJSON().op);
      return route.continue();
    });
    async function select(files) {
      await p.goto(host + "/workspace");
      await p.setInputFiles("#file",files);
    }
    const see = text => p.locator("main").getByText(text).first().waitFor();
    await select([usage,bill,log,bill]);
    await see(/7,880/);
    await see(/target was 68%/);
    await see(/traffic actually moved/);
    await p.tap("#readFiles summary");
    await see(/Same as file 2/);
    assert.doesNotMatch(await p.content(),/private-contact|example.invalid|Violet/);
    await p.tap("#openBatch");
    await p.waitForSelector("#clear");
    const start = await p.innerText("main");
    await p.setInputFiles("#addFiles",file("%PDF-1.0","pdf"));
    await p.waitForSelector(".fileError");
    assert.equal(await p.locator("#openBatch").count(),0);
    await p.goBack();
    await p.waitForSelector("#clear");
    assert.equal(await p.innerText("main"),start);
    await select(two);
    await see(/differ by \$360/);
    await p.tap("#answer0");
    await see(/8,300/);
    await p.tap("#undo0");
    await p.locator("#answer1").press("Enter");
    await see(/7,940/);
    await p.tap("#layout0");
    await see(/Layout saved/);
    const storage = await p.evaluate(() => JSON.stringify(localStorage));
    assert.doesNotMatch(storage,/private-contact|7940|8300|Private/);
    await select(file("Line ID,Billed Cost,List Cost,Currency,Private\nb,7200,8220,USD,other"));
    await see(/Used saved layout/);
    await see(/7,200/);
    await select(file("Line ID,Amount cents,List Cost,Currency,Private\nb,720000,8220,USD,other"));
    await p.waitForSelector("#answer0");
    await p.click("#readFiles summary");
    await p.click("#forgetLayouts");
    assert.equal(await p.evaluate(() => localStorage.length),0);
    await select(bill);
    await p.tap("#openBatch");
    await see(/85% of \$7,940/);
    await p.tap("#change");
    await p.setInputFiles("#file","examples/imports/aws.csv");
    await see(/45\.20/);
    await p.tap("#cancelBatch");
    await see(/7,880/);
    assert.deepEqual([...new Set(calls)],["onboard"]);
    assert.deepEqual(errors,[]);
    console.log("PASS · mixed ordinary intake, deduplication, undo, mapping drift, source privacy and recovery");
  } finally { await b.close(); }
})().catch(e=>{console.error(e); process.exitCode=1;});
