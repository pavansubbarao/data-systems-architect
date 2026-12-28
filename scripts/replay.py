#!/usr/bin/env python3
"""Turn recorded failures into one web page that plays them step by step.

wire_test.py --show page.html and gap_test.show(result, "page.html") use this. Each story is
{"title", "outcome", "normal": [...], "steps": [{"who": "A|B|C|app|tool", "kind", "text"}]}.
The page is one file with no links to other sites. It holds what the programs sent, so look
before you share it.
"""
import html, json, re, sys

PAGE = r'''<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Failure replay</title><style>
:root{color-scheme:light dark;--bg:light-dark(#fff,#0a0d18);--ink:light-dark(#0b0d14,#eef1ff);--zone:light-dark(#e6ecff,#151b31);--co:#1240e0;--hot:light-dark(#c10f33,#ff6b85);--soft:light-dark(#454b5e,#b3bbd6)}
*{box-sizing:border-box;min-width:0}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.45 system-ui,sans-serif}
header{background:#1240e0;color:#fff;padding:24px max(4vw,16px)}h1{font-size:clamp(24px,4vw,40px);line-height:1.1;margin:0 0 14px}.bar{display:flex;flex-wrap:wrap;gap:8px;align-items:center}
button,select{font:600 16px system-ui,sans-serif;min-height:44px;padding:0 14px;border:2px solid #fff;border-radius:4px;background:transparent;color:#fff;cursor:pointer;max-width:100%}select option{color:#000}button.go{background:#fff;color:#0b0d14}button:disabled{opacity:.5}
:focus-visible{outline:3px solid #ff9db0;outline-offset:2px}main{max-width:1100px;margin:auto;padding:20px max(4vw,16px) 60px}
.lanes{display:grid;gap:6px}.lanes>*{display:grid;grid-template-columns:var(--cols);gap:8px}.head{position:sticky;top:0;background:var(--bg);padding:8px 0;font-weight:700;z-index:1}
.s{padding:8px 10px;border-radius:5px;background:var(--zone);overflow-wrap:anywhere;font-size:15px}.s code{font:14px/1.4 ui-monospace,Menlo,Consolas,monospace;white-space:pre-wrap}.s small{display:block;color:var(--soft)}
.pause .s small,.kill .s small{color:#fff}.pause .s,.kill .s{background:#c10f33;color:#fff;font-weight:700;grid-column:1/-1!important}.go .s,.note .s{background:none;border:2px dashed var(--soft);grid-column:1/-1!important;font-weight:600}.end .s{background:var(--co);color:#fff;font-weight:600}.end .s small{color:#fff}.say .s::after{content:" \2192";color:var(--hot);font-weight:700}.hear code::before{content:"\2190 ";color:var(--hot);font-weight:700}
.new .s{outline:3px solid var(--hot);outline-offset:1px}#fin{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-top:22px}#fin div{padding:16px;border-radius:6px;background:var(--zone);overflow-wrap:anywhere}#fin div+div{background:#c10f33;color:#fff}#fin h2{font-size:20px;margin:0 0 8px}#fin p{margin:0;white-space:pre-line}@media(max-width:620px){#fin{grid-template-columns:1fr}.s{font-size:13px;padding:6px 7px}.s code{font-size:12px}}
</style></head><body><header><h1 id="t"></h1><div class="bar"><select id="which" aria-label="Which failure"></select><button id="back">Back</button><button id="next" class="go">Next step</button><button id="play">Play</button><button id="all">Show all</button><b id="n" aria-live="polite"></b></div></header>
<main><div class="lanes" id="lanes"></div><div id="fin" hidden><div><h2>What a normal run gives</h2><p id="good"></p></div><div><h2>What happened here</h2><p id="bad"></p></div></div></main>
<script>{
const S=__DATA__,$=i=>document.getElementById(i);let k=0,at=0,timer=0;
const NAME={A:'Worker A',B:'Worker B',C:'Worker C',app:'The app',tool:''},WHAT={start:'starts',say:'sends',hear:'gets back',run:'runs',end:'ends'};
const el=(t,c,x)=>{const e=document.createElement(t);if(c)e.className=c;if(x!==undefined)e.textContent=x;return e};
const nice=t=>{try{const o=JSON.parse(t);if(!('state' in o))return t;return [`Saved data: ${o.state||'(empty)'}`,...'ABC'.split('').filter(w=>o[w]).map(w=>`${NAME[w]}: ${o[w][0]==='ok'?'':o[w][0]+' '}${o[w][1]||(o[w][0]==='ok'?'done':'')}`)].join('\n')}catch{return t}};
const draw=()=>{const s=S[k],who=['A','app','B','C'].filter(w=>s.steps.some(x=>x.who===w)),L=$('lanes');L.style.setProperty('--cols',`repeat(${Math.max(1,who.length)},minmax(0,1fr))`);L.textContent='';
const h=el('div','head');who.forEach(w=>h.append(el('span','',NAME[w])));L.append(h);
s.steps.slice(0,at).forEach((x,i)=>{const r=el('div',x.kind+(i===at-1?' new':'')),b=el('div','s');b.style.gridColumn=Math.max(0,who.indexOf(x.who))+1;if(WHAT[x.kind])b.append(el('small','',WHAT[x.kind]));b.append(['say','hear','run'].includes(x.kind)?el('code','',x.text):el('span','',x.text));if(x.more)b.append(el('small','',x.more));r.append(b);L.append(r)});
$('t').textContent=s.title;$('n').textContent=`Step ${at} of ${s.steps.length}`;$('back').disabled=at<1;$('next').disabled=at>=s.steps.length;$('fin').hidden=at<s.steps.length;$('good').textContent=s.normal.map(nice).join('\n\nor\n\n');$('bad').textContent=nice(s.outcome);$('play').textContent=timer?'Stop':'Play'};
const stop=()=>{clearInterval(timer);timer=0},go=n=>{at=Math.max(0,Math.min(S[k].steps.length,n));if(at===S[k].steps.length)stop();draw();if(at)(at===S[k].steps.length?$('fin'):$('lanes').lastChild).scrollIntoView({block:'nearest',behavior:matchMedia('(prefers-reduced-motion:reduce)').matches?'auto':'smooth'})};
S.forEach((s,i)=>$('which').add(new Option(`${i+1}. ${s.title}`,i)));$('which').hidden=S.length<2;$('which').onchange=e=>{stop();k=+e.target.value;go(1)};$('next').onclick=()=>{stop();go(at+1)};$('back').onclick=()=>{stop();go(at-1)};$('all').onclick=()=>{stop();go(1e9)};
$('play').onclick=()=>{if(timer)stop();else{if(at>=S[k].steps.length)at=0;timer=setInterval(()=>go(at+1),1100)}draw()};at=1;draw();
}</script></body></html>'''

def plain(data, limit=220):
    """Readable text from a network message. Passwords are left out."""
    if data[:2] == b"p\0" or b"mysql_native_password" in data or b"caching_sha2" in data or (data[:1] == b"R" and data[:9][5:9] != b"\0\0\0\0" and len(data) > 8) or re.match(rb"(?i)(\*\d+\r\n\$\d+\r\n)?(auth|hello)\b", data): return "(sign-in message, not shown)"
    if len(data) > 5 and data[:1] in b"QPBDESC" and int.from_bytes(data[1:5], "big") <= len(data):           # Postgres: show the SQL only
        out, i = [], 0
        while i + 5 <= len(data):
            t, n = data[i:i+1], int.from_bytes(data[i+1:i+5], "big"); body = data[i+5:i+1+n]
            if t == b"Q": out.append(body.rstrip(b"\0"))
            if t == b"P" and body.count(b"\0") > 1: out.append(body.split(b"\0")[1])
            i += 1 + max(4, n)
        if out: data = b"; ".join(out)
    text = data.decode("utf-8", "replace")
    parts = re.findall(r"[^\x00-\x1f\x7f\ufffd]{2,}|[^\x00-\x1f\x7f\ufffd](?=\r?\n)", text) if re.search(r"[\x00-\x08]", text) else [x for x in re.split(r"[\r\n]+", text) if x.strip()]
    out = " · ".join(re.sub(r"\s+", " ", p).strip() for p in parts) or f"({len(data)} bytes)"
    return out if len(out) <= limit else out[:limit] + " ..."

def lines(steps, indent="            "):
    """The same story as plain text for a terminal."""
    who = {"A": "A", "B": "  B", "C": "    C", "app": "app", "tool": "--"}; verb = {"say": "sends ", "hear": "gets  ", "run": "", "start": "starts ", "end": ""}
    return [f"{indent}{who[s['who']]:<6}{verb.get(s['kind'], '')}{s['text'][:150]}" + (f"    [{s['more']}]" if s.get("more") else "") for s in steps]

def write(stories, path):
    data = json.dumps(stories, ensure_ascii=False).replace("<", "\\u003c").replace("\u2028", " ").replace("\u2029", " ")
    with open(path, "w", encoding="utf-8") as f: f.write(PAGE.replace("__DATA__", data))

if __name__ == "__main__": print(__doc__)
