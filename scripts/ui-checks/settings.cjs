// Browser check of Settings against sample data. Needs Playwright (npm i -g playwright).
//   SPACE_ID=example/space python scripts/preview_dashboard.py 7861 &   node scripts/ui-checks/settings.cjs 7861 /tmp/shots
const { chromium } = require(require("child_process").execSync("npm root -g").toString().trim() + "/playwright");
const D=process.argv[3]||require("os").tmpdir(), U="http://127.0.0.1:"+(process.argv[2]||7861);
let bad=0; const ck=(n,v)=>{ if(!v) bad++; console.log((v?"ok   ":"FAIL ")+n); };
(async()=>{ setTimeout(()=>{console.log("TIME");process.exit(2)},45000); const b=await chromium.launch(), errs=[];
 for (const [n,o] of [["desk",{viewport:{width:1280,height:900},deviceScaleFactor:2}],["phone",{viewport:{width:390,height:844},deviceScaleFactor:2,colorScheme:"dark"}]]) {
  const p=await (await b.newContext(o)).newPage(); p.setDefaultTimeout(9000); p.on("pageerror",e=>errs.push(e.message));
  await p.goto(U+"/#connectors"); await p.fill("#token","o".repeat(40)); await p.press("#token","Enter");
  await p.click("text=See all services"); await p.waitForSelector(".svc"); await p.waitForFunction(()=>document.querySelectorAll(".svc .tag").length>=9); ck(n+" live states appear",true);
  const links=await p.$$eval(".svc a.btn",a=>a.map(x=>[x.getAttribute("aria-label"),x.href,x.target,x.rel]));
  ck(n+" every service has a link", links.length===13&&links.every(l=>l[1].startsWith("https://")&&l[2]==="_blank"&&/noopener/.test(l[3])));
  ck(n+" no overflow", await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  await p.screenshot({path:`${D}/settings-${n}.png`,fullPage:true});
  await p.click("text=Sign out"); ck(n+" nothing left", await p.locator(".svc").count()===0);
  await p.fill("#token","e".repeat(40)); await p.press("#token","Enter"); await p.waitForSelector("#app:not([hidden])"); ck(n+" hidden for others", await p.isHidden("#nav-settings"));
 }
 ck("no script errors "+errs.join("; "), !errs.length); await b.close(); process.exit(bad?1:0); })().catch(e=>{console.log("CRASH",e.message.slice(0,300));process.exit(1)});
