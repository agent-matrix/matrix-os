// Browser check of the dashboard against sample data. Needs Playwright (npm i -g playwright).
//   SAMPLE_ACTIVITY=1 python scripts/preview_dashboard.py 7861 &   node scripts/ui-checks/dashboard.cjs 7861 /tmp/shots
const { chromium, devices } = require(require("child_process").execSync("npm root -g").toString().trim() + "/playwright");
const D=process.argv[3]||require("os").tmpdir(), U="http://127.0.0.1:"+(process.argv[2]||7861), O="o".repeat(40), E="e".repeat(40), Q="q".repeat(40);
let bad=0; const ck=(n,v)=>{ if(!v) bad++; console.log((v?"ok   ":"FAIL ")+n); };
(async()=>{
 const b=await chromium.launch(); setTimeout(()=>{console.log('TIME');process.exit(2)},55000); const errs=[];
 const open=async(o,url="/")=>{const c=await b.newContext(o); c.setDefaultTimeout(6000); const p=await c.newPage(); p.on("pageerror",e=>errs.push(e.message)); p.on("console",m=>{if(m.type()=="error"&&!/40[139]/.test(m.text()))errs.push(m.text())}); await p.goto(U+url); return p};
 const login=async(p,t)=>{await p.fill("#token",t); await p.press("#token","Enter")};
 const p=await open({viewport:{width:1360,height:860},deviceScaleFactor:2,colorScheme:"light"});
 await p.screenshot({path:D+"/signin.png"});
 await login(p,"wrong"); await p.waitForTimeout(300); ck("wrong token refused",(await p.textContent("#msg")).includes("not accepted"));
 await login(p,O); await p.waitForSelector("#app:not([hidden])"); ck("token field cleared",(await p.inputValue("#token"))==="");
 await p.waitForSelector(".banner.bad, .banner.ok, .banner.warn",{timeout:30000}); await p.waitForFunction(()=>!document.querySelector("#view").textContent.includes("Loading"),null,{timeout:30000});
 console.log("banner:",await p.textContent(".banner")); await p.screenshot({path:D+"/overview.png",fullPage:true});
 for(const v of ["systems","tasks","activity","access"]){await p.click(`nav a[href="#${v}"]`); await p.waitForTimeout(250); if(v=="tasks"){await p.click(".task:has-text('Check that labels')"); await p.waitForTimeout(400);} await p.screenshot({path:D+`/${v}.png`,fullPage:true});}
 await p.click('nav a[href="#tasks"]'); await p.waitForTimeout(250); ck("text not HTML",(await p.title())==="Matrix OS"&&await p.locator("#view img").count()===0);
 ck("open filter",await p.locator(".task").count()===3); await p.click(".filters button:has-text('Done')"); ck("done filter",await p.locator(".task").count()===1);
 await p.click("#new"); await p.fill("#goal","Check the new deploy form"); await p.fill("#target","agent-matrix/matrix-hub"); await p.screenshot({path:D+"/new.png"});
 await p.click("#save"); await p.waitForSelector("#detail:has-text('Check the new deploy form')"); ck("task created and shown",await p.locator(".task").count()===4||(await p.waitForTimeout(400),await p.locator(".task").count()===4));
 await p.click("#detail summary"); await p.fill("#summary","typed text"); await p.click("#refresh"); await p.waitForTimeout(900); ck("typing survives a refresh",(await p.inputValue("#summary"))==="typed text");
 await p.click("#detail button[type=submit]"); await p.waitForTimeout(700); ck("task cancelled",(await p.textContent("#detail")).includes("Cancelled"));
 // late answer after sign-out is dropped
 await p.route("**/v1/tasks",async r=>{await new Promise(x=>setTimeout(x,700)); await r.continue().catch(()=>{})}); await p.click("#refresh"); await p.click("#out"); await p.waitForTimeout(1000);
 ck("signed out, nothing left",await p.isHidden("#app")&&(await p.textContent("#view"))===""); ck("no storage",await p.evaluate(()=>localStorage.length+sessionStorage.length)===0);
 const e=await open({viewport:{width:1200,height:800}},"/#tasks"); await login(e,E); await e.waitForSelector(".task"); ck("engineer has no New task",await e.isHidden("#new"));
 await e.click(".task:has-text('Write the release')"); await e.fill("#commit","a".repeat(40)); await e.fill("#summary","Notes written"); await e.click("#detail button[type=submit]"); await e.waitForSelector("#detail:has-text('Work recorded')"); ck("engineer records work",true);
 const q=await open({viewport:{width:1200,height:800}},"/#tasks"); await login(q,Q); await q.click(".task:has-text('Write the release')"); await q.selectOption("#outcome","PASS"); await q.fill("#summary","Read them"); await q.click("#detail button[type=submit]"); await q.waitForSelector("#detail:has-text('Checked: PASS')"); ck("verifier records check",true);
 const mon=await open({viewport:{width:1200,height:800}},"/monitor"); await login(mon,O); await mon.waitForSelector("h1:has-text('AI activity')"); ck("/monitor opens AI activity",true);
 const m=await open({...devices["iPhone 13"],colorScheme:"dark"}); await login(m,O); await m.waitForSelector(".row"); await m.waitForTimeout(500); await m.screenshot({path:D+"/m-overview.png",fullPage:true});
 for(const v of ["systems","tasks","activity","access","overview"]){await m.click(`nav a[href="#${v}"]`); await m.waitForTimeout(200); ck("mobile no overflow "+v,await m.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)); if(v=="systems")await m.screenshot({path:D+"/m-systems.png",fullPage:true});}
 const n=await open({viewport:{width:1360,height:860},deviceScaleFactor:2,colorScheme:"dark"}); await login(n,O); await n.waitForSelector(".row"); await n.waitForTimeout(500); await n.screenshot({path:D+"/dark.png",fullPage:true});
 console.log("errors:",errs.length?errs:"none","failures:",bad); process.exit(bad?1:0);
})().catch(e=>{console.log("CRASH",e.message.slice(0,400));process.exit(1)});
