// Browser check of the connector wizards, the people page and "Get help" against sample data. Needs Playwright (npm i -g playwright).
//   SPACE_ID=example/space SPACE_HOST=example.hf.space HF_READ_TOKEN=hf_aaaa python scripts/preview_dashboard.py 7861 &   node scripts/ui-checks/connectors.cjs 7861 /tmp/shots
const { chromium } = require(require("child_process").execSync("npm root -g").toString().trim() + "/playwright");
const D=process.argv[3]||require("os").tmpdir(), U="http://127.0.0.1:"+(process.argv[2]||7861);
let bad=0; const ck=(n,v)=>{ if(!v) bad++; console.log((v?"ok   ":"FAIL ")+n); };
const mcp=key=>fetch(U+"/mcp",{method:"POST",headers:{"Content-Type":"application/json","X-Matrix-Token":key},body:'{"jsonrpc":"2.0","id":1,"method":"ping"}'}).then(r=>r.status);
(async()=>{
 const b=await chromium.launch(), errs=[]; setTimeout(()=>{console.log("TIME");process.exit(2)},75000);
 for (const [n,o] of [["desk",{viewport:{width:1280,height:900},deviceScaleFactor:2,colorScheme:"dark"}],["phone",{viewport:{width:390,height:844},deviceScaleFactor:2}]]) {
  const c=await b.newContext({...o,permissions:["clipboard-read","clipboard-write"]}), p=await c.newPage(); p.setDefaultTimeout(9000); p.on("pageerror",e=>errs.push(String(e))); p.on("console",m=>m.type()==="error"&&!/status of 4(28|03)/.test(m.text())&&errs.push(m.text()));
  const fits=()=>p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth&&[...document.querySelectorAll("dialog[open]")].every(d=>d.scrollWidth<=d.clientWidth)), clip=()=>p.evaluate(()=>navigator.clipboard.readText()), shot=x=>p.screenshot({path:`${D}/${x}-${n}.png`}), sheet=p.locator("#sheet"), next=x=>sheet.getByRole("button",{name:x,exact:true}).click();
  await p.goto(U+"/#connectors"); await p.waitForSelector("#loginButton:not([disabled])"); await p.fill("#token","o".repeat(40)); await p.press("#token","Enter"); await p.waitForSelector("#app:not([hidden])"); await p.waitForTimeout(600); await p.reload(); await p.waitForSelector("#app:not([hidden])");   // back with a remembered login, which holds no key
  await p.waitForSelector("text=Claude Code on your computer"); ck(n+" connectors fit",await fits()); await p.screenshot({path:`${D}/conn-${n}.png`,fullPage:true});
  // the first sensitive step asks again, a wrong answer keeps you here
  await p.click('[aria-label="Connect Claude Code on your computer"]');
  await p.waitForSelector("#confirm[open]"); await shot("confirm"); await p.fill("#secret","x".repeat(40)); await p.click("#confirmGo"); await p.waitForSelector("text=That is not right"); ck(n+" a wrong key opens nothing",!await sheet.isVisible());
  await p.fill("#secret","o".repeat(40)); await p.click("#confirmGo");
  await p.waitForSelector("text=You will use PowerShell"); await shot("wiz1"); await next("Next"); ck(n+" install step",(await sheet.locator(".code code").first().textContent())==="irm https://claude.ai/install.ps1 | iex"); await next("It is installed"); await shot("wiz3");
  await next("Copy command"); ck(n+" ready command",/^claude mcp add --scope user --transport http matrix-os https:\/\/example\.hf\.space\/mcp --header "Authorization: Bearer hf_aaaa" --header "X-Matrix-Token: e{40}"$/.test(await clip()));
  ck(n+" the key is not on the page",!(await p.content()).includes("e".repeat(40))); ck(n+" wizard fits",await fits());
  await next("Back"); await next("It is installed"); await next("Next"); ck(n+" waits for Claude",await sheet.locator("text=Waiting for Claude").isVisible());
  await p.waitForTimeout(5100); await mcp("e".repeat(40)); await sheet.locator("text=Connected").waitFor(); ck(n+" sees the connection by itself",true); await shot("wiz4"); await next("Done"); ck(n+" window is emptied",await p.waitForFunction(()=>!document.getElementById("sheetBody").firstChild,null,{timeout:1000}).then(()=>true,()=>false));
  await p.click('[aria-label="Connect Claude Code on the web"]'); await p.waitForSelector("text=A secure form opens"); await next("Next"); await next("Copy key"); ck(n+" no second confirmation, copies the key",(await clip())==="e".repeat(40)); await p.click("#sheetClose");
  await p.click('[aria-label="Connect Claude app"]'); await next("Next"); await next("Copy Hugging Face token"); ck(n+" app wizard",(await clip())==="hf_aaaa"); await p.keyboard.press("Escape"); ck(n+" Escape closes",!await sheet.isVisible());
  await p.click('[aria-label="Connect OllaBridge"]'); ck(n+" OllaBridge wizard",await sheet.locator("text=create an API key").isVisible()); await p.click("#sheetClose");
  // people
  await p.evaluate(()=>location.hash="access"); await p.waitForSelector('[aria-label="Manage dot"]'); ck(n+" people fit",await fits()); await p.screenshot({path:`${D}/people-${n}.png`,fullPage:true});
  await p.getByRole("button",{name:"Add",exact:true}).click(); const who="anna-"+n; await p.fill("#pname",who); await shot("add"); await sheet.getByText("Checks finished work").click(); ck(n+" a verifier has no server switch",await sheet.getByRole("switch").count()===1); await sheet.getByText("Does the work").click();
  await next("Add and create key"); await sheet.locator("text="+who+" is added").waitFor(); await next("Copy key"); const key=await clip(); ck(n+" new key works",key.length>=40&&await mcp(key)===200); await shot("key"); await next("Done");
  await p.click(`[aria-label="Manage ${who}"]`); await shot("manage"); ck(n+" manage fits",await fits()); await sheet.getByRole("switch").first().click(); await next("Save"); await p.locator(".row",{hasText:who}).locator("text=Off").waitFor(); ck(n+" access off at once",await mcp(key)===401);
  await p.click(`[aria-label="Manage ${who}"]`); await next("Remove"); ck(n+" removing asks twice",await sheet.isVisible()); await next("Remove for good? Press again"); await p.waitForSelector(`[aria-label="Manage ${who}"]`,{state:"detached"}); ck(n+" removed",true);
  await p.click("text=What each role can do"); await p.click("text=Recent changes"); ck(n+" change is recorded",(await p.textContent("#view")).includes("access turned off")); ck(n+" table fits",await fits()); await p.screenshot({path:`${D}/roles-${n}.png`,fullPage:true});
  await p.click('[aria-label="Manage claude-code"]'); ck(n+" a settings key is not changed here",await sheet.getByText("kept in the Space's settings").isVisible()&&await sheet.getByRole("button",{name:"Remove"}).count()===0); await p.click("#sheetClose");
  await p.evaluate(()=>location.hash="overview");
  const h=p.getByRole("button",{name:"Get help"}); await h.first().waitFor({timeout:6000}).catch(()=>{});
  if(await h.count()){ await h.first().click(); await p.waitForSelector("#ask"); ck(n+" help is only drafted",(await p.inputValue("#ask")).includes("Status:")); } else console.log("skip "+n+" help: nothing is failing");
  await c.close();
 }
 ck("no script errors "+errs.join("; "),!errs.length); await b.close(); process.exit(bad?1:0);
})().catch(e=>{console.log("FAIL "+e.message.slice(0,600));process.exit(1)});
