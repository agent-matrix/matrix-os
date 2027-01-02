// Browser check of Connectors and "Get help" against sample data. Needs Playwright (npm i -g playwright).
//   SPACE_ID=example/space SPACE_HOST=example.hf.space HF_READ_TOKEN=hf_aaaa python scripts/preview_dashboard.py 7861 &   node scripts/ui-checks/connectors.cjs 7861 /tmp/shots
const { chromium } = require(require("child_process").execSync("npm root -g").toString().trim() + "/playwright");
const D=process.argv[3]||require("os").tmpdir(), U="http://127.0.0.1:"+(process.argv[2]||7861);
let bad=0; const ck=(n,v)=>{ if(!v) bad++; console.log((v?"ok   ":"FAIL ")+n); };
(async()=>{
 const b=await chromium.launch(), errs=[]; setTimeout(()=>{console.log("TIME");process.exit(2)},55000);
 for (const [n,o] of [["desk",{viewport:{width:1280,height:900},deviceScaleFactor:2}],["phone",{viewport:{width:390,height:844},deviceScaleFactor:2,colorScheme:"dark"}]]) {
  const p=await (await b.newContext(o)).newPage(); p.on("pageerror",e=>errs.push(String(e))); p.on("console",m=>m.type()==="error"&&errs.push(m.text()));
  await p.goto(U); await p.fill("#token","o".repeat(40)); await p.press("#token","Enter"); await p.waitForSelector("#app:not([hidden])");
  await p.evaluate(()=>location.hash="connectors"); await p.click('[aria-label="Connect Claude Code"]');
  await p.waitForSelector("text=type PowerShell"); const codes=await p.locator(".code code").allTextContents(), c=codes.find(x=>x.startsWith("claude mcp"))||"";
  ck(n+" install comes first",codes[0]==="irm https://claude.ai/install.ps1 | iex");
  ck(n+" ready command",/^claude mcp add --scope user --transport http matrix-os https:\/\/example\.hf\.space\/mcp --header "Authorization: Bearer hf_aaaa" --header "X-Matrix-Token: e{40}"$/.test(c));
  ck(n+" no overflow",await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  await p.screenshot({path:`${D}/connectors-${n}.png`,fullPage:true});
  await p.evaluate(()=>location.hash="overview");
  const h=p.getByRole("button",{name:"Get help"}); await h.first().waitFor({timeout:12000}).catch(()=>{});
  if(await h.count()){ await h.first().click(); await p.waitForSelector("#ask"); ck(n+" help is only drafted",(await p.inputValue("#ask")).includes("Status:")); await p.screenshot({path:`${D}/help-${n}.png`}); } else console.log("skip "+n+" help: nothing is failing now");
 }
 ck("no script errors "+errs.join("; "),!errs.length); await b.close(); process.exit(bad?1:0);
})();
