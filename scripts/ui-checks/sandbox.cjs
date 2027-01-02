// The MatrixLab sandbox in Terminal, against a real MatrixLab. Needs Playwright.
//   start MatrixLab (hf/, python start.py) and the preview with the same MATRIX_LAB_KEY, and MATRIXLAB_URL pointing at it
//   node sandbox.cjs PORT [SHOTS]
const { chromium, devices } = require(require("child_process").execSync("npm root -g").toString().trim() + "/playwright");
const D=(process.argv[3]||require("os").tmpdir())+"/", U="http://127.0.0.1:"+process.argv[2], O="o".repeat(40); let bad=0; const ck=(n,v)=>{if(!v)bad++;console.log((v?"ok   ":"FAIL ")+n)};
(async()=>{setTimeout(()=>{console.log("TIME");process.exit(2)},70000);
 const b=await chromium.launch(), c=await b.newContext({viewport:{width:1360,height:860},colorScheme:"light"}); c.setDefaultTimeout(9000); const p=await c.newPage(), errs=[]; p.on("pageerror",e=>errs.push(e.message));
 await p.goto(U+"/#terminal"); await p.fill("#token",O); await p.press("#token","Enter"); await p.waitForSelector("text=MatrixLab sandbox"); await p.screenshot({path:D+"lab-list.png"});
 await p.click("button:has-text('Open')"); await p.waitForSelector(".xterm"); 
 const scr=()=>p.evaluate(()=>[...document.querySelectorAll(".xterm-rows>div")].map(x=>x.textContent).join("\n"));
 const run=async(c,want,ms=9000)=>{const t=Date.now(); await p.keyboard.type(c+"\n"); for(;;){ if(want.test(await scr())) return ck(c+" ("+(Date.now()-t)+" ms)",true); if(Date.now()-t>ms){ck(c+"\n"+await scr(),false);return;} await p.waitForTimeout(60);} };
 await p.waitForFunction(()=>document.querySelector(".xterm-rows").textContent.includes("matrixlab:")); ck("welcome",/Welcome to MatrixLab/.test(await scr()));
 await run("echo $((40+2))-ok",/\n42-ok/); await run("python3 -c 'print(6*7, \"py\")'",/\n42 py/); await run("node -e 'console.log(1+1,\"js\")'",/\n2 js/); await run("matrix --version",/0\.1\.\d+/,15000);
 await run("env | grep -ciE 'key|token|secret'; echo done",/\n0\n(.*\n)*done/); await run("printf '\\033[1;32mgreen\\033[0m caffè ✓\\n'",/\ngreen caffè ✓/);
 await p.keyboard.type("sleep 60\n"); await p.waitForTimeout(400); await p.keyboard.press("Control+c"); await run("echo back-$((1+1))",/\nback-2/); await run("tput cols",/\n1\d\d\b/);
 await p.screenshot({path:D+"lab-live.png"}); await run("seq 1 40000; echo FIN",/\nFIN/,20000);
 await p.click('nav a[href="#overview"]'); await p.waitForTimeout(500); await p.click('nav a[href="#terminal"]'); await p.waitForTimeout(500); await run("echo still-$((2+1))",/still-3/);
 // Ask the chat, without and with a selection
 await run("clear; echo first-line; echo last-$((4+4))",/last-8/); await p.click("text=Ask the chat"); let q=await p.inputValue("#ask"); ck("asks about the latest output",/MatrixLab sandbox/.test(q)&&/first-line\nlast-8/.test(q)&&!/40000/.test(q)); await p.fill("#ask","");
 await p.click('nav a[href="#terminal"]'); await p.waitForTimeout(400); const at=await p.locator(".xterm-rows>div:visible").filter({hasText:/^first-line/}).boundingBox(); await p.mouse.dblclick(at.x+20,at.y+8); await p.waitForTimeout(150); await p.click("text=Ask the chat"); q=await p.inputValue("#ask"); ck("asks about the selected text",/first/.test(q)&&!/last-8/.test(q)); await p.fill("#ask","");
 // tabs: two terminals and the servers, all kept
 await p.click('nav a[href="#terminal"]'); const tab=n=>p.locator(".tabs button",{hasText:n}); const see=()=>p.evaluate(()=>[...document.querySelectorAll(".live:not([hidden]) .xterm-rows>div")].map(x=>x.textContent).join("\n"));
 await p.waitForTimeout(500); await p.keyboard.type("for i in 1 2 3 4; do echo bg$i; sleep 1; done\n"); await tab("Servers").click(); await p.waitForSelector("button:has-text('Open')"); ck("servers beside a running terminal",await p.locator(".live:visible").count()===0);
 await p.click("button:has-text('Open')"); await tab("MatrixLab sandbox 2").waitFor(); await p.waitForFunction(()=>/matrixlab:/.test(document.querySelector(".live:not([hidden]) .xterm-rows")?.textContent||"")); await p.keyboard.type("echo second-$((5+5))\n"); await p.waitForTimeout(3500); let t2=await see(); ck("second terminal is separate",/second-10/.test(t2)&&!/bg1/.test(t2)); ck("mark for new output",await p.locator(".tabs i").count()===1);
 await p.screenshot({path:D+"lab-tabs.png"}); await tab(/^MatrixLab sandbox$|^MatrixLab sandbox(?! 2)/).first().click(); await p.waitForTimeout(300); ck("first one kept running",/bg4/.test(await see())&&await p.locator(".tabs i").count()===0); await p.keyboard.type("echo typed-$((6+6))\n"); await p.waitForTimeout(500); ck("typing goes to the tab in view",/typed-12/.test(await see()));
 await tab("sandbox 2").click(); await p.waitForTimeout(200); ck("and not to the other",!/typed-12/.test(await see()));
 await p.keyboard.type("exit\n"); await p.waitForSelector("text=Close tab"); ck("exit ends only that one",await tab("(ended)").count()===1); await p.click(".live:visible >> text=Close tab"); await p.waitForTimeout(300); ck("closing shows the neighbour",/typed-12/.test(await see())); await p.click(".live:visible >> text=Disconnect"); await p.waitForSelector("button:has-text('Open')"); ck("no tabs left",await p.locator(".tabs:visible").count()===0);
 await p.click("button:has-text('Open')"); await p.waitForSelector(".live:visible"); await p.click("text=Sign out"); await p.waitForTimeout(300); ck("signing out closes all",await p.locator(".xterm").count()===0);
 const m=await b.newPage({...devices["iPhone 13"],colorScheme:"dark"}); await m.goto(U+"/#terminal"); await m.fill("#token",O); await m.press("#token","Enter"); await m.waitForSelector("text=MatrixLab sandbox"); await m.waitForTimeout(400); ck("phone fits",await m.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)); await m.screenshot({path:D+"lab-phone.png"});
 console.log("errors",errs.length?errs:"none","failures",bad); process.exit(bad?1:0)})().catch(e=>{console.log("CRASH",e.message.slice(0,400));process.exit(1)});
