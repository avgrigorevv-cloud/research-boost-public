"""Shared dark theme for all HTML reports: tokens, fonts, grid background, cards, badges."""

# System fonts only: no requests to font servers, the look of the OS (SF Pro on a Mac).
FONT_LINK = ""

CSS = """
:root{color-scheme:dark light;--aurora:radial-gradient(900px 500px at 12% -8%,rgba(91,140,255,.28),transparent 60%),radial-gradient(800px 480px at 92% 4%,rgba(168,85,247,.22),transparent 60%),radial-gradient(900px 600px at 60% 108%,rgba(45,212,191,.12),transparent 60%);--bg:#0a0c1c;--surface:#141830;--surface-2:#1c2142;--surface-3:#2a3160;--ink:#f5f5f7;--muted:#a1a1a6;--dim:#8e8e93;
--line:rgba(255,255,255,.12);--line-2:rgba(255,255,255,.08);--line-strong:rgba(255,255,255,.22);--field:rgba(255,255,255,.07);
--accent:#5b8cff;--accent-2:#8aabff;--hard:#5b8cff;--ok:#30d158;--warn:#ff9f0a;--bad:#ff453a;--grid:transparent;
--shadow:0 1px 2px rgba(0,0,0,.4),0 12px 32px -12px rgba(0,0,0,.6);
--r:18px;--r-s:10px;--ease:cubic-bezier(.2,.8,.2,1);
--f-head:-apple-system,BlinkMacSystemFont,"SF Pro Display","Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;
--f-body:-apple-system,BlinkMacSystemFont,"SF Pro Text","Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;
--f-mono:ui-monospace,"SF Mono",Menlo,Consolas,monospace}
@media(prefers-color-scheme:light){:root{--aurora:radial-gradient(900px 500px at 10% -10%,rgba(0,113,227,.12),transparent 60%),radial-gradient(800px 480px at 95% 0%,rgba(175,82,222,.10),transparent 60%);--bg:#f5f5f7;--surface:#fff;--surface-2:#f5f5f7;--surface-3:#e8e8ed;--ink:#1d1d1f;--muted:#6e6e73;--dim:#86868b;
--line:rgba(0,0,0,.1);--line-2:rgba(0,0,0,.06);--line-strong:rgba(0,0,0,.2);--field:rgba(0,0,0,.045);
--accent:#0071e3;--accent-2:#0077ed;--hard:#0071e3;--ok:#1d8a3e;--warn:#b25000;--bad:#d70015;
--shadow:0 1px 2px rgba(0,0,0,.06),0 12px 32px -12px rgba(0,0,0,.18)}}
*{box-sizing:border-box}
body{margin:0;padding:48px 16px;background-color:var(--bg);background-image:var(--aurora,none);background-attachment:fixed;color:var(--ink);font:400 15px/1.55 var(--f-body);-webkit-font-smoothing:antialiased}
.wrap{max-width:1080px;margin:0 auto;display:flex;flex-direction:column;gap:16px}
h1{font:700 30px/1.1 var(--f-head);letter-spacing:-.02em;margin:0;text-wrap:balance}
h2{font:600 20px/1.25 var(--f-head);letter-spacing:-.01em;margin:0;text-wrap:balance}
@media(min-width:720px){h1{font-size:48px}}
.sub,.num,.cnt,.mono,code,.rcount,.mark{font-family:var(--f-body)}
code{font-family:var(--f-mono)}
.sub{color:var(--muted);font-size:13px;word-break:break-all}
.num,.cnt,.mono{color:var(--muted);font-size:13px;font-weight:500}
.rel{color:var(--muted);font-size:13px}
.card{background:color-mix(in srgb,var(--surface) 82%,transparent);-webkit-backdrop-filter:blur(18px);backdrop-filter:blur(18px);border:1px solid var(--line);border-radius:var(--r);padding:24px;min-width:0;box-shadow:var(--shadow)}
.card.err{border-color:var(--bad)}
.meta{display:grid;gap:4px}
.meta b{color:var(--muted);font:500 13px var(--f-body);margin-right:6px}
.summary{font:500 16px/1.4 var(--f-head)}
.head{display:flex;gap:12px;align-items:center;flex-wrap:wrap;margin-bottom:8px}
code{background:var(--field);border-radius:var(--r-s);padding:2px 8px;font-size:12.5px;color:var(--ink);overflow-wrap:anywhere}
.badge{border-radius:999px;padding:2px 11px;font:600 12.5px/1.5 var(--f-body);color:var(--c,var(--muted));background:color-mix(in srgb,var(--c,var(--muted)) 14%,transparent)}
.good{--c:var(--ok)}.warn{--c:var(--warn)}.info{--c:var(--hard)}
.mark{margin-left:auto;font-weight:600;font-size:14.5px}
.m-ok{color:var(--ok)}.m-nr{color:var(--muted)}.m-err{color:var(--bad)}
.errtext{color:var(--bad);margin:6px 0}
.final{margin-top:12px;font:500 19px/1.3 var(--f-head)}
img{max-width:min(100%,360px);border-radius:14px;border:1px solid var(--line);margin-top:12px;display:block}
:focus-visible{outline:2px solid var(--hard);outline-offset:2px}
@keyframes rise{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:none}}
.card,h1,.sub{animation:rise 320ms var(--ease) both}
@media(prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}
"""
