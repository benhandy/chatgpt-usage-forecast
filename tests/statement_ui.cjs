// Real loopback intake. No operator records, imported examples or provider calls.
const assert = require("node:assert/strict");
const { chromium } = require("playwright");
const host = "http://127.0.0.1:" + (process.env.DEMO_PORT || 8765);
const csv = text => ({name:"private-marker.csv", mimeType:"text/csv", buffer:Buffer.from(text)});
const statement = [
  "Period,Type,Amount,Currency",
  "2026-03,Service,145.25,USD",
  "2026-03,Service,24.75,USD",
  "2026-03,Credit,-5,USD",
  "2026-03,Tax,3.40,USD",
  "2026-03,New charges,168.40,USD",
  "2026-03,Previous balance,33,USD",
  "2026-03,Payment on previous balance,-15,USD",
  "2026-03,Amount due,186.40,USD",
].join("\n");
const disputed = statement.replace("186.40", "186.41");
const choice = "Date,Cost A,Cost B,Currency\n2026-03-04,70,50,USD";

async function checkLayout(p, state) {
  for (const width of [1440, 1280, 1024, 768, 390, 320]) {
    await p.setViewportSize({width, height:844});
    await p.evaluate(() => document.fonts.ready);
    assert(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1),
      state + " overflows at " + width);
    if (process.env.SHOTS && [390,1440].includes(width))
      await p.screenshot({path:process.env.SHOTS + "/" + state + "-" + width + ".png", fullPage:true});
  }
  if (process.env.AXE) {
    const failures = await p.evaluate(async () =>
      (await axe.run(document, {runOnly:{
        type:"tag", values:["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"],
      }})).violations.map(v => [v.id, v.nodes[0].target]));
    assert.deepEqual(failures, []);
  }
}

(async () => {
  const browser = await chromium.launch({executablePath:process.env.CHROMIUM});
  try {
    const context = await browser.newContext({hasTouch:true,reducedMotion:"reduce"});
    context.setDefaultTimeout(6000);
    const errors = [], calls = [];
    await context.route("**/*", route => {
      const r = route.request();
      if (!r.url().startsWith(host + "/") || r.url().includes("private-marker")) {
        errors.push("Unexpected URL");
        return route.abort();
      }
      if (r.method() === "POST") calls.push(r.postDataJSON().op);
      return route.continue();
    });
    if (process.env.AXE) await context.addInitScript({path:process.env.AXE});
    const p = await context.newPage();
    p.on("pageerror", e => errors.push(e.message));
    async function open(text, tab = p) {
      await tab.goto(host + "/workspace");
      await tab.setInputFiles("#file", csv(text));
      await tab.waitForSelector("#readFiles");
    }
    const enter = selector => p.press(selector, "Enter");
    const seen = selector => p.waitForSelector(selector);
    const text = () => p.innerText("main");
    await open(statement);
    assert.match(await p.innerText("h1"), /\$168\.40\s+in new charges/);
    assert.match(await text(), /\$186\.40 due includes \$18 left from an earlier bill/);
    assert.deepEqual(await p.locator(".statement dd").allTextContents(), ["$33","−$15","$168.40","$186.40"]);
    await checkLayout(p, "charges");
    await enter("#readFiles summary");
    assert.match(await p.innerText("#readFiles"), /Row 4 · credit −\$5/);
    assert.match(await p.innerText("#readFiles"), /Row 9 · amount due \$186\.40/);
    await enter("#openBatch");
    await seen("#clear");
    assert(await p.isVisible("#readFiles[open]"));
    assert.match(await text(), /Largest service line/);
    assert(await p.isVisible(".fileContext h2:focus"));
    await p.emulateMedia({media:"print"});
    assert(await p.isVisible(".statement") && await p.isHidden("#replace0"));
    await p.emulateMedia({media:"screen"});
    const accepted = await text();

    // Delay an attachment until the operator cancels it and starts a new review.
    let release;
    const paused = new Promise(resolve => { release = resolve; });
    await p.route("**/opportunities", async route => {
      const response = await route.fetch();
      await paused;
      await route.fulfill({response});
    }, {times:1});
    await Promise.all([p.waitForRequest("**/opportunities"), p.setInputFiles("#addFiles", csv(choice))]);
    await seen("#stopBatch:focus");
    await p.keyboard.press("Escape");
    assert.equal(await text(), accepted);
    const [picker] = await Promise.all([p.waitForEvent("filechooser"), enter("#replace0")]);
    await picker.setFiles(csv(disputed));
    await seen("#openBatch");
    release();
    assert.match(await text(), /\$0\.01/);
    assert.match(await text(), /Adding \$18 from an earlier bill/);
    assert.match(await p.innerText(".statement"), /Row 9 · printed amount due\s+\$186\.41/i);
    assert.doesNotMatch(await p.innerText("h1"), /new charges|billed/);
    await checkLayout(p, "difference");
    await p.setInputFiles("#addFiles", csv("%PDF-1.7"));
    await seen(".fileError:focus");
    assert.match(await text(), /Changes on hold/i);
    assert.doesNotMatch(await text(), /186\.40|186\.41/);
    assert.doesNotMatch(await p.innerText("#readFiles"), /186\.40|186\.41/);
    assert(await p.isHidden("#openBatch"));
    await p.keyboard.press("Escape");
    await seen("#clear");
    assert.equal(await text(), accepted);
    console.log("PASS · statement, printed discrepancy, evidence, failed attachment and recovery");

    await open(choice);
    await seen("#fileQuestion:focus");
    assert.match(await text(), /differ by \$20/);
    await p.keyboard.press("Tab");
    assert(await p.isVisible("#answer0:focus"));
    await p.emulateMedia({forcedColors:"active"});
    const before = calls.length;
    await enter("#questionHelp summary");
    assert.match(await p.innerText("#questionHelp"), /invoice/);
    await checkLayout(p, "question");
    assert.equal(calls.length, before);
    assert(await p.isHidden("#openBatch"));
    await p.keyboard.press("Escape");
    assert(await p.isVisible("#questionHelp:not([open]) summary:focus"));
    await p.emulateMedia({forcedColors:"none"});
    await enter("#answer0");
    await seen("#undo0");
    assert.match(await p.innerText("h1"), /\$70/);
    await p.tap("#undo0");
    await seen("#fileQuestion:focus");
    await p.tap("#answer1");
    await seen("#undo0");
    assert.match(await p.innerText("h1"), /\$50/);
    assert.doesNotMatch(await p.innerText("h1"), /billed/);
    await open("Date,Provider,Charge (USD or USD cents),Currency\n2026-03-04,private-marker,1245,USD");
    assert.match(await p.innerText("#answer0"), /\$1,245/);
    assert.match(await p.innerText("#answer1"), /\$12\.45/);
    await enter("#answer1");
    await seen("#undo0");
    assert.match(await p.innerText("h1"), /\$12\.45/);
    assert.doesNotMatch(await p.content(), /private-marker|undefined/);
    console.log("PASS · keyboard and touch correction, ambiguous cost and scale, no implied answer");

    const header = "Date,Provider,Amount,Currency\n";
    await open(header + Array.from({length:800}, (_,i) => "2026-03-01,A" + i + ",1,USD\n").join("") +
      header + "2026-03-02,B,2,USD");
    assert.equal(await p.innerText("h1 .amount"), "$802");
    await open("Date,Vendor,Amount in USD cents,Currency\n2026-03-04,A,1245,USD");
    assert.equal(await p.innerText("h1 .amount"), "$12.45");
    await open("Fecha de servicio,Tipo,Importe,Moneda\n2026-03-04,Cargo,37,USD");
    assert.equal(await p.innerText("h1 .amount"), "$37");
    await p.goto(host + "/workspace");
    await p.setInputFiles("#file", {name:"flat.json",mimeType:"application/json",
      buffer:Buffer.from(JSON.stringify({Date:"2026-03-04",Amount:15,Currency:"USD"}))});
    assert.equal(await p.innerText("h1 .amount"), "$15");
    console.log("PASS · repeated CSV header, USD cents, localized headings and flat JSON");

    await p.goto(host + "/workspace");
    await p.setInputFiles("#file", {name:"statement.json", mimeType:"application/json",
      buffer:Buffer.from(JSON.stringify({invoice:{invoice_number:"0002",currency:"CAD",
        items:[{description:"private-marker",quantity:2,unit_price:"2.50",amount:"5.00"}],
        summary:{subtotal:"5.00",opening_balance:"10.00",payments:"2.00",amount_due:"13.00"}}}))});
    assert.equal(await p.innerText("h1 .amount"), "CAD 13.00");
    await enter("#readFiles summary");
    assert.match(await p.innerText("#readFiles"), /items\[0\].amount/);
    assert.doesNotMatch(await p.innerText("main"), /private-marker/);
    console.log("PASS · nested invoice enters the ordinary review");

    const bill = "Invoice\nInvoice number,A1\nAccount,C1\nCurrency,USD\nDescription,Qty,Rate,Amount\nUsage,1,4,4\nSubtotal,4\nAmount due,4\n";
    await open(bill + "\n" + bill.replace("A1","A2").replace("C1","C2").replaceAll("4","6"));
    await seen("#answer1");
    await enter("#answer1");
    await seen("#undo0");
    assert.match(await text(), /USD 6.00/);
    await enter("#undo0");
    await seen("#answer0");
    await enter("#answer0");
    await seen("#undo0");
    assert.match(await text(), /USD 4.00/);
    await open(bill.replace("Amount due,4", "Payments,1\nAmount due,4"));
    await seen(".fileError");
    assert.match(await text(), /opening balance/);
    assert.match(await text(), /USD 4.00 in new charges/);
    assert(await p.isHidden("#openBatch"));
    const chooser = p.waitForEvent("filechooser");
    await enter("#replace0");
    await (await chooser).setFiles(csv(bill));
    await seen("#openBatch");
    assert.match(await text(), /Replacement 1/);
    assert.doesNotMatch(await text(), /private-marker/);
    console.log("PASS · isolated invoice choice, undo and partial evidence");

    // Two tabs may show the same saved rule. A stale Forget cannot opt back in.
    await open("Line ID,List cost,Billed cost,Currency\n1,70,50,USD");
    await enter("#answer1");
    await enter("#layout0");
    const other = await context.newPage();
    await open("Line ID,Billed cost,List cost,Currency\n2,24,28,USD", other);
    assert.match(await other.innerText("main"), /Used saved layout/);
    await enter("#layout0");
    await other.click("#layout0");
    assert.match(await other.innerText("#layoutStatus"), /changed/);
    assert.equal(await other.evaluate(() => Object.keys(JSON.parse(localStorage.getItem("yawn.spend:layout-1") || "{}")).length), 0);
    await other.click("#openBatch");
    await other.waitForSelector("#fileQuestion");
    assert(await other.isHidden("#clear"));
    assert.deepEqual([...new Set(calls)], ["onboard"]);
    assert.deepEqual(errors, []);
    console.log("PASS · stale layout and changed confirmation across tabs");
  } finally { await browser.close(); }
})().catch(e => {console.error(e);process.exitCode=1;});
