// Read-only browser checks with deterministic partial service and task responses.
// Run against scripts/preview_dashboard.py with node scripts/ui-checks/overview.cjs 7861
const assert = require("node:assert/strict");
const {launch, previewPage} = require("./browser.cjs");
const origin = "http://127.0.0.1:" + (process.argv[2] || 7861);

async function check(browser) {
  const page = await previewPage(browser, origin, {viewport: {width: 1024, height: 768}});
  page.setDefaultTimeout(8000);
  const errors = [];
  page.on("pageerror", e => errors.push(e.message));
  const select = path => page.click('nav a[href="#' + path + '"]');
  const fit = () => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth);
  const visible = selector => page.waitForSelector(selector, {state: "visible"});
  // Simulate an inaccessible probe, then an outage and a recovery.
  let state = "unknown";
  await page.route("**/api/services", route => route.fulfill({json: {
    checked_at: new Date().toISOString(),
    items: [{name:"Catalog", id:"search", state, detail:state, about:"Catalog search"}]
  }}));
  // Exercise the real cursor API with an intentionally tiny first page.
  await page.route("**/v1/tasks", async route => {
    const response = await route.fetch();
    const {tasks} = await response.json();
    await route.fulfill({json: {tasks: tasks.slice(0, 1), next_after: tasks[0].id}});
  });
  await page.goto(origin);
  await page.fill("#token", "o".repeat(40));
  await page.press("#token", "Enter");
  await visible(".hero.warn");
  await visible('a.metric[href="#tasks"] b:has-text("+")');
  assert(await page.isHidden("#menu") && await page.isVisible("#sidebar"));
  await page.click("#classic");
  assert(await page.isHidden(".banner.ok"));
  await page.click("#classic");
  state = "down";
  await page.click("#refresh");
  await visible(".hero.bad");
  await page.getByRole("button", {name:"Get help"}).first().click();
  await visible("#ask");
  assert.match(await page.inputValue("#ask"), /Status: down/);
  console.log("ok   unverified and down are distinct, help opens a draft");

  await select("tasks");
  await page.getByText("Load more tasks").click();
  await page.waitForFunction(() => document.querySelectorAll(".task").length > 1);
  await page.getByRole("button", {name:"Done", exact:true}).click();
  state = "ok";
  await select("overview");
  await page.click("#refresh");
  await visible(".hero.ok");
  await page.click('a.metric[href="#tasks"]');
  await visible('.filters button[aria-pressed=true]:has-text("Open")');
  await select("decisions");
  await page.getByText("QA passed", {exact:true}).click();
  await visible("h2:has-text('Verification passed')");
  await select("overview");
  await page.click('a.textlink[href="#decisions"]');
  await visible('.filters button[aria-pressed=true]:has-text("Pending")');
  await page.locator(".os-row button").first().click();
  await visible("#detail .goal");
  console.log("ok   pagination, recovery, task and decision filters, task details");

  for (const section of ["agents", "repositories"]) {
    await select(section);
    await page.locator("summary.os-row").first().click();
    await page.locator("details[open] .task").first().click();
    await visible("#detail .goal");
  }
  await select("overview");
  await page.click("button.textlink");
  assert(await page.locator("button.os-row").count() > 4);
  await page.locator("button.os-row").first().click();
  await visible("#detail .goal");
  console.log("ok   assignments, targets and activity open the task history");

  await page.setViewportSize({width:320, height:680});
  await page.click("#menu");
  assert(await page.evaluate(() => document.querySelector("main").inert));
  await page.keyboard.press("Shift+Tab");
  assert.equal(await page.evaluate(() => document.activeElement.id), "out");
  await page.keyboard.press("Tab");
  assert.equal(await page.evaluate(() => document.activeElement.id), "closeMenu");
  await select("overview");
  await visible(".hero");
  assert(await fit());
  await page.click("#menu");
  await select("repositories");
  await visible("summary.os-row");
  assert(await fit());
  await page.click("#menu");
  await page.setViewportSize({width:1024, height:768});
  await page.waitForFunction(() => !document.querySelector("main").inert);
  assert(await page.isVisible("#sidebar") && await page.isHidden("#menu") && await fit());
  assert.deepEqual(errors, []);
  console.log("ok   keyboard focus, 320px phone and return to desktop");
}

(async () => {
  const browser = await launch();
  try { await check(browser); } finally { await browser.close(); }
})().catch(err => { console.error(err); process.exitCode = 1; });
