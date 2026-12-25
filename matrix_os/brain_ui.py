"""Static page served at / by the Brain gateway.

Self-contained (no external fonts, scripts or images). It shows live gateway
health and, when the operator pastes a gateway token, a read-only view of
the ledger. The token lives only in this page's memory (never stored), is
sent only to this origin in X-Matrix-Token, and every value from the ledger
is inserted as text, never as HTML.
"""

INDEX = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Matrix OS Brain</title>
<meta name="description" content="Governed collaboration gateway: owner task, engineer implementation, independent QA, durable evidence.">
<style>
:root{
  --bg:#05080a;--bg2:#0a1014;--card:rgba(16,24,30,.72);--line:rgba(0,255,140,.14);--line2:rgba(255,255,255,.08);
  --fg:#e6f2ec;--muted:#8aa39a;--dim:#5b7068;--accent:#00ff8c;--accent2:#00d4ff;--warn:#ffb020;--bad:#ff5470;
  --mono:ui-monospace,SFMono-Regular,"JetBrains Mono",Menlo,Consolas,monospace;
  --sans:Inter,ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;
  --r:16px;
}
*{box-sizing:border-box}
[hidden]{display:none!important}
html,body{margin:0;background:var(--bg);color:var(--fg);font-family:var(--sans);-webkit-font-smoothing:antialiased}
body{min-height:100vh;background:
  radial-gradient(1200px 600px at 80% -10%,rgba(0,212,255,.10),transparent 60%),
  radial-gradient(900px 500px at -10% 10%,rgba(0,255,140,.10),transparent 60%),var(--bg)}
.grid-bg{position:fixed;inset:0;pointer-events:none;opacity:.35;
  background-image:linear-gradient(var(--line2) 1px,transparent 1px),linear-gradient(90deg,var(--line2) 1px,transparent 1px);
  background-size:44px 44px;mask-image:radial-gradient(ellipse at 50% 0%,#000 30%,transparent 75%)}
a{color:var(--accent);text-decoration:none}a:hover{text-decoration:underline}
.wrap{position:relative;max-width:1120px;margin:0 auto;padding:28px 22px 64px}
header{display:flex;align-items:center;justify-content:space-between;gap:16px}
.brand{display:flex;align-items:center;gap:12px;font-weight:700;letter-spacing:.2px}
.logo{width:34px;height:34px;border-radius:10px;display:grid;place-items:center;
  background:linear-gradient(135deg,rgba(0,255,140,.25),rgba(0,212,255,.18));border:1px solid var(--line)}
.brand small{display:block;font-weight:500;color:var(--muted);font-size:12px;letter-spacing:.4px}
.pill{display:inline-flex;align-items:center;gap:8px;padding:7px 12px;border-radius:999px;border:1px solid var(--line2);
  background:rgba(255,255,255,.03);font:600 12px var(--mono);color:var(--muted);text-transform:uppercase;letter-spacing:.8px}
.dot{width:8px;height:8px;border-radius:50%;background:var(--dim)}
.pill.ok{color:var(--accent);border-color:var(--line)}.pill.ok .dot{background:var(--accent);box-shadow:0 0 0 0 rgba(0,255,140,.6);animation:pulse 2s infinite}
.pill.warn{color:var(--warn)}.pill.warn .dot{background:var(--warn)}
.pill.bad{color:var(--bad)}.pill.bad .dot{background:var(--bad)}
@keyframes pulse{0%{box-shadow:0 0 0 0 rgba(0,255,140,.55)}70%{box-shadow:0 0 0 9px rgba(0,255,140,0)}100%{box-shadow:0 0 0 0 rgba(0,255,140,0)}}
.hero{padding:64px 0 34px}
.eyebrow{font:600 12px var(--mono);color:var(--accent);letter-spacing:2px;text-transform:uppercase}
h1{font-size:clamp(34px,5.4vw,60px);line-height:1.04;margin:14px 0 16px;letter-spacing:-1.2px;font-weight:800}
h1 .grad{background:linear-gradient(90deg,var(--accent),var(--accent2));-webkit-background-clip:text;background-clip:text;color:transparent}
.lead{max-width:680px;color:var(--muted);font-size:17px;line-height:1.6;margin:0}
.flow{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin:38px 0 10px}
.step{position:relative;padding:18px;border-radius:var(--r);background:var(--card);border:1px solid var(--line2);backdrop-filter:blur(8px)}
.step:not(:last-child)::after{content:"";position:absolute;right:-12px;top:50%;width:10px;height:2px;background:linear-gradient(90deg,var(--accent),transparent)}
.step .n{font:700 11px var(--mono);color:var(--accent);letter-spacing:1px}
.step h3{margin:8px 0 6px;font-size:15px}
.step p{margin:0;color:var(--muted);font-size:13px;line-height:1.5}
.step .role{display:inline-block;margin-top:10px;font:600 11px var(--mono);padding:3px 8px;border-radius:6px;background:rgba(0,212,255,.08);color:var(--accent2);border:1px solid rgba(0,212,255,.18)}
section{margin-top:44px}
h2{font-size:13px;font:700 12px var(--mono);letter-spacing:2px;text-transform:uppercase;color:var(--muted);margin:0 0 14px}
.cards{display:grid;grid-template-columns:repeat(4,1fr);gap:14px}
.card{padding:18px;border-radius:var(--r);background:var(--card);border:1px solid var(--line2)}
.card b{display:block;font-size:14px;margin-bottom:6px}
.card span{color:var(--muted);font-size:13px;line-height:1.5}
.console{border-radius:20px;background:linear-gradient(180deg,rgba(16,24,30,.9),rgba(10,16,20,.9));border:1px solid var(--line);overflow:hidden}
.bar{display:flex;align-items:center;gap:8px;padding:12px 16px;border-bottom:1px solid var(--line2);font:600 12px var(--mono);color:var(--muted)}
.bar i{width:10px;height:10px;border-radius:50%;background:#2a3a35;display:inline-block}
.bar .t{margin-left:8px}
.cbody{padding:18px}
.auth{display:flex;gap:10px;flex-wrap:wrap}
input[type=password]{flex:1;min-width:220px;padding:12px 14px;border-radius:12px;border:1px solid var(--line2);background:#071014;color:var(--fg);font:14px var(--mono);outline:none}
input[type=password]:focus{border-color:var(--accent);box-shadow:0 0 0 3px rgba(0,255,140,.15)}
button{cursor:pointer;padding:12px 16px;border-radius:12px;border:1px solid var(--line);background:linear-gradient(180deg,rgba(0,255,140,.18),rgba(0,255,140,.08));color:var(--fg);font:600 13px var(--sans)}
button.ghost{background:transparent;border-color:var(--line2);color:var(--muted)}
button:disabled{opacity:.5;cursor:default}
.note{color:var(--dim);font-size:12px;margin:10px 2px 0}
.msg{margin-top:12px;font:13px var(--mono);color:var(--warn)}
.ledger{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.3fr);gap:14px;margin-top:16px}
.list{display:flex;flex-direction:column;gap:8px;max-height:460px;overflow:auto}
.task{text-align:left;padding:12px 14px;border-radius:12px;border:1px solid var(--line2);background:rgba(255,255,255,.02);color:var(--fg)}
.task:hover,.task.sel{border-color:var(--line);background:rgba(0,255,140,.05)}
.task .id{font:600 13px var(--mono)}
.task .goal{color:var(--muted);font-size:12px;margin-top:4px;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.chip{display:inline-block;font:600 10px var(--mono);letter-spacing:.6px;text-transform:uppercase;padding:3px 7px;border-radius:6px;border:1px solid var(--line2);color:var(--muted);margin-left:6px}
.chip.qa_passed{color:var(--accent);border-color:var(--line)}.chip.awaiting_qa{color:var(--accent2);border-color:rgba(0,212,255,.25)}
.chip.needs_repair,.chip.cancelled{color:var(--bad);border-color:rgba(255,84,112,.3)}.chip.qa_blocked{color:var(--warn)}
.detail{border-radius:14px;border:1px solid var(--line2);padding:16px;min-height:180px;background:rgba(0,0,0,.18)}
.detail h4{margin:0 0 4px;font:700 14px var(--mono)}
.detail .meta{color:var(--muted);font-size:12px;margin-bottom:14px}
.tl{list-style:none;margin:0;padding:0 0 0 16px;border-left:1px solid var(--line)}
.tl li{position:relative;margin:0 0 14px;padding-left:10px}
.tl li::before{content:"";position:absolute;left:-21px;top:4px;width:9px;height:9px;border-radius:50%;background:var(--bg);border:2px solid var(--accent)}
.tl .k{font:700 12px var(--mono);text-transform:uppercase;letter-spacing:.8px}
.tl .w{color:var(--dim);font:12px var(--mono)}
.tl .s{color:var(--muted);font-size:13px;margin-top:4px;white-space:pre-wrap;word-break:break-word}
.tl code{font:12px var(--mono);color:var(--accent2)}
.empty{color:var(--dim);font-size:13px}
.api{display:grid;grid-template-columns:repeat(2,1fr);gap:10px}
.ep{display:flex;flex-wrap:wrap;gap:10px;align-items:baseline;padding:12px 14px;border-radius:12px;border:1px solid var(--line2);background:rgba(255,255,255,.02);font:13px var(--mono)}
.ep .m{font-weight:700;color:var(--accent2);min-width:42px}
.ep .d{color:var(--dim);font-family:var(--sans);font-size:12px;margin-left:auto;text-align:right}
footer{margin-top:54px;padding-top:20px;border-top:1px solid var(--line2);display:flex;justify-content:space-between;gap:16px;flex-wrap:wrap;color:var(--dim);font-size:12px}
@media (max-width:900px){.flow,.cards{grid-template-columns:repeat(2,1fr)}.step::after{display:none}.ledger,.api{grid-template-columns:1fr}}
@media (max-width:520px){.flow,.cards{grid-template-columns:1fr}.hero{padding-top:40px}}
@media (prefers-reduced-motion:reduce){*{animation:none!important}}
</style>
</head>
<body>
<div class="grid-bg" aria-hidden="true"></div>
<div class="wrap">
  <header>
    <div class="brand">
      <div class="logo" aria-hidden="true"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#00ff8c" stroke-width="2" stroke-linecap="round"><path d="M4 18V6l8 7 8-7v12"/></svg></div>
      <div>Matrix OS <span style="color:var(--accent)">Brain</span><small>Governed collaboration gateway</small></div>
    </div>
    <a href="/monitor" class="pill" style="margin-left:auto;margin-right:10px;text-decoration:none">◉ monitor</a>
    <span id="status" class="pill" role="status" aria-live="polite"><span class="dot"></span><span id="statusText">checking</span></span>
  </header>

  <div class="hero">
    <div class="eyebrow">Implementation → independent QA → evidence</div>
    <h1>Every change, <span class="grad">verified</span><br>before it counts.</h1>
    <p class="lead">An authenticated, append-only ledger where the owner assigns work, an engineer records the exact commit, and an independent verifier records the outcome. Nothing here executes code or deploys anything.</p>
    <div class="flow">
      <div class="step"><div class="n">01</div><h3>Owner task</h3><p>Goal, target repository, and the assigned engineer and verifier.</p><span class="role">operator</span></div>
      <div class="step"><div class="n">02</div><h3>Implementation</h3><p>The engineer pins the full 40-character commit and a summary.</p><span class="role">engineer</span></div>
      <div class="step"><div class="n">03</div><h3>Independent QA</h3><p>The verifier tests that exact commit: PASS, FAIL or BLOCKED.</p><span class="role">verifier</span></div>
      <div class="step"><div class="n">04</div><h3>Evidence</h3><p>An append-only timeline, durable across restarts and rebuilds.</p><span class="role">ledger</span></div>
    </div>
  </div>

  <section>
    <h2>Guarantees</h2>
    <div class="cards">
      <div class="card"><b>Roles enforced</b><span>Only the operator creates tasks; only the assigned engineer and verifier can add their events.</span></div>
      <div class="card"><b>Commit-pinned</b><span>Verification must name the same commit as the implementation it checks.</span></div>
      <div class="card"><b>Append-only</b><span>Event IDs are unique; a replay with different content is rejected.</span></div>
      <div class="card"><b>No execution</b><span>No run, merge or deploy endpoints. QA passed is evidence, not approval.</span></div>
    </div>
  </section>

  <section>
    <h2>Ledger console</h2>
    <div class="console">
      <div class="bar"><i></i><i></i><i></i><span class="t">read-only · tokens stay in this page's memory</span></div>
      <div class="cbody">
        <form class="auth" id="auth" autocomplete="off">
          <input type="password" id="token" placeholder="Gateway token (X-Matrix-Token)" aria-label="Gateway token" spellcheck="false">
          <button type="submit" id="connect">Open ledger</button>
          <button type="button" class="ghost" id="forget" disabled>Forget token</button>
        </form>
        <p class="note">Sent only to this origin in the <code>X-Matrix-Token</code> header. Never saved; closing or reloading the page forgets it.</p>
        <div class="msg" id="msg" role="alert"></div>
        <div class="ledger" id="ledger" hidden>
          <div class="list" id="list"></div>
          <div class="detail" id="detail"><p class="empty">Select a task to see its timeline.</p></div>
        </div>
      </div>
    </div>
  </section>

  <section>
    <h2>API</h2>
    <div class="api">
      <div class="ep"><span class="m">GET</span>/api/health<span class="d">public status</span></div>
      <div class="ep"><span class="m">GET</span>/v1/tasks<span class="d">tasks you take part in</span></div>
      <div class="ep"><span class="m">POST</span>/v1/tasks<span class="d">operator</span></div>
      <div class="ep"><span class="m">GET</span>/v1/tasks/{id}<span class="d">task + timeline</span></div>
      <div class="ep"><span class="m">POST</span>/v1/tasks/{id}/implementation<span class="d">engineer</span></div>
      <div class="ep"><span class="m">POST</span>/v1/tasks/{id}/verification<span class="d">verifier</span></div>
    </div>
  </section>

  <footer>
    <span>Matrix OS Brain · Agent-Matrix</span>
    <span>JSON only · bounded bodies · constant-time token checks · fail closed</span>
  </footer>
</div>
<script>
(function(){
  "use strict";
  var token = "";
  var $ = function(id){ return document.getElementById(id); };
  function el(tag, cls, text){ var e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = String(text); return e; }

  function setStatus(kind, text){ var p = $("status"); p.className = "pill " + kind; $("statusText").textContent = text; }
  function health(){
    fetch("/api/health", {cache: "no-store"}).then(function(r){ return r.json(); }).then(function(d){
      if (d.status === "ready") setStatus("ok", "ready"); else setStatus("warn", d.status || "unknown");
    }).catch(function(){ setStatus("bad", "unreachable"); });
  }
  health(); setInterval(health, 30000);

  // Every sign-in, token change or "Forget" starts a new generation and
  // aborts in-flight requests; a response from an older generation is dropped.
  var gen = 0, ctl = null, detailSeq = 0;
  function newSession(){ gen++; if (ctl) ctl.abort(); ctl = new AbortController(); }
  function stale(g){ var e = new Error("stale"); e.stale = true; return e; }
  function api(path){
    var g = gen;
    return fetch(path, {headers: {"X-Matrix-Token": token}, cache: "no-store", signal: ctl.signal}).then(function(r){
      if (g !== gen) throw stale(g);
      if (r.status === 401) throw new Error("Token not accepted.");
      if (r.status === 503) throw new Error("Ledger unavailable right now.");
      if (!r.ok) throw new Error("Request failed (" + r.status + ").");
      return r.json().then(function(d){ if (g !== gen) throw stale(g); return d; });
    });
  }
  function ignorable(err){ return err && (err.stale || err.name === "AbortError"); }
  function chip(status){ return el("span", "chip " + String(status).replace(/[^a-z_]/g, ""), String(status).replace(/_/g, " ")); }

  function showTask(id, btn){
    Array.prototype.forEach.call(document.querySelectorAll(".task"), function(b){ b.classList.remove("sel"); });
    if (btn) btn.classList.add("sel");
    var d = $("detail"); d.textContent = ""; d.appendChild(el("p", "empty", "Loading…"));
    var mine = ++detailSeq;
    api("/v1/tasks/" + encodeURIComponent(id)).then(function(t){
      if (mine !== detailSeq) return;   // a later click won
      d.textContent = "";
      var h = el("h4", null, t.id); h.appendChild(chip(t.status)); d.appendChild(h);
      d.appendChild(el("div", "meta", t.target + " · engineer " + t.engineer + " · verifier " + t.verifier));
      d.appendChild(el("div", "s", t.goal));
      var ul = el("ul", "tl"); ul.style.marginTop = "16px";
      (t.events || []).forEach(function(e){
        var li = el("li");
        li.appendChild(el("div", "k", e.kind + " · " + e.status.replace(/_/g, " ")));
        li.appendChild(el("div", "w", e.actor + " · " + e.created_at + " · " + e.id));
        var p = e.payload || {};
        if (p.commit) { var c = el("div", "s"); c.appendChild(el("span", null, "commit ")); c.appendChild(el("code", null, p.commit)); li.appendChild(c); }
        if (p.outcome) li.appendChild(el("div", "s", "outcome: " + p.outcome));
        if (p.summary) li.appendChild(el("div", "s", p.summary));
        ul.appendChild(li);
      });
      d.appendChild(ul);
      d.appendChild(el("p", "note", "Evidence is participant-reported; QA passed is not owner approval."));
    }).catch(function(err){ if (ignorable(err) || mine !== detailSeq) return; d.textContent = ""; d.appendChild(el("p", "msg", err.message)); });
  }

  function load(){
    $("msg").textContent = "";
    page("", true);
  }
  function page(after, first){
    api("/v1/tasks" + (after ? "?after=" + encodeURIComponent(after) : "")).then(function(data){
      var list = $("list"), old = $("more"); if (old) old.remove();
      if (first) list.textContent = "";
      var tasks = data.tasks || [];
      if (first && !tasks.length) list.appendChild(el("p", "empty", "No tasks for this identity yet."));
      tasks.forEach(function(t){
        var b = el("button", "task"); b.type = "button";
        var top = el("div", "id", t.id); top.appendChild(chip(t.status)); b.appendChild(top);
        b.appendChild(el("div", "goal", t.goal));
        b.addEventListener("click", function(){ showTask(t.id, b); });
        list.appendChild(b);
      });
      $("ledger").hidden = false; $("forget").disabled = false;
      if (data.next_after) {
        var more = el("button", "ghost", "Load more tasks"); more.type = "button"; more.id = "more";
        more.addEventListener("click", function(){ more.disabled = true; page(data.next_after, false); });
        list.appendChild(more);
      }
      if (first && tasks.length) showTask(tasks[0].id, list.querySelector(".task"));
    }).catch(function(err){
      if (ignorable(err)) return;
      $("msg").textContent = err.message;
      if (first) $("ledger").hidden = true; else if ($("more")) $("more").disabled = false;
    });
  }

  $("auth").addEventListener("submit", function(ev){
    ev.preventDefault();
    token = $("token").value.trim(); $("token").value = "";
    newSession(); clearLedger();
    if (!token) { $("msg").textContent = "Paste a gateway token first."; return; }
    $("forget").disabled = false;   // can be forgotten while the first request is in flight
    load();
  });
  $("forget").addEventListener("click", function(){
    token = ""; newSession(); clearLedger();
    $("msg").textContent = "Token forgotten.";
  });
  function clearLedger(){
    $("ledger").hidden = true; $("list").textContent = ""; $("detail").textContent = "";
    $("forget").disabled = true;
  }
  newSession();
})();
</script>
</body>
</html>
"""


MONITOR = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Matrix OS · Monitor</title>
<style>
:root{--g:#00ff41;--g2:#00c830;--g3:#0a5f1f;--bg:#000;--panel:rgba(0,12,4,.78);--line:rgba(0,255,65,.22);--txt:#b6ffc6;--dim:#3f9b57;--red:#ff3b3b;--amber:#ffbf00;
  --mono:"Courier New",ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}
*{box-sizing:border-box}[hidden]{display:none!important}
html,body{margin:0;height:100%;background:var(--bg);color:var(--txt);font-family:var(--mono)}
canvas#rain{position:fixed;inset:0;width:100%;height:100%;z-index:0;opacity:.55}
.scan{position:fixed;inset:0;z-index:1;pointer-events:none;background:repeating-linear-gradient(0deg,rgba(0,0,0,.25) 0 1px,transparent 1px 3px)}
.vignette{position:fixed;inset:0;z-index:1;pointer-events:none;background:radial-gradient(ellipse at center,transparent 45%,rgba(0,0,0,.85) 100%)}
.wrap{position:relative;z-index:2;max-width:1180px;margin:0 auto;padding:26px 20px 60px}
header{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap}
.title{font-size:22px;letter-spacing:6px;color:var(--g);text-shadow:0 0 8px rgba(0,255,65,.8),0 0 22px rgba(0,255,65,.35)}
.title small{display:block;font-size:11px;letter-spacing:3px;color:var(--dim);text-shadow:none;margin-top:4px}
nav a{color:var(--dim);text-decoration:none;font-size:12px;letter-spacing:2px;margin-left:14px}nav a:hover{color:var(--g)}
.wake{margin:30px 0 10px;font-size:15px;color:var(--g);min-height:1.4em;text-shadow:0 0 6px rgba(0,255,65,.6)}
.cursor{display:inline-block;width:.6em;background:var(--g);animation:blink 1s steps(1) infinite;margin-left:2px}
@keyframes blink{50%{opacity:0}}
.panel{background:var(--panel);border:1px solid var(--line);box-shadow:0 0 0 1px rgba(0,255,65,.04) inset,0 0 30px rgba(0,255,65,.06);backdrop-filter:blur(2px)}
.auth{display:flex;gap:10px;flex-wrap:wrap;padding:14px}
input{flex:1;min-width:220px;background:#000;border:1px solid var(--line);color:var(--g);font:14px var(--mono);padding:11px 12px;outline:none;caret-color:var(--g)}
input:focus{border-color:var(--g);box-shadow:0 0 10px rgba(0,255,65,.35)}
button{background:transparent;border:1px solid var(--g);color:var(--g);font:700 13px var(--mono);letter-spacing:2px;padding:11px 16px;cursor:pointer;text-transform:uppercase}
button:hover{background:rgba(0,255,65,.12);box-shadow:0 0 12px rgba(0,255,65,.4)}
button.ghost{border-color:var(--line);color:var(--dim)}
.hint{font-size:11px;color:var(--dim);padding:0 14px 12px}
.msg{color:var(--amber);font-size:13px;padding:0 14px 12px}
.grid{display:grid;grid-template-columns:repeat(6,1fr);gap:12px;margin-top:16px}
.m{padding:14px}
.m .k{font-size:10px;letter-spacing:3px;color:var(--dim)}
.m .v{font-size:30px;color:var(--g);margin-top:8px;text-shadow:0 0 10px rgba(0,255,65,.55)}
.m .s{font-size:11px;color:var(--dim);margin-top:4px}
.m.bad .v{color:var(--red);text-shadow:0 0 10px rgba(255,59,59,.5)}
.two{display:grid;grid-template-columns:minmax(0,2fr) minmax(0,1fr);gap:12px;margin-top:12px}
.h{font-size:11px;letter-spacing:3px;color:var(--dim);padding:12px 14px;border-bottom:1px solid var(--line);display:flex;justify-content:space-between}
.h a{color:var(--g);text-decoration:none}
table{width:100%;border-collapse:collapse;font-size:12.5px}
td{padding:8px 14px;border-bottom:1px solid rgba(0,255,65,.08);vertical-align:top}
tr:hover td{background:rgba(0,255,65,.05)}
td.n{color:var(--txt);word-break:break-word}td.t{color:var(--dim);white-space:nowrap}td.r{text-align:right;white-space:nowrap}
td a{color:var(--g);text-decoration:none}
.err{color:var(--red)}.ok{color:var(--g)}
.bar{height:6px;background:rgba(0,255,65,.12);margin-top:6px}.bar i{display:block;height:100%;background:var(--g);box-shadow:0 0 8px var(--g)}
.mods{padding:10px 14px}.mods div{margin-bottom:12px;font-size:12px}
.empty{padding:16px 14px;color:var(--dim);font-size:12px}
footer{margin-top:26px;font-size:11px;color:var(--dim);letter-spacing:1px;display:flex;justify-content:space-between;flex-wrap:wrap;gap:8px}
@media (max-width:980px){.grid{grid-template-columns:repeat(3,1fr)}.two{grid-template-columns:1fr}}
@media (max-width:560px){.grid{grid-template-columns:repeat(2,1fr)}.m .v{font-size:24px}}
@media (prefers-reduced-motion:reduce){canvas#rain{display:none}.cursor{animation:none}}
</style>
</head>
<body>
<canvas id="rain" aria-hidden="true"></canvas><div class="scan" aria-hidden="true"></div><div class="vignette" aria-hidden="true"></div>
<div class="wrap">
  <header>
    <div class="title">MATRIX&nbsp;OS · MONITOR<small>LANGFUSE TRACES · LAST 24 HOURS</small></div>
    <nav><a href="/">← BRAIN</a><a href="/api/health">HEALTH</a></nav>
  </header>
  <div class="wake" id="wake" aria-live="polite"></div>
  <div class="panel" id="gate">
    <form class="auth" id="auth" autocomplete="off">
      <input type="password" id="token" placeholder="gateway token" aria-label="Gateway token" spellcheck="false">
      <button type="submit">Jack in</button>
      <button type="button" class="ghost" id="out" hidden>Unplug</button>
    </form>
    <div class="hint">The token stays in this page's memory only and is sent only to this Space (X-Matrix-Token).</div>
    <div class="msg" id="msg" role="alert"></div>
  </div>
  <div id="board" hidden>
    <div class="grid">
      <div class="m panel"><div class="k">TRACES</div><div class="v" id="v-traces">–</div><div class="s">requests traced</div></div>
      <div class="m panel"><div class="k">MODEL CALLS</div><div class="v" id="v-gen">–</div><div class="s">generations</div></div>
      <div class="m panel" id="c-err"><div class="k">ERRORS</div><div class="v" id="v-err">–</div><div class="s" id="v-rate">error rate</div></div>
      <div class="m panel"><div class="k">P50 LATENCY</div><div class="v" id="v-p50">–</div><div class="s" id="s-p50">model calls</div></div>
      <div class="m panel"><div class="k">P95 LATENCY</div><div class="v" id="v-p95">–</div><div class="s" id="s-p95">model calls</div></div>
      <div class="m panel"><div class="k">TOKENS · COST</div><div class="v" id="v-tok">–</div><div class="s" id="v-cost">usd</div></div>
    </div>
    <div class="two">
      <div class="panel"><div class="h"><span>TRACE STREAM</span><a id="lf" href="#" target="_blank" rel="noopener noreferrer">OPEN LANGFUSE ↗</a></div>
        <table><tbody id="rows"></tbody></table></div>
      <div class="panel"><div class="h"><span>MODELS</span><span id="gen-at"></span></div><div class="mods" id="mods"></div></div>
    </div>
  </div>
  <footer><span>THERE IS NO SPOON · ONLY TRACES</span><span>operational fields only · refreshes every 30 s</span></footer>
</div>
<script>
(function(){
  "use strict";
  var $=function(id){return document.getElementById(id)}, token="", timer=null;
  function el(tag,cls,text){var e=document.createElement(tag);if(cls)e.className=cls;if(text!=null)e.textContent=String(text);return e}

  // Digital rain
  var c=$("rain"), x=c.getContext("2d"), cols=[], fs=16;
  var glyphs="アイウエオカキクケコサシスセソタチツテトナニヌネノハヒフヘホマミムメモヤユヨラリルレロワヲン0123456789ABCDEF:.=*+-<>";
  function size(){c.width=innerWidth;c.height=innerHeight;cols=Array(Math.ceil(c.width/fs)).fill(0).map(function(){return Math.random()*c.height/fs})}
  size(); addEventListener("resize", size);
  var reduce=matchMedia("(prefers-reduced-motion: reduce)").matches;
  function frame(){
    x.fillStyle="rgba(0,0,0,0.08)"; x.fillRect(0,0,c.width,c.height); x.font=fs+"px monospace";
    for(var i=0;i<cols.length;i++){
      var ch=glyphs[Math.floor(Math.random()*glyphs.length)], y=cols[i]*fs;
      x.fillStyle=Math.random()>.975?"#d6ffe0":"#00ff41"; x.fillText(ch,i*fs,y);
      if(y>c.height&&Math.random()>.975)cols[i]=0; cols[i]+=1;
    }
  }
  if(!reduce)setInterval(frame,50);

  // Wake-up line
  function type(text){var w=$("wake");w.textContent="";var i=0;var cur=el("span","cursor","\u00a0");
    (function t(){w.textContent=text.slice(0,i);w.appendChild(cur);if(i++<text.length)setTimeout(t,reduce?0:35)})()}
  type("Wake up, developer… the traces have you.");

  function ms(v){return v==null?"–":(v>=1000?(v/1000).toFixed(1)+"s":v+"ms")}
  function render(d){
    $("out").hidden=false;
    if(!d.configured){$("board").hidden=true;$("msg").textContent="Langfuse is not configured on this Space (LANGFUSE_PUBLIC_KEY / SECRET_KEY).";return}
    if(d.error){$("board").hidden=true;$("msg").textContent="Langfuse: "+d.error;return}
    $("msg").textContent=d.truncated?"Partial view: more than 2,000 observations in 24 h; totals cover the newest 2,000.":""; $("board").hidden=false;
    $("v-traces").textContent=d.traces; $("v-gen").textContent=d.generations;
    $("v-err").textContent=d.errors; $("v-rate").textContent=(d.error_rate*100).toFixed(1)+"% of observations";
    $("c-err").className="m panel"+(d.errors?" bad":"");
    $("v-p50").textContent=ms(d.latency_ms.p50); $("v-p95").textContent=ms(d.latency_ms.p95);
    $("s-p50").textContent=$("s-p95").textContent=d.latency_ms.basis||"model calls";
    $("v-tok").textContent=d.tokens>=1000?(d.tokens/1000).toFixed(1)+"k":d.tokens; $("v-cost").textContent="$"+Number(d.cost_usd).toFixed(4)+" usd";
    $("lf").href=String(d.langfuse_url||"#").indexOf("https://")===0?d.langfuse_url:"#";
    $("gen-at").textContent="data "+(d.generated_at||"").slice(11,19)+" UTC";
    var rows=$("rows"); rows.textContent="";
    if(!d.recent.length){var tr=el("tr");var td=el("td","empty","No traces in the last 24 hours yet. Send a request to matrix-ai.");td.colSpan=4;tr.appendChild(td);rows.appendChild(tr)}
    d.recent.forEach(function(t){
      var tr=el("tr");
      tr.appendChild(el("td","t",(t.start||"").slice(11,19)));
      var n=el("td","n"); if(t.url&&String(t.url).indexOf("https://")===0){var a=el("a",null,t.name||t.trace_id);a.href=t.url;a.target="_blank";a.rel="noopener noreferrer";n.appendChild(a)}else n.textContent=t.name||t.trace_id;
      if(t.models&&t.models.length)n.appendChild(el("div","t",t.models.join(" · ")));
      tr.appendChild(n);
      tr.appendChild(el("td","r "+(t.errors?"err":"ok"),t.errors?("✕ "+t.errors):"✓"));
      tr.appendChild(el("td","r t",ms(t.ms)));
      rows.appendChild(tr);
    });
    var mods=$("mods"); mods.textContent="";
    if(!d.models.length)mods.appendChild(el("div","empty","No model calls yet."));
    var max=Math.max.apply(null,d.models.map(function(m){return m.calls}).concat([1]));
    d.models.forEach(function(m){var div=el("div");div.appendChild(el("span",null,m.model+" · "+m.calls));var b=el("div","bar");var i=el("i");i.style.width=(100*m.calls/max)+"%";b.appendChild(i);div.appendChild(b);mods.appendChild(div)});
  }
  // Generation guard: unplugging or a new token aborts in-flight requests,
  // and a late response from an older generation is never rendered.
  // One request at a time: a slow answer can't land after a newer rejection.
  var gen=0, ctl=null, busy=false;
  function reset(){gen++;busy=false;if(ctl)ctl.abort();ctl=new AbortController();clearInterval(timer);$("board").hidden=true;$("out").hidden=true;$("rows").textContent="";$("mods").textContent=""}
  function load(){
    if(busy)return;
    busy=true;
    var g=gen, mine=ctl;
    var limit=setTimeout(function(){if(g===gen){mine.abort();ctl=new AbortController();$("msg").textContent="Monitor is not answering; retrying."}},60000);
    fetch("/api/monitor",{headers:{"X-Matrix-Token":token},cache:"no-store",signal:ctl.signal}).then(function(r){
      if(g!==gen)return null;
      if(r.status===401||r.status===403){clearInterval(timer);timer=null}   // no point polling a rejected token
      if(r.status===401)throw new Error("Token not accepted.");
      if(r.status===403)throw new Error("The monitor is for operator tokens only.");
      if(!r.ok)throw new Error("Monitor unavailable ("+r.status+").");
      return r.json()}).then(function(d){if(d&&g===gen)render(d)}).catch(function(e){if(g!==gen||e.name==="AbortError")return;$("msg").textContent=e.message;$("board").hidden=true}).then(function(){clearTimeout(limit);if(g===gen)busy=false});
  }
  $("auth").addEventListener("submit",function(ev){ev.preventDefault();token=$("token").value.trim();$("token").value="";reset();
    if(!token){$("msg").textContent="Enter a gateway token.";return}
    $("out").hidden=false;   // can unplug while the first request is pending or failed
    type("Follow the white rabbit…"); load(); timer=setInterval(load,30000)});
  $("out").addEventListener("click",function(){token="";reset();$("msg").textContent="Unplugged.";type("Wake up, developer… the traces have you.")});
  reset();
})();
</script>
</body>
</html>
"""
