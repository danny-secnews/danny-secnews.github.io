// Local Chrome integration checks. Only files in docs/ are served. No external requests.
const {chromium} = require("playwright-core");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const docs = path.resolve(__dirname, "../docs");
const base = "http://localhost/";
const archive = JSON.parse(fs.readFileSync(path.join(docs, "data/archive.json")));
const dates = archive.map(r => r.date).sort().reverse();
const [latest, prior] = dates;
const older = dates.find(d => Date.parse(latest) - Date.parse(d) >= 8 * 86400000);
const issue = d => "data/" + d + ".json";

async function check(browser, name, run) {
  const page = await browser.newPage({viewport:{width:390, height:860}, timezoneId:"Asia/Seoul"});
  page.setDefaultTimeout(7000);
  const errors = [], calls = [], rules = new Map();
  page.on("pageerror", e => errors.push(e.message));
  await page.route("**/*", async route => {
    const url = new URL(route.request().url());
    const file = url.pathname.slice(1) || "index.html";
    const full = path.resolve(docs, file);
    if (url.origin + "/" !== base || !full.startsWith(docs + path.sep)) return route.abort();
    calls.push(file);
    const rule = rules.get(file);
    if (rule && await rule(route)) return;
    await route.fulfill({path:full});
  });
  try {
    await run(page, rules, calls);
    assert.deepEqual(errors, []);
    console.log("OK", name);
  } finally {
    await page.close();
  }
}

function hold(rules, file) {
  let release;
  const gate = new Promise(resolve => { release = resolve; });
  rules.set(file, async () => { await gate; return false; });
  return release;
}
function fail(rules, file) {
  rules.set(file, async route => { await route.fulfill({status:503}); return true; });
}

(async () => {
  const browser = await chromium.launch({channel:"chrome", headless:true});
  try {
    await check(browser, "Week requests start without a font or timer deadline", async (page, rules, calls) => {
      const releaseFont = hold(rules, "assets/fonts/ko-common.woff2");
      const releaseIssue = hold(rules, issue(latest));
      try {
        const now = Date.now();
        await page.clock.install({time:new Date(now)});
        await page.clock.pauseAt(new Date(now + 1000));
        await page.goto(base, {waitUntil:"domcontentloaded"});
        await page.evaluate(() => { void document.fonts.load('500 16px "SecNews Sans"', "보안"); });
        assert.equal(await page.evaluate(() => document.fonts.status), "loading");
        assert.ok(!calls.includes(issue(prior)));
        const requested = page.waitForRequest(base + issue(prior));
        releaseIssue();
        await requested;
        assert.ok(await page.locator("#articles a").count());
      } finally {
        releaseIssue();
        releaseFont();
        await page.clock.resume();
      }
      await page.waitForLoadState("networkidle");
      assert.equal(calls.filter(n => n === issue(prior)).length, 1);
    });
    await check(browser, "Common and extended symbols use the new subsets", async (page, rules, calls) => {
      await page.goto(base);
      await page.evaluate(async () => {
        await document.fonts.load('500 16px "SecNews Sans"', "← SecNews 123 →");
        await document.fonts.load('700 16px "SecNews Sans"', "ñ");
      });
      for (const file of ["core-v2", "signs-v2"]) {
        assert.equal(calls.filter(n => n === "assets/fonts/" + file + ".woff2").length, 1);
      }
      assert.ok(!calls.includes("assets/fonts/core.woff2"));
    });
    await check(browser, "Slow fonts allow reading before the original weights return", async (page, rules) => {
      const release = hold(rules, "assets/fonts/ko-common.woff2");
      try {
        await page.goto(base, {waitUntil:"domcontentloaded"});
        await page.waitForSelector("#articles a");
        const weight = selector => page.locator(selector).evaluate(el => getComputedStyle(el).fontWeight);
        assert.equal(await weight("h1"), "700");
        assert.equal(await weight(".date-field"), "500");
        // A stalled font must not keep the prior days queued indefinitely.
        await page.waitForSelector("#advisories li:not(.loading)");
        assert.equal(await page.evaluate(() => document.fonts.status), "loading");
        await page.waitForSelector("html:not(.fonts-pending)");
        assert.equal(await weight("h1"), "790");
        assert.equal(await weight(".date-field"), "580");
      } finally {
        release();
      }
      await page.evaluate(async () => { await document.fonts.ready; });
      assert.equal(await page.isVisible("#articles a"), true);
    });
    await check(browser, "Changing dates cancels deferred week requests", async (page, rules, calls) => {
      const releaseFont = hold(rules, "assets/fonts/ko-common.woff2");
      const releaseIssue = hold(rules, issue(latest));
      try {
        await page.goto(base, {waitUntil:"domcontentloaded"});
        await page.waitForFunction(() => document.fonts.status === "loading" && !document.querySelector("#date").disabled);
        assert.equal(await page.isVisible("#share"), false);
        await page.evaluate(date => {
          const observer = new MutationObserver(() => {
            if (!document.querySelector("#articles a")) return;
            observer.disconnect();
            const picker = document.querySelector("#date");
            picker.value = date;
            picker.dispatchEvent(new Event("change"));
          });
          observer.observe(document.querySelector("#articles"), {childList:true});
        }, older);
        releaseIssue();
        await page.waitForSelector("#advisories li:not(.loading)");
        assert.equal(await page.inputValue("#date"), older);
        assert.equal(await page.isVisible("#share"), true);
      } finally {
        releaseIssue();
        releaseFont();
      }
      await page.waitForLoadState("networkidle");
      assert.equal(calls.includes(issue(prior)), false);
      assert.equal(calls.filter(n => n === issue(older)).length, 1);
    });
    await check(browser, "Failed font requests preserve the original styling and articles", async (page, rules, calls) => {
      fail(rules, "assets/fonts/ko-common.woff2");
      await page.goto(base);
      assert.ok(calls.includes("assets/fonts/ko-common.woff2"));
      await page.waitForSelector("html:not(.fonts-pending)");
      await page.waitForSelector("#articles a");
      assert.equal(await page.locator("h1").evaluate(el => getComputedStyle(el).fontWeight), "790");
    });
    await check(browser, "Slow prior day, search fallback and filter persistence", async (page, rules, calls) => {
      const release = hold(rules, issue(prior));
      fail(rules, "data/search/catalog.json");
      await page.goto(base, {waitUntil:"domcontentloaded"});
      await page.waitForSelector("#articles a");
      await page.click("#grades [data-id=important]");
      const titles = await page.locator("#articles h3").allTextContents();
      await page.click("#search-open");
      await page.waitForFunction(() => document.querySelector("#info").textContent.includes("주간 자료 확인 중"));
      release();
      await page.waitForFunction(() => document.querySelector("#info").textContent.includes("–"));
      await page.click("#close-dialog");
      assert.equal(await page.getAttribute("#grades [data-id=important]", "aria-pressed"), "true");
      assert.deepEqual(await page.locator("#articles h3").allTextContents(), titles);
      for (const f of ["data/manifest.json", issue(latest), issue(prior)]) {
        assert.equal(calls.filter(n => n === f).length, 1, f);
      }
    });

    await check(browser, "Out-of-order navigation and requested archive date", async (page, rules, calls) => {
      const release = hold(rules, issue(latest));
      await page.goto(base, {waitUntil:"domcontentloaded"});
      await page.selectOption("#date", older);
      await page.waitForSelector("#articles a");
      const titles = await page.locator("#articles h3").allTextContents();
      release();
      await page.waitForLoadState("networkidle");
      assert.equal(await page.inputValue("#date"), older);
      assert.deepEqual(await page.locator("#articles h3").allTextContents(), titles);
      assert.equal(await page.isVisible("#action-panel"), false);
      calls.length = 0;
      await page.goto(base + "?date=" + older, {waitUntil:"networkidle"});
      assert.equal(calls.includes(issue(latest)), false);
      assert.equal(calls.filter(n => n === issue(older)).length, 1);
    });

    for (const d of [prior, latest]) {
      await check(browser, "Failed issue and recovery " + d, async (page, rules) => {
        fail(rules, issue(d));
        await page.goto(base + "?date=invalid", {waitUntil:"networkidle"});
        await page.waitForSelector("#notice button");
        assert.equal(await page.isVisible("#articles a"), d !== latest);
        rules.delete(issue(d));
        await page.click("#notice button");
        await page.waitForSelector("#articles a");
        await page.waitForLoadState("networkidle");
        assert.equal(await page.isVisible("#notice button"), false);
      });
    }

    await check(browser, "Manifest failure retains direct daily link", async (page, rules) => {
      fail(rules, "data/manifest.json");
      await page.goto(base);
      await page.waitForSelector('#notice a[href="daily/"]');
      assert.equal(await page.isVisible("#action-panel"), false);
    });
  } finally {
    await browser.close();
  }
})().catch(e => { console.error(e); process.exitCode = 1; });
