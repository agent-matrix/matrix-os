"""The Matrix OS dashboard, served at / by the Brain gateway.

One self-contained page: no external fonts, scripts or images. The gateway
token lives only in this page's memory (never stored) and is sent only to this
origin in X-Matrix-Token. Every value from the server is inserted as text,
never as HTML, and links are used only when they are https.
"""

INDEX = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Matrix OS</title>
<meta name="description" content="Status, tasks and activity of the Matrix systems in one place.">
<style>
:root{color-scheme:light dark;
  --bg:light-dark(#f6f7f7,#0e1211);--panel:light-dark(#fff,#161b1a);--side:light-dark(#fff,#121615);
  --line:light-dark(#e1e5e3,#27302d);--ink:light-dark(#151a18,#e9efec);--muted:light-dark(#5a6661,#9aa8a2);
  --hover:light-dark(#f0f3f1,#1d2422);--brand:light-dark(#0b7a43,#3ddc84);--on-brand:light-dark(#fff,#06210f);
  --ok:light-dark(#0b7a43,#3ddc84);--warn:light-dark(#9a5b00,#f2b445);--bad:light-dark(#c02632,#ff7b81);
  --ok-bg:light-dark(#e5f5ec,#12301f);--warn-bg:light-dark(#fdf1dc,#352813);--bad-bg:light-dark(#fdeaeb,#3a1a1d);--off-bg:light-dark(#edf0ef,#222a27);
  --sans:Inter,ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;
  --mono:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}
*{box-sizing:border-box;min-width:0}[hidden]{display:none!important}
html,body{margin:0;height:100%}
body{background:var(--bg);color:var(--ink);font:15px/1.5 var(--sans);-webkit-font-smoothing:antialiased}
h1,h2,h3,p,ul,dl,dd{margin:0;padding:0}ul{list-style:none}
h1:focus{outline:0}h1{font-size:24px;line-height:1.2;font-weight:650;letter-spacing:-.01em}h2{font-size:16px;font-weight:620}
a{color:var(--brand)}
button,input,select,textarea{font:inherit;color:inherit}
button,.btn{display:inline-flex;align-items:center;justify-content:center;gap:8px;min-height:40px;padding:0 14px;border:1px solid var(--line);border-radius:8px;background:var(--panel);cursor:pointer;text-decoration:none;color:var(--ink);font-weight:550;white-space:nowrap}
button:hover,.btn:hover{background:var(--hover)}button:disabled{opacity:.55;cursor:default}
.primary{background:var(--brand);border-color:var(--brand);color:var(--on-brand)}.primary:hover{background:var(--brand);filter:brightness(1.08)}
.quiet{border-color:transparent;background:none}.danger{color:var(--bad)}
:focus-visible{outline:2px solid var(--brand);outline-offset:2px}
input,select,textarea{width:100%;min-height:42px;padding:9px 12px;border:1px solid var(--line);border-radius:8px;background:var(--panel);font-size:16px}
textarea{min-height:96px;resize:vertical}label{display:block;font-weight:550;margin-bottom:6px}
.help{color:var(--muted);font-size:13.5px;margin-top:5px}.error{color:var(--bad);font-size:14px}.error:empty{display:none}
code{font-family:var(--mono);font-size:13px;overflow-wrap:anywhere}
.mark{width:30px;height:30px;flex:none}

/* sign in */
#gate{min-height:100%;display:grid;place-items:center;padding:24px 16px}
#gate form{width:100%;max-width:380px;background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:30px 28px;display:grid;gap:18px}
#gate .brand{display:flex;align-items:center;gap:12px}#gate p{color:var(--muted)}

/* frame */
#app{display:grid;grid-template-columns:224px minmax(0,1fr);min-height:100%}
aside{background:var(--side);border-right:1px solid var(--line);padding:20px 12px;display:flex;flex-direction:column;gap:22px;position:sticky;top:0;height:100vh}
.brand{display:flex;align-items:center;gap:10px;font-weight:650;font-size:17px}aside .brand{padding:0 8px}
nav{display:grid;gap:2px}
nav a{display:flex;align-items:center;gap:11px;min-height:40px;padding:0 10px;border-radius:8px;color:var(--muted);text-decoration:none;font-weight:550}
nav a:hover{background:var(--hover);color:var(--ink)}nav a[aria-current]{background:var(--ok-bg);color:var(--brand)}
nav svg{width:19px;height:19px;flex:none;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}
nav .count{margin-left:auto;min-width:22px;padding:0 6px;border-radius:11px;background:var(--bad-bg);color:var(--bad);font-size:13px;text-align:center}
.who{margin-top:auto;border-top:1px solid var(--line);padding:14px 8px 0;display:grid;gap:8px}.who span{color:var(--muted);font-size:13.5px}
.who button{justify-self:start;min-height:36px;margin-left:-14px}
main{padding:28px clamp(16px,3.2vw,44px) 60px;max-width:1240px;width:100%}
.top{display:flex;flex-wrap:wrap;gap:12px;align-items:center;justify-content:space-between;margin-bottom:22px}
.top p{color:var(--muted);margin-top:4px}.top .acts{display:flex;gap:8px;flex-wrap:wrap}

/* pieces */
.panel{background:var(--panel);border:1px solid var(--line);border-radius:12px;overflow:hidden}
.panel>header{display:flex;justify-content:space-between;align-items:center;gap:12px;padding:14px 18px;border-bottom:1px solid var(--line)}
.panel>header span{color:var(--muted);font-size:13.5px}
.stack{display:grid;gap:18px}.cols{display:grid;grid-template-columns:minmax(0,3fr) minmax(0,2fr);gap:18px;align-items:start}
.banner{display:flex;gap:14px;align-items:center;padding:18px 20px;border-radius:12px;background:var(--off-bg)}
.banner b{font-size:18px;font-weight:620;display:block;line-height:1.3}.banner i{width:12px;height:12px;border-radius:50%;background:var(--muted);flex:none}
.banner.ok{background:var(--ok-bg)}.banner.ok i{background:var(--ok)}.banner.bad{background:var(--bad-bg)}.banner.bad i{background:var(--bad)}.banner.warn{background:var(--warn-bg)}.banner.warn i{background:var(--warn)}
.figs{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));background:var(--panel);border:1px solid var(--line);border-radius:12px}
.figs div{padding:16px 18px;border-left:1px solid var(--line)}.figs div:first-child{border-left:0}
.figs dt{color:var(--muted);font-size:14px}.figs dd{font-size:27px;font-weight:620;line-height:1.25;font-variant-numeric:tabular-nums}
.row{display:grid;grid-template-columns:minmax(0,1fr) auto auto;gap:6px 16px;align-items:center;padding:13px 18px;border-top:1px solid var(--line)}
.row:first-child{border-top:0}.row b{font-weight:580}.row small{display:block;color:var(--muted);font-size:13.5px}
.row .num{color:var(--muted);font-variant-numeric:tabular-nums;font-size:14px;white-space:nowrap;text-align:right}
.row .btn{min-height:36px}
.tag{display:inline-flex;align-items:center;gap:7px;padding:3px 10px;border-radius:20px;font-size:13.5px;font-weight:550;background:var(--off-bg);color:var(--muted);white-space:nowrap}
.tag::before{content:"";width:7px;height:7px;border-radius:50%;background:currentColor}
.tag.ok{background:var(--ok-bg);color:var(--ok)}.tag.warn{background:var(--warn-bg);color:var(--warn)}.tag.bad{background:var(--bad-bg);color:var(--bad)}
.empty{padding:26px 18px;color:var(--muted);text-align:center}
.filters{display:flex;gap:6px;flex-wrap:wrap}.filters button{min-height:36px;padding:0 12px}.filters button[aria-pressed=true]{background:var(--ok-bg);border-color:transparent;color:var(--brand)}
.task{display:block;width:100%;text-align:left;border:0;border-top:1px solid var(--line);border-radius:0;padding:13px 18px;background:none;white-space:normal;font-weight:400;min-height:0}
.task:first-child{border-top:0}.task[aria-current]{background:var(--hover);box-shadow:inset 3px 0 var(--brand)}
.task b{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;font-weight:580;overflow-wrap:anywhere}
.task div{display:flex;justify-content:space-between;gap:10px;margin-top:7px;color:var(--muted);font-size:13.5px;align-items:center;flex-wrap:wrap}
#detail .in{padding:18px;display:grid;gap:16px}#detail .goal{font-size:16px;white-space:pre-wrap;overflow-wrap:anywhere}
.facts{display:grid;grid-template-columns:96px minmax(0,1fr);gap:7px 14px}.facts dt{color:var(--muted)}.facts dd{overflow-wrap:anywhere}
.steps li{position:relative;padding:0 0 18px 24px;overflow-wrap:anywhere}.steps li::before{content:"";position:absolute;left:3px;top:7px;width:9px;height:9px;border-radius:50%;background:var(--brand)}
.steps li::after{content:"";position:absolute;left:7px;top:20px;bottom:-3px;width:1px;background:var(--line)}.steps li:last-child{padding-bottom:0}.steps li:last-child::after{display:none}
.steps small{display:block;color:var(--muted);font-size:13.5px}.steps p{margin-top:4px;white-space:pre-wrap}
.act{border-top:1px solid var(--line);padding-top:16px;display:grid;gap:14px}
.bar{height:6px;border-radius:3px;background:var(--off-bg);margin-top:6px;overflow:hidden}.bar i{display:block;height:100%;background:var(--brand)}
.list{padding:18px;display:grid;gap:14px}.list li{color:var(--muted)}.list b{display:block;color:var(--ink);font-weight:580}
dialog{border:1px solid var(--line);border-radius:14px;padding:0;background:var(--panel);color:var(--ink);width:min(560px,calc(100vw - 32px))}dialog::backdrop{background:rgba(5,12,9,.5)}
dialog form{padding:24px;display:grid;gap:16px}.two{display:grid;grid-template-columns:1fr 1fr;gap:14px}.end{display:flex;justify-content:flex-end;gap:8px;flex-wrap:wrap}
@media(max-width:1020px){.cols{grid-template-columns:minmax(0,1fr)}}
@media(max-width:760px){
  #app{display:block}aside{position:static;height:auto;border-right:0;border-bottom:1px solid var(--line);padding:12px 16px 8px;display:grid;grid-template-columns:1fr auto;gap:10px;align-items:center}
  aside .brand{padding:0}.who{margin:0;border:0;padding:0}.who div{display:none}nav{grid-column:1/-1;grid-row:2;display:flex;overflow-x:auto;margin:0 -16px;padding:0 12px}nav a{flex:none}nav svg{display:none}
  .figs{grid-template-columns:1fr 1fr}.figs div:nth-child(3){border-left:0}.figs div:nth-child(n+3){border-top:1px solid var(--line)}
  main{padding-top:20px}.row{padding-inline:14px}.row .num{display:none}.two{grid-template-columns:1fr}}
@media(max-width:460px){.row{grid-template-columns:minmax(0,1fr) auto}.row .btn,.row>button{grid-column:1/-1}}
@media(prefers-reduced-motion:no-preference){button,.btn,nav a{transition:background .12s}}
</style>
</head>
<body>
<div id="gate">
  <form id="auth" autocomplete="off">
    <div class="brand"><svg class="mark" viewBox="0 0 32 32" aria-hidden="true"><rect width="32" height="32" rx="8" fill="var(--brand)"/><path d="M8 23V9l8 9 8-9v14" fill="none" stroke="var(--on-brand)" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/></svg><h1>Matrix OS</h1></div>
    <p>Sign in to see and manage the Matrix systems.</p>
    <div><label for="token">Access token</label>
      <input type="password" id="token" spellcheck="false" autocomplete="off" aria-describedby="tokenhelp">
      <p class="help" id="tokenhelp">Kept only while this page is open. It is never saved.</p></div>
    <p class="error" id="msg" role="alert"></p>
    <button type="submit" class="primary">Sign in</button>
  </form>
</div>

<div id="app" hidden>
  <aside>
    <div class="brand"><svg class="mark" viewBox="0 0 32 32" aria-hidden="true"><rect width="32" height="32" rx="8" fill="var(--brand)"/><path d="M8 23V9l8 9 8-9v14" fill="none" stroke="var(--on-brand)" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/></svg>Matrix OS</div>
    <nav aria-label="Sections">
      <a href="#overview"><svg viewBox="0 0 24 24"><path d="M4 11l8-7 8 7v9h-5v-6H9v6H4z"/></svg>Overview</a>
      <a href="#systems"><svg viewBox="0 0 24 24"><rect x="4" y="4" width="16" height="6" rx="1.5"/><rect x="4" y="14" width="16" height="6" rx="1.5"/><path d="M8 7h.01M8 17h.01"/></svg>Systems<span class="count" id="n-systems" hidden></span></a>
      <a href="#tasks"><svg viewBox="0 0 24 24"><path d="M9 6h11M9 12h11M9 18h11M4 6l1 1 2-2M4 12l1 1 2-2M4 18l1 1 2-2"/></svg>Tasks<span class="count" id="n-tasks" hidden></span></a>
      <a href="#activity"><svg viewBox="0 0 24 24"><path d="M3 12h4l3-7 4 14 3-7h4"/></svg>AI activity</a>
      <a href="#access"><svg viewBox="0 0 24 24"><path d="M12 3l8 3v6c0 5-3.500 8-8 9-4.500-1-8-4-8-9V6z"/></svg>Access</a>
    </nav>
    <div class="who"><div><b id="me"></b><br><span id="role"></span></div><button type="button" class="quiet" id="out">Sign out</button></div>
  </aside>
  <main>
    <div class="top"><div><h1 id="title" tabindex="-1"></h1><p id="sub"></p></div>
      <div class="acts"><button type="button" id="refresh">Refresh</button><button type="button" class="primary" id="new" hidden>New task</button></div></div>
    <div id="view" class="stack" aria-live="off"></div>
  </main>
</div>

<dialog id="dlg" aria-labelledby="dlgt"><form id="create" autocomplete="off">
  <h2 id="dlgt">New task</h2>
  <div><label for="goal">What should be done?</label><textarea id="goal" maxlength="8000" required></textarea></div>
  <div><label for="target">Where?</label><input id="target" maxlength="512" required placeholder="agent-matrix/matrix-hub, branch ultimate"><p class="help">The repository and branch, or the page.</p></div>
  <div class="two"><div><label for="engineer">Who does it</label><select id="engineer" required></select></div>
    <div><label for="verifier">Who checks it</label><select id="verifier" required></select></div></div>
  <p class="help">This records the task for them. It does not run or deploy anything.</p>
  <p class="error" id="cmsg" role="alert"></p>
  <div class="end"><button type="button" class="quiet" id="cancel">Cancel</button><button type="submit" class="primary" id="save">Create task</button></div>
</form></dialog>

<script>
(function(){
  "use strict";
  function $(id){ return document.getElementById(id); }
  // el("div.cls", {attr}, child, child…): text children are always text nodes
  function el(spec, attrs){
    var p = spec.split("."), e = document.createElement(p[0]), i;
    if (p.length > 1) e.className = p.slice(1).join(" ");
    for (var k in (attrs || {})) { if (k === "on") e.addEventListener("click", attrs.on); else if (attrs[k] != null && attrs[k] !== false) e.setAttribute(k, attrs[k] === true ? "" : attrs[k]); }
    for (i = 2; i < arguments.length; i++) { var c = arguments[i]; if (c != null && c !== false) e.appendChild(c.nodeType ? c : document.createTextNode(String(c))); }
    return e;
  }
  function link(url, text, cls){
    if (String(url || "").indexOf("https:" + "//") !== 0) return null;
    return el("a" + (cls || ""), {href: url, target: "_blank", rel: "noopener noreferrer"}, text);
  }
  function ago(t){
    var s = (Date.now() - new Date(t).getTime()) / 1000; if (!t || isNaN(s)) return "";
    if (s < 60) return "just now"; if (s < 3600) return Math.floor(s / 60) + " min ago";
    if (s < 86400) return Math.floor(s / 3600) + " h ago"; var d = Math.floor(s / 86400); return d === 1 ? "yesterday" : d + " days ago";
  }
  function dur(v){ return v == null ? "–" : v >= 1000 ? (v / 1000).toFixed(1) + " s" : v + " ms"; }
  function short(n){ return n >= 1e6 ? (n / 1e6).toFixed(1) + "M" : n >= 1000 ? (n / 1000).toFixed(1) + "k" : String(n); }

  var STATE = {ok: ["ok", "Working"], slow: ["warn", "Slow"], down: ["bad", "Not working"], unknown: ["", "Unknown"], running: ["warn", "Running"]};
  var RUN = {ok: "Succeeded", down: "Failed", running: "Running", unknown: "Unknown"};
  var TASK = {awaiting_implementation: ["warn", "To do"], awaiting_qa: ["warn", "To check"], needs_repair: ["bad", "Needs repair"], qa_blocked: ["bad", "Check blocked"], qa_passed: ["ok", "Passed"], cancelled: ["", "Cancelled"]};
  var EVENT = {create: "Task created", implementation: "Work recorded", verification: "Checked", cancel: "Cancelled"};
  function taskInfo(s){ return TASK[s] || ["", String(s).replace(/_/g, " ")]; }
  function tag(pair){ return el("span.tag" + (pair[0] ? "." + pair[0] : ""), null, pair[1]); }

  // One session: signing out or in again aborts its requests, and an answer
  // that arrives for an older session is dropped.
  var token = "", gen = 0, ctl = null, me = null, timer = null, view = "overview", filter = "open", picked = null, detail = null, detailSeq = 0, form = null,
    detailBox = el("section.panel", {id: "detail"});   // one element for the whole session, so a redraw keeps a half-filled form
  var data = {}, fail = {}, busy = {};
  function api(path, body){
    var g = gen, opt = {headers: {"X-Matrix-Token": token}, cache: "no-store", signal: ctl.signal};
    if (body) { opt.method = "POST"; opt.headers["Content-Type"] = "application/json"; opt.body = JSON.stringify(body); }
    return fetch(path, opt).then(function(r){
      return r.json().catch(function(){ return {}; }).then(function(d){
        if (g !== gen) throw {stale: true};
        if (r.status === 401) { signOut("Your access token was not accepted."); throw {stale: true}; }
        if (!r.ok) throw new Error(r.status === 503 ? "The task record can't be reached right now. Try again in a minute." : r.status === 403 ? "Your role can't do this." : r.status === 409 ? "The task has changed. Refresh and try again." : "The request failed (" + r.status + ").");
        return d;
      });
    }, function(e){ throw g !== gen || e.name === "AbortError" ? {stale: true} : new Error("No connection to Matrix OS."); });
  }
  function load(key, path){
    if (busy[key]) return busy[key];
    var g = gen;
    var p = api(path).then(function(d){ data[key] = d; fail[key] = null; }, function(e){ if (e.stale) return; fail[key] = e.message; })
      .then(function(){ if (g !== gen) return; busy[key] = null; draw(); });
    busy[key] = p; return p;
  }
  function refresh(){
    load("tasks", "/v1/tasks"); load("services", "/api/services"); load("workflows", "/api/workflows");
    if (me.role === "operator") load("monitor", "/api/monitor");
    if (picked) loadDetail();
  }
  function loadDetail(){
    var mine = ++detailSeq, id = picked;
    api("/v1/tasks/" + encodeURIComponent(id)).then(function(t){ if (mine !== detailSeq) return; detail = t; fail.detail = null; drawDetail(); },
      function(e){ if (e.stale || mine !== detailSeq) return; fail.detail = e.message; drawDetail(); });
  }

  // views
  var VIEWS = {overview: "Overview", systems: "Systems", tasks: "Tasks", activity: "AI activity", access: "Access"};
  var SUBS = {systems: "Every part of Matrix, checked live.", tasks: "Work for the engineers, checked by someone else.", activity: "What Matrix AI did in the last 24 hours.", access: "Who you are and what this dashboard can do."};
  function wait(key){ return el("p.empty", null, fail[key] || "Loading…"); }
  function items(key){ return data[key] && !fail[key] ? data[key].items : null; }
  function serviceRow(s){ return el("div.row", null, el("div", null, el("b", null, s.name), el("small", null, s.about)), el("div.num", null, s.ms == null ? "" : dur(s.ms)), tag(s.state === "unknown" ? ["", s.detail] : STATE[s.state] || STATE.unknown)); }
  function problems(){
    var out = [];
    (items("services") || []).forEach(function(s){ if (s.state === "down" || s.state === "slow") out.push([s.state === "down" ? "bad" : "warn", s.name, s.detail, link(s.url, "Open", ".btn")]); });
    (items("workflows") || []).forEach(function(w){ if (w.state === "down") out.push(["bad", w.name, w.detail + " " + ago(w.at), link(w.run_url || w.url, "See why", ".btn")]); });
    openTasks().forEach(function(t){ var i = taskInfo(t.status); if (i[0] === "bad") out.push(["bad", t.goal, "Task: " + i[1].toLowerCase(), el("button", {type: "button", on: function(){ pick(t.id); location.hash = "tasks"; }}, "Open")]); });
    return out;
  }
  function openTasks(){ return ((data.tasks || {}).tasks || []).filter(function(t){ return t.status !== "qa_passed" && t.status !== "cancelled"; }); }
  function figures(list){ var d = el("dl.figs"); list.forEach(function(x){ d.appendChild(el("div", null, el("dt", null, x[0]), el("dd", null, x[1]))); }); return d; }
  function panel(title, note){ var p = el("section.panel", null, el("header", null, el("h2", null, title), note ? el("span", null, note) : null)); p.body = el("div"); p.appendChild(p.body); return p; }

  function overview(box){
    var sv = items("services"), bad = problems(), down = bad.filter(function(b){ return b[0] === "bad"; }).length;
    var missing = ["services", "workflows", "tasks"].filter(function(k){ return fail[k]; }).length;
    var b = !sv && !fail.services ? ["", "Checking the systems…", "This takes a few seconds."] :
      bad.length ? [down ? "bad" : "warn", bad.length === 1 ? "One thing needs attention" : bad.length + " things need attention", "Listed below, with a link to each."] :
      missing ? ["warn", "Some checks could not be made", "See the sections below."] : ["ok", "Everything is working", "All systems answered and no task is stuck."];
    box.appendChild(el("div.banner" + (b[0] ? "." + b[0] : ""), {role: "status"}, el("i"), el("div", null, el("b", null, b[1]), b[2])));
    var m = data.monitor && data.monitor.configured && !data.monitor.error && !fail.monitor ? data.monitor : null, none = "–";
    var f = [["Systems working", sv ? sv.filter(function(s){ return s.state === "ok"; }).length + " of " + sv.length : none], ["Open tasks", data.tasks && !fail.tasks ? openTasks().length + (data.tasks.next_after ? "+" : "") : none]];
    if (me.role === "operator") f.push(["AI requests, 24 h", m ? short(m.traces) + (m.truncated ? "+" : "") : none], ["AI errors, 24 h", m ? (m.error_rate * 100).toFixed(1) + "%" : none]);
    box.appendChild(figures(f));
    var cols = el("div.cols"), left = panel("Needs attention"), right = panel("Systems", data.services ? "Checked " + ago(data.services.checked_at) : "");
    bad.forEach(function(x){ left.body.appendChild(el("div.row", null, el("div", null, el("b", null, x[1]), el("small", null, x[2])), tag([x[0], x[0] === "bad" ? "Problem" : "Watch"]), x[3])); });
    if (!bad.length) left.body.appendChild(sv ? el("p.empty", null, missing ? "Nothing found in the checks that were made." : "Nothing. All good.") : wait("services"));
    if (sv) sv.forEach(function(s){ right.body.appendChild(serviceRow(s)); }); else right.body.appendChild(wait("services"));
    cols.appendChild(left); cols.appendChild(right); box.appendChild(cols);
  }
  function systems(box){
    var a = panel("Services", data.services ? "Checked " + ago(data.services.checked_at) : ""), b = panel("Automation", "Runs on GitHub");
    var sv = items("services"), wf = items("workflows");
    if (sv) sv.forEach(function(s){ var r = serviceRow(s); r.style.gridTemplateColumns = ""; r.removeChild(r.children[1]); r.firstChild.lastChild.textContent = s.about + (s.ms == null ? "" : " · answered in " + dur(s.ms)); r.appendChild(link(s.url, "Open", ".btn")); a.body.appendChild(r); }); else a.body.appendChild(wait("services"));
    if (wf) wf.forEach(function(w){ b.body.appendChild(el("div.row", null, el("div", null, el("b", null, w.name), el("small", null, w.about + (w.at ? " · " + ago(w.at) : w.state === "unknown" ? " · " + w.detail : ""))), w.run_url ? el("a.tag" + (STATE[w.state][0] ? "." + STATE[w.state][0] : ""), {href: w.run_url, target: "_blank", rel: "noopener noreferrer", style: "text-decoration:none"}, RUN[w.state]) : tag([STATE[w.state][0], RUN[w.state]]), link(w.url, "Run on GitHub", ".btn"))); }); else b.body.appendChild(wait("workflows"));
    box.appendChild(a); box.appendChild(b);
    box.appendChild(el("p.help", null, "“Run on GitHub” opens the page with the Run workflow button. GitHub asks for your own login, so nobody can deploy from this dashboard alone."));
  }
  function tasks(box){
    var all = (data.tasks || {}).tasks, F = {open: "Open", done: "Done", all: "All"}, bar = el("div.filters", {role: "group", "aria-label": "Show"});
    Object.keys(F).forEach(function(k){ bar.appendChild(el("button", {type: "button", "aria-pressed": String(filter === k), on: function(){ filter = k; draw(); }}, F[k])); });
    box.appendChild(bar);
    var cols = el("div.cols"), list = el("section.panel", {id: "list"}); box.appendChild(cols); cols.style.gridTemplateColumns = "";
    if (fail.tasks || !all) list.appendChild(wait("tasks"));
    else {
      var open = openTasks(), show = filter === "all" ? all : filter === "open" ? open : all.filter(function(t){ return open.indexOf(t) < 0; });
      if (!show.length) list.appendChild(el("p.empty", null, filter === "open" ? "No open tasks." : "No tasks here yet."));
      show.forEach(function(t){ list.appendChild(el("button.task", {type: "button", "aria-current": picked === t.id, on: function(){ pick(t.id); draw(); }}, el("b", null, t.goal), el("div", null, el("span", null, t.target), tag(taskInfo(t.status))))); });
      if (data.tasks.next_after) list.appendChild(el("p.empty", null, "Showing the first 100 tasks."));
    }
    cols.appendChild(list); cols.appendChild(detailBox); drawDetail();
  }
  function pick(id){ picked = id; detail = null; fail.detail = null; form = null; loadDetail(); }
  function field(id, name, input, help){ input.id = id; return el("div", null, el("label", {for: id}, name), input, help ? el("p.help", null, help) : null); }
  function drawDetail(){
    var box = detailBox;
    if (form && detail && form.dataset.key === detail.id + detail.status && box.contains(form)) return;   // keep what is being typed
    box.textContent = "";
    if (!picked) { box.appendChild(el("p.empty", null, "Choose a task to see its history.")); return; }
    if (!detail) { box.appendChild(el("p.empty", null, fail.detail || "Loading…")); return; }
    var t = detail, d = el("div.in"), facts = el("dl.facts");
    d.appendChild(el("div", null, tag(taskInfo(t.status)))); d.appendChild(el("p.goal", null, t.goal));
    [["Where", t.target], ["Done by", t.engineer], ["Checked by", t.verifier], ["Commit", t.commit_sha && el("code", null, t.commit_sha)], ["Task ID", el("code", null, t.id)]].forEach(function(x){ if (x[1]) { facts.appendChild(el("dt", null, x[0])); facts.appendChild(el("dd", null, x[1])); } });
    d.appendChild(facts); d.appendChild(el("h2", null, "History"));
    var ul = el("ul.steps");
    (t.events || []).forEach(function(e){ var p = e.payload || {}; ul.appendChild(el("li", null, el("b", null, (EVENT[e.kind] || e.kind) + (p.outcome ? ": " + p.outcome : "")), el("small", {title: e.created_at}, e.actor + " · " + ago(e.created_at)), e.kind !== "create" && p.summary ? el("p", null, p.summary) : null)); });
    d.appendChild(ul); d.appendChild(el("p.help", null, "History is reported by the people named. A passed check is not your approval to merge or deploy."));
    form = action(t); if (form) d.appendChild(form);
    box.appendChild(d);
  }
  function action(t){
    var kind = null, title, parts = [], build;
    if (me.role === "engineer" && me.name === t.engineer && (t.status === "awaiting_implementation" || t.status === "needs_repair")) {
      kind = "implementation"; title = "Record your work";
      var c = el("input", {required: true, pattern: "[0-9a-f]{40}", maxlength: 40, spellcheck: "false"}); parts.push(field("commit", "Commit", c, "The full 40-character commit ID."));
      build = function(b){ b.commit = c.value.trim(); };
    } else if (me.role === "verifier" && me.name === t.verifier && t.status === "awaiting_qa") {
      kind = "verification"; title = "Record your check";
      var o = el("select", {required: true}, el("option", {value: ""}, "Choose…"), el("option", {value: "PASS"}, "Passed"), el("option", {value: "FAIL"}, "Failed"), el("option", {value: "BLOCKED"}, "Could not be checked")); parts.push(field("outcome", "Result", o));
      build = function(b){ b.outcome = o.value; b.commit = t.commit_sha; b.implementation_event = t.implementation_event; };
    } else if (me.role === "operator" && me.name === t.owner && t.status !== "qa_passed" && t.status !== "cancelled") { kind = "cancel"; title = "Cancel this task"; build = function(){}; }
    if (!kind) return null;
    var s = el("textarea", {required: true, maxlength: 8000}), msg = el("p.error", {role: "alert"}), go = el("button" + (kind === "cancel" ? ".danger" : ".primary"), {type: "submit"}, kind === "cancel" ? "Cancel task" : "Save");
    parts.push(field("summary", kind === "cancel" ? "Why?" : "What was done and seen", s));
    var f = el("form.act", {autocomplete: "off"}); f.dataset.key = t.id + t.status; if (kind === "cancel") { var det = el("details", null, el("summary", {style: "cursor:pointer"}, title)), inner = el("div.act", {style: "border:0"}); parts.concat([msg, el("div", null, go)]).forEach(function(x){ inner.appendChild(x); }); det.appendChild(inner); f.appendChild(det); }
    else { f.appendChild(el("h2", null, title)); parts.concat([msg, el("div", null, go)]).forEach(function(x){ f.appendChild(x); }); }
    var send = once();
    f.addEventListener("submit", function(ev){
      ev.preventDefault(); var body = {summary: s.value.trim()}; build(body);
      if (!body.summary) { msg.textContent = "Please write a short summary."; return; }
      go.disabled = true; msg.textContent = "";
      api("/v1/tasks/" + encodeURIComponent(t.id) + "/" + kind, send(body)).then(function(){ form = null; if (picked === t.id) { detail = null; drawDetail(); } refresh(); }, function(e){ if (e.stale) return; go.disabled = false; msg.textContent = e.message; });
    });
    return f;
  }
  // The same content keeps its event ID, so sending it again after a lost answer cannot record it twice.
  function once(prefix){ var last = "", id = ""; return function(body){ var k = JSON.stringify(body); if (k !== last) { last = k; id = (prefix || "ui") + "-" + uid(); } return Object.assign({event_id: id}, body); }; }
  function uid(){ var a = new Uint8Array(8); crypto.getRandomValues(a); return Array.prototype.map.call(a, function(b){ return ("0" + b.toString(16)).slice(-2); }).join(""); }

  function activity(box){
    var d = data.monitor;
    if (me.role !== "operator") { box.appendChild(el("div.panel", null, el("p.empty", null, "Only the operator can see AI activity."))); return; }
    if (!d || fail.monitor) { box.appendChild(el("div.panel", null, wait("monitor"))); return; }
    if (!d.configured || d.error) { box.appendChild(el("div.panel", null, el("p.empty", null, d.configured ? "Langfuse can't be read: " + d.error + "." : "Langfuse is not connected. Add LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY to this Space."))); return; }
    if (d.truncated) box.appendChild(el("p.help", null, "Only the newest 2,000 records are counted."));
    box.appendChild(figures([["Requests", short(d.traces)], ["Errors", (d.error_rate * 100).toFixed(1) + "%"], ["Typical answer time", dur(d.latency_ms.p50)], ["Cost", "$" + Number(d.cost_usd).toFixed(2)]]));
    var cols = el("div.cols"), a = panel("Latest requests", "Updated " + ago(d.generated_at)), m = panel("Models used", short(d.tokens) + " tokens");
    if (!d.recent.length) a.body.appendChild(el("p.empty", null, "No requests in the last 24 hours."));
    d.recent.forEach(function(t){ var name = link(t.url, t.name || t.trace_id) || (t.name || t.trace_id); a.body.appendChild(el("div.row", null, el("div", null, el("b", null, name), el("small", null, [ago(t.start), (t.models || []).join(", ")].filter(Boolean).join(" · "))), el("div.num", null, dur(t.ms)), tag(t.errors ? ["bad", t.errors === 1 ? "1 error" : t.errors + " errors"] : ["ok", "OK"]))); });
    if (!d.models.length) m.body.appendChild(el("p.empty", null, "No model calls yet."));
    else { var top = Math.max.apply(null, d.models.map(function(x){ return x.calls; })), l = el("div.list"); d.models.forEach(function(x){ var i = el("i"); i.style.width = 100 * x.calls / top + "%"; l.appendChild(el("div", null, el("div", {style: "display:flex;justify-content:space-between;gap:12px"}, el("span", {style: "overflow-wrap:anywhere"}, x.model), el("span", null, x.calls)), el("div.bar", null, i))); }); m.body.appendChild(l); }
    cols.appendChild(a); cols.appendChild(m); box.appendChild(cols);
    var lf = link(d.langfuse_url, "Open Langfuse", ".btn"); if (lf) box.appendChild(el("div", null, lf));
  }
  function access(box){
    var CAN = {operator: "Create and cancel tasks, and see everything.", engineer: "Record finished work on the tasks assigned to you.", verifier: "Record check results on the tasks assigned to you."};
    var a = panel("You"), f = el("dl.facts", {style: "padding:18px"}); [["Name", me.name], ["Role", me.role], ["You can", CAN[me.role]]].forEach(function(x){ f.appendChild(el("dt", null, x[0])); f.appendChild(el("dd", null, x[1])); }); a.body.appendChild(f); box.appendChild(a);
    if (me.people) { var p = panel("People"), any = false; ["engineer", "verifier"].forEach(function(r){ me.people[r].forEach(function(n){ any = true; p.body.appendChild(el("div.row", null, el("b", null, n), el("span", {style: "color:var(--muted)"}, r === "engineer" ? "Does the work" : "Checks the work"))); }); }); if (!any) p.body.appendChild(el("p.empty", null, "Nobody else has access yet.")); box.appendChild(p); }
    var s = panel("How it is protected"), u = el("ul.list"); [["Nothing runs from here", "Deployments and imports start on GitHub, with your own login."], ["Work and checks are separate", "The person who does a task can't approve it."], ["The history can't be edited", "Every step is added with its author, time and exact commit."], ["Your token is not saved", "Closing or reloading this page signs you out."]].forEach(function(x){ u.appendChild(el("li", null, el("b", null, x[0]), x[1])); }); s.body.appendChild(u); box.appendChild(s);
    box.appendChild(el("p.help", null, "To add people or change tokens, edit MATRIX_BRAIN_IDENTITIES in this Space's settings."));
  }

  function badge(id, n){ $(id).hidden = !n; $(id).textContent = n; }
  function draw(){
    if (!me) return;
    var typing = document.activeElement && document.activeElement.closest && document.activeElement.closest("#detail form");
    Array.prototype.forEach.call(document.querySelectorAll("nav a"), function(a){ if (a.hash === "#" + view) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current"); });
    badge("n-systems", (items("services") || []).concat(items("workflows") || []).filter(function(s){ return s.state === "down"; }).length);
    badge("n-tasks", openTasks().filter(function(t){ return taskInfo(t.status)[0] === "bad"; }).length);
    $("title").textContent = VIEWS[view]; $("sub").textContent = SUBS[view] || ""; $("sub").hidden = !SUBS[view];
    $("new").hidden = me.role !== "operator" || (view !== "tasks" && view !== "overview");
    if (typing && view === "tasks") return;   // a refresh must not take the form away
    var box = $("view"); box.textContent = "";
    ({overview: overview, systems: systems, tasks: tasks, activity: activity, access: access})[view](box);
  }
  function route(){ var h = location.hash.slice(1); view = VIEWS[h] ? h : location.pathname === "/monitor" ? "activity" : "overview"; if (me) { form = null; draw(); $("title").focus({preventScroll: true}); scrollTo(0, 0); } }
  addEventListener("hashchange", route);

  function signOut(text){
    token = ""; gen++; if (ctl) ctl.abort(); ctl = new AbortController(); clearInterval(timer);
    me = null; data = {}; fail = {}; busy = {}; picked = detail = form = null; if ($("dlg").open) $("dlg").close();
    $("create").reset(); $("view").textContent = detailBox.textContent = ""; $("app").hidden = true; $("gate").hidden = false; $("msg").textContent = text || "";
  }
  $("auth").addEventListener("submit", function(ev){
    ev.preventDefault(); var t = $("token").value.trim(); $("token").value = ""; signOut("");
    if (!t) { $("msg").textContent = "Paste your access token first."; return; }
    token = t; $("msg").textContent = "";
    api("/api/session").then(function(s){
      me = s; $("me").textContent = s.name; $("role").textContent = s.role.charAt(0).toUpperCase() + s.role.slice(1);
      $("gate").hidden = true; $("app").hidden = false; route(); refresh();
      timer = setInterval(function(){ if (!document.hidden) refresh(); }, 60000);
    }).catch(function(e){ if (!e.stale) $("msg").textContent = e.message; });
  });
  $("out").addEventListener("click", function(){ signOut("You are signed out."); $("token").focus(); });
  $("refresh").addEventListener("click", refresh);

  var prepared = once("create"), newId = "", newFor = "";
  $("new").addEventListener("click", function(){
    ["engineer", "verifier"].forEach(function(r){ var s = $(r); s.textContent = ""; me.people[r].forEach(function(n){ s.appendChild(el("option", {value: n}, n)); }); });
    var ready = me.people.engineer.length && me.people.verifier.length; $("save").disabled = !ready;
    $("cmsg").textContent = ready ? "" : "A task needs one engineer and one verifier. Add them in the Space's settings first."; $("dlg").showModal(); $("goal").focus();
  });
  $("cancel").addEventListener("click", function(){ $("dlg").close(); });
  $("create").addEventListener("submit", function(ev){
    ev.preventDefault(); var b = {goal: $("goal").value.trim(), target: $("target").value.trim(), engineer: $("engineer").value, verifier: $("verifier").value};
    if (!b.goal || !b.target) { $("cmsg").textContent = "Fill in what and where."; return; }
    var k = JSON.stringify(b); if (k !== newFor) { newFor = k; newId = (b.goal.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+/, "").slice(0, 40).replace(/-+$/, "") || "task") + "-" + uid().slice(0, 6); }
    b.id = newId; $("save").disabled = true; $("cmsg").textContent = "";
    api("/v1/tasks", prepared(b)).then(function(){ $("save").disabled = false; $("dlg").close(); $("create").reset(); newFor = ""; filter = "open"; pick(b.id); location.hash = "tasks"; refresh(); },
      function(e){ if (e.stale) return; $("save").disabled = false; $("cmsg").textContent = e.message; });
  });
  ctl = new AbortController(); route(); $("token").focus();
})();
</script>
</body>
</html>
"""
