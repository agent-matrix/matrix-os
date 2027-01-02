"""The Matrix OS dashboard, served at / by the Brain gateway.

One self-contained page: no external fonts, scripts or images. The gateway
key or password session lives only in this page's memory. Its header goes
only to this origin. Every value from the server is inserted as text,
never as HTML, and links are used only when they are https. Chat answers are
Markdown: marked renders them and DOMPurify cleans the result. The terminal is
xterm.js. Those files are served by the gateway itself from matrix_os/static.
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
  --bg:light-dark(#f4f7f6,#0b0f10);--panel:light-dark(#fff,#131819);--side:light-dark(#fff,#101415);
  --line:light-dark(#e1e5e3,#283031);--ink:light-dark(#151a18,#f2f6f5);--muted:light-dark(#5a6661,#9aa8a6);
  --hover:light-dark(#f0f3f1,#1d2525);--brand:light-dark(#0b7a43,#61e5a5);--on-brand:light-dark(#fff,#06210f);
  --ok:light-dark(#0b7a43,#61e5a5);--warn:light-dark(#9a5b00,#f2b445);--bad:light-dark(#c02632,#ff7b81);
  --ok-bg:light-dark(#e5f5ec,#15372a);--warn-bg:light-dark(#fdf1dc,#352813);--bad-bg:light-dark(#fdeaeb,#3a1a1d);--off-bg:light-dark(#edf0ef,#222a27);
  --fg:light-dark(#3f5149,#c3cccb);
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
#gate .brand{display:flex;align-items:center;gap:12px}#gate p:not(.error){color:var(--muted)}
#gate form[data-password="true"]{max-width:410px;padding:28px clamp(16px,6vw,31px);border-radius:17px;gap:22px}
#auth[data-password="true"] h1,#auth h2{font-size:clamp(18px,5.6vw,22px);font-weight:640;letter-spacing:-.03em}
#auth[data-password="true"] .mark{width:32px;height:32px}
#gateWave{height:60px;flex:1;margin:-14px calc(-1 * clamp(16px,6vw,31px)) -14px auto;pointer-events:none;color:var(--brand)}
#methods{display:grid;grid-template-columns:1fr 1fr;gap:2px;background:var(--bg);border:1px solid var(--line);border-radius:10px;padding:3px}
#methods button{font-size:14px;padding:0 4px;color:var(--muted);background:none;border-color:transparent}
#methods button:hover{background:var(--hover)}
#methods button[aria-pressed=true]{color:var(--brand);background:var(--ok-bg);border-color:color-mix(in srgb,var(--brand) 22%,transparent)}
#auth .entry{position:relative;display:flex;align-items:center;color:var(--muted)}
#auth .entry input{width:100%;background:var(--bg);color:var(--ink);height:48px;padding-inline:42px}
#auth .entry>svg{position:absolute;left:13px;pointer-events:none}
#auth .entry button{position:absolute;right:2px;width:42px;height:44px;padding:0}
#auth .entry button[aria-pressed=true]{color:var(--brand)}
#auth .entry input::placeholder{font-size:14px;color:var(--muted)}
#auth .primary{min-height:46px;font-size:16px}
#auth[data-password="true"] #keyFields{min-height:172px}
#auth label{font-size:14px}
#auth #tokenhelp{margin-top:12px}
@media(max-width:380px){
  #gate form{padding:22px 16px}
  #methods button{gap:4px;font-size:13px;min-height:44px}
  #auth .entry input::placeholder{font-size:13px}
  #methods .icon{width:16px}
}

/* One sidebar. It becomes a modal drawer on smaller screens. */
#app{display:grid;grid-template-columns:232px minmax(0,1fr);min-height:100%}
aside{background:var(--side);border-right:1px solid var(--line);padding:22px 14px 14px;display:flex;flex-direction:column;gap:20px;position:sticky;top:0;height:100vh;height:100dvh;overflow-y:auto;overscroll-behavior:contain}
.brand{display:flex;align-items:center;gap:11px;font-weight:700;font-size:20px;letter-spacing:-.04em}aside .brand{padding:0 10px}
nav{display:grid;gap:2px}
nav hr{width:100%;margin:9px 0;border:0;border-top:1px solid var(--line)}
nav a{display:flex;align-items:center;gap:12px;min-height:40px;padding:0 12px;border-radius:8px;color:var(--fg);text-decoration:none;font-weight:500;letter-spacing:-.01em}
nav a:hover{background:var(--hover);color:var(--ink)}nav a[aria-current]{background:var(--ok-bg);color:var(--brand);font-weight:600}
nav svg,.icon{width:19px;height:19px;flex:none;fill:none;stroke:currentColor;stroke-width:1.75;stroke-linecap:round;stroke-linejoin:round}
nav .count{margin-left:auto;min-width:22px;padding:1px 5px;border-radius:6px;background:var(--bad-bg);color:var(--bad);font-size:12px;text-align:center}
#n-decisions{background:var(--warn-bg);color:var(--warn)}
#classic{margin-top:auto;justify-content:flex-start;padding:0 10px;font-size:14px;color:var(--muted)}
.who{border-top:1px solid var(--line);padding:14px 4px 0;display:flex;gap:8px;align-items:center;font-size:14px;line-height:1.3}
.who div{overflow-wrap:anywhere;flex:1}.who span{color:var(--muted);font-size:13px}.who button{padding:0 8px;flex:none}
main{padding:28px clamp(16px,3vw,54px) 60px;max-width:1460px;width:100%;margin-inline:auto}
.top{display:grid;grid-template-columns:1fr auto;align-items:center;gap:4px 12px;margin-bottom:22px}
.top h1{font-size:27px;letter-spacing:-.04em}
.top p{grid-column:1/-1;color:var(--muted)}.top .acts{display:flex;gap:8px;font-size:14px}
.square svg{display:block}.square{padding:0;width:40px;flex:none;color:var(--fg)}
#menu,#closeMenu{display:none}#closeMenu{margin-left:auto}
#shade{position:fixed;inset:0;background:#03070ab0;z-index:10}
body.drawer-open{overflow:hidden}
#new{font-weight:600;background:#57e29d;color:#092619;border:0}
#new:hover{background:#75eeb1}
#new .icon{width:17px}
@media(max-width:1023px){
  #app{display:block}
  #menu,#closeMenu{display:inline-flex}
  aside{position:fixed;inset:0 auto 0 0;width:min(298px,90vw);z-index:11;padding-bottom:max(16px,env(safe-area-inset-bottom))}
  aside .brand{padding-right:0}nav a{min-height:44px}
  .top{grid-template-columns:auto minmax(0,1fr) auto;column-gap:8px}
  .top h1{font-size:23px}
  #menu{margin-left:-8px}
  #detail{order:-1}
}
@media(max-width:640px){
  .top{margin-bottom:16px}.top .acts{gap:6px}
  .top h1{font-size:21px}
  .top p{font-size:14px}
  #refresh,#new{padding:0;width:40px}
  #refresh span,#new span{display:none}
}
@media(max-width:374px){
  .top h1{font-size:18px}.top{column-gap:4px}.top .acts{gap:4px}
}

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
.row .btn{min-height:36px}.row small{overflow-wrap:anywhere}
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
.tools{margin:0;display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.live{background:#0b0f0e;border-radius:12px;overflow:hidden;border:1px solid var(--line)}
.live header{display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;padding:10px 12px;background:var(--panel);border-bottom:1px solid var(--line)}
.tabs i{display:inline-block;width:8px;height:8px;margin-left:8px;border-radius:50%;background:var(--brand)}
.live .screen{height:max(300px,calc(100vh - 300px));padding:10px 4px 10px 12px}.live button{min-height:36px}
.chat{display:grid;grid-template-columns:250px minmax(0,1fr);gap:18px;height:max(420px,calc(100vh - 170px))}
.chat .past{display:flex;flex-direction:column;overflow:hidden}.chat .past>div{overflow:auto}
.past button.item{display:block;width:100%;min-height:0;border:0;border-radius:0;background:none;text-align:left;padding:10px 16px;font-weight:500;overflow:hidden;text-overflow:ellipsis}
.past button.item[aria-current]{background:var(--hover);box-shadow:inset 3px 0 var(--brand)}.past button.item small{display:block;color:var(--muted);font-weight:400}
.talk{display:flex;flex-direction:column}.talk .log{flex:1;overflow:auto;padding:22px clamp(14px,3vw,34px);display:flex;flex-direction:column;gap:18px}
.msg{max-width:74ch;overflow-wrap:anywhere}.msg.user{align-self:flex-end;background:var(--ok-bg);padding:10px 15px;border-radius:14px;white-space:pre-wrap;max-width:min(74ch,85%)}
.msg>:is(.code,p,ul,ol,pre,table,blockquote,h1,h2,h3,h4)+*{margin-top:12px}.msg ul,.msg ol{padding-left:22px;list-style:revert}.msg :is(h1,h2,h3,h4){font-size:16px}
.msg table{border-collapse:collapse;display:block;overflow:auto}.msg :is(td,th){border:1px solid var(--line);padding:5px 10px;text-align:left}
.code{border:1px solid var(--line);border-radius:10px;overflow:hidden;margin-top:12px}.code pre{margin:0;padding:12px 14px;overflow:auto;background:var(--bg)}.code pre code{overflow-wrap:normal}
.code .tools{padding:6px 8px;border-top:1px solid var(--line)}.msg .code.one{display:flex;align-items:center;background:var(--bg)}.msg .code.one pre{flex:1;min-width:0}.msg .code.one .tools{border:0;flex-wrap:nowrap;flex:none}
.msg .foot{display:flex;flex-wrap:wrap;align-items:center;gap:4px 12px;margin-top:12px;color:var(--muted);font-size:14px}.msg .foot button{min-height:32px;padding:0 10px;font-size:14px}.msg .sources{color:var(--muted);font-size:14px}
.dots i{display:inline-block;width:7px;height:7px;margin-right:5px;border-radius:50%;background:var(--muted);animation:dot 1.2s infinite}.dots i:nth-child(2){animation-delay:.2s}.dots i:nth-child(3){animation-delay:.4s}@keyframes dot{0%,60%,100%{opacity:.25}30%{opacity:1}}@media(prefers-reduced-motion:reduce){.dots i{animation:none}}
.ideas{display:flex;flex-wrap:wrap;gap:10px;justify-content:center}.hello{margin:auto;text-align:center;display:grid;gap:18px}.hello b{font-size:20px}.code button{min-height:32px;padding:0 10px;font-size:14px}
.talk form{border-top:1px solid var(--line);padding:12px;display:grid;gap:8px}.talk .send{display:flex;gap:8px;align-items:flex-end}.talk textarea{min-height:46px;height:46px;max-height:180px;resize:none}
.talk .send button{min-height:46px}
details>summary{cursor:pointer}dialog{border:1px solid var(--line);border-radius:14px;padding:0;background:var(--panel);color:var(--ink);width:min(560px,calc(100vw - 32px))}dialog::backdrop{background:rgba(5,12,9,.5)}
dialog form{padding:24px;display:grid;gap:16px}.two{display:grid;grid-template-columns:1fr 1fr;gap:14px}
#sheet{width:min(600px,calc(100vw - 32px));max-height:calc(100dvh - 32px)}#sheet .top{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:4px 12px;padding:22px 24px 0;margin:0}#sheet .top p{color:var(--muted);grid-column:1/-1}
#sheet .top button{min-height:36px;width:36px;padding:0;margin:-6px -8px 0 0;font-size:20px}#sheetBody{padding:20px 24px 24px;display:grid;gap:18px}#sheetBody form{padding:0}
.wizbar{display:flex;gap:6px}.wizbar i{flex:1;height:4px;border-radius:4px;background:var(--off-bg)}.wizbar i.on{background:var(--brand)}
.pick{display:flex;gap:12px;align-items:flex-start;padding:14px;border:1px solid var(--line);border-radius:10px;cursor:pointer;margin:0;font-weight:400}.pick b{display:block;font-weight:580}.pick small{display:block;color:var(--muted);font-size:13.5px}
.pick:hover{background:var(--hover)}.pick:has(:checked){border-color:var(--brand);background:var(--ok-bg)}.pick input{width:18px;height:18px;min-height:0;flex:none;margin:3px 0 0;accent-color:var(--brand)}
.sw{display:flex;justify-content:space-between;align-items:center;gap:16px;margin:0;padding:12px 0;border-top:1px solid var(--line);font-weight:400;cursor:pointer}.sw:first-child{border-top:0}.sw+div .sw:first-child{border-top:1px solid var(--line)}.sw b{display:block;font-weight:580}.sw small{display:block;color:var(--muted);font-size:13.5px}
.sw input{appearance:none;flex:none;width:44px;height:26px;min-height:0;padding:0;border:1px solid var(--line);border-radius:26px;background:var(--off-bg);cursor:pointer;position:relative;transition:background .15s}
.sw input::before{content:"";position:absolute;top:2px;left:2px;width:20px;height:20px;border-radius:50%;background:var(--muted);transition:transform .15s}.sw input:checked{background:var(--brand);border-color:var(--brand)}.sw input:checked::before{transform:translateX(18px);background:var(--on-brand)}.sw input:disabled{opacity:.5}
.idc{display:flex;gap:12px;align-items:center}.idc i{flex:none;width:36px;height:36px;border-radius:10px;display:grid;place-items:center;background:var(--ok-bg);color:var(--ok);font-style:normal;font-weight:650;text-transform:uppercase}
.row.duo{grid-template-columns:minmax(0,1fr) auto}
.can{width:100%;border-collapse:collapse;font-size:14px}.can th,.can td{padding:10px 8px;border-top:1px solid var(--line);text-align:center}.can th:first-child,.can td:first-child{text-align:left;padding-left:0}.can thead th{border:0;color:var(--muted);font-weight:550}
@media(prefers-reduced-motion:reduce){.sw input,.sw input::before{transition:none}}.end{display:flex;justify-content:flex-end;gap:8px;flex-wrap:wrap}
@media(max-width:900px){.chat{grid-template-columns:minmax(0,1fr);height:auto}.chat .past{max-height:180px}.talk{height:max(420px,calc(100vh - 240px))}.msg .code.one{display:block}.msg .code.one .tools{border-top:1px solid var(--line)}}
/* Operator overview */
.banner.hero{position:relative;isolation:isolate;overflow:hidden;border-radius:0;min-height:162px;color:#eafaf2;padding:26px 28px;background:linear-gradient(108deg,#11251e,#0c211b 55%,#0b211c)}
.hero canvas{position:absolute;inset:0;width:100%;height:100%;z-index:-1;pointer-events:none}
.hero .eyebrow{display:flex;align-items:center;gap:10px;font-size:12px;letter-spacing:.11em;font-weight:650;text-transform:uppercase;color:#b4ccc1}
.hero.ok .eyebrow{color:#75efaf}.hero.warn .eyebrow{color:#ffcb7a}.hero.bad .eyebrow{color:#ff9999}
.banner.hero i{width:8px;height:8px;background:currentColor;box-shadow:0 0 0 4px #ffffff12,0 0 10px currentColor}
.hero h2{font-size:clamp(23px,2.1vw,32px);line-height:1.2;font-weight:630;letter-spacing:-.04em;margin:11px 0 9px}
.hero p{font-size:14px;color:#bedacd}
.metrics{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));border-top:1px solid var(--line);padding:17px 0}
.metrics.pair{grid-template-columns:1fr 1fr}
.metric{padding:3px clamp(15px,1.9vw,30px);color:var(--ink);text-decoration:none}
.metric+.metric{border-left:1px solid var(--line)}
.metric:hover,summary.os-row:hover{background:var(--hover)}
.metric:focus-visible,button.os-row:focus-visible,summary.os-row:focus-visible,.task:focus-visible{outline-offset:-3px}
.metric>span{display:flex;gap:8px;align-items:center;color:var(--fg);font-size:14px}
.metric .icon{width:17px;height:17px;color:var(--muted)}
.metric b{display:block;font-size:28px;line-height:1.25;font-weight:620;letter-spacing:-.035em;margin-top:8px;font-variant-numeric:tabular-nums}
.metric small{color:var(--muted);font-size:12px}
.notice{color:var(--muted);padding:11px 18px;font-size:14px;border-top:1px solid var(--line)}
.command-pair{grid-template-columns:minmax(0,1.1fr) minmax(0,1fr);align-items:stretch}
.textlink{background:none;border:0;padding:0;min-height:0;color:var(--brand);font-weight:550;font-size:14px;text-decoration:none}
.textlink:hover{text-decoration:underline;background:none}
.tile{display:grid;place-items:center;flex:none;width:36px;height:36px;border-radius:10px;color:var(--muted);background:var(--off-bg)}
.tile.ok{background:var(--ok-bg);color:var(--ok)}.tile.warn{background:var(--warn-bg);color:var(--warn)}.tile.bad{background:var(--bad-bg);color:var(--bad)}
.tile.blue{background:light-dark(#e9f2ff,#18293b);color:light-dark(#2b65ac,#85baff)}
.tile.violet{background:light-dark(#f4edff,#2a2239);color:light-dark(#7747b7,#be9cff)}
.os-row{display:flex;align-items:center;gap:12px;padding:15px 18px;line-height:1.4}
button.os-row{width:100%;text-align:left;white-space:normal;border:0;border-radius:0;background:transparent;font-weight:400}
button.os-row:hover{background:var(--hover)}
.os-row+.os-row,details+details:has(>summary.os-row){border-top:1px solid var(--line)}
.os-row .grow{flex:1;overflow-wrap:anywhere}
.os-row b{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;font-size:14px;font-weight:600}
.os-row small,.os-row time{display:block;color:var(--muted);font-size:13px;font-weight:400}
.os-row small{margin-top:3px}
.os-row time,.os-row button{flex:none}
.os-row button{min-height:35px;font-size:13px;padding:0 11px;background:var(--hover)}
.os-row button:hover{border-color:var(--muted)}
summary.os-row{cursor:pointer;list-style:none}summary.os-row::-webkit-details-marker{display:none}
details[open]>summary.os-row .disclosure{transform:rotate(180deg)}
.row b,.task span{overflow-wrap:anywhere}
@media(max-width:1023px){.cols{grid-template-columns:minmax(0,1fr)}}
@media(max-width:760px){
  .banner.hero{min-height:152px;padding:22px 18px}
  .hero canvas{opacity:.52;mask-image:linear-gradient(90deg,transparent 30%,#000)}
  .hero h2{font-size:22px}.hero p{font-size:13px}
  .metrics{grid-template-columns:1fr 1fr;padding:0}.metric{padding:14px 15px}
  .metric:nth-child(3){border-left:0}.metric:nth-child(n+3){border-top:1px solid var(--line)}
  .metric>span{font-size:13px;gap:6px;flex-wrap:wrap}.metric b{font-size:24px}
  .os-row{padding:14px;gap:10px}.os-row button{min-height:40px}
  .os-row time{font-size:12px}
  .row .tag{white-space:normal;max-width:38vw;overflow-wrap:anywhere}
  .row .tag::before{flex:none}
  .textlink{display:inline-flex;align-items:center;min-height:36px}
  .panel>header{padding:12px 14px}
}
@media(max-width:374px){
  .os-row .tile,.metric .icon{display:none}
}
@media(max-width:760px){
  .figs{grid-template-columns:1fr 1fr}.figs div:nth-child(3){border-left:0}.figs div:nth-child(n+3){border-top:1px solid var(--line)}
  main{padding-top:20px}.row{padding-inline:14px}.row .num{display:none}.two{grid-template-columns:1fr}}
@media(max-width:460px){.row{grid-template-columns:minmax(0,1fr) auto}.row .btn,.row>button{grid-column:1/-1}}
@media(prefers-reduced-motion:no-preference){button,.btn,nav a{transition:background .12s}}
</style>
</head>
<body>
<div id="gate">
  <form id="auth" data-password="false" method="post">
    <div class="brand"><svg class="mark" viewBox="0 0 32 32" aria-hidden="true"><rect width="32" height="32" rx="8" fill="var(--brand)"/><path d="M8 23V9l8 9 8-9v14" fill="none" stroke="var(--on-brand)" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/></svg><h1>Matrix OS</h1><canvas id="gateWave" aria-hidden="true" hidden></canvas></div>
    <p id="keyIntro">Sign in to see and manage the Matrix systems.</p>
    <h2 id="loginTitle" hidden>Sign in to your workspace</h2>
    <div id="methods" role="group" aria-label="Sign-in method" hidden>
      <button type="button" id="passwordMode" aria-controls="passwordFields"><svg class="icon" aria-hidden="true" viewBox="0 0 24 24"><rect x="2" y="4" width="20" height="16" rx="3"/><path d="m3 6 9 7 9-7"/></svg>Password</button>
      <button type="button" id="keyMode" aria-controls="keyFields"><svg class="icon" aria-hidden="true" viewBox="0 0 24 24"><path d="M21 7a5 5 0 0 1-6.5 4.77L11 15v3H8v3H3v-4l8.4-8.5A5 5 0 1 1 21 7Z"/><circle cx="17.5" cy="5.8" r=".7"/></svg>Access key</button>
    </div>
    <div id="passwordFields" class="stack" hidden>
      <div><label for="email">Admin email</label>
        <div class="entry"><svg class="icon" aria-hidden="true" viewBox="0 0 24 24"><rect x="2" y="4" width="20" height="16" rx="3"/><path d="m3 6 9 7 9-7"/></svg>
          <input type="email" name="email" id="email" autocomplete="username" autocapitalize="none" spellcheck="false" placeholder="you@example.com" required disabled>
        </div></div>
      <div><label for="password">Password</label>
        <div class="entry"><svg class="icon" aria-hidden="true" viewBox="0 0 24 24"><rect x="4" y="10" width="16" height="12" rx="2.8"/><path d="M7 10V7a5 5 0 0 1 10 0v3M12 15v2"/></svg>
          <input type="password" name="password" id="password" autocomplete="current-password" spellcheck="false" autocapitalize="none" placeholder="Matrix OS password" required disabled>
          <button type="button" class="quiet" id="togglePassword" aria-label="Show password" aria-pressed="false" aria-controls="password"><svg class="icon" aria-hidden="true" viewBox="0 0 24 24"><path d="M2 12S6 5 12 5s10 7 10 7-4 7-10 7-10-7-10-7Z"/><circle cx="12" cy="12" r="3"/></svg></button>
        </div></div>
    </div>
    <div id="keyFields"><label for="token">Access key</label>
      <div class="entry"><svg class="icon" aria-hidden="true" viewBox="0 0 24 24"><path d="M21 7a5 5 0 0 1-6.5 4.77L11 15v3H8v3H3v-4l8.4-8.5A5 5 0 1 1 21 7Z"/><circle cx="17.5" cy="5.8" r=".7"/></svg>
        <input type="password" id="token" spellcheck="false" autocapitalize="none" autocomplete="off" aria-describedby="tokenhelp" placeholder="Paste your access key">
        <button type="button" class="quiet" id="toggleToken" aria-label="Show access key" aria-pressed="false" aria-controls="token"><svg class="icon" aria-hidden="true" viewBox="0 0 24 24"><path d="M2 12S6 5 12 5s10 7 10 7-4 7-10 7-10-7-10-7Z"/><circle cx="12" cy="12" r="3"/></svg></button>
      </div>
      <p class="help" id="tokenhelp">Use your existing Matrix OS key. Your role and permissions stay the same.</p></div>
    <label style="display:flex;gap:10px;align-items:center;font-weight:400;min-height:24px"><input type="checkbox" id="keep" style="width:18px;height:18px;min-height:0;flex:none;margin:0;accent-color:var(--brand)">Keep me signed in on this device</label>
    <p class="error" id="msg" role="alert"></p>
    <button type="submit" id="loginButton" class="primary">Sign in<svg class="icon" aria-hidden="true" viewBox="0 0 24 24"><path d="M4 12h16m-7-7 7 7-7 7"/></svg></button>
  </form>
</div>

<div id="app" hidden>
  <div id="shade" hidden aria-hidden="true"></div>
  <aside id="sidebar" aria-label="Matrix OS">
    <div class="brand"><svg class="mark" viewBox="0 0 32 32" aria-hidden="true"><rect width="32" height="32" rx="8" fill="var(--brand)"/><path d="M8 23V9l8 9 8-9v14" fill="none" stroke="var(--on-brand)" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/></svg>Matrix OS
      <button class="quiet square" type="button" id="closeMenu" aria-label="Close menu"><svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M6 18 18 6"/></svg></button>
    </div>
    <nav aria-label="Sections">
      <a href="#overview"><svg viewBox="0 0 24 24"><path d="M4 11l8-7 8 7v9h-5v-6H9v6H4z"/></svg>Overview</a>
      <a href="#decisions"><svg viewBox="0 0 24 24"><path d="M12 3 3 7l9 14 9-14zM8 11l3 3 5-6"/></svg>Decisions<span class="count" id="n-decisions" hidden></span></a>
      <a href="#tasks"><svg viewBox="0 0 24 24"><path d="M9 6h11M9 12h11M9 18h11M4 6l1 1 2-2M4 12l1 1 2-2M4 18l1 1 2-2"/></svg>Tasks<span class="count" id="n-tasks" hidden></span></a>
      <a href="#agents"><svg viewBox="0 0 24 24"><rect x="3" y="7" width="18" height="14" rx="4"/><path d="M12 3v4M8 13v2m8-2v2M1 12v4m22-4v4"/></svg>Agents</a>
      <a href="#systems"><svg viewBox="0 0 24 24"><rect x="4" y="4" width="16" height="6" rx="1.5"/><rect x="4" y="14" width="16" height="6" rx="1.5"/><path d="M8 7h.01M8 17h.01"/></svg>Systems<span class="count" id="n-systems" hidden></span></a>
      <a href="#repositories"><svg viewBox="0 0 24 24"><path d="M3 19V5a2 2 0 0 1 2-2h14v14H5a2 2 0 0 0 0 4h14m-1-4v4M8 7h6"/></svg>Repositories</a>
      <hr>
      <a href="#chat"><svg viewBox="0 0 24 24"><path d="M4 5h16v11H10l-5 4v-4H4z"/></svg>Chat</a>
      <a href="#terminal" id="nav-terminal"><svg viewBox="0 0 24 24"><rect x="3" y="5" width="18" height="14" rx="2"/><path d="M7 10l3 2-3 2M12 15h4"/></svg>Terminal</a>
      <a href="#runs" id="nav-runs"><svg viewBox="0 0 24 24"><path d="M8 5v14l11-7zM4 5v14"/></svg>Runs</a>
      <a href="#knowledge" id="nav-knowledge"><svg viewBox="0 0 24 24"><path d="M5 4h11a3 3 0 0 1 3 3v13H8a3 3 0 0 1-3-3zM5 17a3 3 0 0 1 3-3h11"/></svg>Knowledge</a>
      <a href="#connectors" id="nav-connectors"><svg viewBox="0 0 24 24"><path d="M9 3v5M15 3v5M6 8h12v3a6 6 0 0 1-12 0zM12 17v4"/></svg>Connectors</a>
      <a href="#activity"><svg viewBox="0 0 24 24"><path d="M3 12h4l3-7 4 14 3-7h4"/></svg>AI activity</a>
      <hr>
      <a href="#access"><svg viewBox="0 0 24 24"><path d="M12 3l8 3v6c0 5-3.500 8-8 9-4.500-1-8-4-8-9V6z"/></svg>Access</a>
      <a href="#settings" id="nav-settings"><svg viewBox="0 0 24 24"><path d="M4 7h9M17 7h3M4 17h3M11 17h9"/><circle cx="15" cy="7" r="2"/><circle cx="9" cy="17" r="2"/></svg>Settings</a>
    </nav>
    <button class="quiet" type="button" id="classic"><svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="4" width="18" height="16" rx="3"/><path d="M3 10h18M10 10v10"/></svg><span id="layout">Classic overview</span></button>
    <div class="who"><div><b id="me"></b><br><span id="role"></span></div><button type="button" class="quiet" id="out">Sign out</button></div>
  </aside>
  <main>
    <div class="top">
      <button type="button" id="menu" class="quiet square" aria-label="Open menu" aria-controls="sidebar" aria-expanded="false"><svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M3 6h18M3 12h18M3 18h12"/></svg></button>
      <h1 id="title" tabindex="-1"></h1>
      <div class="acts">
        <button type="button" class="square" id="theme" aria-label="Switch theme">
          <span id="moon"><svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M20 14A9 9 0 1 1 10 3a7.5 7.5 0 0 0 10 11Z"/></svg></span>
          <span id="sun" hidden><svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5"/></svg></span>
        </button>
        <button type="button" id="refresh" aria-label="Refresh" title="Refresh"><svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M21 5v6h-6M3 19v-6h6M4 8a9 9 0 0 1 17 3M3 13a9 9 0 0 0 17 3"/></svg><span>Refresh</span></button>
        <button type="button" class="primary" id="new" aria-label="New task" title="New task" hidden><svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 4v16M4 12h16"/></svg><span>New task</span></button>
      </div>
      <p id="sub"></p>
    </div>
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

<dialog id="srv" aria-labelledby="srvt"><form id="addserver" autocomplete="off">
  <h2 id="srvt">Add a server</h2>
  <div id="srv1" class="stack">
    <div><label for="sname">Name</label><input id="sname" maxlength="80" required placeholder="MatrixHub server"></div>
    <div class="two"><div><label for="shost">Address</label><input id="shost" maxlength="253" required spellcheck="false" placeholder="203.0.113.10"></div>
      <div><label for="sport">Port</label><input id="sport" type="number" min="1" max="65535" value="22" required></div></div>
    <p class="help" id="porthelp" hidden>This dashboard runs on Hugging Face, which blocks SSH’s usual port 22. The server must also accept SSH on port 8080; the guide in docs/hf-brain-space.md has the two steps.</p>
    <div><label for="suser">User name</label><input id="suser" maxlength="64" required spellcheck="false" autocapitalize="none" placeholder="ubuntu or opc"><p class="help">Oracle servers use “ubuntu” on Ubuntu and “opc” on Oracle Linux.</p></div>
  </div>
  <div id="srv2" class="stack" hidden><p>This server answered. Its identity is:</p><code id="sfp"></code><p class="help">If PuTTY shows the same SHA256 value for this server, it is the right one. Matrix OS will stop the connection if it ever changes.</p></div>
  <p class="error" id="smsg" role="alert"></p>
  <div class="end"><button type="button" class="quiet" data-close>Cancel</button><button type="submit" class="primary" id="ssave">Continue</button></div>
</form></dialog>

<dialog id="conn" aria-labelledby="connt"><form id="signin" autocomplete="off">
  <h2 id="connt">Connect</h2>
  <div><label for="ckey">Key file</label><input id="ckey" type="file"><p class="help">Your PuTTY .ppk file or an OpenSSH key. It is used to connect and is never saved; this page forgets it when you sign out.</p></div>
  <div><label for="cphrase">Key passphrase, if it has one</label><input id="cphrase" type="password" autocomplete="off"></div>
  <details><summary>Use a password instead</summary><div style="margin-top:10px"><label for="cpass">Password</label><input id="cpass" type="password" autocomplete="off"></div></details>
  <p class="error" id="nmsg" role="alert"></p>
  <div class="end"><button type="button" class="quiet" data-close>Cancel</button><button type="submit" class="primary" id="cgo">Connect</button></div>
</form></dialog>

<dialog id="sheet" aria-labelledby="sheetTitle"><div class="top"><h2 id="sheetTitle" tabindex="-1"></h2><button type="button" class="quiet" id="sheetClose" aria-label="Close">×</button><p id="sheetSub"></p></div><div id="sheetBody"></div></dialog>

<dialog id="confirm" aria-labelledby="confirmTitle"><form id="confirmform" autocomplete="off">
  <h2 id="confirmTitle">Confirm it's you</h2>
  <p style="margin:0">This is a sensitive step. You won't be asked again for 10 minutes.</p>
  <div><label for="secret" id="secretLabel"></label><input id="secret" type="password" required autocomplete="current-password" spellcheck="false" autocapitalize="none"></div>
  <p class="error" id="confirmMsg" role="alert"></p>
  <div class="end"><button type="button" class="quiet" id="confirmNo">Cancel</button><button type="submit" class="primary" id="confirmGo">Confirm</button></div>
</form></dialog>

<dialog id="grant" aria-labelledby="gtitle"><form id="grantform" autocomplete="off">
  <h2 id="gtitle">Terminal access</h2>
  <p id="gwho" style="margin:0"></p>
  <blockquote id="gwhy" style="margin:0;padding:10px 12px;border-left:3px solid currentColor;overflow-wrap:anywhere"></blockquote>
  <div><label for="gcode">Code the assistant shows you</label><input id="gcode" required maxlength="8" autocomplete="off" autocapitalize="characters" spellcheck="false"><p class="help">If you didn't ask for this, or you see no code, choose Deny.</p></div>
  <div><label for="gserver">Server</label><select id="gserver" required></select></div>
  <div><label for="gtime">For how long</label><select id="gtime"></select></div>
  <div><label for="gkey">Your key file for this server</label><input id="gkey" type="file"><p class="help">Used once to sign in. The assistant never sees it and it is never saved.</p></div>
  <div><label for="gphrase">Key passphrase, if it has one</label><input id="gphrase" type="password" autocomplete="off"></div>
  <details><summary>Use a password instead</summary><div style="margin-top:10px"><label for="gpass">Password</label><input id="gpass" type="password" autocomplete="off"></div></details>
  <p class="help" style="margin:0">The assistant can then run commands there as this user. Every command is logged, and you can stop it at any time on the Terminal page.</p>
  <p class="error" id="gmsg" role="alert"></p>
  <div class="end"><button type="button" class="quiet" id="gdeny">Deny</button><button type="submit" class="primary" id="ggo">Approve</button></div>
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
  var token = "", session = "", gen = 0, ctl = null, me = null, timer = null, view = "overview", filter = "open", picked = null, detail = null, detailSeq = 0, form = null,
    detailBox = el("section.panel", {id: "detail"});   // one element for the whole session, so a redraw keeps a half-filled form
  var data = {}, fail = {}, busy = {};
  // Report each user interaction at most once. Polling, terminal output and
  // returning to a background tab never keep an idle session alive on their own.
  var interacted = false;
  ["pointerdown", "keydown", "wheel", "touchstart"].forEach(function(event){
    addEventListener(event, function(ev){ if (session && ev.isTrusted) interacted = true; }, {capture: true, passive: true});
  });
  function authHeaders(){
    if (!session) return token ? {"X-Matrix-Token": token} : {};
    var headers = {"X-Matrix-Session": session};
    if (interacted) { headers["X-Matrix-Activity"] = "1"; interacted = false; }
    return headers;
  }
  function closeRequest(path){
    var headers = authHeaders();
    headers["Content-Type"] = "application/json";
    fetch(path, {method: "POST", headers: headers, body: "{}", keepalive: true, redirect: "error"}).catch(function(){});
  }
  function unauthorized(){
    var was = session; signOut(session ? "Your session has expired. Sign in again." : "Your access key was not accepted."); if (was) reopen();
  }
  function api(path, body){
    var g = gen, login = path === "/api/login";
    var opt = {headers: login ? {} : authHeaders(), cache: "no-store", signal: ctl.signal, redirect: "error"};
    if (body) { opt.method = "POST"; opt.headers["Content-Type"] = "application/json"; opt.body = JSON.stringify(body); }
    return fetch(path, opt).then(function(r){
      return r.json().catch(function(){ return {}; }).then(function(d){
        if (g !== gen) throw {stale: true};
        if (login && !r.ok) throw new Error(r.status === 429 ? "Too many attempts. Try again later." :
          r.status === 503 ? "Password sign-in is unavailable. Use your access key." : "Email or password not accepted.");
        if (r.status === 401) { unauthorized(); throw {stale: true}; }
        if (r.status === 428) throw {status: 428, message: "Confirm it's you first."};
        if (!r.ok) throw new Error(d.message ? d.message : r.status === 503 ? "The task record can't be reached right now. Try again in a minute." : r.status === 403 ? "Your role can't do this." : r.status === 409 ? "The task has changed. Refresh and try again." : "The request failed (" + r.status + ").");
        return d;
      });
    }, function(e){ throw g !== gen || e.name === "AbortError" ? {stale: true} : new Error("No connection to Matrix OS."); });
  }
  // Keep the desktop navigation visible. On small screens the same navigation
  // is modal, with keyboard focus inside it until the operator leaves it.
  var compact = matchMedia("(max-width:1023px)"), sidebar = $("sidebar");
  function drawer(open){
    open = compact.matches && open;
    sidebar.hidden = compact.matches && !open;
    $("shade").hidden = !open;
    $("menu").setAttribute("aria-expanded", String(open));
    document.querySelector("main").inert = open;
    document.body.classList.toggle("drawer-open", open);
    if (open) {
      sidebar.setAttribute("role", "dialog"); sidebar.setAttribute("aria-modal", "true");
      $("closeMenu").focus();
    } else {
      sidebar.removeAttribute("role"); sidebar.removeAttribute("aria-modal");
    }
  }
  function dismissMenu(){ drawer(false); $("menu").focus(); }
  $("menu").addEventListener("click", function(){ drawer(true); });
  $("closeMenu").addEventListener("click", dismissMenu);
  $("shade").addEventListener("click", dismissMenu);
  sidebar.querySelector("nav").addEventListener("click", function(ev){
    if (compact.matches && ev.target.closest("a")) dismissMenu();
  });
  sidebar.addEventListener("keydown", function(ev){
    if ($("shade").hidden) return;
    if (ev.key === "Escape") dismissMenu();
    if (ev.key === "Tab") {
      var last = document.activeElement === $("out") && !ev.shiftKey;
      if (last || (document.activeElement === $("closeMenu") && ev.shiftKey)) {
        ev.preventDefault(); $(last ? "closeMenu" : "out").focus();
      }
    }
  });
  compact.addEventListener("change", function(){ drawer(false); });
  drawer(false);
  $("classic").addEventListener("click", function(){
    data.classic = !data.classic;
    if (compact.matches) dismissMenu();
    if (view === "overview") draw(); else location.hash = "overview";
  });
  var preferredDark = matchMedia("(prefers-color-scheme: dark)");
  function displayTheme(mode){
    document.documentElement.style.colorScheme = mode;
    var dark = mode === "dark" || (!mode && preferredDark.matches);
    $("moon").hidden = dark; $("sun").hidden = !dark;
    $("theme").title = "Switch to " + (dark ? "light" : "dark") + " mode";
    $("theme").setAttribute("aria-label", $("theme").title);
  }
  $("theme").addEventListener("click", function(){ displayTheme($("moon").hidden ? "light" : "dark"); });
  preferredDark.addEventListener("change", function(){ displayTheme(document.documentElement.style.colorScheme); });
  displayTheme("");

  // Fetch only as many pages as the user has asked to see, including on refresh.
  var taskPages = 1;
  async function taskBatch(path, pages){
    var batch = await api(path);
    while (--pages > 0 && batch.next_after) {
      var next = await api(path + "?after=" + encodeURIComponent(batch.next_after));
      batch.tasks = batch.tasks.concat(next.tasks);
      batch.next_after = next.next_after;
    }
    return batch;
  }
  function load(key, path, replace){
    if (busy[key] && !replace) return busy[key];
    var g = gen;
    var pending = key === "tasks" ? taskBatch(path, taskPages) : api(path);
    // A task write supersedes reads started before it, including paged reads.
    function current(){ return g === gen && busy[key] === p; }
    var p = pending.then(function(d){
      if (current()) { data[key] = d; fail[key] = null; }
    }, function(e){
      if (current() && !e.stale) fail[key] = e.message;
    }).then(function(){ if (current()) { busy[key] = null; draw(); } });
    busy[key] = p; return p;
  }
  function refresh(taskChanged){
    load("events", "/api/task-activity", taskChanged === true);
    load("tasks", "/v1/tasks", taskChanged === true);
    load("services", "/api/services"); load("workflows", "/api/workflows");
    if (me.role === "operator") load("monitor", "/api/monitor");
    if (picked) loadDetail();
  }
  function loadDetail(){
    var mine = ++detailSeq, id = picked;
    api("/v1/tasks/" + encodeURIComponent(id)).then(function(t){ if (mine !== detailSeq) return; detail = t; fail.detail = null; drawDetail(); },
      function(e){ if (e.stale || mine !== detailSeq) return; fail.detail = e.message; drawDetail(); });
  }

  // views
  var VIEWS = {overview: "Overview", decisions: "Decisions", agents: "Agents", repositories: "Repositories", systems: "Systems", tasks: "Tasks", chat: "Chat", terminal: "Terminal", knowledge: "Knowledge", runs: "Runs", connectors: "Connectors", activity: "AI activity", access: "Access", settings: "Settings"};
  var SUBS = {decisions: "Review evidence, repairs and blocked checks for your tasks.",
    agents: "Engineers and verifiers assigned to your tasks. Assignments do not indicate who is online.",
    repositories: "Grouped by the target recorded on each task. GitHub status is not checked here.",
    systems: "Every part of Matrix, checked live.", tasks: "Work for the engineers, checked by someone else.", terminal: "Work on your servers, or safely in the sandbox.", knowledge: "The documents the chat can look things up in.", runs: "Approve one governed check, then accept or reject its evidence.", connectors: "What answers the chat, and which assistants can work with Matrix OS.", activity: "What Matrix AI did in the last 24 hours.", access: "Who can use Matrix OS, and what each of them may do.", settings: "Every service Matrix uses, and where to manage it."};
  function wait(key){ return el("p.empty", null, fail[key] || "Loading…"); }
  function items(key){ return data[key] && !fail[key] ? data[key].items : null; }
  function serviceRow(s){ return el("div.row", null, el("div", null, el("b", null, s.name), el("small", null, s.about)), el("div.num", null, s.ms == null ? "" : dur(s.ms)), tag(s.state === "unknown" ? ["", s.detail] : STATE[s.state] || STATE.unknown)); }
  // Facts and safe first checks for each system: they work even when no assistant answers.
  var HELP = {
    website: ["The website is hosted on Vercel and reads the Hub API.", []],
    hub: ["The Hub API runs in the Docker container matrix-hub on my Ubuntu server. Its PostgreSQL database is hosted by Aiven.", ["docker ps -a --filter name=matrix-hub", "docker logs --tail 60 matrix-hub", "df -h / && free -m"]],
    search: ["Search is part of the Hub API (Docker container matrix-hub on my Ubuntu server) and uses the PostgreSQL database at Aiven. A query is stopped after 3 seconds.", ["docker logs --tail 60 matrix-hub", "docker stats --no-stream"]],
    "matrix-ai": ["Matrix AI is a Hugging Face Space. It uses Groq, Gemini and the Hugging Face router.", []],
    ollabridge: ["OllaBridge is the gateway to the AI models and runs as a Hugging Face Space.", []],
    matrixlab: ["MatrixLab is a Hugging Face Space.", []],
    deploy: ["This GitHub workflow in matrix-hub puts a new version on my server. If it fails, the old version should keep running.", ["docker ps -a --filter name=matrix-hub"]],
    registry: ["This weekly GitHub workflow in the catalog repository opens a pull request with new entries.", []],
    ibm: ["This GitHub workflow in the catalog repository updates the IBM entries.", []],
    "import": ["This GitHub workflow in matrixhub-db copies the catalog into the PostgreSQL database at Aiven. A full disk or a dropped connection can stop it.", []]
  };
  function helpWith(x, when){
    var h = HELP[x.id] || ["", []];
    return el("button", {type: "button", on: function(){
      draft = "Help me recover from a problem.\n\nSystem: " + x.name + "\nStatus: " + x.detail + (when ? " (" + ago(when) + ")" : "") + (x.ms ? ", answered in " + dur(x.ms) : "") + "\nFacts: " + h[0] +
        "\nOther systems with problems: " + (problems().filter(function(p){ return p[1] !== x.name; }).map(function(p){ return p[1]; }).join(", ") || "none") +
        (h[1].length ? "\nSafe first checks, which only read:\n" + h[1].map(function(c){ return "- " + c; }).join("\n") : "") +
        "\n\nTell me the likely causes, what to check first, and how to recover step by step.";
      if (chatBox.firstChild && !asking) openChat(""); location.hash = "chat";
    }}, "Get help");
  }
  function both(a, b){ return el("div.tools", null, a, b); }
  function problems(){
    var out = [];
    (items("services") || []).forEach(function(s){ if (s.state === "down" || s.state === "slow") out.push([s.state === "down" ? "bad" : "warn", s.name, s.detail, both(helpWith(s), link(s.url, "Open", ".btn"))]); });
    (items("workflows") || []).forEach(function(w){ if (w.state === "down") out.push(["bad", w.name, w.detail + " " + ago(w.at), both(helpWith(w, w.at), link(w.run_url || w.url, "See why", ".btn"))]); });
    openTasks().forEach(function(t){ var i = taskInfo(t.status); if (i[0] === "bad") out.push(["bad", t.goal, "Task: " + i[1].toLowerCase(), el("button", {type: "button", on: function(){ pick(t.id); location.hash = "tasks"; }}, "Open")]); });
    return out;
  }
  function openTasks(){ return ledgerRows().filter(function(t){ return t.status !== "qa_passed" && t.status !== "cancelled"; }); }
  function figures(list){ var d = el("dl.figs"); list.forEach(function(x){ d.appendChild(el("div", null, el("dt", null, x[0]), el("dd", null, x[1]))); }); return d; }
  function panel(title, note){ var p = el("section.panel", null, el("header", null, el("h2", null, title), note ? el("span", null, note) : null)); p.body = el("div"); p.appendChild(p.body); return p; }

  function classicOverview(box){
    var sv = items("services"), bad = problems(), down = bad.filter(function(b){ return b[0] === "bad"; }).length;
    var wf = items("workflows"), missing = serviceHealth(sv)[0] !== "ok" || !wf || !wf.length ||
      wf.some(function(w){ return w.state === "unknown"; }) || fail.tasks || !data.tasks || data.tasks.next_after;
    var b = !sv && !fail.services ? ["", "Checking the systems…", "This takes a few seconds."] :
      bad.length ? [down ? "bad" : "warn", bad.length === 1 ? "One thing needs attention" : bad.length + " things need attention", "Listed below, with a link to each."] :
      missing ? ["warn", "Some results are incomplete", "Review Systems and Tasks for details."] : ["ok", "All services operational", "No failing workflows or blocked tasks in this view."];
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
  function glyph(name){
    var icon = sidebar.querySelector('a[href="#' + name + '"] svg').cloneNode(true);
    icon.setAttribute("class", "icon"); icon.setAttribute("aria-hidden", "true");
    return icon;
  }
  // Draw the decorative wave locally only on size changes. Reuse its bitmap
  // across refreshes and keep every status readable without the canvas.
  var wave = el("canvas", {"aria-hidden": "true"});
  function paintWave(canvas){
    var w = canvas.clientWidth, h = canvas.clientHeight, ratio = Math.min(devicePixelRatio, 2);
    if (!w || !h || (canvas.width === Math.round(w * ratio) && canvas.height === Math.round(h * ratio))) return;
    canvas.width = Math.round(w * ratio); canvas.height = Math.round(h * ratio);
    var c = canvas.getContext("2d"); if (!c) return;
    c.scale(ratio, ratio);
    if (canvas === $("gateWave")) {
      c.fillStyle = getComputedStyle(canvas).color;
      for (let i = 0; i < w; i += 3) {
        const x = i / w;
        c.globalAlpha = .68 * x;
        for (let j = 0; j < 12; j++) {
          const t = j / 11, y = h/2 + Math.sin(x*7+t*1.6)*15 + (t-.5)*(15+11*Math.cos(x*10));
          c.fillRect(i, y, 1.3, 1.3);
        }
      }
      return;
    }
    var glow = c.createRadialGradient(w*.79, h*.6, 0, w*.79, h*.6, w*.34);
    glow.addColorStop(0, "#1ede8330"); glow.addColorStop(1, "#0d472800");
    c.fillStyle = glow; c.fillRect(0, 0, w, h);
    var left = w * (w < 630 ? .40 : .32), span = w - left;
    for (let j = 0; j < 46; j++) {
      const t = j / 45;
      for (let i = 0; i < span + 4; i += 4.2) {
        const u = i / span;
        const y = h * (.49 + .30*(t-.5) + .16*Math.sin(u*11-1.6+t*3.1)
          + .206*Math.sin(u*9.5+1.6-t*2.7) + .09*Math.sin(u*16-3+t*2));
        const fade = Math.pow(Math.min(1, u*2), 1.85);
        const intensity = (.27 + .73*Math.pow(Math.sin(t*5+u*2), 2)) * fade;
        c.fillStyle = "rgba(" + (t > .62 ? "83,234,184" : "94,255,162") + "," + intensity*.89 + ")";
        c.beginPath(); c.arc(left+i, y, .55+.55*intensity, 0, Math.PI*2); c.fill();
      }
    }
    for (let i = 0; i < 120; i++) {
      const u = (i*.618)%1, v = (Math.sin(i*304.52)+1)/2;
      c.fillStyle = "rgba(114,255,167," + u*.36 + ")"; c.fillRect(left+u*span, v*h, 1.3, 1.3);
    }
  }
  var waveSizes = new ResizeObserver(function(entries){ entries.forEach(function(e){ paintWave(e.target); }); });
  waveSizes.observe(wave);
  waveSizes.observe($("gateWave"));

  function serviceHealth(sv){
    if (!sv && !fail.services) return ["", "Checking services…", "Waiting for service checks."];
    if (!sv || !sv.length) return ["warn", "Service status unavailable", "Refresh to try again."];
    var healthy = sv.filter(function(s){ return s.state === "ok"; }).length;
    var down = sv.some(function(s){ return s.state === "down"; });
    var slow = sv.some(function(s){ return s.state === "slow"; });
    var time = ago(data.services.checked_at), unverified = sv.length - healthy;
    var note = healthy + " of " + sv.length + " services healthy" + (time ? " · Checked " + time : "");
    if (down) return ["bad", "Service interruption", note];
    if (slow) return ["warn", "Service performance degraded", note];
    if (unverified) return ["warn", unverified === 1 ? "One service unverified" : unverified + " services unverified", note];
    if (!time || Date.now() - Date.parse(data.services.checked_at) > 180000) return ["warn", "Service checks out of date", note];
    return ["ok", "All services operational", note];
  }
  function metric(to, label, value, period, icon){
    return el("a.metric", {href: "#" + to, on: function(){ if (to === "tasks") filter = "open"; }},
      el("span", null, glyph(icon || to), label, period && el("small", null, period)), el("b", null, value));
  }
  function snapshot(sv, wf){
    var b = serviceHealth(sv), operator = me.role === "operator";
    var stats = el(operator ? "div.metrics" : "div.metrics.pair");
    var p = el("section.panel", null, el("div.banner.hero" + (b[0] ? "." + b[0] : ""), {role: "status"}, wave,
      el("div", null, el("div.eyebrow", null, el("i"), "System health"), el("h2", null, b[1]), el("p", null, b[2]))), stats);
    var loaded = data.tasks && !fail.tasks, more = loaded && data.tasks.next_after, names = new Set(), open = openTasks();
    open.forEach(function(t){ names.add(t.engineer); names.add(t.verifier); });
    stats.appendChild(metric("agents", "Assigned agents", loaded ? names.size + (more ? "+" : "") : "–"));
    stats.appendChild(metric("tasks", "Open tasks", loaded ? open.length + (more ? "+" : "") : "–"));
    if (operator) {
      var m = !fail.monitor && data.monitor && data.monitor.configured && !data.monitor.error ? data.monitor : null;
      stats.appendChild(metric("activity", "AI requests", m ? m.traces.toLocaleString() + (m.truncated ? "+" : "") : "–", "24h"));
      stats.appendChild(metric("activity", "Error rate", m && m.traces ? (m.error_rate*100).toFixed(1) + "%" : "–", "24h", "access"));
      if (!m && !data.monitor && !fail.monitor) p.appendChild(el("p.notice", null, "Loading AI activity…"));
      else if (!m || m.truncated) p.appendChild(el("p.notice", null,
        m ? "AI metrics cover the latest records only. " : "AI metrics unavailable. ", el("a.textlink", {href: "#activity"}, "View AI activity")));
    }
    // Workflow runs do not affect the service probe result. Keep failures visible
    // even if all HTTP services are healthy.
    var automation = wf && wf.some(function(w){ return w.state === "down"; }) ? "A workflow failed. " :
      fail.workflows || (wf && (!wf.length || wf.some(function(w){ return w.state === "unknown"; }))) ? "Some workflow results are unavailable. " : "";
    if (automation) p.appendChild(el("p.notice", null, automation, el("a.textlink", {href: "#systems"}, "Check automation")));
    return p;
  }
  function recentActivity(){
    var p = panel("Agent activity"), events = items("events");
    if (!events) { p.body.appendChild(wait("events")); return p; }
    if (!events.length) p.body.appendChild(el("p.empty", null, "No activity recorded for your tasks yet."));
    if (events.length > 4) p.firstChild.appendChild(el("button.textlink", {type: "button", "aria-expanded": String(!!data.moreEvents),
      on: function(){ data.moreEvents = !data.moreEvents; draw(); }}, data.moreEvents ? "Show fewer" : "Show " + events.length));
    events.slice(0, data.moreEvents ? events.length : 4).forEach(function(e){
      var verified = e.kind === "verification";
      var tone = verified ? taskInfo(e.status)[0] : e.kind === "implementation" ? "violet" : "blue";
      var label = verified ? taskInfo(e.status)[1] : EVENT[e.kind] || e.kind;
      p.body.appendChild(el("button.os-row", {type: "button", on: function(){ openTask({id: e.task_id}); }},
        el("span.tile." + tone, null, glyph(verified ? "decisions" : e.kind === "implementation" ? "terminal" : "tasks")),
        el("span.grow", null, el("b", null, e.actor + " · " + label), el("small", null, e.target + " · " + e.task_id)),
        el("time", {datetime: e.created_at, title: e.created_at}, ago(e.created_at))));
    });
    return p;
  }
  function overview(box){
    if (data.classic) { classicOverview(box); return; }
    var sv = items("services"), wf = items("workflows"), systemsPanel = panel("Systems");
    box.appendChild(snapshot(sv, wf));
    box.appendChild(el("div.cols.command-pair", null, attentionPanel(), recentActivity()));
    systemsPanel.firstChild.appendChild(el("a.textlink", {href: "#systems"}, "View systems"));
    if (sv) sv.forEach(function(s){
      if (s.state === "ok") { systemsPanel.body.appendChild(serviceRow(s)); return; }
      systemsPanel.body.appendChild(el("div.row", null, el("div", null, el("b", null, s.name), el("small", null, s.detail)),
        tag(STATE[s.state] || STATE.unknown), helpWith(s)));
    });
    else systemsPanel.body.appendChild(wait("services"));
    if (!wf) systemsPanel.body.appendChild(wait("workflows"));
    (wf || []).filter(function(w){ return w.state === "down" || w.state === "unknown"; }).forEach(function(w){
      systemsPanel.body.appendChild(el("div.row", null, el("div", null, el("b", null, w.name), el("small", null, w.detail)),
        tag([w.state === "down" ? "bad" : "warn", RUN[w.state]]), helpWith(w, w.at)));
    });
    box.appendChild(systemsPanel);
  }
  function openTask(t){
    // A historical event may describe an earlier state of a task.
    filter = !t.status ? "all" : t.status === "qa_passed" || t.status === "cancelled" ? "done" : "open";
    pick(t.id); location.hash = "tasks";
  }

  // All three views are projections of the same role-scoped ledger page(s).
  // Targets are free text. Treat them as labels, never links or repository IDs.
  function ledgerRows(){
    return !fail.tasks && data.tasks ? data.tasks.tasks : [];
  }
  var reviewOrder = ["qa_blocked", "needs_repair", "awaiting_qa"];
  function reviewTasks(){
    return ledgerRows().filter(function(t){ return reviewOrder.includes(t.status); })
      .sort(function(a, b){ return reviewOrder.indexOf(a.status) - reviewOrder.indexOf(b.status); });
  }
  function coverage(p){
    if (data.tasks.next_after) p.body.appendChild(el("p.empty", null,
      "Only loaded tasks are included. ", el("a.textlink", {href: "#tasks"}, "Load more in Tasks")));
  }
  function reviewRow(t){
    var status = taskInfo(t.status), person = t.status === "needs_repair" ? t.engineer :
      t.status === "qa_blocked" ? t.owner : t.verifier;
    var caption = [status[1], person, t.target].filter(Boolean).join(" · ");
    var label = t.status === "awaiting_qa" ? "Review" : t.status === "qa_passed" ? "Evidence" : "Inspect";
    return el("div.os-row", null,
      el("span.tile." + status[0], null, glyph(t.status === "awaiting_qa" ? "tasks" : "decisions")),
      el("div.grow", null, el("b", null, t.goal), el("small", null, caption)),
      el("button", {type: "button", "aria-label": label + " · " + t.goal, on: function(){ openTask(t); }}, label));
  }
  function reviewPanel(compact, passed){
    var rows = passed ? ledgerRows().filter(function(t){ return t.status === "qa_passed"; }) : reviewTasks();
    var p = panel(passed ? "Verification passed" : "Needs attention");
    if (compact) p.firstChild.appendChild(el("a.textlink", {href: "#decisions", on: function(){ data.showPassed = false; }}, "View all"));
    if (fail.tasks || !data.tasks) { p.body.appendChild(wait("tasks")); return p; }
    if (!rows.length) p.body.appendChild(el("p.empty", null,
      passed ? "No passed checks in this list." : "No blocked tasks, repairs or pending checks in this list."));
    (compact ? rows.slice(0, 4) : rows).forEach(function(t){ p.body.appendChild(reviewRow(t)); });
    coverage(p);
    return p;
  }
  function attentionPanel(){ return reviewPanel(true, false); }
  function decisions(box){
    var bar = el("div.filters", {role: "group", "aria-label": "Review status"});
    [false, true].forEach(function(passed){
      bar.appendChild(el("button", {type: "button", "aria-pressed": String(!!data.showPassed === passed),
        on: function(){ data.showPassed = passed; draw(); }}, passed ? "QA passed" : "Pending"));
    });
    box.appendChild(bar);
    box.appendChild(reviewPanel(false, data.showPassed));
    box.appendChild(el("p.help", null, "Checks are reported by the assigned verifier. Merge and release approvals remain separate."));
  }

  function groupedLedger(box, byAgent){
    var p = panel(byAgent ? "Assigned agents" : "Task targets");
    box.appendChild(p);
    if (fail.tasks || !data.tasks) { p.body.appendChild(wait("tasks")); return; }
    var groups = new Map(), expanded = byAgent ? "expandedAgents" : "expandedTargets";
    if (!data[expanded]) data[expanded] = new Set();
    var shown = data[expanded];
    ledgerRows().forEach(function(t){
      var names = byAgent ? [t.engineer, t.verifier] : [t.target];
      names.forEach(function(name){
        if (!groups.has(name)) groups.set(name, []);
        groups.get(name).push(t);
      });
    });
    p.firstChild.appendChild(el("span", null, groups.size + " listed"));
    if (!groups.size) p.body.appendChild(el("p.empty", null, "No assigned tasks to display."));
    Array.from(groups.keys()).sort(function(a, b){ return a.localeCompare(b); }).forEach(function(name){
      var list = groups.get(name);
      var count = list.filter(function(t){ return t.status !== "cancelled" && t.status !== "qa_passed"; }).length;
      var stats = count + " open · " + list.length + " total";
      var group = el("details", {open: shown.has(name)}, el("summary.os-row", null,
        el("span.tile.blue", null, glyph(byAgent ? "agents" : "repositories")),
        el("span.grow", null, el("b", null, name), el("small", null, stats)),
        el("span.disclosure", {"aria-hidden": "true"}, "⌄")));
      group.addEventListener("toggle", function(){
        if (group.open) shown.add(name); else shown.delete(name);
      });
      list.forEach(function(t){
        var who = byAgent ? (t.engineer === name ? "Engineer" : "Verifier") + " · " + t.target :
          t.engineer + " · " + t.verifier;
        group.appendChild(el("button.task", {type: "button", on: function(){ openTask(t); }},
          el("b", null, t.goal), el("div", null, el("span", null, who), tag(taskInfo(t.status)))));
      });
      p.body.appendChild(group);
    });
    coverage(p);
  }
  function agents(box){ groupedLedger(box, true); }
  function repositories(box){ groupedLedger(box, false); }

  function systems(box){
    var a = panel("Services", data.services ? "Checked " + ago(data.services.checked_at) : ""), b = panel("Automation", "Runs on GitHub");
    var sv = items("services"), wf = items("workflows");
    if (sv) sv.forEach(function(s){ var r = serviceRow(s); r.style.gridTemplateColumns = ""; r.removeChild(r.children[1]); r.firstChild.lastChild.textContent = s.about + (s.ms == null ? "" : " · answered in " + dur(s.ms)); r.appendChild(link(s.url, "Open", ".btn")); a.body.appendChild(r); }); else a.body.appendChild(wait("services"));
    if (wf) wf.forEach(function(w){ b.body.appendChild(el("div.row", null, el("div", null, el("b", null, w.name), el("small", null, w.about + (w.at ? " · " + ago(w.at) : w.state === "unknown" ? " · " + w.detail : ""))), w.run_url ? el("a.tag" + (STATE[w.state][0] ? "." + STATE[w.state][0] : ""), {href: w.run_url, target: "_blank", rel: "noopener noreferrer", style: "text-decoration:none"}, RUN[w.state]) : tag([STATE[w.state][0], RUN[w.state]]), link(w.url, "Run on GitHub", ".btn"))); }); else b.body.appendChild(wait("workflows"));
    box.appendChild(a); box.appendChild(b);
    box.appendChild(el("p.help", null, "“Run on GitHub” opens the page with the Run workflow button. GitHub asks for your own login."));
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
      show.forEach(function(t){ list.appendChild(el("button.task", {type: "button", "aria-current": picked === t.id, on: function(){ pick(t.id); draw(); if (compact.matches) detailBox.scrollIntoView(); }}, el("b", null, t.goal), el("div", null, el("span", null, t.target), tag(taskInfo(t.status))))); });
      if (data.tasks.next_after) list.appendChild(el("div.empty", null, el("button", {type: "button", on: function(){
        if (!busy.tasks) { taskPages++; load("tasks", "/v1/tasks"); }
      }}, "Load more tasks")));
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
      api("/v1/tasks/" + encodeURIComponent(t.id) + "/" + kind, send(body)).then(function(){ form = null; if (picked === t.id) { detail = null; drawDetail(); } refresh(true); }, function(e){ if (e.stale) return; go.disabled = false; msg.textContent = e.message; });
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
  // One window for every guided task. It is emptied when it closes, because it can hold a key.
  var sheetTimer = 0, sheetDone = null;
  function sheet(title, sub, done){
    clearInterval(sheetTimer); if (done !== undefined) sheetDone = done;
    $("sheetTitle").textContent = title; $("sheetSub").textContent = sub || ""; $("sheetSub").hidden = !sub; var b = $("sheetBody"); b.textContent = "";
    if (!$("sheet").open) $("sheet").showModal(); $("sheetTitle").focus({preventScroll: true}); $("sheet").scrollTop = 0; return b;
  }
  $("sheetClose").addEventListener("click", function(){ $("sheet").close(); });
  $("sheet").addEventListener("close", function(){ clearInterval(sheetTimer); $("sheetBody").textContent = ""; var f = sheetDone; sheetDone = null; if (f && me) f(); });

  // Showing a key or changing who has access needs the password or key again, once in ten minutes.
  var confirming = null;
  function guarded(path, body){
    return api(path, body).catch(function(e){ if (e.status !== 428) throw e;
      return new Promise(function(yes, no){ confirming = [yes, no]; $("secretLabel").textContent = passwords ? "Password or access key" : "Access key"; $("confirmMsg").textContent = ""; $("confirmGo").disabled = false; $("confirm").showModal(); $("secret").focus(); }).then(function(){ return api(path, body); });
    });
  }
  $("confirmNo").addEventListener("click", function(){ $("confirm").close(); });
  $("confirm").addEventListener("close", function(){ $("secret").value = ""; var c = confirming; confirming = null; if (c) c[1]({message: ""}); });
  $("confirmform").addEventListener("submit", function(ev){
    ev.preventDefault(); var v = $("secret").value; $("secret").value = ""; $("confirmGo").disabled = true; $("confirmMsg").textContent = "";
    api("/api/confirm", {secret: v}).then(function(){ var c = confirming; confirming = null; $("confirm").close(); if (c) c[0](); },
      function(e){ if (e.stale) return; $("confirmGo").disabled = false; $("confirmMsg").textContent = /429/.test(e.message) ? "Too many attempts. Wait a minute." : /role/.test(e.message) ? "That is not right. Try again." : e.message; $("secret").focus(); });
  });

  // access: who may do what
  var accessBox = el("div.stack"), JOB = {engineer: ["Engineer", "Does the work on tasks and records it."], verifier: ["Verifier", "Checks finished work and records the result."]},
    MAY = {knowledge: ["Search your documents", "Finds passages in the Knowledge engine."], servers: ["Ask for your servers", "You still approve every request, for a limited time."]};
  function access(box){
    box.appendChild(accessBox);
    if (me.role !== "operator") { accessBox.textContent = ""; var a = panel("You"), f = el("dl.facts", {style: "padding:18px"}); [["Name", me.name], ["Role", JOB[me.role][0]], ["You can", JOB[me.role][1]]].forEach(function(x){ f.appendChild(el("dt", null, x[0])); f.appendChild(el("dd", null, x[1])); }); a.body.appendChild(f); accessBox.appendChild(a); accessBox.appendChild(devicesPanel()); return; }
    if (!accessBox.firstChild) accessBox.appendChild(el("p.empty", null, "Checking…"));
    loadPeople();
  }
  function loadPeople(){
    return api("/api/people").then(drawAccessPage, function(e){ if (!e.stale) { accessBox.textContent = ""; accessBox.appendChild(el("div.panel", null, el("p.empty", null, e.message))); } });
  }
  function who(name, about){ return el("div.idc", null, el("i", {"aria-hidden": "true"}, name.charAt(0)), el("div", null, el("b", null, name), el("small", null, about))); }
  function usedText(p){ return p.last_used ? "Last used " + ago(p.last_used) : "Not used yet"; }
  function drawAccessPage(d){
    accessBox.textContent = "";
    var p = panel("People and assistants"); p.firstChild.appendChild(el("button.primary", {type: "button", on: addPerson}, "Add"));
    p.body.appendChild(el("div.row.duo", null, who(me.name, "You. Full control of Matrix OS."), tag(["ok", "Owner"])));
    d.people.forEach(function(x){
      var can = Object.keys(x.permissions).filter(function(k){ return x.permissions[k]; }).map(function(k){ return MAY[k][0].toLowerCase(); });
      p.body.appendChild(el("div.row", null, who(x.name, JOB[x.role][0] + (can.length ? ". Can " + can.join(" and ") : "") + ". " + usedText(x) + "."), tag(x.status === "active" ? ["ok", "On"] : ["warn", "Off"]), el("button", {type: "button", "aria-label": "Manage " + x.name, on: function(){ managePerson(x); }}, "Manage")));
    });
    accessBox.appendChild(p);
    var s = panel("Your sign-in"); s.body.appendChild(el("div.row", null, el("div", null, el("b", null, "Email and password"), el("small", null, passwords ? "On. Your access key keeps working too." : "Off. You sign in with your access key.")), el("span"), el("button", {type: "button", on: passwordSetup}, passwords ? "Change" : "Set up")));
    accessBox.appendChild(s); accessBox.appendChild(devicesPanel());
    var w = panel("Good to know"), t = el("table.can", null, el("thead", null, el("tr", null, el("th", null, ""), el("th", null, "You"), el("th", null, "Engineer"), el("th", null, "Verifier")))), tb = el("tbody");
    [["Create and cancel tasks", 1, 0, 0], ["Record finished work", 0, 1, 0], ["Check finished work", 0, 0, 1], ["See the live status of the systems", 1, 1, 1], ["Search your documents", 1, 2, 2], ["Run commands on a server", 1, 3, 0], ["Manage people, keys and connectors", 1, 0, 0]].forEach(function(x){
      tb.appendChild(el("tr", null, el("td", null, x[0]), el("td", null, ["–", "Yes"][x[1]]), el("td", null, ["–", "Yes", "If you allow it", "With your approval"][x[2]]), el("td", null, ["–", "Yes", "If you allow it"][x[3]]))); });
    t.appendChild(tb);
    var more = el("details", {style: "padding:14px 18px"}, el("summary", null, "What each role can do"), el("div", {style: "overflow-x:auto;margin-top:8px"}, t)), log = el("details", {style: "padding:14px 18px;border-top:1px solid var(--line)"}, el("summary", null, "Recent changes"));
    if (!d.log.length) log.appendChild(el("p.help", null, "No changes yet."));
    d.log.forEach(function(x){ log.appendChild(el("p", {style: "margin-top:10px"}, el("b", null, x.name), " " + x.change, el("small", {style: "display:block;color:var(--muted)"}, ago(x.created_at) + " by " + x.operator))); });
    w.body.appendChild(more); w.body.appendChild(log); accessBox.appendChild(w);
  }
  function devicesPanel(){
    var p = panel("Your devices"), m = el("p.error", {role: "alert", style: "padding:0 18px 14px"}), sure = false;
    var b = el("button", {type: "button", on: function(){ if (!sure) { sure = true; b.textContent = "Press again to sign out"; setTimeout(function(){ sure = false; b.textContent = "Sign out everywhere"; }, 4000); return; }
      forget(true).then(function(r){ if (!r.ok) throw 0; signOut("You are signed out on every device."); }).catch(function(){ m.textContent = "That didn't work. Try again."; }); }}, "Sign out everywhere");
    p.body.appendChild(el("div.row", null, el("div", null, el("b", null, "Lost a device?"), el("small", null, "This signs you out on all of them, here too.")), el("span"), b)); p.body.appendChild(m); return p;
  }
  function toggle(name, about, on){ var i = el("input", {type: "checkbox", role: "switch"}); i.checked = on; var l = el("label.sw", null, el("span", null, el("b", null, name), el("small", null, about)), i); l.input = i; return l; }
  function rights(role, now){
    var box = el("div"), got = {}; (role === "engineer" ? ["knowledge", "servers"] : ["knowledge"]).forEach(function(k){ var t = toggle(MAY[k][0], MAY[k][1], now ? now[k] : k === "knowledge"); got[k] = t.input; box.appendChild(t); });
    box.read = function(){ var o = {}; Object.keys(got).forEach(function(k){ o[k] = got[k].checked; }); return o; }; return box;
  }
  function failed(msg, buttons){ return function(e){ if (e.stale) return; buttons.forEach(function(b){ b.disabled = false; }); msg.textContent = e.message; }; }
  function showKey(d, renewed){
    var b = sheet(renewed ? "New key for " + d.name : d.name + " is added", "Copy the key now. It is shown only this once.");
    b.appendChild(copyKey(d.key, "Copy key"));
    b.appendChild(steps("Give the key to " + d.name + " in a safe way, for example with a password manager.", "To open this dashboard, choose Access key and paste it. An assistant sends it in the header X-Matrix-Token.", "This dashboard is private, so they also need access to it on Hugging Face."));
    b.appendChild(el("div.end", null, el("button.primary", {type: "button", on: function(){ $("sheet").close(); }}, "Done")));
  }
  function addPerson(){
    var b = sheet("Add a person or assistant", "", loadPeople), name = el("input", {id: "pname", required: true, maxlength: 32, pattern: "[a-z0-9][a-z0-9\\-]{1,31}", placeholder: "for example anna or codex", autocomplete: "off", autocapitalize: "none", spellcheck: "false"}), picks = el("div", {role: "radiogroup", "aria-label": "Role", style: "display:grid;gap:10px"}), may = el("div"), role = "engineer", set;
    var fill = function(){ may.textContent = ""; set = rights(role); may.appendChild(set); };
    Object.keys(JOB).forEach(function(k){ var i = el("input", {type: "radio", name: "job", value: k}); i.checked = k === role; i.addEventListener("change", function(){ role = k; fill(); }); picks.appendChild(el("label.pick", null, i, el("span", null, el("b", null, JOB[k][0]), el("small", null, JOB[k][1])))); });
    fill(); var m = el("p.error", {role: "alert"}), go = el("button.primary", {type: "submit"}, "Add and create key");
    var f = el("form", null, el("div", null, el("label", {"for": "pname"}, "Name"), name, el("p.help", null, "Small letters, digits and hyphens. It appears in the history.")), picks, may, m, el("div.end", null, el("button.quiet", {type: "button", on: function(){ $("sheet").close(); }}, "Cancel"), go));
    f.addEventListener("submit", function(e){ e.preventDefault(); go.disabled = true; m.textContent = ""; guarded("/api/people", {name: name.value.trim(), role: role, permissions: set.read()}).then(function(d){ showKey(d); }, failed(m, [go])); });
    b.appendChild(f); name.focus();
  }
  function managePerson(x, done){
    var b = sheet(x.name, JOB[x.role][0] + ". " + usedText(x) + ".", done || loadPeople), at = "/api/people/" + encodeURIComponent(x.name) + "/";
    var on = toggle("Access", "Turn it off to block " + x.name + " at once. Nothing is deleted.", x.status === "active"), set = rights(x.role, x.permissions), m = el("p.error", {role: "alert"}), go = el("button.primary", {type: "submit"}, "Save");
    var f = el("form", null, el("div", null, on, set), m, el("div.end", null, el("button.quiet", {type: "button", on: function(){ $("sheet").close(); }}, "Cancel"), go));
    f.addEventListener("submit", function(e){ e.preventDefault(); go.disabled = true; m.textContent = ""; guarded(at + "update", {active: on.input.checked, permissions: set.read()}).then(function(){ $("sheet").close(); }, failed(m, [go])); });
    b.appendChild(f);
    if (x.from_settings) { b.appendChild(el("p.help", {style: "margin:0"}, "This key is kept in the Space's settings, in MATRIX_BRAIN_IDENTITIES. Change or delete it there.")); return; }
    var act = function(word, sure, path, then, cls){ var armed = false, n = el(cls, {type: "button", on: function(){ if (!armed) { armed = true; n.textContent = sure; setTimeout(function(){ armed = false; n.textContent = word; }, 5000); return; } n.disabled = true; m.textContent = ""; guarded(at + path, {}).then(then, failed(m, [n])); }}, word); return n; };
    b.appendChild(el("div.tools", null, act("Create a new key", "The old key stops working. Press again", "key", function(d){ showKey(d, true); }, "button"), act("Remove", "Remove for good? Press again", "remove", function(){ $("sheet").close(); }, "button.danger")));
  }
  function passwordSetup(){
    var b = sheet(passwords ? "Change your email or password" : "Sign in with email and password", "Choose a password only for Matrix OS. Your access key keeps working too.", null);
    var mail = el("input", {id: "pmail", type: "email", required: true, maxlength: 254, autocomplete: "username"}), one = el("input", {id: "pone", type: "password", required: true, minlength: 15, maxlength: 256, autocomplete: "new-password"}), two = el("input", {id: "ptwo", type: "password", required: true, maxlength: 256, autocomplete: "new-password"});
    var msg = el("p.error", {role: "alert"}), go = el("button.primary", {type: "submit"}, "Continue"), f = el("form", null,
      el("div", null, el("label", {"for": "pmail"}, "Email"), mail), el("div", null, el("label", {"for": "pone"}, "New password, at least 15 characters"), one), el("div", null, el("label", {"for": "ptwo"}, "Repeat the password"), two), msg, el("div.end", null, go));
    f.addEventListener("submit", function(e){
      e.preventDefault(); if (one.value !== two.value) { msg.textContent = "The passwords are different."; return; }
      go.disabled = true; msg.textContent = "";
      guarded("/api/password-setup", {email: mail.value, password: one.value}).then(function(d){
        f.reset(); var names = Object.keys(d.settings), pages = [];
        names.forEach(function(k, i){ pages.push({title: "Save " + (i + 1) + " of " + names.length, draw: function(x){ x.appendChild(steps(d.settings_url ? [link(d.settings_url, "Open this Space's settings"), " and find Variables and secrets."] : "Open this installation's environment.", "Add a secret, not a variable. If it exists already, replace it.", ["Name:", copyBox(k)], ["Value:", copyBox(d.settings[k])])); }}); });
        pages.push({title: "Sign in", draw: function(x){ x.appendChild(el("p", null, "The Space restarts by itself after you save. Then sign in here with your email and password.")); x.appendChild(el("p.help", null, "Your password is not in these values and was not saved.")); }});
        wizard("Email and password", pages, null);
      }, failed(msg, [go]));
    });
    b.appendChild(f);
  }

  // A guided task: one step at a time, with a bar that shows how far it is.
  function wizard(title, pages, done){
    var at = 0;
    (function show(){
      var page = pages[at], b = sheet(title, "Step " + (at + 1) + " of " + pages.length + ": " + page.title, done), bar = el("div.wizbar", {"aria-hidden": "true"});
      pages.forEach(function(_p, i){ bar.appendChild(el(i <= at ? "i.on" : "i")); }); b.appendChild(bar);
      var inner = el("div", {style: "display:grid;gap:14px"}), last = at === pages.length - 1; b.appendChild(inner);
      var next = el("button.primary", {type: "button", on: function(){ if (last) $("sheet").close(); else { at++; show(); } }}, last ? "Done" : page.next || "Next");
      page.draw(inner, next); b.appendChild(el("div.end", null, at ? el("button.quiet", {type: "button", on: function(){ at--; show(); }}, "Back") : null, next));
    })();
  }

  // Third-party files are loaded from this server when first needed.
  var loaded = {};
  function need(file){
    return loaded[file] || (loaded[file] = new Promise(function(done, no){
      var css = /css$/.test(file), e = el(css ? "link" : "script", css ? {rel: "stylesheet", href: "/static/" + file} : {src: "/static/" + file});
      e.onload = done; e.onerror = function(){ loaded[file] = null; no(new Error("A part of this page could not be loaded. Refresh it.")); }; document.head.appendChild(e);
    }));
  }

  // terminal
  var termBox = el("div.stack"), servers = null, lab = null, keys = {}, tabs = [], live = null, last = null, adding = null, target = null;
  var strip = el("div.filters.tabs", {role: "group", "aria-label": "Open terminals", hidden: true}), home = el("div.stack");   // live: the terminal in view, null while the servers are; last: the one used before
  function terminal(box){
    box.appendChild(termBox);
    if (!me.terminal) { termBox.textContent = ""; termBox.appendChild(el("div.panel", null, el("p.empty", null, "Only the operator can use the terminal."))); return; }
    if (strip.parentNode !== termBox) { termBox.textContent = ""; termBox.appendChild(strip); termBox.appendChild(home); }
    showTab(live);
  }
  function showTab(x){   // show one terminal, or the servers; the others keep running
    live = x; if (x) { last = x; x.fresh = false; }
    home.hidden = !!x; tabs.forEach(function(t){ t.pane.hidden = t !== x; }); drawTabs();
    if (x) { x.fit.fit(); x.term.focus(); } else { drawServers(); loadServers(); }
  }
  function drawTabs(){
    var had = strip.contains(document.activeElement); strip.hidden = !tabs.length; strip.textContent = "";
    [null].concat(tabs).forEach(function(x){
      strip.appendChild(el("button", {type: "button", "aria-pressed": String(x === live), on: function(){ showTab(x); }}, x ? x.name + (x.id ? "" : " (ended)") : "Servers", x && x.fresh ? el("i", {role: "img", "aria-label": "new output"}) : null));
    });
    if (had) strip.querySelector("[aria-pressed=true]").focus();
  }
  // an assistant's terminal access: the request opens by itself wherever the operator is
  var grants = null, accTimer = null, asked = null, accBox = el("div.stack");
  function watchAccess(){
    clearTimeout(accTimer); if (!me || !me.terminal) return;
    var again = function(){ clearTimeout(accTimer); accTimer = setTimeout(watchAccess, 5000); };
    if (document.hidden) return again();
    api("/api/access").then(function(d){ grants = d; drawAccess(); offerAccess(); again(); }, function(e){ if (!e.stale) again(); });
  }
  function offerAccess(){
    var wait = grants.items.filter(function(i){ return i.status === "waiting"; })[0];
    if (asked && !(wait && wait.id === asked)) { asked = null; if ($("grant").open) { $("grantform").reset(); $("grant").close(); } }
    if (!wait || asked === wait.id || document.querySelector("dialog[open]")) return;
    asked = wait.id; $("grantform").reset(); $("gmsg").textContent = ""; $("ggo").disabled = false;
    $("gwho").textContent = wait.assistant + " asks to run commands on one of your servers. It says:"; $("gwhy").textContent = wait.reason;
    $("gtime").textContent = ""; grants.minutes.forEach(function(m){ $("gtime").appendChild(el("option", {value: m}, m + " minutes")); });
    api("/api/terminal/servers").then(function(d){ $("gserver").textContent = ""; d.servers.forEach(function(x){ $("gserver").appendChild(el("option", {value: x.id}, x.name + " (" + x.username + ")")); });
      if (!d.servers.length) { $("ggo").disabled = true; $("gmsg").textContent = "Add a server on the Terminal page first."; } $("grant").showModal(); }, function(e){ asked = null; });
  }
  function drawAccess(){
    accBox.textContent = ""; if (!grants) return;
    var open = grants.items.filter(function(i){ return i.status === "open"; });
    if (!open.length && !grants.log.length) return;
    var p = panel("Assistant access", open.length ? "" : "No assistant has access now");
    open.forEach(function(i){ p.body.appendChild(el("div.row", null, el("div", null, el("b", null, i.assistant + " on " + i.server), el("small", null, i.reason)), tag(["warn", Math.ceil(i.seconds_left / 60) + " min left"]),
      el("button", {type: "button", on: function(){ api("/api/access/" + i.id + "/revoke", {}).then(watchAccess, function(e){ if (!e.stale) { alert(e.message); watchAccess(); } }); }}, "Stop now"))); });
    if (grants.log.length) { var was = accBox.dataset.open === "1", d = el("details", {style: "padding:12px 16px"}, el("summary", null, "Log of requests and commands")); d.open = was; d.addEventListener("toggle", function(){ accBox.dataset.open = d.open ? "1" : ""; });
      grants.log.forEach(function(r){ d.appendChild(el("div", {style: "padding:8px 0;min-width:0"}, el("small", null, ago(r.created_at) + " · " + r.assistant + (r.server ? " · " + r.server : "") + (r.kind === "command" ? "" : " · " + r.kind)), r.detail ? el("code", {style: "display:block;white-space:pre-wrap;overflow-wrap:anywhere"}, r.detail) : null)); }); p.body.appendChild(d); }
    accBox.appendChild(p);
  }
  $("gdeny").addEventListener("click", function(){ var id = asked; if (!id) return; $("grantform").reset(); $("grant").close(); api("/api/access/" + id + "/deny", {}).then(watchAccess, function(){ watchAccess(); }); });
  $("grant").addEventListener("cancel", function(e){ e.preventDefault(); });
  $("grantform").addEventListener("submit", function(ev){
    ev.preventDefault(); var id = asked, f = $("gkey").files[0], pw = $("gpass").value, g = gen;
    if (!f && !pw) { $("gmsg").textContent = "Choose your key file or enter a password."; return; }
    if (f && f.size > 16384) { $("gmsg").textContent = "That file is too large to be a private key."; return; }
    $("ggo").disabled = true; $("gmsg").textContent = "";
    (f ? f.text() : Promise.resolve("")).then(function(k){ if (g !== gen) throw {stale: true}; return api("/api/access/" + id + "/approve", {code: $("gcode").value, server: $("gserver").value, minutes: Number($("gtime").value), key: k, password: pw, passphrase: $("gphrase").value}); })
      .then(function(){ $("grantform").reset(); $("grant").close(); watchAccess(); }, function(e){ if (e.stale) return; $("ggo").disabled = false; $("gmsg").textContent = e.message; });
  });
  function loadServers(){ api("/api/terminal/servers").then(function(d){ servers = d.servers; lab = d.sandbox; drawServers(); }, function(e){ if (!e.stale) drawServers(e.message); }); }
  function drawServers(note, labNote){
    home.textContent = ""; var p = panel("Servers"); p.firstChild.appendChild(el("button", {type: "button", on: function(){ adding = null; $("srv1").hidden = false; $("srv2").hidden = true; $("ssave").textContent = "Continue"; $("smsg").textContent = ""; $("srv").showModal(); }}, "Add a server"));
    if (note || !servers) p.body.appendChild(el("p.empty", null, note || "Loading…"));
    else if (!servers.length) p.body.appendChild(el("p.empty", null, "No servers yet. Add one to connect to it."));
    (servers || []).forEach(function(s){
      p.body.appendChild(el("div.row", null, el("div", null, el("b", null, s.name), el("small", null, s.username + "@" + s.host + (s.port === 22 ? "" : ":" + s.port) + (s.last_used_at ? " · used " + ago(s.last_used_at) : ""))),
        el("button.quiet", {type: "button", "aria-label": "Remove " + s.name, on: function(){ if (confirm("Remove " + s.name + " from this list? The server itself is not touched.")) api("/api/terminal/servers/" + s.id + "/remove", {}).then(loadServers, function(e){ if (!e.stale) drawServers(e.message); }); }}, "Remove"),
        el("button.primary", {type: "button", on: function(){ connect(s); }}, "Connect")));
    });
    if (lab) { var b = panel("Sandbox"); b.body.appendChild(el("div.row", null, el("div", null, el("b", null, lab.name), el("small", null, "Try commands and code here, away from your servers. Its files are deleted when you disconnect."), labNote ? el("small", {role: "status"}, labNote) : null),
      el("button.primary", {type: "button", on: function(){ connect(lab); }}, "Open"))); home.appendChild(b); }
    home.appendChild(p); home.appendChild(accBox); drawAccess();
  }
  function connect(s){
    target = s; $("nmsg").textContent = "";
    if (s.sandbox) { drawServers("", "Opening the sandbox…"); return start({key: "", password: "", passphrase: ""}); }
    if (keys[s.id]) { $("connt").textContent = "Connecting to " + s.name + "…"; $("conn").showModal(); return start(keys[s.id]); }
    $("signin").reset(); $("connt").textContent = "Connect to " + s.name; $("conn").showModal();
  }
  function start(cred){
    var s = target, g = gen; $("cgo").disabled = true; $("nmsg").textContent = "";
    Promise.all([need("xterm.js"), need("addon-fit.js"), need("xterm.css")]).then(function(){
      if (g !== gen) throw {stale: true};
      return api("/api/terminal/open", {server: s.id, key: cred.key, password: cred.password, passphrase: cred.passphrase, cols: 80, rows: 24});
    }).then(function(d){ keys[s.id] = cred; $("cgo").disabled = false; $("signin").reset(); $("conn").close(); show(s, d.id); },
      function(e){ if (e.stale) return; if (s.sandbox) { drawServers("", e.message); return; } delete keys[s.id]; $("cgo").disabled = false; $("connt").textContent = "Connect to " + s.name; $("nmsg").textContent = e.message; });
  }
  function show(s, id){
    var screen = el("div.screen"), state = el("span.tag.ok", null, "Connected"), off = el("button", {type: "button", on: function(){ stopTerminal(me_); }}, "Disconnect");
    var same = tabs.filter(function(t){ return t.server === s.id; }), n = same.length ? Math.max.apply(null, same.map(function(t){ return t.n; })) + 1 : 1, name = s.name + (n > 1 ? " " + n : ""), pane = el("section.live", null, el("header", null, el("div.tools", null, el("b", null, name), state),
      el("div.tools", null, el("button", {type: "button", title: "Explains the selected text, or the latest output", on: function(){ askChat(me_); }}, "Ask the chat"), off)), screen);
    home.hidden = true; tabs.forEach(function(t){ t.pane.hidden = true; }); termBox.appendChild(pane);
    var t = new Terminal({cursorBlink: true, fontSize: 14, scrollback: 5000, fontFamily: "ui-monospace,SFMono-Regular,Menlo,Consolas,monospace", theme: {background: "#0b0f0e", foreground: "#dce6e1", cursor: "#61e5a5", selectionBackground: "#2c5a43"}}), fit = new FitAddon.FitAddon();
    t.loadAddon(fit); t.open(screen);
    var me_ = {id: id, server: s.id, name: name, n: n, pane: pane, fresh: false, term: t, fit: fit, queue: "", sending: false, position: 0, state: state, off: off};
    t.onData(function(x){ type(me_, x); });
    t.onResize(function(z){ clearTimeout(me_.wait); me_.wait = setTimeout(function(){ if (me_.id) api("/api/terminal/" + me_.id + "/resize", {cols: z.cols, rows: z.rows}).catch(function(){}); }, 150); });
    me_.watch = new ResizeObserver(function(){ if (screen.offsetWidth) fit.fit(); }); me_.watch.observe(screen);
    tabs.push(me_); showTab(view === "terminal" ? me_ : live); listen(me_, 0);
  }
  function type(x, text){
    x.queue += text; if (x.sending || !x.id) return; x.sending = true;
    (function next(){
      if (!x.queue || !x.id) { x.sending = false; return; }
      var n = Math.min(x.queue.length, 4000), c = x.queue.charCodeAt(n - 1); if (c >= 0xD800 && c < 0xDC00 && n > 1) n--;
      var part = x.queue.slice(0, n); x.queue = x.queue.slice(n);
      api("/api/terminal/" + x.id + "/input", {data: part}).then(next, function(e){ x.sending = false; if (!e.stale) ended(x, e.message); });
    })();
  }
  function listen(x, failures){
    var g = gen; if (!x.id) return;
    fetch("/api/terminal/" + x.id + "/stream?after=" + x.position, {headers: authHeaders(), cache: "no-store", signal: ctl.signal, redirect: "error"}).then(function(r){
      if (g !== gen || !x.id) return;
      if (r.status === 401) { unauthorized(); return; }
      if (!r.ok) throw {done: r.status === 410};
      x.position = Number(r.headers.get("X-Position")); var reader = r.body.getReader();
      return (function pump(){ return reader.read().then(function(c){ if (c.done || g !== gen) return; failures = 0; x.position += c.value.length; x.term.write(c.value); if (x !== live && !x.fresh) { x.fresh = true; drawTabs(); } return pump(); }); })();
    }).then(function(){ if (g === gen) listen(x, 0); }, function(e){
      if (g !== gen || !x.id) return;
      if (e.done || failures > 6) ended(x, e.done ? "The connection has ended." : "The connection to Matrix OS was lost."); else setTimeout(function(){ listen(x, failures + 1); }, 1000);
    });
  }
  function ended(x, text){ if (!x.id) return; x.id = ""; x.state.className = "tag"; x.state.textContent = "Ended"; x.off.textContent = "Close tab"; drawTabs(); x.term.write("\r\n\r\n" + text + "\r\n"); x.term.options.disableStdin = true; }
  function stopTerminal(x){
    var at = tabs.indexOf(x); if (at < 0) return; tabs.splice(at, 1); x.watch.disconnect(); clearTimeout(x.wait);
    if (x.id && (token || session)) closeRequest("/api/terminal/" + x.id + "/close");
    x.id = ""; x.term.dispose(); x.pane.remove(); if (last === x) last = null;
    if (x === live) { live = null; if (me && view === "terminal") showTab(tabs[at] || tabs[at - 1] || null); }
  }
  function latest(term){   // the last lines on the screen and above it, as they were printed
    var b = term.buffer.active, out = [];
    for (var i = b.baseY + b.cursorY; i >= 0 && out.length < 40; i--) {
      var line = b.getLine(i), text = line.translateToString(true);
      while (line.isWrapped && i > 0) { line = b.getLine(--i); text = line.translateToString(true) + text; }
      if (text.trim() || out.length) out.unshift(text);
    }
    return out.join("\n").trim();
  }
  function askChat(x){
    var chosen = x.term.getSelection().trim(), s = chosen ? chosen.slice(0, 2500) : latest(x.term).slice(-2500);
    draft = "Explain this output from " + x.name + ":\n\n" + s; location.hash = "chat";
  }
  $("signin").addEventListener("submit", function(ev){
    ev.preventDefault(); var f = $("ckey").files[0], pw = $("cpass").value, g = gen;
    if (!f && !pw) { $("nmsg").textContent = "Choose your key file."; return; }
    if (f && f.size > 16000) { $("nmsg").textContent = "That file is too large to be a private key."; return; }
    (f ? f.text() : Promise.resolve("")).then(function(k){ if (g === gen) start({key: k, password: pw, passphrase: $("cphrase").value}); });
  });
  $("addserver").addEventListener("submit", function(ev){
    ev.preventDefault(); var b = {host: $("shost").value.trim(), port: Number($("sport").value)}, go = $("ssave"); go.disabled = true; $("smsg").textContent = "";
    var bad = function(e){ if (e.stale) return; go.disabled = false; $("smsg").textContent = e.message; };
    if (!adding) { go.textContent = "Checking…"; api("/api/terminal/identify", b).then(function(d){ adding = d.fingerprint; go.disabled = false; go.textContent = "Save server"; $("sfp").textContent = d.fingerprint; $("srv1").hidden = true; $("srv2").hidden = false; }, function(e){ go.textContent = "Continue"; bad(e); }); return; }
    b.name = $("sname").value.trim(); b.username = $("suser").value.trim(); b.fingerprint = adding;
    api("/api/terminal/servers", b).then(function(){ go.disabled = false; $("srv").close(); $("addserver").reset(); loadServers(); }, bad);
  });
  Array.prototype.forEach.call(document.querySelectorAll("[data-close]"), function(b){ b.addEventListener("click", function(){ b.closest("dialog").close(); $("cpass").value = $("cphrase").value = ""; }); });

  // knowledge
  var knowBox = el("div.stack"), know = null, knowTimer = 0, KIND = {github: "GitHub", website: "Website", page: "Page"};
  function knowledge(box){ box.appendChild(knowBox); if (me.role !== "operator") { knowBox.textContent = ""; knowBox.appendChild(el("div.panel", null, el("p.empty", null, "Only the operator can manage the knowledge."))); return; } if (!knowBox.firstChild) buildKnow(); loadKnow(); }
  function buildKnow(){
    var kind = el("select", {id: "kkind", "aria-label": "Kind of source"}, el("option", {value: "github"}, "GitHub repository"), el("option", {value: "website"}, "Whole website"), el("option", {value: "page"}, "Single page"));
    var value = el("input", {id: "kvalue", required: true, maxlength: 500, spellcheck: "false", autocapitalize: "none", "aria-label": "Address", placeholder: "owner/name"}), go = el("button.primary", {type: "submit"}, "Add");
    kind.addEventListener("change", function(){ value.placeholder = {github: "owner/name", website: "www.example.com", page: "www.example.com/guide"}[kind.value]; });
    var msg = el("p.error", {role: "alert"}), f = el("form", {id: "kadd", style: "padding:16px;display:grid;gap:8px"}, el("div.tools", {style: "flex-wrap:nowrap"}, el("div", {style: "flex:0 1 210px"}, kind), el("div", {style: "flex:1 1 auto"}, value), go), el("p.help", {style: "margin:0"}, "Public content only. A whole website needs a sitemap.xml."), msg);
    f.addEventListener("submit", function(e){ e.preventDefault(); go.disabled = true; msg.textContent = ""; api("/api/knowledge/sources", {kind: kind.value, value: value.value}).then(function(){ go.disabled = false; value.value = ""; loadKnow(); }, function(x){ if (x.stale) return; go.disabled = false; msg.textContent = x.message; }); });
    var ask = el("input", {id: "kask", required: true, maxlength: 1000, "aria-label": "Question", placeholder: "How do I install Matrix CLI?"}), out = el("div", {id: "kout"}), sgo = el("button", {type: "submit"}, "Search");
    var s = el("form", {id: "ksearch", style: "padding:16px"}, el("div.tools", {style: "flex-wrap:nowrap"}, ask, sgo));
    s.addEventListener("submit", function(e){ e.preventDefault(); sgo.disabled = true; api("/api/knowledge/search", {question: ask.value}).then(function(d){
      sgo.disabled = false; out.textContent = ""; if (!d.results.length) out.appendChild(el("p.empty", null, "Nothing found."));
      d.results.forEach(function(r){ out.appendChild(el("div.row", null, el("div", null, link(r.url, r.title), el("small", null, r.text.replace(/\s+/g, " ").slice(0, 260))))); });
    }, function(x){ if (x.stale) return; sgo.disabled = false; out.textContent = ""; out.appendChild(el("p.empty", null, x.message)); }); });
    var a = panel("Sources"), b = panel("Try a search"); a.id = "ksources"; b.id = "ktry"; a.appendChild(f); b.body.appendChild(s); b.body.appendChild(out);
    knowBox.appendChild(el("div", {id: "kstate"})); knowBox.appendChild(a); knowBox.appendChild(b);
  }
  function loadKnow(){
    clearTimeout(knowTimer); if (view !== "knowledge" || !me || document.hidden) { if (me && view === "knowledge") knowTimer = setTimeout(loadKnow, 4000); return; }
    api("/api/knowledge").then(function(d){ know = d; drawKnow(); if (d.sources.some(function(s){ return s.status === "reading"; })) knowTimer = setTimeout(loadKnow, 4000); }, function(e){ if (!e.stale) { $("kstate").textContent = ""; $("kstate").appendChild(el("div.panel", null, el("p.empty", null, e.message))); } });
  }
  function drawKnow(){
    var st = $("kstate"), on = know.configured; st.textContent = ""; $("ksources").hidden = $("ktry").hidden = !on;
    if (!on) { var p = panel("Connect your Qdrant cluster"); p.body.appendChild(el("div", {style: "padding:16px"}, know.available ? el("ol", {style: "padding-left:20px;list-style:decimal;display:grid;gap:8px"}, el("li", null, "Open this Space's Settings on Hugging Face, then Variables and secrets."), el("li", null, "Add the variable QDRANT_URL with your cluster's endpoint."), el("li", null, "Add the secret QDRANT_API_KEY with the key Qdrant showed you."), el("li", null, "The Space restarts by itself. Then sign in here again.")) : el("p", null, "This installation does not include the knowledge engine."))); st.appendChild(p); return; }
    if (know.problem) st.appendChild(el("div.panel", null, el("p.error", {role: "alert", style: "padding:16px;margin:0"}, know.problem)));
    else st.appendChild(el("p.help", {style: "margin:0"}, know.passages.toLocaleString() + " passages in Qdrant" + (know.meaning === null || !know.passages ? "." : know.meaning ? ", searched by words and by meaning." : ", searched by words. This cluster does not offer search by meaning.")));
    var l = $("ksources").body; l.textContent = ""; if (!know.sources.length) l.appendChild(el("p.empty", null, "Nothing yet. Add a repository or a website below."));
    know.sources.forEach(function(s){
      var act = function(what){ return function(){ if (what === "remove" && !confirm("Remove " + s.value + " and its passages?")) return; api("/api/knowledge/sources/" + s.id + "/" + what, {}).then(loadKnow, function(e){ if (!e.stale) alert(e.message); }); }; }, busy = s.status === "reading";
      l.appendChild(el("div.row", null, el("div", null, el("b", null, s.value), el("small", null, KIND[s.kind] + (s.synced_at ? " · " + s.documents.toLocaleString() + " documents, " + s.passages.toLocaleString() + " passages · read " + ago(s.synced_at) : "")), s.note ? el("small", null, s.note) : null),
        el("span.tag" + ({ready: ".ok", failed: ".bad"}[s.status] || ""), null, {ready: "Ready", failed: "Failed", reading: "Reading…", "new": "Not read yet"}[s.status]),
        el("div.tools", null, el("button.quiet", {type: "button", disabled: busy, on: act("remove")}, "Remove"), el("button", {type: "button", disabled: busy, on: act("read")}, "Read again"))));
    });
  }

  // governed runs
  var runBox = el("div.stack"), VERDICT = {pass: ["ok", "Passed"], fail: ["bad", "Failed"], blocked: ["bad", "Blocked"], cancelled: ["", "Cancelled"], uncertain: ["bad", "Uncertain"], unresolved: ["bad", "Needs reconciliation"]};
  function runs(box){
    box.appendChild(runBox); if (!runBox.firstChild) runBox.appendChild(el("p.empty", null, "Checking…"));
    if (me.role !== "operator") { runBox.textContent = ""; runBox.appendChild(el("div.panel", null, el("p.empty", null, "Only the operator can start or review runs."))); return; }
    loadRuns();
  }
  function loadRuns(){ api("/api/pilot").then(drawRuns, function(e){ if (!e.stale) { runBox.textContent = ""; runBox.appendChild(el("div.panel", null, el("p.empty", null, e.message))); } }); }
  function repairPanel(list){
    var p = panel("Repairs"), STATES = {waiting_approval: ["warn", "Waiting for you"], approved: ["ok", "Approved"], rejected: ["bad", "Rejected"], repaired: ["ok", "Repaired"], blocked: ["bad", "Blocked"], checking: ["", "Checking"]};
    list.forEach(function(r){
      var decide = function(ok){ return function(){ if (!confirm(ok ? "Approve exactly this patch?" : "Reject this patch?")) return; api("/api/pilot/repairs/" + r.id + "/decision", {accepted: ok, patch_ref: r.patch_ref}).then(loadRuns, function(e){ if (!e.stale) alert(e.message); }); }; };
      var changes = (r.patch || "").split("\n").filter(function(l){ return /^[+-](?![+-])/.test(l); });
      var info = el("div", {style: "min-width:0;flex:1 1 320px"}, el("b", null, r.repository), el("small", null, r.file + " · " + (r.coder === "fixture" ? "fixed test answer" : "proposed by " + r.coder) + " · " + ago(r.created_at) + (r.seeded ? " · failure seeded on purpose" : "")));
      if (changes.length) info.appendChild(el("pre", {style: "overflow:auto;margin:8px 0 0;font-size:12px;max-width:100%"}, changes.join("\n")));
      if (r.decision) info.appendChild(el("small", null, (r.decision.accepted ? "Approved by " : "Rejected by ") + r.decision.reviewer + (r.repaired_commit ? " · checked again in the private copy" : "")));
      p.body.appendChild(el("div.row", {style: "flex-wrap:wrap"}, info, tag(STATES[r.state] || ["", r.state]), r.state === "waiting_approval" ? el("div.tools", null, el("button.quiet", {type: "button", on: decide(false)}, "Reject patch"), el("button", {type: "button", on: decide(true)}, "Approve patch")) : null));
    });
    return p;
  }
  function drawRuns(d){
    runBox.textContent = "";
    if (!d.enabled) { var off = panel("Governed runs are off"); off.body.appendChild(el("p", {style: "padding:16px;margin:0"}, "This installation cannot start runs. An operator enables them on a machine where the Matrix services run locally, by setting MATRIX_PILOT.")); runBox.appendChild(off); return; }
    var p = d.profile, a = panel("Approve one check", p.profile), msg = el("p.error", {role: "alert"});
    var go = el("button.primary", {type: "button", on: function(){ go.disabled = true; msg.textContent = ""; go.textContent = "Running…";
      api("/api/pilot/runs", {approve: true}).then(loadRuns, function(e){ if (e.stale) return; go.disabled = false; go.textContent = "Approve and run"; msg.textContent = e.message; }); }}, "Approve and run");
    a.body.appendChild(figures([["Tool", p.tool], ["Calls", String(p.limits.tool_calls)], ["AI tokens", String(p.limits.tokens)], ["Time limit", p.limits.seconds + " s"]]));
    a.body.appendChild(el("div", {style: "padding:16px;display:grid;gap:8px"}, el("p.help", {style: "margin:0"}, "You approve one call of the pinned hello tool, in a sandbox without network. MatrixLab checks the answer. Your name is recorded as the reviewer. Nothing is published or deployed."), el("div.tools", null, go), msg));
    var b = panel("Recent runs"); if (!d.runs.length) b.body.appendChild(el("p.empty", null, "No runs yet."));
    d.runs.forEach(function(r){
      var decide = function(ok){ return function(){ if (!confirm(ok ? "Accept this evidence?" : "Reject this evidence?")) return; api("/api/pilot/runs/" + encodeURIComponent(r.run_id) + "/review", {accepted: ok}).then(loadRuns, function(e){ if (!e.stale) alert(e.message); }); }; };
      var took = (r.steps || []).filter(function(s){ return s.name !== "review"; }).map(function(s){ return s.name + " " + dur(Math.round((s.ended - s.started) / 1e6)); }).join(" · ");
      var tools = r.review ? tag(r.review.accepted ? ["ok", "Accepted by " + r.review.reviewer] : ["bad", "Rejected by " + r.review.reviewer])
        : r.verdict === "pass" ? el("div.tools", null, el("button.quiet", {type: "button", on: decide(false)}, "Reject"), el("button", {type: "button", on: decide(true)}, "Accept"))
        : r.verdict && r.verdict !== "unresolved" && r.verdict !== "blocked" ? el("button.quiet", {type: "button", on: decide(false)}, "Record rejection") : null;
      b.body.appendChild(el("div.row", null, el("div", null, el("b", null, r.run_id), el("small", null, "Approved by " + r.requested_by + " · " + ago(r.created_at) + (r.settlement ? " · " + r.settlement.tool_calls + " call charged" : "")), took ? el("small", null, took) : null),
        tag(VERDICT[r.verdict] || ["", r.verdict || "Pending"]), tools));
    });
    runBox.appendChild(a); runBox.appendChild(b);
    if (d.repairs.length) runBox.appendChild(repairPanel(d.repairs));
    runBox.appendChild(el("p.help", {style: "margin:0"}, "A pass is a calibration of the pinned fixture. It does not mark any release as tested."));
  }

  // connectors
  var connBox = el("div.stack");
  function connectors(box){
    box.appendChild(connBox); if (!connBox.firstChild) connBox.appendChild(el("p.empty", null, "Checking…"));
    if (me.role !== "operator") { connBox.textContent = ""; connBox.appendChild(el("div.panel", null, el("p.empty", null, "Only the operator can manage connectors."))); return; }
    loadConn();
  }
  function loadConn(){
    return api("/api/connectors").then(drawConn, function(e){ if (!e.stale) { connBox.textContent = ""; connBox.appendChild(el("div.panel", null, el("p.empty", null, e.message))); } });
  }
  function steps(){ var o = el("ol", {style: "padding-left:20px;list-style:decimal;display:grid;gap:10px;margin-top:12px"}); Array.prototype.forEach.call(arguments, function(x){ var li = el("li"); (x.pop ? x : [x]).forEach(function(y){ li.appendChild(y.nodeType ? y : document.createTextNode(y)); }); o.appendChild(li); }); return o; }
  function copyBox(text){
    var c = el("button", {type: "button", on: function(){ navigator.clipboard.writeText(text).then(function(){ c.textContent = "Copied"; setTimeout(function(){ c.textContent = "Copy"; }, 1500); }, function(){ var k = c.closest(".code").querySelector("code"), z = getSelection(); z.selectAllChildren(k); c.textContent = document.execCommand("copy") ? "Copied" : "Press Ctrl+C"; }); }}, "Copy");
    return el("div.code", null, el("pre", null, el("code", null, text)), el("div.tools", null, c));
  }
  // Copies without showing the key. Where the browser refuses, the key appears in a box instead.
  function copyKey(text, name){
    var box = el("div", {style: "margin-top:8px"}), b = el("button.primary", {type: "button", on: function(){ navigator.clipboard.writeText(text).then(function(){ b.textContent = "Copied"; setTimeout(function(){ b.textContent = name; }, 2500); }, function(){ box.textContent = ""; box.appendChild(copyBox(text)); }); }}, name);
    box.appendChild(b); return box;
  }
  function drawConn(d){
    connBox.textContent = ""; var o = d.ollabridge, a = panel("AI models"), b = panel("Claude"), who_ = d.assistant;
    a.body.appendChild(el("div.row", null, who("OllaBridge", o.configured ? "Answers your chat. " + o.detail + "." : "Answers your chat with the models you choose."), o.configured ? tag([o.ok ? "ok" : "bad", o.ok ? "Connected" : "Problem"]) : tag(["", "Not connected"]),
      el("button", {type: "button", "aria-label": (o.configured ? "Manage" : "Connect") + " OllaBridge", on: function(){ bridgeWizard(d); }}, o.configured ? "Manage" : "Connect")));
    a.body.appendChild(el("div.row.duo", null, who("Matrix AI", o.configured ? "Answers when OllaBridge can't." : "Answers your chat."), tag(["ok", o.configured ? "Backup" : "Ready"])));
    if (who_) b.body.appendChild(el("div.row", null, who(who_.name, "The name Claude uses here. " + usedText(who_) + "."), tag(who_.status === "active" ? ["ok", "On"] : ["warn", "Off"]), el("button", {type: "button", "aria-label": "Manage " + who_.name, on: function(){ managePerson(who_, loadConn); }}, "Manage")));
    [["Claude Code on the web", "A chat at claude.ai/code."], ["Claude Code on your computer", "In PowerShell or a terminal."], ["Claude app", "Claude on the web, desktop or phone."]].forEach(function(x){
      b.body.appendChild(el("div.row", null, who(x[0], x[1]), el("span"), el("button.primary", {type: "button", "aria-label": "Connect " + x[0], on: function(){ if (who_ && who_.status !== "active") managePerson(who_, loadConn); else connectClaude(d, x[0]); }}, "Connect")));
    });
    var c = panel("Other assistants"); c.body.appendChild(el("div.row", null, who("Another assistant", "For a program that can send its own header. It gets its own name, key and permissions."), el("span"), el("button", {type: "button", on: function(){ location.hash = "access"; addPerson(); }}, "Add")));
    c.body.appendChild(el("div.row.duo", null, who("ChatGPT", "It connects only to public addresses, and this dashboard is private."), tag(["", "Not possible yet"])));
    connBox.appendChild(a); connBox.appendChild(b); connBox.appendChild(c); connBox.appendChild(el("p.help", null, "Assistants can't deploy or approve their own work. ", el("a", {href: "#access"}, "See what each role can do"), " or ", el("a", {href: "#settings"}, "all services"), "."));
  }
  function bridgeWizard(d){
    wizard("OllaBridge", [
      {title: "Get a key", draw: function(x){ x.appendChild(el("p", null, "In OllaBridge, create an API key for Matrix OS and copy it.")); x.appendChild(el("div", null, link(d.ollabridge_url, "Open OllaBridge", ".btn"))); }},
      {title: "Save it", draw: function(x){ x.appendChild(steps([link(d.settings_url, "Open this Space's settings"), " and find Variables and secrets."], "Add a secret, not a variable. If it exists already, replace it.", ["Name:", copyBox("OLLABRIDGE_API_KEY")], "Value: paste the key from OllaBridge.")); }},
      {title: "Check", draw: function(x){ x.appendChild(el("p", null, "The Space restarts by itself after you save. Then open Connectors again: OllaBridge shows “Connected”.")); }}], loadConn);
  }
  // the last step: wait until Claude has really been here
  function waitPage(say){
    return {title: "Check", draw: function(x, next){
      var since = Date.now() - 5000, state = el("div", {role: "status"}, tag(["", "Waiting for Claude…"])), look = function(){ api("/api/people").then(function(d){ var n = d.people.filter(function(p){ return p.last_used && new Date(p.last_used) >= since && p.role === "engineer"; })[0]; if (n && state.isConnected) { state.textContent = ""; state.appendChild(tag(["ok", "Connected"])); next.textContent = "Done"; clearInterval(sheetTimer); } }, function(){}); };
      next.textContent = "Finish later"; x.appendChild(el("p", null, say)); x.appendChild(copyBox("What is the status of my Matrix systems?")); x.appendChild(state); x.appendChild(el("p.help", {style: "margin:0"}, "This changes by itself as soon as Claude has reached Matrix OS.")); sheetTimer = setInterval(look, 4000);
    }};
  }
  function connectClaude(d, name){
    if (d.private_space && !d.read_token) return wizard(name, [
      {title: "Create a token", draw: function(x){ x.appendChild(steps([link(d.tokens_url, "Create a Hugging Face token"), " of the type Read."], "Copy it.")); }},
      {title: "Save it", draw: function(x){ x.appendChild(steps([link(d.settings_url || d.tokens_url, "Open this Space's settings"), " and find Variables and secrets."], ["Add a secret, not a variable, named:", copyBox("HF_READ_TOKEN")], "When the Space has restarted, come back and press Connect again.")); }}], loadConn);
    guarded("/api/connectors/access", {}).then(function(k){
      if (!k.matrix || (d.private_space && !k.hugging_face)) { sheet(name, "", loadConn).appendChild(el("p", {role: "alert"}, !k.matrix ? "MATRIX_BRAIN_IDENTITIES has no usable key for claude-code. Use only letters, digits, - and _." : "HF_READ_TOKEN doesn't look like a Hugging Face token. It starts with hf_.")); return; }
      var host = d.address.replace(/^https?:\/\//, "").replace(/\/mcp$/, ""), windows = true;
      var command = function(){ return "claude mcp add --scope user --transport http matrix-os " + d.address + (d.private_space ? ' --header "Authorization: Bearer ' + k.hugging_face + '"' : "") + ' --header "X-Matrix-Token: ' + k.matrix + '"'; };
      if (name === "Claude Code on the web") wizard(name, [
        {title: "Ask Claude", draw: function(x){ x.appendChild(el("p", null, "Write this in your Claude Code chat. A secure form opens there.")); x.appendChild(copyBox("Connect to Matrix OS")); }},
        {title: "Paste the key", draw: function(x){ x.appendChild(el("p", null, "Copy the key and paste it into that form. Don't paste it into the chat.")); x.appendChild(copyKey(k.matrix, "Copy key"));
          x.appendChild(el("details", null, el("summary", null, "If the form asks for more"), el("dl.facts", {style: "padding:12px 0"}, el("dt", null, "Host"), el("dd", null, host), el("dt", null, "Header"), el("dd", null, "X-Matrix-Token")),
            d.private_space ? el("div", null, el("p.help", {style: "margin:0"}, "A chat that was never connected before also needs your Hugging Face token, in the header Authorization."), copyKey(k.hugging_face, "Copy Hugging Face token")) : null)); }},
        waitPage("When you have saved the form, ask Claude:")], loadConn);
      else if (name === "Claude app") wizard(name, [
        {title: "Add a connector", draw: function(x){ x.appendChild(el("p", null, "In Claude, open Settings, then Connectors, and add a custom connector with this address:")); x.appendChild(copyBox(d.address)); }}].concat(d.private_space ? [
        {title: "Sign-in", draw: function(x){ x.appendChild(el("p", null, "For sign-in, choose API key and paste this:")); x.appendChild(copyKey(k.hugging_face, "Copy Hugging Face token")); }}] : [], [
        {title: "Matrix key", draw: function(x){ x.appendChild(el("p", null, "Add an extra header with this name:")); x.appendChild(copyBox("X-Matrix-Token")); x.appendChild(el("p", null, "And this value:")); x.appendChild(copyKey(k.matrix, "Copy key")); }},
        waitPage("Save the connector, start a chat and ask:")]), loadConn);
      else wizard(name, [
        {title: "Your computer", draw: function(x){ var g = el("div", {role: "radiogroup", "aria-label": "Your computer", style: "display:grid;gap:10px"}); [["Windows", "You will use PowerShell.", true], ["Mac or Linux", "You will use the Terminal app.", false]].forEach(function(v){ var i = el("input", {type: "radio", name: "pc"}); i.checked = windows === v[2]; i.addEventListener("change", function(){ windows = v[2]; }); g.appendChild(el("label.pick", null, i, el("span", null, el("b", null, v[0]), el("small", null, v[1])))); }); x.appendChild(g); }},
        {title: "Install Claude Code", next: "It is installed", draw: function(x){ x.appendChild(steps(windows ? "Open the Start menu, type PowerShell and open it. Don't use PuTTY: that runs on your server." : "Open the Terminal app.", ["Paste this, press Enter and wait until it finishes:", copyBox(windows ? d.install.windows : d.install.other)])); x.appendChild(el("p.help", {style: "margin:0"}, "Do you have it already? Then go on.")); }},
        {title: "Connect it", draw: function(x){ x.appendChild(steps(windows ? "Close PowerShell and open it again. Otherwise it says that “claude” is not recognized." : "Close the Terminal window and open a new one.", ["Copy the command, paste it there and press Enter. You do this only once.", copyKey(command(), "Copy command")])); x.appendChild(el("p.help", {style: "margin:0"}, "The command contains your keys. Don't share it.")); }},
        waitPage("Type claude and press Enter. Then ask:")], loadConn);
    }, function(e){ if (!e.stale && e.message) { sheet(name, "", null).appendChild(el("p", {role: "alert"}, e.message)); } });
  }

  // settings: every service, with a link to the place where it is managed
  var setBox = el("div.stack"), setData = null;
  function settings(box){
    box.appendChild(setBox);
    if (me.role !== "operator") { setBox.textContent = ""; setBox.appendChild(el("div.panel", null, el("p.empty", null, "Only the operator can see the settings."))); return; }
    if (!setBox.firstChild) setBox.appendChild(el("p.empty", null, "Checking…"));
    var no = function(e){ if (!e.stale) { setBox.textContent = ""; setBox.appendChild(el("div.panel", null, el("p.empty", null, e.message))); } };
    api("/api/settings").then(function(d){ return (me.terminal ? api("/api/terminal/servers") : Promise.resolve({servers: []})).then(function(s){ drawSettings(d, s.servers); }, function(e){ if (!e.stale) drawSettings(d, null); }); }, no);
  }
  function drawSettings(d, mine){
    var at = setBox.contains(document.activeElement) ? document.activeElement.getAttribute("aria-label") : null;
    setData = [d, mine]; setBox.textContent = "";
    if (me.terminal) {
      var v = panel("Your servers");
      if (!mine || !mine.length) v.body.appendChild(el("p.empty", null, mine ? "No servers yet. Add one in Terminal." : "The saved servers can't be read right now."));
      (mine || []).forEach(function(s){ v.body.appendChild(el("div.row", null, el("div", null, el("b", null, s.name), el("small", null, s.username + "@" + s.host + (s.port === 22 ? "" : ":" + s.port))), el("a.btn", {href: "#terminal", "aria-label": "Open " + s.name + " in Terminal"}, "Terminal"))); });
      setBox.appendChild(v);
    }
    d.groups.forEach(function(g){
      var p = panel(g.name);
      g.items.forEach(function(x){
        var live = x.system && (items("services") || []).filter(function(s){ return s.id === x.system; })[0], state = x.state || (live ? (live.state === "unknown" ? ["", live.detail] : STATE[live.state]) : null);
        var open = link(x.url, "Open", ".btn"); open.setAttribute("aria-label", "Open " + x.name);
        p.body.appendChild(el("div.row.svc", null, el("div", null, el("b", null, x.name), el("small", null, x.about), x.detail ? el("small", null, x.detail) : null, x.settings.length ? el("small", null, "Set by " + x.settings.join(", ")) : null), state ? tag(state) : el("span"), open));
      });
      setBox.appendChild(p);
    });
    setBox.appendChild(el("p.help", null, "Each link opens the service, where you sign in with your own account. Keys are kept in ", link(d.settings_url, "this Space's settings"), " and are never shown here."));
    if (at) Array.prototype.forEach.call(setBox.querySelectorAll("a[aria-label]"), function(a){ if (a.getAttribute("aria-label") === at) a.focus({preventScroll: true}); });
  }
  // chat
  var chatBox = el("div.chat"), chats = null, chatId = "", draft = "", chatSeq = 0, asking = false;
  function chat(box){
    box.appendChild(chatBox); if (!chatBox.firstChild) buildChat();
    if (draft) { $("ask").value = draft; draft = ""; grow(); } $("ask").focus();
  }
  function buildChat(){
    var past = el("section.panel.past", null, el("header", null, el("h2", null, "History"), el("button", {type: "button", id: "newchat", style: "min-height:36px", on: function(){ openChat(""); }}, "New chat")), el("div", {id: "past"}));
    var ask = el("textarea", {id: "ask", maxlength: 3000, rows: 1, "aria-label": "Message", placeholder: "Ask about your servers, MatrixHub or anything else"});
    var f = el("form", {id: "askform"}, el("div.send", null, ask, el("button.primary", {type: "submit", id: "send"}, "Send")), el("div", {style: "display:flex;flex-wrap:wrap;gap:4px 18px;align-items:center"}, el("label.tools", {id: "useknow", hidden: !me.knowledge, style: "font-weight:500;cursor:pointer;margin:0"}, el("input", {type: "checkbox", id: "know", checked: me.knowledge, style: "width:18px;height:18px;min-height:0"}), "Use my knowledge"), el("p.help", {style: "margin:0"}, "It can be wrong and can't run anything itself. " + (me.chats_recorded ? "Chats are saved in Langfuse. " : "") + "Don't paste passwords or keys.")));
    chatBox.appendChild(past); chatBox.appendChild(el("section.panel.talk", null, el("div.log", {id: "log", "aria-live": "polite"}), f));
    ask.addEventListener("input", grow);
    ask.addEventListener("keydown", function(e){ if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); f.requestSubmit(); } });
    f.addEventListener("submit", function(e){ e.preventDefault(); sendChat(); });
    welcome(); loadChats();
  }
  function grow(){ var a = $("ask"); a.style.height = "46px"; a.style.height = Math.min(180, a.scrollHeight + 2) + "px"; }
  function welcome(){ $("log").textContent = ""; var ideas = el("div.ideas");
    ["Is everything working?", "How do I see free disk space?", "How do I install Matrix CLI?", "How do I read the Hub's latest logs?"].forEach(function(q){ ideas.appendChild(el("button", {type: "button", on: function(){ $("ask").value = q; sendChat(); }}, q)); });
    $("log").appendChild(el("div.hello", null, el("b", null, "How can I help?"), ideas)); }
  function loadChats(){ api("/api/chat").then(function(d){ chats = d.chats; drawChats(); }, function(e){ if (!e.stale) { $("past").textContent = ""; $("past").appendChild(el("p.empty", null, e.message)); } }); }
  function drawChats(){
    var p = $("past"); p.textContent = ""; if (!chats.length) p.appendChild(el("p.empty", null, "No chats yet."));
    chats.forEach(function(c){ p.appendChild(el("button.item", {type: "button", "aria-current": c.id === chatId, on: function(){ openChat(c.id); }}, c.title, el("small", null, ago(c.updated_at)))); });
  }
  function openChat(id){
    if (asking) return; chatId = id; var mine = ++chatSeq; if (chats) drawChats(); welcome(); $("ask").focus(); if (!id) return;
    $("log").textContent = ""; $("log").appendChild(el("p.empty", null, "Loading…"));
    api("/api/chat/" + id).then(function(d){
      if (mine !== chatSeq) return; $("log").textContent = "";
      $("log").appendChild(el("div.tools", {style: "justify-content:flex-end"}, el("button.quiet.danger", {type: "button", on: function(){ if (confirm("Delete this chat for good?")) api("/api/chat/" + id + "/remove", {}).then(function(){ openChat(""); loadChats(); }, function(e){ if (!e.stale) alert(e.message); }); }}, "Delete chat")));
      return Promise.all(d.messages.map(function(m){ return say(m.role, m.content); })).then(function(){ $("log").scrollTop = $("log").scrollHeight; });
    }).catch(function(e){ if (!e.stale && mine === chatSeq) { $("log").textContent = ""; $("log").appendChild(el("p.empty", null, e.message)); } });
  }
  function say(role, content){
    var m = el("div.msg." + (role === "user" ? "user" : "ai")), log = $("log"); log.appendChild(m); m.textContent = content;
    if (role === "user") { log.scrollTop = log.scrollHeight; return Promise.resolve(m); }
    return Promise.all([need("marked.umd.js"), need("purify.min.js")]).then(function(){
      var clean = DOMPurify.sanitize(marked.parse(content), {RETURN_DOM_FRAGMENT: true, ALLOWED_ATTR: ["href", "start"], ALLOWED_TAGS: ["p", "br", "strong", "em", "del", "a", "ul", "ol", "li", "code", "pre", "blockquote", "h1", "h2", "h3", "h4", "hr", "table", "thead", "tbody", "tr", "th", "td"]});
      Array.prototype.forEach.call(clean.querySelectorAll("a"), function(a){ if (a.protocol !== "https:") a.removeAttribute("href"); a.target = "_blank"; a.rel = "noopener noreferrer"; });
      Array.prototype.forEach.call(clean.querySelectorAll("pre"), function(pre){
        var code = pre.textContent.trim(), box = el("div.code" + (/\n/.test(code) ? "" : ".one")), bar = el("div.tools"), copy = el("button", {type: "button", on: function(){ navigator.clipboard.writeText(code).then(function(){ copy.textContent = "Copied"; setTimeout(function(){ copy.textContent = "Copy"; }, 1500); }, function(){ copy.textContent = "Select and copy"; }); }}, "Copy");
        pre.parentNode.replaceChild(box, pre); box.appendChild(pre); bar.appendChild(copy);
        // one line only, and never with Enter: the operator reads it and runs it
        if (me.terminal && !/[\x00-\x1f\x7f]/.test(code)) bar.appendChild(el("button", {type: "button", on: function(){ var x = live && live.id ? live : last && last.id ? last : tabs.filter(function(t){ return t.id; })[0]; if (!x) { alert("Connect to a server in Terminal first."); return; } live = x; type(x, code); location.hash = "terminal"; }}, "Put in terminal"));
        box.appendChild(bar);
      });
      Array.prototype.forEach.call(clean.querySelectorAll("p"), function(p){ if (/^(Sources|Found in your knowledge): /.test(p.textContent) && p.querySelector("a")) p.className = "sources"; });
      m.textContent = ""; m.appendChild(clean); return m;
    }, function(){ return m; });
  }
  function sendChat(){
    var a = $("ask"), text = a.value.trim(); if (!text || asking) return; asking = true; $("send").disabled = true;
    if (!chatId) $("log").textContent = "";
    var asked; say("user", text).then(function(m){ asked = m; }); var wait_ = el("div.dots", {role: "status", "aria-label": "Thinking"}, el("i"), el("i"), el("i")); $("log").appendChild(wait_); a.value = ""; grow(); $("log").scrollTop = $("log").scrollHeight;
    var over = function(){ asking = false; $("send").disabled = false; wait_.remove(); };
    api("/api/chat", {chat: chatId, message: text, knowledge: $("know").checked}).then(function(d){ over(); chatId = d.chat; loadChats(); return say("assistant", d.answer).then(function(m){
        var c = el("button.quiet", {type: "button", on: function(){ navigator.clipboard.writeText(d.answer).then(function(){ c.textContent = "Copied"; setTimeout(function(){ c.textContent = "Copy answer"; }, 1500); }, function(){ c.textContent = "Select and copy"; }); }}, "Copy answer");
        m.appendChild(el("div.foot", null, c, el("span", null, d.by)));
        var log = $("log"); log.scrollTop = Math.min(log.scrollHeight, log.scrollTop + asked.getBoundingClientRect().top - log.getBoundingClientRect().top - 12);   // read from the start
      }); },
      function(e){ asking = false; if (e.stale) return; over(); if (asked) asked.remove(); if (!a.value) { a.value = text; grow(); } $("log").appendChild(el("p.error", {role: "alert"}, e.message + " Your message is still in the box.")); });
  }

  function badge(id, n){ $(id).hidden = !n; $(id).textContent = n; }
  function draw(){
    if (!me) return;
    var typing = document.activeElement && document.activeElement.closest && document.activeElement.closest("#detail form");
    Array.prototype.forEach.call(document.querySelectorAll("nav a"), function(a){ if (a.hash === "#" + view) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current"); });
    $("layout").textContent = data.classic ? "Command center" : "Classic overview";
    badge("n-decisions", reviewTasks().length);
    badge("n-systems", (items("services") || []).concat(items("workflows") || []).filter(function(s){ return s.state === "down"; }).length);
    badge("n-tasks", openTasks().filter(function(t){ return taskInfo(t.status)[0] === "bad"; }).length);
    $("title").textContent = VIEWS[view]; $("sub").textContent = SUBS[view] || ""; $("sub").hidden = !SUBS[view];
    $("new").hidden = me.role !== "operator" || (view !== "tasks" && view !== "overview");
    $("refresh").hidden = view === "chat" || view === "terminal" || view === "knowledge" || view === "runs" || view === "connectors" || view === "access" || view === "settings";
    if (typing && view === "tasks") return;   // a refresh must not take the form away
    var box = $("view"), live = {chat: chatBox, terminal: termBox, knowledge: knowBox, connectors: connBox, settings: setBox, runs: runBox, access: accessBox}[view];
    if (view === "settings" && live.parentNode === box && setData) drawSettings(setData[0], setData[1]);   // the live states arrive later
    if (live && live.parentNode === box) return;   // never take away a running terminal or a message being written
    box.textContent = "";
    ({overview: overview, decisions: decisions, agents: agents, repositories: repositories, systems: systems, tasks: tasks, activity: activity, access: access, chat: chat, terminal: terminal, knowledge: knowledge, runs: runs, connectors: connectors, settings: settings})[view](box);
  }
  function route(){ var h = location.hash.slice(1); view = Object.hasOwn(VIEWS, h) ? h : location.pathname === "/monitor" ? "activity" : "overview"; if (me) { drawer(false); form = null; draw(); if (view !== "chat" && view !== "terminal") $("title").focus({preventScroll: true});   // those two focus their own input
      scrollTo(0, 0); } }
  addEventListener("hashchange", route);

  var passwords = $("auth").dataset.password === "true";
  var secureLogin = location.protocol === "https:" || ["localhost", "127.0.0.1"].includes(location.hostname);
  function clearSecrets(){
    ["togglePassword", "toggleToken"].forEach(function(id){
      var button = $(id), field = $(button.getAttribute("aria-controls"));
      field.value = ""; field.type = "password"; button.setAttribute("aria-pressed", "false");
    });
  }
  function loginMode(usePassword){
    clearSecrets();
    if (!usePassword) $("email").value = "";
    $("msg").textContent = "";
    $("passwordMode").setAttribute("aria-pressed", String(usePassword));
    $("keyMode").setAttribute("aria-pressed", String(!usePassword));
    $("email").disabled = $("password").disabled = $("passwordFields").hidden = !usePassword;
    $("token").disabled = $("keyFields").hidden = usePassword;
    $(usePassword ? "email" : "token").focus();
  }
  function loginBusy(pending){
    $("passwordMode").disabled = pending || !secureLogin;
    $("keyMode").disabled = $("loginButton").disabled = pending;
    $("loginButton").firstChild.nodeValue = pending ? "Signing in…" : "Sign in";
  }
  $("passwordMode").addEventListener("click", function(){ loginMode(true); });
  $("keyMode").addEventListener("click", function(){ loginMode(false); });
  ["togglePassword", "toggleToken"].forEach(function(id){
    var button = $(id), field = $(button.getAttribute("aria-controls"));
    button.addEventListener("click", function(){
      var show = field.type === "password";
      field.type = show ? "text" : "password"; button.setAttribute("aria-pressed", String(show));
    });
  });
  function signOut(text){
    live = last = null; tabs.slice().forEach(function(t){ stopTerminal(t); });
    if (session) closeRequest("/api/logout");
    token = session = ""; interacted = false; gen++; if (ctl) ctl.abort(); ctl = new AbortController(); clearInterval(timer);
    clearSecrets(); loginBusy(false);
    adding = target = null; home.textContent = draft = ""; asking = false; chatSeq++;
    keys = {}; servers = lab = setData = null; clearTimeout(knowTimer); know = null; termBox.textContent = accessBox.textContent = chatBox.textContent = knowBox.textContent = connBox.textContent = setBox.textContent = ""; chatId = ""; chats = null; clearTimeout(accTimer); grants = asked = null; accBox.textContent = ""; $("grantform").reset(); ["srv", "conn", "grant", "confirm", "sheet"].forEach(function(d){ if ($(d).open) $(d).close(); }); $("signin").reset(); $("addserver").reset();
    drawer(false); taskPages = 1; filter = "open"; detailSeq++;
    $("me").textContent = $("role").textContent = "";
    me = null; data = {}; fail = {}; busy = {}; picked = detail = form = null; if ($("dlg").open) $("dlg").close();
    $("create").reset(); $("view").textContent = detailBox.textContent = ""; $("app").hidden = true; $("gate").hidden = false; $("msg").textContent = text || "";
    if (text) $($("passwordFields").hidden ? "token" : "email").focus();
  }
  async function enter(attempt){
    var s = await api("/api/session");
    if (attempt !== gen) return false;
    $("auth").reset(); clearSecrets();
    me = s; $("me").textContent = s.name; $("role").textContent = s.role.charAt(0).toUpperCase() + s.role.slice(1);
    $("nav-terminal").hidden = !s.terminal; $("nav-settings").hidden = $("nav-connectors").hidden = $("nav-knowledge").hidden = $("nav-runs").hidden = s.role !== "operator"; $("sport").defaultValue = s.ssh_port || 22; $("porthelp").hidden = !s.ssh_port || s.ssh_port === 22; $("gate").hidden = true; $("app").hidden = false; route(); refresh(); watchAccess();
    timer = setInterval(function(){ if (!document.hidden) refresh(); }, 60000);
    reopening = 0;   // the guard below only stops a loop of failed attempts
    return true;
  }
  // Open the page again without asking, when this browser is remembered. The cookie is exchanged
  // for a login here; no script can read it.
  var reopening = 0;
  async function reopen(){
    if (!secureLogin || me || Date.now() - reopening < 5000) return;
    reopening = Date.now(); var attempt = gen; loginBusy(true); $("loginButton").firstChild.nodeValue = "Opening…";
    try {
      var r = await fetch("/api/device/open", {method: "POST", headers: {"Content-Type": "application/json"}, body: "{}", cache: "no-store", redirect: "error"}), d = r.ok ? await r.json() : {};
      if (attempt !== gen) return;
      if (d.session) { session = d.session; $("msg").textContent = ""; await enter(attempt); }
    } catch (e) { if (attempt === gen && !e.stale) { session = ""; } } finally { if (attempt === gen) loginBusy(false); }
  }
  $("auth").addEventListener("submit", async function(ev){
    ev.preventDefault(); var keep = $("keep").checked;
    if ($("loginButton").disabled || me) return;
    var usePassword = !$("passwordFields").hidden;
    var request = usePassword ? {email: $("email").value.trim(), password: $("password").value} : null;
    var key = usePassword ? "" : $("token").value.trim();
    signOut("");
    if (usePassword && (!passwords || !secureLogin)) { $("msg").textContent = "Password sign-in requires HTTPS."; return; }
    if (!usePassword && !key) { $("msg").textContent = "Paste your access key first."; return; }
    loginBusy(true);
    var attempt = gen;
    try {
      if (usePassword) {
        var result = await api("/api/login", request);
        if (attempt !== gen) return;
        if (typeof result.session !== "string" || !result.session) throw new Error("Unable to start a session.");
        session = result.session;
      } else token = key;
      if (!await enter(attempt)) return;
      api("/api/device/remember", {keep: keep}).catch(function(){});
    } catch (e) {
      if (attempt === gen && !e.stale) signOut(e.message);
    } finally { if (attempt === gen) loginBusy(false); }
  });
  function forget(everywhere){
    var h = everywhere ? authHeaders() : {}; h["Content-Type"] = "application/json";
    return fetch("/api/device/forget", {method: "POST", headers: h, body: JSON.stringify({everywhere: everywhere}), keepalive: true, redirect: "error"});
  }
  $("out").addEventListener("click", function(){ forget(false).catch(function(){}); signOut("You are signed out."); });
  addEventListener("pagehide", function(){ signOut(""); $("auth").reset(); });
  addEventListener("pageshow", function(e){ if (e.persisted) { reopening = 0; reopen(); } });
  document.addEventListener("visibilitychange", function(){
    if (!document.hidden && me && session) api("/api/session").catch(function(){});
  });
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
    api("/v1/tasks", prepared(b)).then(function(){ $("save").disabled = false; $("dlg").close(); $("create").reset(); newFor = ""; filter = "open"; pick(b.id); location.hash = "tasks"; refresh(true); },
      function(e){ if (e.stale) return; $("save").disabled = false; $("cmsg").textContent = e.message; });
  });
  ctl = new AbortController(); route();
  $("keyIntro").hidden = passwords;
  $("methods").hidden = $("loginTitle").hidden = $("gateWave").hidden = !passwords;
  loginMode(passwords && secureLogin);
  if (passwords && !secureLogin) {
    $("passwordMode").disabled = true;
    $("msg").textContent = "Password sign-in requires HTTPS.";
  }
  reopen();
})();
</script>
</body>
</html>
"""
