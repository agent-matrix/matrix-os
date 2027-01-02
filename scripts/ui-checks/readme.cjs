// Takes the pictures for README.md. Start it with: python scripts/readme_screenshots.py
const { chromium } = require(require("child_process").execSync("npm root -g").toString().trim() + "/playwright");
const [port, D] = process.argv.slice(2), U = "http://127.0.0.1:" + port, KEY = "operator-sample-".padEnd(40, "x");
// The page itself is never retouched: it only gets a window frame and a background.
const frame = (shots, w, h, css) => `<style>*{box-sizing:border-box}body{margin:0;width:${w}px;height:${h}px;display:flex;align-items:center;justify-content:center;gap:44px;
  background:radial-gradient(60% 80% at 78% 8%,#12503466,transparent),radial-gradient(50% 70% at 12% 96%,#0d3b2c80,transparent),linear-gradient(160deg,#0a1411,#050908)}
  figure{margin:0;overflow:hidden;border:1px solid #2c3b37;box-shadow:0 30px 80px #000c,0 0 0 1px #0008;background:#0b0f10}figure img{display:block;width:100%}
  .win{border-radius:14px}.win header{height:38px;display:flex;align-items:center;gap:8px;padding:0 16px;background:#161c1d;border-bottom:1px solid #283031}.win header i{width:11px;height:11px;border-radius:50%;background:#3a4645}
  .tel{border-radius:38px;border:8px solid #1b2322}${css || ""}</style>` +
  shots.map(s => `<figure class="${s.phone ? "tel" : "win"}" style="width:${s.w}px">${s.phone ? "" : "<header><i></i><i></i><i></i></header>"}<img src="data:image/png;base64,${s.png.toString("base64")}"></figure>`).join("");
(async () => {
  setTimeout(() => { console.log("TIME"); process.exit(2); }, 90000);
  const b = await chromium.launch(), errs = [];
  const open = async o => {
    const c = await b.newContext({deviceScaleFactor: 2, colorScheme: "dark", reducedMotion: "reduce", ...o}), p = await c.newPage(); p.setDefaultTimeout(9000);
    p.on("pageerror", e => errs.push(String(e)));
    await p.goto(U); await p.waitForSelector("#loginButton:not([disabled])"); await p.fill("#token", KEY); await p.press("#token", "Enter"); await p.waitForSelector("#app:not([hidden])"); await p.waitForTimeout(1500); return p;
  };
  const go = async (p, hash, wait) => { await p.evaluate(h => { location.hash = h; }, hash); await p.waitForSelector(wait); await p.evaluate(() => scrollTo(0, 0)); await p.mouse.move(2, 2); await p.waitForTimeout(500); };
  const save = async (name, w, h, shots) => { const p = await (await b.newContext({viewport: {width: w, height: h}, deviceScaleFactor: 1.5})).newPage(); await p.setContent(frame(shots, w, h)); await p.waitForTimeout(200); await p.screenshot({path: `${D}/${name}.png`}); await p.close(); console.log("saved " + name); };

  const p = await open({viewport: {width: 1360, height: 850}});
  await save("command-center-desktop", 1400, 960, [{w: 1280, png: await p.screenshot()}]);
  await go(p, "connectors", "text=Claude Code on your computer");
  await p.click('[aria-label="Connect Claude Code on your computer"]'); await p.waitForSelector("text=You will use PowerShell"); await p.click("#sheet >> text=Next"); await p.click("#sheet >> text=It is installed"); await p.waitForSelector("#sheet >> text=Copy command"); await p.mouse.move(2, 2); await p.waitForTimeout(300);
  await save("connector-wizard", 1400, 960, [{w: 1280, png: await p.screenshot()}]); await p.click("#sheetClose");
  await go(p, "access", '[aria-label="Manage claude-code"]');
  await save("access", 1400, 960, [{w: 1280, png: await p.screenshot()}]);
  await p.click('[aria-label="Manage claude-code"]'); await p.waitForSelector("#sheet[open]"); await p.mouse.move(2, 2); await p.waitForTimeout(300);
  await save("permissions", 1400, 960, [{w: 1280, png: await p.screenshot()}]); await p.click("#sheetClose");
  await go(p, "decisions", "h1:has-text('Decisions')"); await p.click("text=Inspect"); await p.waitForSelector("text=The retry works"); await p.evaluate(() => scrollTo(0, 0)); await p.mouse.move(2, 2); await p.waitForTimeout(500);
  await save("task-evidence", 1400, 960, [{w: 1280, png: await p.screenshot()}]);

  const m = await open({viewport: {width: 390, height: 800}, isMobile: true, hasTouch: true}), one = await m.screenshot();
  await go(m, "connectors", "text=Claude Code on your computer"); const two = await m.screenshot();
  await m.click('[aria-label="Connect Claude Code on the web"]'); await m.waitForSelector("text=A secure form opens"); await m.click("#sheet >> text=Next"); await m.waitForSelector("#sheet >> text=Copy key"); await m.waitForTimeout(300);
  await save("command-center-mobile", 1400, 900, [{phone: 1, w: 380, png: one}, {phone: 1, w: 380, png: two}, {phone: 1, w: 380, png: await m.screenshot()}]);
  await b.close(); if (errs.length) console.log("ERRORS " + errs.join("; ")); process.exit(errs.length ? 1 : 0);
})().catch(e => { console.log("FAIL " + e.message.slice(0, 500)); process.exit(1); });
