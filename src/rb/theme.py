"""Shared dark theme for all HTML reports: tokens, fonts, grid background, cards, badges."""

FONT_LINK = (
    '<link rel="preconnect" href="https://fonts.googleapis.com">'
    '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
    '<link href="https://fonts.googleapis.com/css2?family=Geologica:wght@500;700'
    "&family=Golos+Text:wght@400;600&family=JetBrains+Mono:wght@400;600&display=swap"
    '" rel="stylesheet">'
)

CSS = """
:root{--bg:#070B13;--surface:#0E1522;--surface-2:#131C2C;--ink:#E7ECF4;--muted:#8E9AAD;--line:#202B3D;
--accent:#FF6A3D;--hard:#7C96FF;--ok:#3FCB98;--warn:#E0A84A;--bad:#F0736D;--grid:rgba(142,154,173,.07);
--r:14px;--r-s:8px;--ease:cubic-bezier(.2,.8,.2,1);
--f-head:Geologica,"Segoe UI",system-ui,sans-serif;--f-body:"Golos Text",-apple-system,"Segoe UI",Helvetica,Arial,sans-serif;
--f-mono:"JetBrains Mono",ui-monospace,Menlo,Consolas,monospace}
*{box-sizing:border-box}
body{margin:0;padding:40px 16px;background:var(--bg);color:var(--ink);font:400 14.5px/1.6 var(--f-body);
background-image:linear-gradient(var(--grid) 1px,transparent 1px),linear-gradient(90deg,var(--grid) 1px,transparent 1px);
background-size:32px 32px}
.wrap{max-width:1080px;margin:0 auto;display:grid;gap:16px}
h1{font:700 27px/1.2 var(--f-head);margin:0;text-wrap:balance}
h2{font:500 19px/1.3 var(--f-head);margin:0;text-wrap:balance}
@media(min-width:720px){h1{font-size:44px}}
.sub,.num,.cnt,.mono,code,.rcount,.mark{font-family:var(--f-mono)}
.sub{color:var(--muted);font-size:11.5px;letter-spacing:.08em;text-transform:uppercase;word-break:break-all}
.num,.cnt,.mono{color:var(--muted);font-size:11.5px;letter-spacing:.08em;text-transform:uppercase}
.rel{color:var(--muted);font-size:11.5px}
.card{background:var(--surface);border:1px solid var(--line);border-radius:var(--r);padding:20px;min-width:0}
.card.err{border-color:var(--bad)}
.meta{display:grid;gap:4px}
.meta b{color:var(--muted);font:400 11.5px var(--f-mono);letter-spacing:.08em;text-transform:uppercase;margin-right:6px}
.summary{font:500 16px/1.4 var(--f-head)}
.head{display:flex;gap:12px;align-items:center;flex-wrap:wrap;margin-bottom:8px}
code{background:var(--surface-2);border:1px solid var(--line);border-radius:var(--r-s);padding:2px 8px;font-size:11.5px;color:var(--ink);overflow-wrap:anywhere}
.badge{border:1px solid currentColor;border-radius:999px;padding:1px 10px;font:600 11.5px/1.6 var(--f-mono);letter-spacing:.08em;text-transform:uppercase;color:var(--c,var(--muted))}
.good{--c:var(--ok)}.warn{--c:var(--warn)}.info{--c:var(--hard)}
.mark{margin-left:auto;font-weight:600;font-size:14.5px}
.m-ok{color:var(--ok)}.m-nr{color:var(--muted)}.m-err{color:var(--bad)}
.errtext{color:var(--bad);margin:6px 0}
.final{margin-top:12px;font:500 19px/1.3 var(--f-head)}
img{max-width:min(100%,360px);border-radius:var(--r-s);border:1px solid var(--line);margin-top:12px;display:block}
:focus-visible{outline:2px solid var(--hard);outline-offset:2px}
@keyframes rise{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:none}}
.card,h1,.sub{animation:rise 320ms var(--ease) both}
@media(prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}
"""
