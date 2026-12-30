import json
from pathlib import Path

from rb.audit.store import save_audit
from rb.audit.types import CLASSES, AuditRun, Finding
from rb.heuristics.catalog import load_catalog
from rb.imgsize import ImageError, image_size
from rb.theme import FONT_LINK
from rb.report import CSS, _data_uri, _e, _embed_src, model_label

CLASS_LABELS = {"critical": "Критичная", "debt": "UX-долг", "minor": "Незначительная"}
SCALE_NOTE = "Оценка от 1 до 5, где 5 самое тяжёлое"

EXTRA_CSS = """
.fb{display:flex;flex-wrap:wrap;gap:8px;margin-top:10px}
.fb button{font:600 14px/1 var(--f-body);padding:9px 18px;border-radius:999px;border:1.5px solid var(--line-strong);color:var(--ink);background:transparent;cursor:pointer;transition:background-color .2s,color .2s,border-color .2s}
.fb button:hover{background:var(--field)}
.fb button[aria-pressed=true]{background:var(--ink);color:var(--bg);border-color:var(--ink)}
.fb .fb-cm{flex:1 1 100%;display:flex;gap:8px;align-items:flex-start}
.fb .fb-cm[hidden]{display:none}
.fb .fb-req{color:var(--bad);font:700 22px/40px var(--f-body);width:14px;text-align:center}
.fb .fb-comment{flex:1 1 0;min-width:0;min-height:40px;height:40px;padding:9px 12px;border-radius:12px;border:1px solid transparent;background:var(--field);color:var(--ink);font:inherit;font-size:14px;resize:vertical}
.fb .fb-comment.bad{border-color:var(--bad)}
#fb-msg{flex:1 1 100%;color:var(--bad);font-size:14px;font-weight:600}
#fb-msg[hidden]{display:none}
.fb .fb-comment:focus{outline:none;border-color:var(--accent)}
.fb .fb-comment[hidden]{display:none}
.fbbar{display:flex;flex-wrap:wrap;gap:12px 16px;align-items:center;position:sticky;top:12px;z-index:5;padding:14px 18px;-webkit-backdrop-filter:saturate(1.8) blur(20px);backdrop-filter:saturate(1.8) blur(20px);background:color-mix(in srgb,var(--surface) 78%,transparent)}
.fbbar label{display:flex;align-items:center;gap:8px;color:var(--muted);font-size:14px}
.fbbar input{font:inherit;font-size:15px;padding:8px 12px;border-radius:10px;border:1px solid transparent;background:var(--field);color:var(--ink);min-width:170px}
.fbbar input:focus{outline:none;border-color:var(--accent)}
.fbbar #fb-count{font-weight:600;font-variant-numeric:tabular-nums;margin-left:auto}
.fbbar button{font:600 15px/1 var(--f-body);padding:11px 20px;border-radius:999px;border:0;background:var(--accent);color:#fff;cursor:pointer}
.fbbar button:hover{filter:brightness(1.1)}
.fbbar .hint{flex:1 1 100%;color:var(--muted);font-size:13px}
.k-critical{--c:var(--bad)}.k-debt{--c:var(--warn)}.k-minor{--c:var(--hard)}
.k-critical{--bc:#e11942}.k-debt{--bc:#f5851a}.k-minor{--bc:#1a5cf0}
.kl{color:var(--c);font-weight:600}
.row{display:flex;flex-wrap:wrap;gap:20px;align-items:flex-start;margin-top:12px}
.shot{position:relative;display:block;flex:0 1 360px;max-width:360px}
.finds{flex:1 1 280px;min-width:280px}
.shot img{display:block;margin-top:0;width:100%}
.minorbox>summary{padding:14px 12px;color:var(--accent);font-size:14px}
.meta{padding:0}.meta>div{padding:0 24px;font-size:14px}.meta>div:last-child{padding-bottom:20px}
summary{cursor:pointer;list-style:none;font-weight:600;padding:16px 24px;display:flex;gap:12px;align-items:center}
summary::-webkit-details-marker{display:none}
summary::after{content:"";margin-left:auto;width:8px;height:8px;border-right:2px solid var(--muted);border-bottom:2px solid var(--muted);transform:rotate(45deg);transition:transform .2s}
details[open]>summary::after{transform:rotate(-135deg)}
summary span{color:var(--muted);font-weight:400;font-size:14px}
.box{position:absolute;box-sizing:border-box;min-width:18px;min-height:18px}
.box::before{content:"";position:absolute;inset:-6px;border:1.5px solid var(--bc);border-radius:8px;box-shadow:0 0 0 1px rgba(255,255,255,.9),inset 0 0 0 1px rgba(255,255,255,.9);pointer-events:none}
.box span{position:absolute;left:-6px;top:-6px;transform:translate(-62%,-62%);width:22px;height:22px;border-radius:50%;background:var(--bc);color:#fff;font:700 12px/22px var(--f-body);text-align:center;box-shadow:0 0 0 2px #fff,0 2px 6px rgba(0,0,0,.35);z-index:1}
.box.el span{transform:translate(0,-62%)}
.box.et span{transform:translate(-62%,0)}
.box.el.et span{transform:none;left:-6px;top:-6px}
.finding{border-top:1px solid var(--line-2);padding:16px 12px 12px;margin:12px -12px 0;display:grid;gap:8px;font-size:16px;line-height:1.5;transition:background-color .25s}
.panel{display:grid;gap:20px;padding:32px}
.gauges{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:1px;background:var(--line-2);border-radius:var(--r);overflow:hidden}
.gauge{background:var(--surface-2);padding:20px;display:grid;gap:4px;align-content:start}
.big{font:700 52px/1 var(--f-head);letter-spacing:-.03em;font-variant-numeric:tabular-nums;color:var(--c,var(--ink))}
.gauge.total .big{color:var(--accent)}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
.meter{display:inline-flex;gap:3px;align-items:center}
.meter i{width:16px;height:6px;border-radius:3px;background:var(--field)}
.meter i.on{background:var(--c,var(--ink))}
.score{display:inline-flex;gap:8px;align-items:center}
"""


STOPS = {"interrupted": "Проверка прервана пользователем",
         "crashed": "Проверка остановлена из-за неожиданной ошибки",
         "errors": "Проверка остановлена после нескольких ошибок подряд"}

def _rule_titles() -> dict[str, tuple[str, list[str]]]:
    return {r.id: (r.title, r.related) for r in load_catalog()}


def _name(rid: str, rules: dict) -> str:
    return f"{rid}: {rules[rid][0]}" if rid in rules else rid


def _sorted(findings: list[Finding]) -> list[Finding]:
    return sorted(findings, key=lambda f: -f.score)  # 5 of 5 first; equal scores keep the model's order


def _pct(v: float, total: int) -> str:
    return f"{v / total * 100:.2f}%"


def _size(image: Path) -> tuple[int, int] | None:
    try:
        return image_size(image)
    except (ImageError, OSError):
        return None


def _overlays(items: list[tuple[int, Finding]], size: tuple[int, int] | None) -> str:
    if size is None:
        return ""
    w, h = size
    out = []
    for n, f in items:
        if f.box is None:
            continue
        b = f.box
        style = (f"left:{_pct(b.x, w)};top:{_pct(b.y, h)};width:{_pct(b.w, w)};height:{_pct(b.h, h)}")
        sc = min(w, 360) / w  # on-screen scale of the capped screenshot
        edge = (" el" if b.x * sc < 14 else "") + (" et" if b.y * sc < 14 else "")
        out.append(f'<div class="box k-{_e(f.klass)}{edge}" style="{style}"><span>{n}</span></div>')
    return "".join(out)


def _meter(f: Finding) -> str:
    try:
        v = max(0, min(5, round(float(f.score))))
    except (TypeError, ValueError):
        v = 0
    segs = "".join(f'<i class="on"></i>' if i < v else "<i></i>" for i in range(5))
    return (f'<span class="score k-{_e(f.klass)}" role="img" aria-label="Оценка: {_e(f.score)} из 5">'
            f'<span class="meter">{segs}</span><span class="cnt">{_e(f.score)} из 5</span></span>')


def _finding_html(n: int, f: Finding, rules: dict, fid: str) -> str:
    label = CLASS_LABELS.get(f.klass, f.klass)
    parts = [f'<div class="finding" data-fid="{_e(fid)}" data-rule="{_e(f.rule_id)}"><div class="head"><span class="num">{n}</span>',
             f'<span class="badge k-{_e(f.klass)}">{_e(label)}</span>',
             _meter(f),
             "</div>",
             f"<div>{_e(f.problem)}</div>",
             f"<div><b>Совет:</b> {_e(f.fix)}</div>"]
    parts.append('<div class="fb"><button type="button" class="fb-agree" aria-pressed="false">✓ Согласен</button>'
                 '<button type="button" class="fb-disagree" aria-pressed="false">✗ Не согласен</button>'
                 '<div class="fb-cm" hidden><span class="fb-req" title="Обязательное поле" aria-hidden="true">*</span>'
                 '<textarea class="fb-comment" placeholder="Почему не согласны? (обязательно)" required aria-required="true" aria-label="Комментарий, обязательное поле"></textarea></div></div>')
    parts.append("</div>")
    return "".join(parts)


CHUNK = 3


def _card_html(sa, base_dir, rules, idx: int, total: int, items: list, part: tuple[int, int] | None,
               shown: int = 0) -> str:
    err = sa.status == "error"
    micro = f"Экран {shown or idx} из {total}"
    if part and part[0] > 1:
        micro += f", часть {part[0]} из {part[1]}"
    parts = [f'<div class="card{" err" if err else ""}"><div class="head">',
             f'<span class="num">{micro}</span>', f"<h2>{_e(sa.screen.label)}</h2></div>"]
    if err:
        parts.append(f'<div class="errtext">Ошибка: {_e(sa.error or "")}</div>')
    src = _embed_src(sa.screen.image, base_dir)
    size = _size(sa.screen.image)
    overlays = "" if err else _overlays(items, size)
    cap = min(size[0], 360) if size else 360
    ratio = f";aspect-ratio:{size[0]} / {size[1]}" if size else ""
    parts.append(f'<div class="row"><div class="shot" style="max-width:{cap}px{ratio}">'
                 f'<img src="{src}" alt="{_e(sa.screen.label)}">{overlays}</div>')
    parts.append('<div class="finds">')
    if not err:
        if not items:
            parts.append('<div class="summary">Находок нет</div>')
        major = [(n, f) for n, f in items if f.klass != "minor"]
        minor = [(n, f) for n, f in items if f.klass == "minor"]
        parts.extend(_finding_html(n, f, rules, f"s{idx}-{n}") for n, f in major)
        if minor:
            parts.append(f'<details class="minorbox"><summary>Незначительные ({len(minor)})</summary>')
            parts.extend(_finding_html(n, f, rules, f"s{idx}-{n}") for n, f in minor)
            parts.append("</details>")
    parts.append("</div></div></div>")
    return "".join(parts)


def _screen_html(sa, base_dir: Path | None, rules: dict, idx: int = 0, total: int = 0, shown: int = 0) -> str:
    items = [] if sa.status == "error" else list(enumerate(_sorted(sa.findings), 1))
    chunks = [items[i:i + CHUNK] for i in range(0, len(items), CHUNK)] or [[]]
    k = len(chunks)
    return "".join(_card_html(sa, base_dir, rules, idx, total, c, (i, k) if k > 1 else None, shown)
                   for i, c in enumerate(chunks, 1))


def _method(run: AuditRun) -> str:
    parts = []
    if run.prompt_version != "v1":
        parts.append("чек-лист по всем правилам" if run.prompt_version.startswith("checklist") else run.prompt_version)
    if run.repeat > 1:
        parts.append(f"согласие {run.repeat} независимых проверок, оставлены находки большинства")
    return f"<div><b>Метод:</b> {_e(', '.join(parts))}</div>\n" if parts else ""


FB_JS = r"""
(function(){
var D=JSON.parse(document.getElementById("fb-data").textContent);
var KEY="rb-feedback:"+D.report.started+":"+D.report.source;
var S={name:"",a:{}};
try{var raw=localStorage.getItem(KEY);if(raw)S=JSON.parse(raw)}catch(e){}
var name=document.getElementById("fb-name"),cnt=document.getElementById("fb-count");
function store(){try{localStorage.setItem(KEY,JSON.stringify(S))}catch(e){}}
function paint(el){
  var id=el.getAttribute("data-fid"),x=S.a[id]||{v:"none",c:""};
  el.querySelector(".fb-agree").setAttribute("aria-pressed",x.v==="agree");
  el.querySelector(".fb-disagree").setAttribute("aria-pressed",x.v==="disagree");
  var t=el.querySelector(".fb-comment");t.parentNode.hidden=x.v!=="disagree";if(t.value!==x.c)t.value=x.c;
}
function count(){var n=0;D.findings.forEach(function(f){var x=S.a[f.id];if(x&&x.v!=="none")n++});
  cnt.textContent="Отмечено "+n+" из "+D.findings.length}
function all(){[].forEach.call(document.querySelectorAll(".finding[data-fid]"),paint);name.value=S.name||"";count()}
document.addEventListener("click",function(e){
  var b=e.target.closest(".fb-agree,.fb-disagree");if(!b)return;
  var el=b.closest(".finding"),id=el.getAttribute("data-fid"),v=b.classList.contains("fb-agree")?"agree":"disagree";
  var x=S.a[id]||{v:"none",c:""};x.v=x.v===v?"none":v;S.a[id]=x;store();paint(el);count();
});
document.addEventListener("input",function(e){
  if(e.target===name){S.name=name.value;store();return}
  if(e.target.classList.contains("bad")&&e.target.value.trim())e.target.classList.remove("bad");
  if(!e.target.classList.contains("fb-comment"))return;
  var id=e.target.closest(".finding").getAttribute("data-fid"),x=S.a[id]||{v:"disagree",c:""};x.c=e.target.value;S.a[id]=x;store();
});
document.getElementById("fb-save").addEventListener("click",function(){
  var msg=document.getElementById("fb-msg"),first=null;
  [].forEach.call(document.querySelectorAll(".finding[data-fid]"),function(el){
    var x=S.a[el.getAttribute("data-fid")],t=el.querySelector(".fb-comment"),miss=!!x&&x.v==="disagree"&&!(x.c||"").trim();
    t.classList.toggle("bad",miss);if(miss&&!first)first=t});
  if(first){var dd=first.closest("details");if(dd)dd.open=true;msg.hidden=false;msg.textContent="Напишите комментарий к каждому «Не согласен», тогда ответы можно сохранить.";first.scrollIntoView({block:"center",behavior:"smooth"});first.focus();return}
  msg.hidden=true;
  var out={report:D.report,reviewer:(S.name||"").trim(),saved:new Date().toISOString(),answers:D.findings.map(function(f){
    var x=S.a[f.id]||{v:"none",c:""};
    return {id:f.id,screen:f.screen,rule_id:f.rule_id,problem:f.problem,verdict:x.v,comment:x.v==="disagree"?x.c:""}})};
  var who=out.reviewer.replace(/[^\p{L}\p{N}_-]+/gu,"-")||"без-имени";
  var a=document.createElement("a");
  a.href=URL.createObjectURL(new Blob([JSON.stringify(out,null,2)],{type:"application/json"}));
  a.download="ответы_"+who+"_"+new Date().toISOString().slice(0,10)+".json";
  document.body.appendChild(a);a.click();a.remove();
});
all();
})();
"""


def _feedback_block(run: AuditRun) -> str:
    snap = []
    for i, sa in enumerate(run.screens, 1):
        if sa.status == "error":
            continue
        for n, f in enumerate(_sorted(sa.findings), 1):
            snap.append({"id": f"s{i}-{n}", "screen": sa.screen.label, "rule_id": f.rule_id, "problem": f.problem})
    data = {"report": {"started": run.started, "model": model_label(run), "source": run.source}, "findings": snap}
    blob = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    return (f'<div class="card fbbar"><label>Ваше имя <input id="fb-name" type="text" autocomplete="off" placeholder="необязательно"></label>'
            f'<span id="fb-count" role="status">Отмечено 0 из {len(snap)}</span>'
            f'<button type="button" id="fb-save">Сохранить ответы</button>'
            f'<div class="hint">Отметьте каждую находку: согласны или нет. Если не согласны, комментарий обязателен. '
            f'Потом сохраните файл и пришлите его владельцу продукта.</div>'
            f'<div id="fb-msg" role="alert" hidden></div></div>'
            f'<script type="application/json" id="fb-data">{blob}</script>')


def render_audit(run: AuditRun, base_dir: Path | None = None) -> str:
    rules = _rule_titles()
    findings = [f for sa in run.screens for f in sa.findings]
    by_class = " · ".join(f"{CLASS_LABELS[k]}: {sum(f.klass == k for f in findings)}" for k in CLASSES)
    gauges = "".join(
        f'<div class="gauge k-{k}"><div class="big">{sum(f.klass == k for f in findings)}</div>'
        f'<div class="mono">{CLASS_LABELS[k]}</div></div>' for k in CLASSES)
    stop = STOPS.get(run.stop_reason)
    stop_line = f"<div><b>Остановка:</b> {stop}</div>\n" if stop else ""
    # screens with the heaviest findings come first; ids keep the original screen number, the label shows the position
    order = sorted(enumerate(run.screens, 1), key=lambda p: (-max((f.score for f in p[1].findings), default=0), p[0]))
    screens = "\n".join(_screen_html(sa, base_dir, rules, i, len(run.screens), pos)
                        for pos, (i, sa) in enumerate(order, 1))
    return f"""<!DOCTYPE html>
<html lang="ru"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>UX-аудит интерфейса</title>{FONT_LINK}<style>{CSS}{EXTRA_CSS}</style></head>
<body><div class="wrap">
<h1>UX-аудит интерфейса</h1>
<details class="card meta"><summary>Параметры проверки <span>{_e(model_label(run))}</span></summary>
<div><b>Модель:</b> {_e(model_label(run))}</div>
<div><b>Версия CLI:</b> {_e(run.cli_version)}</div>
<div><b>Дата:</b> {_e(run.started)}</div>
<div><b>Источник:</b> {_e(run.source)}</div>
<div><b>Версия каталога:</b> {_e(run.catalog_version)}</div>
{_method(run)}{stop_line}</details>
<div class="card panel"><div class="mono">Сводка аудита</div>
<div class="sr">Находок: {len(findings)}. {by_class}</div>
<div class="gauges" aria-hidden="true"><div class="gauge total"><div class="big">{len(findings)}</div><div class="mono">Находок</div></div>{gauges}</div>
<div class="cnt">{SCALE_NOTE}</div></div>
{_feedback_block(run)}
{screens}
</div><script>{FB_JS}</script></body></html>
"""


def write_audit(run: AuditRun, out_dir: Path) -> Path:
    out_dir = Path(out_dir)
    save_audit(run, out_dir)
    path = out_dir / "audit.html"
    path.write_text(render_audit(run, base_dir=out_dir), encoding="utf-8")
    return path
