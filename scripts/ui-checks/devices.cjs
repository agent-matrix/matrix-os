// Staying signed in: reload, close and reopen, sign out, and the page inside another site's frame, as on Hugging Face.
//   python scripts/ui-checks/access_server.py 7875 /tmp/key.pem & node scripts/ui-checks/devices.cjs 7875 /tmp/shots
const { chromium } = require(require("child_process").execSync("npm root -g").toString().trim() + "/playwright");
const http = require("http"), [port, D] = [process.argv[2], process.argv[3] || require("os").tmpdir()], U = "http://127.0.0.1:" + port;
let bad = 0; const ck = (n, v) => { if (!v) bad++; console.log((v ? "ok   " : "FAIL ") + n); };
const inside = p => p.waitForSelector("#app:not([hidden])", {timeout: 8000}).then(() => true, () => false);
const login = async (p, keep) => { await p.fill("#token", "o".repeat(40)); if (keep) await p.check("#keep"); const saved = (p.page ? p.page() : p).waitForResponse(r => r.url().endsWith("/api/device/remember")); await p.press("#token", "Enter"); await saved; return inside(p); };
(async () => {
  setTimeout(() => { console.log("TIME"); process.exit(2); }, 60000);
  process.on("unhandledRejection", e => { console.log("CRASH", e.message.slice(0, 300)); process.exit(1); });
  const b = await chromium.launch();
  for (const [n, o] of [["desk", {viewport: {width: 1280, height: 860}}], ["phone", {viewport: {width: 360, height: 740}, colorScheme: "dark"}]]) {
    const c = await b.newContext({...o, permissions: ["clipboard-read", "clipboard-write"]}), p = await c.newPage(), errs = []; p.on("pageerror", e => errs.push(String(e)));
    await p.goto(U); await p.waitForSelector("#loginButton:not([disabled])"); await p.screenshot({path: `${D}/gate-${n}.png`});
    ck(n + " gate fits", await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    ck(n + " signs in", await login(p, true));
    const jar = await c.cookies(), left = await p.evaluate(() => [document.cookie, localStorage.length, sessionStorage.length].join("|"));
    ck(n + " one cookie, hidden from scripts " + (left === "|0|0" ? "" : left), jar.length === 1 && jar[0].httpOnly && jar[0].secure && jar[0].expires > 0 && left === "|0|0");
    await p.reload(); ck(n + " reload stays in", await inside(p));
    const q = await c.newPage(); await p.close(); await q.goto(U + "/#access"); ck(n + " new tab stays in", await inside(q)); ck(n + " key field is empty", (await q.inputValue("#token")) === "");
    await q.screenshot({path: `${D}/devices-${n}.png`, fullPage: true});
    // a remembered login has no key, so the page asks for it in place
    await q.fill("#pmail", "me@example.com"); await q.fill("#pone", "a long fixture password"); await q.fill("#ptwo", "a long fixture password"); await q.fill("#pkey", "x".repeat(40)); await q.click("text=Continue"); await q.waitForSelector("text=That access key was not accepted.");
    await q.fill("#pkey", "o".repeat(40)); await q.click("text=Continue"); await q.waitForSelector("text=MATRIX_ADMIN_PASSWORD_HASH"); ck(n + " password setup with the key in place", true);
    await q.evaluate(() => location.hash = "connectors"); await q.click('[aria-label="Connect Claude Code"]'); await q.fill('[aria-label="Access key"]', "x".repeat(40)); await q.keyboard.press("Enter"); await q.waitForSelector("text=That access key was not accepted.");
    ck(n + " a wrong key shows nothing and keeps the login", !(await q.textContent("#view")).includes("claude mcp add") && await q.isVisible("#app"));
    await q.fill('[aria-label="Access key"]', "o".repeat(40)); await q.keyboard.press("Enter"); await q.waitForSelector("text=claude mcp add"); ck(n + " connector steps with the key in place", !(await q.content()).includes("o".repeat(40)));
    await q.click('[aria-label="Connect Claude app"]'); ck(n + " the key is not kept", await q.isVisible('[aria-label="Access key"]')); ck(n + " connectors fit", await q.evaluate(() => document.documentElement.scrollWidth <= innerWidth)); await q.screenshot({path: `${D}/conn-${n}.png`, fullPage: true});
    await q.click('[aria-label="Connect Claude Code on the web"]'); const kf = q.locator('[aria-label="Access key"]').first(); await kf.fill("o".repeat(40)); await kf.press("Enter"); await q.waitForSelector("text=Copy key");
    await q.screenshot({path: `${D}/web-${n}.png`, fullPage: true}); await q.click("text=Copy key"); ck(n + " copies only the key", await q.evaluate(() => navigator.clipboard.readText()) === "e".repeat(40));
    await fetch(U + "/mcp", {method: "POST", headers: {"Content-Type": "application/json", "X-Matrix-Token": "e".repeat(40)}, body: '{"jsonrpc":"2.0","id":1,"method":"ping"}'});
    await q.waitForSelector("#linkstate:has-text('Connected')", {timeout: 9000}); ck(n + " page shows the connection by itself", true); await q.screenshot({path: `${D}/web-on-${n}.png`, fullPage: true});
    await q.evaluate(() => location.hash = "access");
    await q.click("text=Sign out everywhere"); await q.waitForSelector("text=You are signed out on every device."); await q.reload(); await q.waitForSelector("#loginButton:not([disabled])"); ck(n + " sign out everywhere holds", await q.isHidden("#app"));
    ck(n + " signs in for this visit", await login(q, false)); ck(n + " ends with the browser", (await c.cookies())[0].expires === -1);
    const out = q.waitForResponse(r => r.url().endsWith("/api/device/forget")); if (!await q.isVisible("#out")) await q.click('[aria-controls="sidebar"]'); await q.click("#out"); await out; await q.reload(); await q.waitForSelector("#loginButton:not([disabled])"); ck(n + " sign out holds", await q.isHidden("#app") && !(await c.cookies()).length);
    ck(n + " no script errors " + errs.join("; "), !errs.length); await c.close();
  }
  // "localhost" and "127.0.0.1" are different sites, so this frame is a third-party one
  const host = http.createServer((_q, r) => { r.setHeader("Content-Type", "text/html"); r.end(`<iframe src="${U}" style="width:1200px;height:800px"></iframe>`); }).listen(0);
  const f = await (await b.newContext({viewport: {width: 1240, height: 860}})).newPage(), at = "http://localhost:" + host.address().port;
  const frame = async () => (await f.waitForSelector("iframe")).contentFrame();
  // the page allows only Hugging Face as its frame, so that one rule is lifted for this stand-in
  await f.route(U + "/", async r => { const a = await r.fetch(), h = a.headers(); h["content-security-policy"] = h["content-security-policy"].replace(/;?\s*frame-ancestors[^;]*/, ""); await r.fulfill({response: a, headers: h}); });
  await f.goto(at); let x = await frame(); await x.waitForSelector("#loginButton:not([disabled])"); ck("frame signs in", await login(x, true));
  await f.goto(at); x = await frame(); ck("frame stays in after a reload", await inside(x));
  await b.close(); host.close(); process.exit(bad ? 1 : 0);
})().catch(e => { console.log("CRASH", e.message.slice(0, 500)); process.exit(1); });
