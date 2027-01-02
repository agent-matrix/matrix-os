// Run with node scripts/ui-checks/login.cjs 7861 against the local password-enabled
// preview. Provide PREVIEW_EMAIL and PREVIEW_PASSWORD using disposable test data.
const assert = require("node:assert/strict");
const port = process.argv[2] || "7861";
const origin = "http://127.0.0.1:" + port;
const {PREVIEW_EMAIL: email, PREVIEW_PASSWORD: password} = process.env;
// Keep preview credentials out of subprocess environments and Playwright's debug logs.
delete process.env.PREVIEW_EMAIL;
delete process.env.PREVIEW_PASSWORD;
delete process.env.DEBUG;
const {launch, previewPage} = require("./browser.cjs");
const key = "o".repeat(40); // preview_dashboard.py operator
let phase = "configuration";

async function check(browser, mobile) {
  const layout = mobile ? "phone, dark" : "desktop, light";
  const step = name => { phase = layout + " / " + name; };
  step("preview");
  const page = await previewPage(browser, origin, {
    viewport: mobile ? {width: 320, height: 720} : {width: 1360, height: 900},
    isMobile: mobile, hasTouch: mobile, colorScheme: mobile ? "dark" : "light"
  });
  page.setDefaultTimeout(8000);
  let pageError = false;
  const secrets = [email, password, key];
  const urls = [];
  page.on("pageerror", () => { pageError = true; });
  page.on("request", req => urls.push(req.url()));
  for (const endpoint of ["/api/services", "/api/workflows"]) {
    await page.route(origin + endpoint, r => r.fulfill({json: {items: []}}));
  }
  const noStorage = async () => {
    assert(await page.evaluate(async () =>
      localStorage.length === 0 && sessionStorage.length === 0 && !(await indexedDB.databases()).length));
    // at most the remembered-browser cookie, which no script can read
    assert((await page.context().cookies()).every(c => c.name === "__Host-matrix_device" && c.httpOnly && c.secure));
  };
  const submit = async path => {
    const [response] = await Promise.all([
      page.waitForResponse(origin + path),
      page.click('#auth button[type="submit"]')
    ]);
    return response;
  };
  const signOut = async () => {
    if (mobile) await page.click("#menu");
    await page.click("#out");
    await page.waitForSelector("#gate");
    assert(await page.isHidden("#app"));
    await noStorage();
  };
  await page.goto(origin);
  await page.waitForSelector("#password");
  assert(await page.isHidden("#token"));
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  await page.click("#togglePassword");
  assert.equal(await page.getAttribute("#password", "type"), "text");
  await page.click("#togglePassword");
  assert.equal(await page.getAttribute("#password", "type"), "password");
  step("switching login methods");
  await page.fill("#password", "discard on switch");
  await page.click("#keyMode");
  assert(!await page.inputValue("#password"));
  await page.fill("#token", "discard on switch");
  await page.click("#toggleToken");
  assert.equal(await page.getAttribute("#token", "type"), "text");
  await page.click("#passwordMode");
  assert(!await page.inputValue("#token"));
  assert.equal(await page.getAttribute("#token", "type"), "password");

  if (!mobile) {
    step("generic failure");
    const wrong = (password.startsWith("A") ? "B" : "A") + Array.from(password).slice(1).join("");
    secrets.push(wrong);
    const fail = async address => {
      await page.fill("#email", address);
      await page.fill("#password", wrong);
      const response = await submit("/api/login");
      assert.equal(response.status(), 401);
      await page.waitForSelector("#msg:not(:empty)");
      assert(await page.isHidden("#app"));
      return page.textContent("#msg");
    };
    const message = await fail(email);
    assert(message && message === await fail("other-" + email));
  }

  step("password session");
  await page.fill("#email", email);
  await page.fill("#password", password);
  const [session, login] = await Promise.all([
    page.waitForResponse(origin + "/api/session"), submit("/api/login")
  ]);
  assert(login.ok() && login.request().method() === "POST");
  const id = (await login.json()).session;
  assert(typeof id === "string" && id.length > 0 && id !== key);
  secrets.push(id);
  const headers = session.request().headers();
  assert(session.ok() && headers["x-matrix-session"] === id && !headers["x-matrix-token"]);
  await page.waitForSelector("#app");
  assert.equal(await page.textContent("#me"), "operator");
  assert(!await page.inputValue("#password"));
  await noStorage();

  step("logout and revocation");
  const [logout] = await Promise.all([page.waitForResponse(origin + "/api/logout"), signOut()]);
  assert(logout.ok() && logout.request().headers()["x-matrix-session"] === id);
  const status = await page.evaluate(async sessionID =>
    (await fetch("/api/session", {headers: {"X-Matrix-Session": sessionID}})).status, id);
  assert.equal(status, 401);

  step("server-side expiry on refresh");
  await page.fill("#email", email);
  await page.fill("#password", password);
  const renewed = (await (await submit("/api/login")).json()).session;
  assert(renewed && renewed !== id);
  secrets.push(renewed);
  await page.waitForSelector("#app");
  await page.waitForFunction(() => document.querySelector("#me").textContent === "operator");
  const revoke = sessionID => page.evaluate(async value =>
    (await fetch("/api/logout", {method: "POST", headers: {
      "X-Matrix-Session": value, "Content-Type": "application/json"
    }, body: "{}"})).ok, sessionID);
  assert(await revoke(renewed));
  // a remembered browser gets a new session by itself
  const [reopened] = await Promise.all([
    page.waitForResponse(origin + "/api/device/open"), page.click("#refresh")
  ]);
  const again = (await reopened.json()).session;
  assert(again && again !== renewed);
  secrets.push(again);
  await page.waitForSelector("#app");
  await page.waitForFunction(() => document.querySelector("#me").textContent === "operator");
  // without the cookie it has to sign in again
  await page.context().clearCookies();
  assert(await revoke(again));
  await page.click("#refresh");
  await page.waitForSelector("#gate");
  assert(await page.isHidden("#app") && !(await page.textContent("#me")));
  assert.match(await page.textContent("#msg"), /expired/);

  step("key fallback");
  await page.click("#keyMode");
  await page.waitForSelector("#token");
  assert(await page.isHidden("#password") && await page.isHidden("#email"));
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  await page.fill("#token", key);
  const fallback = await submit("/api/session");
  const keyHeaders = fallback.request().headers();
  assert(fallback.ok() && keyHeaders["x-matrix-token"] === key && !keyHeaders["x-matrix-session"]);
  await page.waitForSelector("#app");
  assert.equal(await page.textContent("#me"), "operator");
  assert(!await page.inputValue("#token"));
  await noStorage();
  await signOut();
  await page.reload();
  await page.waitForSelector("#password");
  assert(!await page.inputValue("#password") && !await page.inputValue("#token"));
  step("credential hygiene");
  assert(!pageError);
  for (const url of urls) {
    assert(new URL(url).origin === origin);
    const decoded = decodeURIComponent(url.replace(/\+/g, " "));
    assert(!secrets.some(value => url.includes(value) || decoded.includes(value)));
  }
  await page.context().close();
  console.log("ok   " + layout + " password, logout, access key, fresh start");
}

(async () => {
  assert(email && password && /^\d+$/.test(port) && +port > 0 && +port <= 65535);
  const browser = await launch();
  try {
    await check(browser, false);
    await check(browser, true);
  } finally { await browser.close(); }
})().catch(() => {
  // Playwright diagnostics may contain filled values or request headers.
  console.error("Login check failed at " + phase);
  process.exitCode = 1;
});
