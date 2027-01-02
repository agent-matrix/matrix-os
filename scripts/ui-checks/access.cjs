// The approval window for an assistant's terminal access. Needs Playwright and the test server:
//   python scripts/ui-checks/access_server.py 7875 /tmp/key.pem & node scripts/ui-checks/access.cjs 7875 /tmp/key.pem /tmp/shots
const { chromium } = require(require("child_process").execSync("npm root -g").toString().trim() + "/playwright");
const [port, key, D] = [process.argv[2], process.argv[3], process.argv[4] || require("os").tmpdir()], U = "http://127.0.0.1:" + port;
let bad = 0; const ck = (n, v) => { if (!v) bad++; console.log((v ? "ok   " : "FAIL ") + n); };
const tool = async (name, args) => { const r = await fetch(U + "/mcp", {method: "POST", headers: {"Content-Type": "application/json", "X-Matrix-Token": "e".repeat(40)}, body: JSON.stringify({jsonrpc: "2.0", id: 1, method: "tools/call", params: {name, arguments: args}})}); const j = await r.json(); return j.result.content[0].text; };
(async () => {
  setTimeout(() => { console.log("TIME"); process.exit(2); }, 70000);
  const b = await chromium.launch();
  for (const [n, o] of [["desk", {viewport: {width: 1280, height: 900}, deviceScaleFactor: 2}], ["phone", {viewport: {width: 390, height: 844}, deviceScaleFactor: 2, colorScheme: "dark"}]]) {
    const p = await (await b.newContext(o)).newPage(), errs = []; p.on("pageerror", e => errs.push(String(e))); p.on("console", m => m.type() === "error" && !/400/.test(m.text()) && errs.push(m.text()));
    await p.goto(U); await p.fill("#token", "o".repeat(40)); await p.press("#token", "Enter"); await p.waitForSelector("#app:not([hidden])");
    const ask = JSON.parse(await tool("terminal_request", {reason: "Read the logs to find why search is slow. <b>x</b>"}));
    await p.waitForSelector("#grant[open]", {timeout: 12000}); ck(n + " opens by itself", true);
    ck(n + " reason is plain text", (await p.textContent("#gwhy")).includes("<b>x</b>"));
    ck(n + " code is not shown", !(await p.textContent("#grant")).includes(ask.code));
    ck(n + " fits", await p.evaluate(() => document.querySelector("#grant").scrollWidth <= innerWidth && document.documentElement.scrollWidth <= innerWidth));
    await p.screenshot({path: `${D}/access-${n}.png`});
    await p.keyboard.press("Escape"); ck(n + " needs a decision", await p.evaluate(() => document.querySelector("#grant").open));
    await p.setInputFiles("#gkey", key); await p.fill("#gcode", "AAAAAA"); await p.click("#ggo"); await p.waitForSelector("text=not the code the assistant shows");
    await p.fill("#gcode", ask.code); await p.click("#ggo"); await p.waitForSelector("#grant", {state: "hidden"});
    ck(n + " command runs", JSON.parse(await tool("terminal_run", {access: ask.access, command: "uptime"})).output.includes("up 3 days"));
    await p.evaluate(() => location.hash = "terminal"); await p.waitForSelector("text=claude-code on Hub", {timeout: 12000}); await p.click("text=Log of requests and commands"); await p.waitForSelector("code:has-text('uptime')", {timeout: 12000});
    await p.screenshot({path: `${D}/access-log-${n}.png`, fullPage: true});
    await p.click("text=Stop now"); await p.waitForSelector("text=No assistant has access now");
    ck(n + " stopped", (await tool("terminal_run", {access: ask.access, command: "id"})).includes("ended this access"));
    await p.evaluate(() => location.hash = "access"); await p.click("text=Set up"); await p.fill("#pmail", "me@example.com"); await p.fill("#pone", "a long fixture password"); await p.fill("#ptwo", "a long fixture passwore"); await p.click("#sheet >> text=Continue"); await p.waitForSelector("text=The passwords are different");
    await p.fill("#ptwo", "a long fixture password"); await p.click("#sheet >> text=Continue"); await p.waitForSelector("text=Save 1 of"); let shown = ""; for (let i = 0; i < 4 && !shown.includes("$argon2id$"); i++) { shown += await p.textContent("#sheetBody"); if (!shown.includes("$argon2id$")) await p.click("#sheet >> text=Next"); }
    ck(n + " password setup shows only the hash", shown.includes("$argon2id$") && !shown.includes("fixture password") && !shown.includes("MATRIX_ADMIN_IDENTITY"));
    ck(n + " access page fits", await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth)); await p.screenshot({path: `${D}/setup-${n}.png`, fullPage: true});
    ck(n + " no script errors " + errs.join("; "), !errs.length); await p.close();
  }
  await b.close(); process.exit(bad ? 1 : 0);
})().catch(e => { console.log("CRASH", e.message.slice(0, 400)); process.exit(1); });
