"""The single self-contained page of `rb ui`. Data comes in as JSON; no external scripts or images."""

import json

from rb.theme import FONT_LINK


def render_page(data: dict) -> str:
    blob = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    return PAGE.replace("{{FONTS}}", FONT_LINK).replace("{{DATA}}", blob)


PAGE = r"""<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="color-scheme" content="dark light">
<meta name="referrer" content="no-referrer">
<title>Research Boost</title>
{{FONTS}}
<style>
:root{--aurora:radial-gradient(900px 500px at 12% -8%,rgba(91,140,255,.30),transparent 60%),radial-gradient(800px 480px at 92% 4%,rgba(168,85,247,.24),transparent 60%),radial-gradient(900px 600px at 60% 108%,rgba(45,212,191,.14),transparent 60%);--bg:#0a0c1c;--surface:#141830;--surface-2:#1c2142;--surface-3:#2a3160;--ink:#f5f5f7;--muted:#a1a1a6;--dim:#8e8e93;--line:rgba(255,255,255,.12);--line-2:rgba(255,255,255,.08);--line-strong:rgba(255,255,255,.22);--field:rgba(255,255,255,.07);
--thumb:#4a5390;--accent:#5b8cff;--accent-2:#8aabff;--hard:#0a84ff;--ok:#30d158;--warn:#ff9f0a;--bad:#ff453a;
--c-critical:#e11942;--c-debt:#f5851a;--c-minor:#1a5cf0;--shadow:0 1px 2px rgba(0,0,0,.4),0 24px 48px -24px rgba(0,0,0,.7);
--ease:cubic-bezier(.16,1,.3,1);--ease-io:cubic-bezier(.65,0,.35,1);
--f-head:-apple-system,BlinkMacSystemFont,"SF Pro Display","Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;
--f-body:-apple-system,BlinkMacSystemFont,"SF Pro Text","Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;
--f-mono:ui-monospace,"SF Mono",Menlo,Consolas,monospace;
--pad:24px}
@media(prefers-color-scheme:light){:root{--aurora:radial-gradient(900px 500px at 10% -10%,rgba(0,113,227,.12),transparent 60%),radial-gradient(800px 480px at 95% 0%,rgba(175,82,222,.10),transparent 60%);--bg:#f5f5f7;--surface:#fff;--surface-2:#f5f5f7;--surface-3:#e8e8ed;--ink:#1d1d1f;--muted:#6e6e73;--dim:#86868b;--line:rgba(0,0,0,.1);--line-2:rgba(0,0,0,.06);--line-strong:rgba(0,0,0,.2);--field:rgba(0,0,0,.045);
--thumb:#fff;--accent:#0071e3;--accent-2:#0077ed;--hard:#0071e3;--ok:#1d8a3e;--warn:#b25000;--bad:#d70015;--shadow:0 1px 2px rgba(0,0,0,.06),0 24px 48px -24px rgba(0,0,0,.22)}}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;min-height:100vh;background-color:var(--bg);background-image:var(--aurora,none);background-attachment:fixed;color:var(--ink);font:400 14px/1.5 var(--f-body);-webkit-font-smoothing:antialiased;overflow-x:hidden}
button,input,select,textarea{font:inherit;color:inherit}
button{cursor:pointer}
:focus-visible{outline:2px solid var(--hard);outline-offset:2px}
[hidden]{display:none!important}

/* background: static blue to orange wash */
.bg{display:none}

/* layout */
.app{position:relative;z-index:1;min-height:100vh;display:flex;flex-direction:column;align-items:center;justify-content:center;padding:24px var(--pad)}
.view{width:100%;max-width:760px;opacity:0;transform:translateY(10px);transition:opacity .5s var(--ease),transform .7s var(--ease)}
.view.on{opacity:1;transform:none}
.view.wide{max-width:720px}
.card{position:relative;background:var(--surface);border:1px solid var(--line-2);border-radius:24px;padding:22px 28px 26px;box-shadow:var(--shadow)}
.hd{display:flex;align-items:center;justify-content:space-between;gap:12px;margin:0 0 4px}
.brand{font:700 20px/1.3 var(--f-head);letter-spacing:-.02em}
.eyebrow{display:flex;align-items:center;gap:8px;margin:0;font:500 13px/1.4 var(--f-body);color:var(--muted)}
.live{width:7px;height:7px;border-radius:50%;background:var(--ok);flex:none}
.lbl{font:500 14px/1.4 var(--f-body);color:var(--muted)}

/* rows */
.row{position:relative;display:grid;grid-template-columns:150px minmax(0,1fr);gap:8px 14px;align-items:center;padding:14px 0;border-top:1px solid var(--line-2)}
.row>.lbl{align-self:center;white-space:nowrap}
.ctl{min-width:0}

/* row 1: link or files */
.zone{display:flex;flex-wrap:wrap;align-items:center;gap:6px 10px;min-height:50px;padding:4px 10px 4px 16px;border-radius:14px;border:1px solid transparent;background:var(--field);transition:border-color .25s,box-shadow .25s,background-color .25s}
.zone:focus-within{border-style:solid;border-color:var(--hard);box-shadow:0 0 0 3px rgba(124,150,255,.14)}
.zone.over{border-style:solid;border-color:var(--hard);background-color:rgba(124,150,255,.08)}
.zone.bad{border-style:solid;border-color:var(--bad)}
.zone input{flex:1 1 220px;min-width:0;height:38px;padding:0;border:0;background:none;outline:none;font-size:16px}
.zone input::placeholder{color:var(--dim)}
.pick{flex:none;border:0;background:none;padding:2px 0;color:var(--accent);font-size:14px;font-weight:500;white-space:nowrap}
.pick:hover{color:var(--accent-2)}
.kind{flex:none;font:500 13px/1.4 var(--f-body);color:var(--muted);white-space:nowrap}
.thumbs{display:flex;gap:6px;flex:1 1 120px;min-width:0;overflow-x:auto;padding:3px 0;scrollbar-width:none}
.thumbs::-webkit-scrollbar{display:none}
.th{position:relative;flex:none;animation:pop .35s var(--ease) both}
.th img{display:block;width:30px;height:40px;object-fit:cover;object-position:top;border-radius:6px;border:1px solid var(--line);background:var(--surface-2)}
.th .x{position:absolute;right:-1px;top:-1px;width:16px;height:16px;padding:0;border-radius:50%;border:0;background:var(--surface-3);color:var(--ink);display:grid;place-items:center}
.th .x:hover{background:var(--bad)}
@keyframes pop{from{opacity:0;transform:scale(.9)}to{opacity:1;transform:none}}
.goal{display:block;margin-top:6px;min-height:34px;padding:5px 12px}
.q{flex:none;width:24px;height:24px;border-radius:50%;border:0;background:var(--surface-3);display:grid;place-items:center;color:var(--muted);font:600 12px/1 var(--f-body);cursor:pointer}
.q:hover,.q:focus-visible{color:var(--ink)}
.qw{position:relative;flex:none;display:inline-flex}
.q{padding:0;background:none}
.q[aria-expanded=true]{color:#fff;background:var(--accent)}
.qp{position:absolute;right:0;top:30px;z-index:20;width:300px;padding:14px 16px;border-radius:14px;border:1px solid var(--line);background:var(--surface);color:var(--ink);font-size:13px;line-height:1.45;box-shadow:0 8px 24px rgba(0,0,0,.4)}
.qp[hidden]{display:none}
.chip{display:inline-flex;align-items:center;gap:8px;padding:8px 8px 8px 14px;border-radius:999px;background:var(--surface-3);font-size:14px;max-width:100%}.chip span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.chip .x{border:0;background:var(--field);color:var(--ink);width:22px;height:22px;border-radius:50%;cursor:pointer;font-size:15px;line-height:1}
.qp ul{margin:0;padding-left:18px}.qp li{margin:0 0 6px}.qp li:last-child{margin:0}
.in{width:100%;min-height:46px;padding:8px 14px;border-radius:12px;border:1px solid transparent;background:var(--field);font-size:16px;transition:border-color .25s,box-shadow .25s}
.in::placeholder{color:var(--dim)}
.in:focus{outline:none;border-color:var(--hard);box-shadow:0 0 0 3px rgba(124,150,255,.14)}
.in.bad{border-color:var(--bad)}
.note{margin:6px 0 0;font-size:12.5px;color:var(--muted)}
.note:empty{display:none}
.note.err{color:var(--bad)}

/* row 2: CLI */
.seg{display:inline-flex;max-width:100%;padding:3px;border-radius:12px;background:var(--field)}
.cli[hidden]{display:none}
.cli{display:inline-flex;align-items:center;gap:7px;border:0;background:none;padding:7px 16px;border-radius:9px;color:var(--muted);font-weight:500;font-size:15px;line-height:1.3;white-space:nowrap;transition:color .25s,background-color .25s}
.cli:hover{color:var(--ink)}
.cli[aria-checked=true]{background:var(--thumb);color:var(--ink);box-shadow:0 1px 3px rgba(0,0,0,.25),0 3px 8px rgba(0,0,0,.12)}
.cli .dot{width:7px;height:7px;border-radius:50%;flex:none}
.cli .dot{background:var(--ok)}
.one{display:inline-flex;align-items:center;gap:8px;font-size:15px;font-weight:500}
.one .dot{width:7px;height:7px;border-radius:50%;background:var(--ok);flex:none}
.one small{color:var(--muted);font-size:12.5px;font-weight:400}
.one.wait .dot{background:var(--dim);box-shadow:none;animation:blink 1.2s ease-in-out infinite}
.hints{margin:4px 0 0;padding:0;list-style:none;font-size:13px;color:var(--warn)}
.hints:empty{display:none}
@keyframes blink{50%{opacity:.25}}

/* row 3: thorough */
.tg{display:flex;align-items:center;gap:12px;width:100%;padding:0;border:0;background:none;text-align:left}
.sw{position:relative;flex:none;width:46px;height:28px;border-radius:999px;background:var(--surface-3);border:0;transition:background-color .3s,border-color .3s}
.sw i{position:absolute;left:2px;top:2px;width:24px;height:24px;border-radius:50%;background:#fff;box-shadow:0 2px 5px rgba(0,0,0,.3);transition:transform .35s var(--ease),background-color .3s}
.tg[aria-checked=true] .sw{background:var(--ok)}
.tg[aria-checked=true] .sw i{transform:translateX(18px)}
.tg .td{flex:1 1 auto;min-width:0;color:var(--muted);font-size:14px;line-height:1.4}
.tgl{display:flex;align-items:center;gap:12px}
.est{flex:none;font:500 13px/1.4 var(--f-body);color:var(--ink);white-space:nowrap}
.est:empty{display:none}

/* launch */
.go{display:flex;align-items:center;justify-content:center;gap:10px;width:100%;min-height:54px;margin-top:16px;border:0;border-radius:16px;
background:var(--accent);color:#fff;font:600 17px/1 var(--f-head);letter-spacing:-.01em;transition:transform .35s var(--ease),filter .25s}
.go svg{transition:transform .35s var(--ease)}
.go:hover:not(:disabled){filter:brightness(1.08)}
.go:hover:not(:disabled) svg{transform:translateX(3px)}
.go:active:not(:disabled){transform:scale(.99)}
.go:disabled{cursor:not-allowed;background:var(--surface-3);color:var(--dim)}
.why{min-height:19px;margin:10px 0 0;color:var(--muted);font-size:13.5px;text-align:center}
.why.err{color:var(--bad)}
.why:empty{display:none}



/* run view */
.run{display:grid;grid-template-columns:auto minmax(0,1fr);gap:22px;align-items:center}
.phone-wrap{--fh:300px;position:relative;display:flex;justify-content:center;align-items:center;height:var(--fh);min-width:120px}
.frame{position:relative;max-height:100%;max-width:100%;border-radius:14px;overflow:hidden;background:var(--surface);
box-shadow:0 0 0 1px rgba(255,255,255,.09),0 30px 60px -24px rgba(0,0,0,.9);transition:opacity .4s var(--ease),transform .6s var(--ease)}
.frame.off{opacity:0;transform:scale(.97)}
.frame img{display:block;height:var(--fh);max-width:220px;width:auto;object-fit:contain}
.frame.cut{background:none;box-shadow:none;border-radius:0;overflow:visible}
.frame.cut img{filter:drop-shadow(0 24px 36px rgba(0,0,0,.65))}
.scanbox{position:absolute;inset:0;overflow:hidden;pointer-events:none;-webkit-mask-size:100% 100%;mask-size:100% 100%}
.frame.empty{width:140px;height:var(--fh);display:block}
.frame.empty img{display:none}
.scan{position:absolute;left:0;right:0;top:0;height:28%;background:linear-gradient(180deg,rgba(124,150,255,0),rgba(124,150,255,.16) 70%,rgba(124,150,255,.5));border-bottom:1px solid rgba(124,150,255,.8);animation:scan 2.8s var(--ease-io) infinite}
@keyframes scan{from{transform:translateY(-100%)}to{transform:translateY(360%)}}
.ph{position:absolute;inset:0;display:grid;place-items:center;text-align:center;padding:12px;color:var(--muted);font:500 13px/1.5 var(--f-body)}
.stage-t{display:flex;align-items:center;gap:8px;margin:10px 0 0;font-size:13px;color:var(--muted)}
.stage-t .pp{display:inline-flex;gap:3px;flex:none}
.stage-t .pp i{width:14px;height:4px;border-radius:999px;background:var(--surface-3)}
.stage-t .pp i.on{background:var(--accent)}
.stage-t .pp i.done{background:var(--ok)}
.big{font:700 30px/1.15 var(--f-head);letter-spacing:-.025em;margin:8px 0 0;font-variant-numeric:tabular-nums}
.big .sm{display:block;font:500 12px/1.4 var(--f-body);color:var(--muted);letter-spacing:0;margin-bottom:2px}
.pass{display:inline-flex;align-items:center;gap:8px;margin-top:10px;padding:3px 10px;border-radius:999px;background:color-mix(in srgb,var(--accent) 12%,transparent);color:var(--accent);font:600 12.5px/1.5 var(--f-body)}
.pass i{display:inline-flex;gap:4px}
.pass i s{width:6px;height:6px;border-radius:50%;background:color-mix(in srgb,var(--accent) 30%,transparent);text-decoration:none}
.pass i s.on{background:var(--accent)}
.bar{position:relative;height:8px;border-radius:999px;background:var(--surface-3);overflow:hidden;margin-top:16px}
.bar i{position:absolute;inset:0;transform-origin:left;transform:scaleX(0);background:var(--accent);border-radius:inherit;transition:transform 1.2s var(--ease)}
.bar i::after{content:"";position:absolute;inset:0;background:linear-gradient(90deg,transparent,rgba(255,255,255,.22),transparent);animation:shine 2.2s linear infinite;transform:translateX(-100%)}
@keyframes shine{to{transform:translateX(100%)}}
.times{display:flex;gap:24px;margin-top:12px}
.times div{display:grid;gap:1px}
.times b{font:600 16px/1.3 var(--f-head);font-variant-numeric:tabular-nums}
.acts{display:flex;flex-wrap:wrap;gap:8px;margin-top:16px}
.btn{display:inline-flex;align-items:center;justify-content:center;gap:8px;min-height:40px;padding:0 16px;border-radius:11px;border:0;background:var(--surface-3);font:600 15px/1 var(--f-head);text-decoration:none;color:var(--ink);transition:transform .3s var(--ease),border-color .25s}
.btn:hover{filter:brightness(1.1)}
.btn.primary{border:0;background:var(--accent);color:#fff}
.btn.stop:hover{color:var(--bad)}
.btn:disabled{opacity:.5;cursor:default;transform:none}
.small{margin:12px 0 0;color:var(--dim);font-size:12.5px}

/* result */
.meta{display:flex;flex-wrap:wrap;gap:4px 14px;margin-top:6px;font:400 13px/1.6 var(--f-body);color:var(--muted)}
.meta i{font-style:normal;color:var(--ink)}
.gauges{display:grid;grid-template-columns:repeat(4,1fr);gap:1px;margin-top:14px;border-radius:16px;overflow:hidden;border:0;background:var(--line-2)}
.g{background:var(--surface);padding:10px 12px;display:grid;gap:2px}
.g b{font:700 30px/1.1 var(--f-head);letter-spacing:-.02em;font-variant-numeric:tabular-nums;color:var(--c,var(--ink))}
.g span{display:flex;align-items:center;gap:6px;font-size:12px;color:var(--muted)}
.g span::before{content:"";width:7px;height:7px;border-radius:2px;background:var(--c,transparent);flex:none}
.g.total span::before{display:none}
.g.critical{--c:var(--c-critical)}.g.debt{--c:var(--c-debt)}.g.minor{--c:var(--hard)}
.g.minor span::before{background:var(--c-minor)}
.mix{display:flex;height:6px;border-radius:999px;overflow:hidden;margin-top:10px;background:var(--surface-3);gap:2px}
.mix i{display:block;height:100%;transform-origin:left;transform:scaleX(0);transition:transform 1.2s var(--ease)}
.mix.on i{transform:none}
.mix .critical{background:var(--c-critical)}.mix .debt{background:var(--c-debt)}.mix .minor{background:var(--c-minor)}
.warnline{margin:10px 0 0;color:var(--warn);font-size:13px}
.errcard{border-color:color-mix(in srgb,var(--bad) 40%,transparent)}
.errcard.calm{border-color:var(--line-2)}
.errcard p{margin:6px 0 0;font-size:14px;max-width:36em}
.errcard .big{color:var(--ink)}
.errcard:not(.calm) .eyebrow{color:var(--bad)}

/* narrow screens */
@media(max-width:560px){
 :root{--pad:12px}
 .app{justify-content:flex-start;padding-top:14px}
 .card{padding:14px 14px 16px}
 .row{grid-template-columns:1fr;gap:6px;padding:9px 0}
 .zone input{font-size:13.5px}
 .est{position:absolute;right:0;top:9px}
 .run{grid-template-columns:1fr;gap:14px}
 .phone-wrap{--fh:220px}
 .gauges{grid-template-columns:1fr 1fr}
 .btn{flex:1 1 auto}
}
@media(prefers-reduced-motion:reduce){*,*::before,*::after{animation:none!important;transition:none!important}.view{opacity:1;transform:none}}
</style>
</head>
<body>
<div class="bg" aria-hidden="true"></div>
<main class="app" id="app">

<!-- setup -->
<section class="view" id="v-setup" aria-label="Настройка проверки">
 <div class="card" id="card">
  <div class="hd"><span class="brand">Research Boost</span><p class="eyebrow"><span class="live" aria-hidden="true"></span>на этом компьютере</p></div>

  <div class="row" id="r1">
   <label class="lbl" for="link">Что проверяем</label>
   <div class="ctl">
    <div class="zone" id="zone">
     <input id="link" type="text" inputmode="url" autocomplete="off" spellcheck="false" placeholder="Ссылка на Figma или файл HTML, PNG, JPEG">
     <div class="thumbs" id="thumbs" hidden></div>
     <span class="kind" id="kind"></span>
     <button type="button" class="pick" id="pick">выбрать файлы</button>
     <span class="qw"><button type="button" class="q" id="q" aria-label="Подсказка" aria-expanded="false" aria-controls="qp">?</button><div class="qp" id="qp" role="note" hidden><ul><li>Прототип Figma: ссылка вида figma.com/proto/…</li><li>HTML прототип: только файлом .html, один самодостаточный файл (стили и картинки внутри)</li><li>Ссылка на Figma должна открываться без входа в аккаунт</li><li>Скриншоты: PNG или JPEG, до 12 штук</li></ul></div></span>
     <input type="file" id="file" accept="image/png,image/jpeg,.html,.htm,text/html" multiple hidden>
    </div>
    <p class="note" id="zone-note" role="status" aria-live="polite"></p>
    <input class="in goal" id="goal" type="text" autocomplete="off" maxlength="300" aria-label="Цель" placeholder="Цель, например: записаться к врачу" hidden>
   </div>
  </div>

  <div class="row" id="r2">
   <span class="lbl" id="cli-l">Какая CLI</span>
   <div class="ctl" id="cli">
    <span class="one wait" id="cli-wait"><span class="dot" aria-hidden="true"></span>Ищем CLI</span>
    <span class="one" id="cli-one" hidden><span class="dot" aria-hidden="true"></span><span id="cli-one-n">Claude</span><small>определена автоматически</small></span>
    <div class="seg" id="cli-seg" role="radiogroup" aria-labelledby="cli-l" hidden>
     <button type="button" class="cli" role="radio" data-model="claude" aria-checked="true"><span class="dot" aria-hidden="true"></span>Claude</button>
     <button type="button" class="cli" role="radio" data-model="codex" aria-checked="false"><span class="dot" aria-hidden="true"></span>Codex</button>
     <button type="button" class="cli" role="radio" data-model="agy" aria-checked="false" hidden><span class="dot" aria-hidden="true"></span>Antigravity</button>
     <button type="button" class="cli" role="radio" data-model="api" aria-checked="false" hidden><span class="dot" aria-hidden="true"></span>API</button>
    </div>
    <ul class="hints" id="cli-hints"></ul>
   </div>
  </div>

  <div class="row" id="r3">
   <span class="lbl" id="tg-t">Дотошная проверка</span>
   <div class="ctl tgl"><button type="button" class="tg" id="thorough" role="switch" aria-checked="false" aria-labelledby="tg-t" aria-describedby="tg-d"
     title="Каждый экран проверяется 3 раза, в отчет идут находки большинства проходов. По нашим замерам 97% находок по правилу совпадают между запусками.">
    <span class="sw" aria-hidden="true"><i></i></span>
    <span class="td" id="tg-d">3 прохода: стабильнее, но втрое дольше и дороже по подписке</span>
   </button><span class="est" id="est"></span></div>
  </div>

  <button class="go" id="go" type="button" disabled>Запустить проверку
   <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12h14M13 6l6 6-6 6"/></svg></button>
  <p class="why" id="why" role="status" aria-live="polite"></p>
 </div>

</section>

<!-- running -->
<section class="view wide" id="v-run" hidden aria-label="Идет проверка">
 <div class="card run">
  <div class="phone-wrap">
   <div class="frame empty" id="frame">
    <img id="shot" alt="">
    <div class="ph" id="ph">Готовим экраны</div>
    <div class="scanbox" id="scanbox" aria-hidden="true"><div class="scan"></div></div>
   </div>
  </div>
  <div>
   <p class="eyebrow"><span class="live" aria-hidden="true"></span><span id="r-eyebrow">Идет проверка</span></p>
   <p class="stage-t" id="r-stage" hidden><span class="pp" aria-hidden="true"><i id="pp1"></i><i id="pp2"></i></span><span id="r-stage-t"></span></p>
   <p class="big" id="r-big" aria-live="polite">Готовим экраны</p>
   <div class="pass" id="r-pass" hidden><span id="r-pass-t">проход 1 из 3</span><i id="r-dots"></i></div>
   <div class="bar" role="progressbar" aria-label="Ход проверки" aria-valuemin="0" aria-valuemax="100" id="r-barw"><i id="r-bar"></i></div>
   <div class="times">
    <div><span class="lbl">Прошло</span><b id="r-el">0:00</b></div>
    <div><span class="lbl">Осталось</span><b id="r-left">около 1 мин</b></div>
   </div>
   <div class="acts"><button type="button" class="btn stop" id="stop">
    <svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><rect x="6" y="6" width="12" height="12" rx="2.5"/></svg>Остановить</button></div>
   <p class="small">Окно можно свернуть. Не закрывайте терминал с rb ui.</p>
  </div>
 </div>
</section>

<!-- finished -->
<section class="view wide" id="v-done" hidden aria-label="Итог проверки">
 <div class="card">
  <p class="eyebrow" id="d-eyebrow">Проверка завершена</p>
  <p class="big" id="d-big">Найдено 0 проблем</p>
  <div class="meta" id="d-meta"></div>
  <div class="gauges">
   <div class="g total"><b id="c-total">0</b><span>всего</span></div>
   <div class="g critical"><b id="c-critical">0</b><span>критичные</span></div>
   <div class="g debt"><b id="c-debt">0</b><span>UX-долг</span></div>
   <div class="g minor"><b id="c-minor">0</b><span>незначительные</span></div>
  </div>
  <div class="mix" id="mix" aria-hidden="true"><i class="critical"></i><i class="debt"></i><i class="minor"></i></div>
  <p class="warnline" id="d-warn" hidden></p>
  <div class="acts">
   <a class="btn primary" id="open" href="report" target="_blank" rel="noopener noreferrer"><span id="open-t">Открыть отчет</span>
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M7 17 17 7M8 7h9v9"/></svg></a>
   <button type="button" class="btn" data-again>Проверить еще</button>
  </div>
  <p class="small" id="d-note">Отчет сохранен в папке runs.</p>
 </div>
</section>

<!-- error -->
<section class="view" id="v-err" hidden aria-label="Ошибка">
 <div class="card errcard" id="e-card">
  <p class="eyebrow">Проверка</p>
  <p class="big" id="e-title">Не получилось</p>
  <p id="e-msg"></p>
  <div class="acts"><button type="button" class="btn primary" id="e-back" data-again>Вернуться к настройкам</button>
  <a class="btn" id="e-open" href="report" target="_blank" rel="noopener noreferrer" hidden>Открыть отчет</a>
  <a class="btn" id="e-walk" href="walk" target="_blank" rel="noopener noreferrer" hidden>Открыть прохождение</a></div>
 </div>
</section>

</main>

<script id="data" type="application/json">{{DATA}}</script>
<script>
(function(){
"use strict";
var D=JSON.parse(document.getElementById("data").textContent);
var $=function(id){return document.getElementById(id)};
var S={html:null,files:[],model:"claude",modelPicked:false,thorough:false,status:null,busy:false,kind:"audit"};
var MAXF=D.max_files,MAXB=D.max_file_mb*1024*1024,SEC=D.seconds_per_screen,P3=D.thorough_passes,SSTEP=D.seconds_per_step,STEPS=D.steps.default;
var DEFAULT_PERSONA="Обычный человек, впервые открывает этот сервис с телефона и хочет быстро решить свою задачу без лишних шагов.";
(function(){var b=$("q"),p=$("qp");
function set(o){p.hidden=!o;b.setAttribute("aria-expanded",o?"true":"false")}
b.addEventListener("click",function(e){e.stopPropagation();set(p.hidden)});
document.addEventListener("click",function(e){if(!p.contains(e.target))set(false)});
document.addEventListener("keydown",function(e){if(e.key==="Escape")set(false)})})();
function link(){return $("link").value.trim()}
function source(){return S.html?"proto":S.files.length?"screens":link()?"proto":"none"}

function plural(n,a,b,c){var m=Math.abs(n)%100,k=m%10;if(m>10&&m<20)return c;if(k>1&&k<5)return b;if(k===1)return a;return c}
function minutes(sec){var m=Math.max(1,Math.round(sec/60));return m+" "+plural(m,"минуты","минут","минут")}
function clock(s){s=Math.max(0,Math.floor(s));var m=Math.floor(s/60),r=s%60;return m+":"+(r<10?"0":"")+r}
function api(path,opts){return fetch(path,Object.assign({credentials:"same-origin",cache:"no-store"},opts||{})).then(function(r){
  return r.json().catch(function(){return {}}).then(function(j){if(!r.ok)throw new Error(j.error||"Что-то пошло не так. Попробуйте еще раз.");return j})})}
function post(path,body){return api(path,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body||{})})}

/* views */
var current=null;
function show(id){
  ["v-setup","v-run","v-done","v-err"].forEach(function(v){var el=$(v);if(v===id)return;el.classList.remove("on");el.hidden=true});
  var el=$(id);el.hidden=false;void el.offsetWidth;el.classList.add("on");current=id;window.scrollTo(0,0);
}

/* row 1: files */
function magic(file){return file.slice(0,8).arrayBuffer().then(function(b){var a=new Uint8Array(b);
  if(a.length>=8&&a[0]===0x89&&a[1]===0x50&&a[2]===0x4E&&a[3]===0x47&&a[4]===0x0D&&a[5]===0x0A&&a[6]===0x1A&&a[7]===0x0A)return "png";
  if(a.length>=3&&a[0]===0xFF&&a[1]===0xD8&&a[2]===0xFF)return "jpg";return null})}
function addFiles(list){
  var arr=[].slice.call(list||[]),notes=[];if(!arr.length)return;
  var hf=arr.filter(function(f){return /\.html?$/i.test(f.name)})[0];
  if(hf){
    if(hf.size>MAXB)notes.push("«"+hf.name+"» больше "+D.max_file_mb+" МБ, пропущен");
    else{S.files.forEach(function(it){URL.revokeObjectURL(it.url)});S.files=[];S.html=hf;$("link").value=""}
    var n0=$("zone-note");n0.textContent=notes.join(". ");n0.classList.toggle("err",notes.length>0);renderThumbs();update();return;
  }
  Promise.all(arr.map(function(f){return magic(f).then(function(k){return {f:f,k:k}})})).then(function(res){
    res.forEach(function(r){
      if(!r.k){notes.push("«"+r.f.name+"» не PNG, не JPEG и не HTML, пропущен");return}
      if(r.f.size>MAXB){notes.push("«"+r.f.name+"» больше "+D.max_file_mb+" МБ, пропущен");return}
      if(S.files.length>=MAXF){notes.push("Не больше "+MAXF+" файлов");return}
      S.html=null;S.files.push({file:r.f,url:URL.createObjectURL(r.f)});
    });
    if(S.files.length)$("link").value="";
    var n=$("zone-note");n.textContent=notes.filter(function(v,i,a){return a.indexOf(v)===i}).join(". ");n.classList.toggle("err",notes.length>0);
    renderThumbs();update();
  });
}
function renderThumbs(){
  var st=$("thumbs");st.innerHTML="";
  if(S.html){
    var c=document.createElement("div");c.className="chip";
    var nm=document.createElement("span");nm.textContent="HTML: "+S.html.name;
    var cx=document.createElement("button");cx.type="button";cx.className="x";cx.setAttribute("aria-label","Убрать HTML файл");cx.textContent="×";
    cx.addEventListener("click",function(){S.html=null;renderThumbs();update();$("link").focus()});
    c.appendChild(nm);c.appendChild(cx);st.appendChild(c);st.hidden=false;$("link").hidden=true;$("pick").textContent="заменить";return;
  }
  S.files.forEach(function(it,i){
    var d=document.createElement("div");d.className="th";
    var im=document.createElement("img");im.src=it.url;im.alt="Скриншот "+(i+1);
    var x=document.createElement("button");x.type="button";x.className="x";x.setAttribute("aria-label","Убрать скриншот "+(i+1));
    x.innerHTML='<svg width="8" height="8" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="4" stroke-linecap="round"><path d="M6 6l12 12M18 6 6 18"/></svg>';
    x.addEventListener("click",function(){URL.revokeObjectURL(it.url);S.files.splice(i,1);renderThumbs();update();if(!S.files.length)$("link").focus()});
    d.appendChild(im);d.appendChild(x);st.appendChild(d);
  });
  var has=S.files.length>0;st.hidden=!has;$("link").hidden=has;
  $("pick").textContent=has?"добавить":"выбрать файлы";
}
var zone=$("zone");
$("pick").addEventListener("click",function(){$("file").click()});
$("file").addEventListener("change",function(e){addFiles(e.target.files);e.target.value=""});
["dragenter","dragover"].forEach(function(ev){zone.addEventListener(ev,function(e){e.preventDefault();zone.classList.add("over")})});
["dragleave","drop"].forEach(function(ev){zone.addEventListener(ev,function(e){e.preventDefault();zone.classList.remove("over")})});
zone.addEventListener("drop",function(e){e.stopPropagation();if(e.dataTransfer)addFiles(e.dataTransfer.files)});
window.addEventListener("dragover",function(e){e.preventDefault()});
window.addEventListener("drop",function(e){e.preventDefault();if(current==="v-setup"&&e.dataTransfer)addFiles(e.dataTransfer.files)});
$("link").addEventListener("input",update);
$("goal").addEventListener("input",update);

/* link checks */
function urlProblem(){
  var v=link();if(!v)return "";
  if(v.length>D.max_url||/[\u0000- \u007f\\]/.test(v))return "Ссылка выглядит неверно";
  try{var u=new URL(v)}catch(e){return "Ссылка должна начинаться с https:// или http://"}
  if(u.protocol!=="https:"&&u.protocol!=="http:")return "Ссылка должна начинаться с https:// или http://";
  if(u.username||u.password)return "Уберите из ссылки логин и пароль";
  if(!u.hostname)return "Ссылка выглядит неверно";
  if(u.hostname!=="figma.com"&&!/\.figma\.com$/.test(u.hostname))return "Ссылка только на Figma. HTML прототип загрузите файлом";
  return "";
}
/* row 2: CLI, detected on load and when the window gets focus again */
var clis=[].slice.call(document.querySelectorAll(".cli"));
var NAME={claude:"Claude",codex:"Codex",agy:"Antigravity",api:"API"};
function ready(){return S.status?["claude","codex","agy","api"].filter(function(m){return S.status[m]&&S.status[m].ok}):[]}
function pickModel(m){S.model=m;clis.forEach(function(x){x.setAttribute("aria-checked",x.dataset.model===m)});update()}
clis.forEach(function(c){c.addEventListener("click",function(){S.modelPicked=true;pickModel(c.dataset.model)})});
function renderStatus(){
  var ok=ready();
  $("cli-wait").hidden=!!S.status;$("cli-one").hidden=ok.length!==1;$("cli-seg").hidden=ok.length<2;
  if(ok.length===1)$("cli-one-n").textContent=NAME[ok[0]];
  if(ok.length&&ok.indexOf(S.model)<0)S.model=ok[0];
  if(ok.length>=2&&!S.modelPicked)S.model=ok[0];
  clis.forEach(function(x){x.hidden=ok.indexOf(x.dataset.model)<0});
  clis.forEach(function(x){x.setAttribute("aria-checked",x.dataset.model===S.model)});
  var ul=$("cli-hints");ul.innerHTML="";
  if(!S.status)return;
  ["claude","codex"].forEach(function(m){var st=S.status[m];if(!st||st.ok)return;
    var h=st.hint||"не готова",li=document.createElement("li");
    li.textContent=h.indexOf(NAME[m])===0?h:NAME[m]+": "+h.charAt(0).toLowerCase()+h.slice(1);ul.appendChild(li)});
}
var asking=false;
function refreshStatus(force){
  if(asking)return;asking=true;
  (force?post("api/status"):api("api/status")).then(function(j){S.status=j.models}).catch(function(){
    if(!S.status)S.status={claude:{ok:true,hint:""},codex:{ok:true,hint:""}}}).then(function(){asking=false;renderStatus();update()});
}
window.addEventListener("focus",function(){if(current==="v-setup")refreshStatus(true)});

/* row 3: thorough */
var tg=$("thorough");
tg.addEventListener("click",function(){S.thorough=!S.thorough;tg.setAttribute("aria-checked",S.thorough);update()});

/* state of the form */
function screens(){var src=source();return src==="screens"?S.files.length:src==="proto"?STEPS:0}
function problem(){
  var src=source();
  if(src==="none")return "Вставьте ссылку на Figma или добавьте файлы";
  if(src==="proto"){var up=urlProblem();if(up)return up;
    var g=$("goal").value.trim();if(!g)return "Напишите цель";
    if(g.length>D.max_goal)return "Цель длиннее "+D.max_goal+" знаков"}
  if(!S.status)return "Ищем CLI";
  if(!ready().length)return "Нет готовой CLI, подсказка выше";
  return "";
}
function nScreens(n){return n+" "+plural(n,"экран","экрана","экранов")}
function update(){
  var src=source(),n=screens(),passes=S.thorough?P3:1,proto=src==="proto",total=n*passes*SEC+(proto?n*SSTEP:0);
  $("est").textContent=n?(proto?"до ":"около ")+minutes(total):"";
  $("est").title=n?(proto?"Прохождение до "+n+" шагов, примерно "+SSTEP+" секунд на шаг, затем проверка экранов. ":"")+nScreens(n)+" × "+passes+", примерно "+SEC+" секунд на проход. Это оценка.":"";
  $("kind").textContent=src==="screens"?S.files.length+" из "+MAXF:S.html?"HTML файл":proto?"прототип":"";
  $("goal").hidden=!proto;
  var up=proto?urlProblem():"";$("zone").classList.toggle("bad",!!up);
  var p=problem();$("go").disabled=!!p||S.busy;var w=$("why");w.textContent=p;w.classList.toggle("err",!!up&&p===up);
}

/* start */
$("go").addEventListener("click",function(){
  if(problem()||S.busy)return;S.busy=true;$("go").disabled=true;
  var src=source(),base={model:S.model,cli_model:"",thorough:S.thorough},req;
  if(src==="screens"){var fd=new FormData();Object.keys(base).forEach(function(k){fd.append(k,String(base[k]))});fd.append("source","screens");
    S.files.forEach(function(it){fd.append("files",it.file,"screen")});req=api("api/start",{method:"POST",body:fd})}
  else if(S.html){var hd=new FormData();Object.keys(base).forEach(function(k){hd.append(k,String(base[k]))});
    hd.append("source","proto");hd.append("persona",DEFAULT_PERSONA);hd.append("goal",$("goal").value.trim());hd.append("max_steps",String(STEPS));
    hd.append("files",S.html,"prototype.html");req=api("api/start",{method:"POST",body:hd})}
  else req=post("api/start",Object.assign(base,{source:"proto",url:link(),persona:DEFAULT_PERSONA,goal:$("goal").value.trim(),max_steps:STEPS}));
  req.then(function(st){S.busy=false;startRun(st)}).catch(function(e){S.busy=false;update();var w=$("why");w.textContent=e.message;w.classList.add("err")});
});

/* phone cutout: screenshots of a phone come on a black canvas; make the black around it transparent
   and crop to the phone. Returns {uri} or null, then the picture is shown as is. */
function cutout(img){
  var nw=img.naturalWidth,nh=img.naturalHeight;
  if(!nw||!nh||nw*nh>6e6)return null;
  var c=document.createElement("canvas");c.width=nw;c.height=nh;
  var ctx=c.getContext("2d"),px;
  try{ctx.drawImage(img,0,0);px=ctx.getImageData(0,0,nw,nh)}catch(e){return null}
  var d=px.data,seen=new Uint8Array(nw*nh),stack=[],removed=0;
  function dark(i){var o=i*4;return d[o+3]<20||(d[o]<=16&&d[o+1]<=16&&d[o+2]<=16)}
  function push(i){if(!seen[i]&&dark(i)){seen[i]=1;stack.push(i)}}
  for(var x=0;x<nw;x++){push(x);push((nh-1)*nw+x)}
  for(var y=0;y<nh;y++){push(y*nw);push(y*nw+nw-1)}
  while(stack.length){var i=stack.pop(),ix=i%nw;d[i*4+3]=0;removed++;
    if(ix>0)push(i-1);if(ix<nw-1)push(i+1);if(i>=nw)push(i-nw);if(i<nw*(nh-1))push(i+nw)}
  if(removed<nw*nh*0.05)return null;
  var x0=nw,y0=nh,x1=-1,y1=-1;
  for(var j=0;j<nw*nh;j++){if(seen[j])continue;var jx=j%nw,jy=(j-jx)/nw;
    if(jx<x0)x0=jx;if(jx>x1)x1=jx;if(jy<y0)y0=jy;if(jy>y1)y1=jy;
    var o=j*4,m=Math.max(d[o],d[o+1],d[o+2]);
    if(m<64&&((jx>0&&seen[j-1])||(jx<nw-1&&seen[j+1])||(j>=nw&&seen[j-nw])||(j<nw*(nh-1)&&seen[j+nw])))d[o+3]=Math.min(d[o+3],m*4)}
  if(x1<x0||y1<y0)return null;
  ctx.putImageData(px,0,0);
  var out=document.createElement("canvas");out.width=x1-x0+1;out.height=y1-y0+1;
  out.getContext("2d").drawImage(c,x0,y0,out.width,out.height,0,0,out.width,out.height);
  try{return {uri:out.toDataURL("image/png")}}catch(e){return null}
}

/* running */
var poll=null,tick=null,last=null,lastAt=0,shownKey="",loadingKey="";
function startRun(st){
  shownKey=loadingKey="";S.kind=st.kind||"audit";$("shot").removeAttribute("src");$("frame").className="frame empty";
  $("scanbox").style.webkitMaskImage=$("scanbox").style.maskImage="";
  $("ph").hidden=false;$("ph").textContent=S.kind==="proto"?"Открываем прототип":"Готовим экраны";
  $("stop").disabled=false;$("r-eyebrow").textContent="Идет проверка";
  show("v-run");apply(st);
  clearInterval(poll);clearInterval(tick);
  poll=setInterval(function(){api("api/state").then(apply).catch(function(){})},800);
  tick=setInterval(renderTime,250);
}
function renderTime(){if(!last)return;var el=last.elapsed+(last.phase==="running"?(Date.now()-lastAt)/1000:0);$("r-el").textContent=clock(el)}
function setBar(frac){$("r-bar").style.transform="scaleX("+frac.toFixed(4)+")";$("r-barw").setAttribute("aria-valuenow",Math.round(frac*100))}
function showShot(key,alt){
  if(key===shownKey||key===loadingKey)return;loadingKey=key;var fr=$("frame"),im=$("shot");
  var pre=new Image();pre.onerror=function(){loadingKey=""};pre.onload=function(){shownKey=key;loadingKey="";
    var cut=cutout(pre),src=cut?cut.uri:pre.src;
    var swap=function(){im.src=src;im.alt=alt;fr.classList.remove("empty");fr.classList.toggle("cut",!!cut);
      var sb=$("scanbox");sb.style.webkitMaskImage=sb.style.maskImage=cut?"url("+cut.uri+")":"";
      $("ph").hidden=true;void fr.offsetWidth;fr.classList.remove("off")};
    if(fr.classList.contains("empty"))swap();else{fr.classList.add("off");setTimeout(swap,420)}};
  pre.src="api/screen?k="+encodeURIComponent(key)+"&t="+Date.now();
}
function apply(st){
  last=st;lastAt=Date.now();
  if(st.phase==="idle")return;
  if(st.kind)S.kind=st.kind;
  if(st.phase!=="running"){finish(st);return}
  var proto=st.kind==="proto",passes=st.passes||1;
  $("r-stage").hidden=!proto;
  if(proto){$("r-stage-t").textContent=st.stage===1?"Шаг 1 из 2. Модель проходит прототип":"Шаг 2 из 2. Проверка экранов";
    $("pp1").className=st.stage===1?"on":"done";$("pp2").className=st.stage===2?"on":""}
  if(proto&&st.stage===1){
    var k=st.step,N=st.max_steps||1;
    $("r-pass").hidden=true;
    if(k>0){$("r-big").innerHTML="";var sm=document.createElement("span");sm.className="sm";sm.textContent="Шаг пользователя";
      $("r-big").appendChild(sm);$("r-big").appendChild(document.createTextNode(k+" из "+N))}
    else $("r-big").textContent="Открываем прототип";
    setBar(k>0?Math.min(1,(k-.5)/N):.02);
    var left1=Math.max(0,(N-Math.max(k,1)+1)*SSTEP-(k>0?0:st.elapsed))+N*passes*SEC;
    $("r-left").textContent="до "+Math.max(1,Math.round(left1/60))+" мин";
    if(st.has_screen)showShot("w"+k,"Шаг "+k);
  }else{
    var total=st.total||1,s=st.screen,p=st.pass;
    if(s>0)$("r-big").textContent="Экран "+s+" из "+total;
    else $("r-big").textContent="Готовим экраны";
    var pw=$("r-pass");pw.hidden=!(passes>1&&s>0);
    if(passes>1&&s>0){$("r-pass-t").textContent="проход "+p+" из "+passes;var dots=$("r-dots");
      if(dots.children.length!==passes){dots.innerHTML="";for(var i=0;i<passes;i++)dots.appendChild(document.createElement("s"))}
      [].forEach.call(dots.children,function(d,i){d.classList.toggle("on",i<p)})}
    var done=s>0?((s-1)*passes+(p-1)):0,all=total*passes,frac=Math.min(1,(done+.35)/all);
    setBar(s<1?.02:frac);
    var per=done>0?st.elapsed/done:SEC,left=Math.max(0,(all-done)*(done>0&&!proto?per:SEC)-(done>0||proto?0:st.elapsed));
    $("r-left").textContent=left<60?"меньше минуты":"около "+Math.round(left/60)+" мин";
    if(st.has_screen)showShot("s"+s,"Экран "+s);
  }
  if(st.stopping){$("stop").disabled=true;$("r-eyebrow").textContent="Останавливаем"}
  renderTime();
}
$("stop").addEventListener("click",function(){$("stop").disabled=true;$("r-eyebrow").textContent="Останавливаем";
  post("api/stop").then(apply).catch(function(){})});

/* finished */
function count(id,to){var el=$(id),t0=performance.now(),dur=matchMedia("(prefers-reduced-motion: reduce)").matches?0:700;
  function step(t){var k=dur?Math.min(1,(t-t0)/dur):1;k=1-Math.pow(1-k,3);el.textContent=Math.round(to*k);if(k<1)requestAnimationFrame(step)}requestAnimationFrame(step)}
function finish(st){
  clearInterval(poll);clearInterval(tick);poll=tick=null;
  var r=st.result,proto=st.kind==="proto";
  $("e-walk").hidden=!(st.has_walk&&!st.has_report);$("e-card").classList.toggle("calm",st.phase==="stopped");
  var walkFirst=st.phase==="stopped"&&st.has_walk&&!r;$("e-walk").classList.toggle("primary",walkFirst);$("e-back").classList.toggle("primary",!walkFirst);
  if(walkFirst)$("e-back").parentNode.appendChild($("e-back"));else $("e-back").parentNode.insertBefore($("e-back"),$("e-back").parentNode.firstChild);
  if(st.phase==="error"){$("e-title").textContent="Не получилось";$("e-msg").textContent=st.message||"Проверка не удалась. Попробуйте еще раз.";
    $("e-open").hidden=!st.has_report;show("v-err");return}
  if(!r){
    if(proto&&st.has_walk){$("e-title").textContent="Прохождение остановлено";
      $("e-msg").textContent="Модель успела сделать "+st.walk_steps+" "+plural(st.walk_steps,"шаг","шага","шагов")+". Проверку экранов не запускали. Прохождение сохранено, его можно открыть."}
    else{$("e-title").textContent="Проверка остановлена";$("e-msg").textContent="Вы остановили проверку до первого результата. Отчета нет, можно начать заново."}
    $("e-open").hidden=true;show("v-err");return}
  var stopped=st.phase==="stopped"||r.stop_reason==="interrupted";
  $("d-eyebrow").textContent=stopped?"Проверка остановлена, отчет по готовым экранам":"Проверка завершена";
  $("d-big").textContent=r.total?"Найдено "+r.total+" "+plural(r.total,"проблема","проблемы","проблем"):"Проблем не найдено";
  var meta=$("d-meta");meta.innerHTML="";
  var items=[];if(proto)items.push([st.walk_steps+" "+plural(st.walk_steps,"шаг","шага","шагов")+" пользователя",""]);
  items.push([nScreens(r.screens),""],[r.repeat>1?"дотошная проверка":"обычная проверка",""],["время ",clock(st.elapsed)]);
  items.forEach(function(p){var s=document.createElement("span");s.textContent=p[0];if(p[1]){var i=document.createElement("i");i.textContent=p[1];s.appendChild(i)}meta.appendChild(s)});
  show("v-done");
  count("c-total",r.total);count("c-critical",r.critical);count("c-debt",r.debt);count("c-minor",r.minor);
  var mix=$("mix"),is=mix.children;mix.classList.remove("on");mix.hidden=!r.total;
  [r.critical,r.debt,r.minor].forEach(function(v,i){is[i].style.flex=String(v||0);is[i].style.display=v?"block":"none"});
  setTimeout(function(){mix.classList.add("on")},60);
  var w=$("d-warn");w.hidden=!r.errors;w.textContent=r.errors?(nScreens(r.errors)+" не удалось проверить. Они отмечены в отчете."):"";
  $("open").hidden=!st.has_report;$("open-t").textContent="Открыть отчет";
  $("d-note").textContent="Отчет сохранен в папке runs.";
}
document.querySelectorAll("[data-again]").forEach(function(b){b.addEventListener("click",function(){show("v-setup");update()})});

/* boot */
$("goal").maxLength=D.max_goal;
update();refreshStatus(false);
api("api/state").then(function(st){if(st.phase==="running"){startRun(st)}else{show("v-setup")}}).catch(function(){show("v-setup")});
window.__rb=S;
})();
</script>
</body>
</html>
"""
