const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const [base, price, old] = process.argv.slice(2);
const legacy = +old === 1,
  priced = +price > 0,
  url = base + "/inbox";
async function main() {
  const b = await chromium.launch({
    executablePath: process.env.CHROMIUM,
    args: ["--enable-precise-memory-info"],
  });
  try {
    const p = await b.newPage({
      viewport: { width: 1440, height: 960 },
      reducedMotion: "reduce",
    });
    p.setDefaultTimeout(10000);
    const errors = [],
      steps = {};
    p.on("pageerror", (e) => errors.push(e.message));
    await p.route("**/*", (r) => {
      const u = r.request().url();
      if (u.startsWith(base + "/") || /^(data|blob):/.test(u))
        return r.continue();
      errors.push("Outside loopback");
      return r.abort();
    });
    const click = (s) => p.click("#" + s);
    const wait = (s) =>
      p.waitForFunction(
        (id) => document.getElementById(id)?.getClientRects().length > 0,
        s,
      );
    const paints = () =>
      p.evaluate(
        () =>
          new Promise((ok) =>
            requestAnimationFrame(() => requestAnimationFrame(() => ok())),
          ),
      );
    async function timed(name, fn) {
      await p.evaluate(() => performance.clearResourceTimings());
      const start = performance.now();
      await fn();
      await paints();
      const totalMs = +(performance.now() - start).toFixed(3);
      const sample = await p.evaluate(() => {
        const post = performance
          .getEntriesByType("resource")
          .filter((r) => r.name.endsWith("/opportunities"));
        return {
          requests: post.length,
          responseBodyBytes: post.reduce((n, r) => n + r.encodedBodySize, 0),
          downloadMs: +post
            .reduce((n, r) => n + r.responseEnd - r.responseStart, 0)
            .toFixed(3),
          lastResponseToPaintMs: post.length
            ? +(
                performance.now() - Math.max(...post.map((r) => r.responseEnd))
              ).toFixed(3)
            : 0,
          httpMs: +post.reduce((n, r) => n + r.duration, 0).toFixed(3),
          jsHeapMiB: +(performance.memory.usedJSHeapSize / 2 ** 20).toFixed(2),
        };
      });
      (steps[name] ??= []).push({ totalMs, ...sample });
    }
    async function load() {
      await p.goto(url);
      await wait(
        legacy
          ? priced
            ? "preview"
            : "evidence"
          : priced
            ? "planPreview"
            : "editGoal",
      );
    }
    await timed("cold", load);
    for (let i = 0; i < 5; i++) await timed("warm", load);
    if (priced) {
      for (let i = 0; i < 5; i++) {
        if (!legacy) {
          await click("editGoal");
          await p.fill("#reserve", String(i + 1));
          await timed("edit", async () => {
            const response = p.waitForResponse(
              (r) =>
                r.url().endsWith("/opportunities") &&
                ["overview", "plan"].includes(r.request().postDataJSON().op),
            );
            await click("applyGoal");
            await (await response).finished();
            await wait("planPreview");
          });
        }
        await timed("preview", async () => {
          await click(legacy ? "preview" : "planPreview");
          await wait(legacy ? "approve" : "planApprove");
        });
        await p.keyboard.press("Escape");
        await p.locator("dialog[open]").waitFor({ state: "hidden" });
      }
    }
    await p.locator('nav a[href="#usage"]').click();
    await wait("results");
    if (!legacy) await click("filters");
    const field = priced ? "team" : "provider";
    await wait(field);
    for (let i = 0; i < 5; i++) {
      const value = (priced ? ["Support", "Finance"] : ["OpenAI", "Anthropic"])[
        i % 2
      ];
      const before = await p.innerText("#results");
      await timed("filter", async () => {
        await p.selectOption("#" + field, { label: value });
        await p.waitForFunction(
          (before) => document.querySelector("#results")?.innerText !== before,
          before,
        );
        await p.waitForSelector("#results tbody");
      });
    }
    assert.deepEqual(errors, []);
    console.log(JSON.stringify({ chromium: b.version(), steps }));
  } finally {
    await b.close();
  }
}
main().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
