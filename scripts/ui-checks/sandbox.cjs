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
 await p.keyboard.type("exit\n"); await p.waitForSelector("text=Back to servers"); ck("exit ends it",true); await p.click("text=Back to servers"); await p.click("button:has-text('Open')"); await p.waitForSelector(".xterm"); await p.waitForTimeout(800); ck("opens again",/matrixlab:/.test(await scr())); await p.click("text=Disconnect"); await p.waitForSelector("button:has-text('Open')");
 const m=await b.newPage({...devices["iPhone 13"],colorScheme:"dark"}); await m.goto(U+"/#terminal"); await m.fill("#token",O); await m.press("#token","Enter"); await m.waitForSelector("text=MatrixLab sandbox"); await m.waitForTimeout(400); ck("phone fits",await m.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)); await m.screenshot({path:D+"lab-phone.png"});
 console.log("errors",errs.length?errs:"none","failures",bad); process.exit(bad?1:0)})().catch(e=>{console.log("CRASH",e.message.slice(0,400));process.exit(1)});
