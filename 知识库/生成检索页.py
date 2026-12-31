#!/usr/bin/env python3
"""从经过校验的知识卡、原译段落和全书注释生成单文件离线检索页。"""
import argparse
import base64
import hashlib
import html
import json
import re
import sys
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote, unquote

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / ".agents/skills/maintain-freud-knowledge-base/scripts"))
from cards import WIKI, audit, read_cards
from freud_corpus import Work, files, nfc, resolve
from freud_notes import TRANSLATOR, translator_placements
from freud_kb import generated


@lru_cache(None)
def work_for(prefix):
    work, _ = resolve(ROOT, prefix)
    return work, work.draft()


def preview(raw):
    """保留正文、注号和译注。图版另列，省略项目导航及重复的公式转写。"""
    raw = raw.split("<!-- gw-navigation -->")[0]
    raw = re.sub(r"<!-- gw-formula -->\s*\$\$.*?\$\$\s*(?=<!-- gw-figure -->)", "", raw, flags=re.S)
    raw = re.sub(r"<!--.*?-->|!\[[^\]]*\]\([^)]+\)|</?(?:em|a)(?:\s[^>]*)?>", "", raw, flags=re.S)
    raw = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", raw)
    raw = re.sub(r"(?m)^(?:> |#+ )", "", raw)
    raw = re.sub(r"\n{3,}", "\n\n", raw)
    raw = re.sub(r"\$([^$]+)\$", lambda m: m[1].replace(r"\frac{1}{2}", "½"), raw)
    return html.unescape(raw.replace("<br>", "\n").strip().replace("**", "").strip("*"))


def segment(key, translated):
    work, draft = work_for(key.rsplit("-", 1)[0])
    b = work.block(key)
    result = dict(original=preview(b.body), name=preview(work.title),
                  path="../" + quote(work.source) + "#" + key)
    if translated:
        result.update(chinese=preview(draft[1][b.id].body),
                      zhPath="../" + quote(work.translation) + "#" + key)
    for alt, src in re.findall(r"!\[([^\]]*)\]\(([^)]+)\)", b.body):
        image = (work.path.parent / unquote(src)).resolve()
        if image.suffix != ".png" or ROOT / "assets" not in image.parents:
            raise ValueError("请核对图版路径 " + src)
        result.setdefault("images", []).append([alt, base64.b64encode(image.read_bytes()).decode()])
    return result


def fingerprint(paths):
    """供只含公开文件的阅读版核实检索数据与知识卡、阅读顺序同步。"""
    digest = hashlib.sha256()
    for path in sorted(paths, key=lambda p: nfc(p.name)):
        digest.update(nfc(path.name).encode("utf-8") + b"\0")
        digest.update(path.read_text(encoding="utf-8").encode("utf-8") + b"\0")
    return digest.hexdigest()


def note_text(raw):
    value = preview(raw.split("<!-- gw-figure -->")[0])
    value = re.sub(r"</?span[^>]*>", "", value)
    return re.sub(r"(?m)^>[ \t]*$", "", value).strip()


def annotations():
    """原注按注首收拢两种文字的续段，编译者补充单列。"""
    works, notes = {}, []
    for path in files(ROOT):
        work = Work(ROOT, path)
        header, draft = work.draft()
        prefix = work.prefix
        start = len(notes)
        heads = {}

        def addition(text, kind, key="", pages="", original=False):
            notes.append(dict(work=prefix, kind=kind, ids=[key] if key else [],
                              pages=[pages] if pages else [], zh=note_text(text),
                              onOriginal=original))

        editorial = r"(?m)^> \*\*项目编者注[^\n]*(?:\n>[^\n]*)*"
        # 同一条说明有时也抄在译稿篇首。
        for entry in re.findall(editorial, work.header):
            addition(entry, "项目编者注", original=True)
        for entry in re.findall(editorial, header):
            if entry not in work.header:
                addition(entry, "项目编者注")
        for entry in TRANSLATOR.findall(header):
            addition(entry.removeprefix("> [注] "), "篇名译注")
        for block in work.blocks:
            meta = block.meta
            zh = draft[block.id]
            number = meta.get("gw-note-number")
            if meta["gw-type"] != "note" and not number:
                continue
            if block.mapping() != zh.mapping() or not zh.translated_text():
                raise ValueError(f"原注和译稿不对应 {block.id}")
            original = block.body
            text = TRANSLATOR.split(zh.body, maxsplit=1)[0]
            anchor = block.note_anchor
            inline = None
            if meta["gw-type"] != "note":
                # 补遗的栏目注等与正文共用段号，两种文字都只取专用锚点下的注释。
                pattern = r'(?m)^<a id="(nb-[\w-]+)"></a>\n\n(> \[[^\]]+\]\(#([^)]+)\).*?(?:\n>[^\n]*)*)$'
                src, dst = re.search(pattern, original), re.search(pattern, text)
                if not src or not dst or (src[1], src[3]) != (dst[1], dst[3]):
                    raise ValueError(f"段内原注和译稿锚点不对应 {block.id}")
                inline, original, anchor = src.groups()
                text = dst[2]
            text = note_text(text)
            head = meta.get("gw-note-head")
            if head:
                row = heads[head]
            else:
                kind = "编号原注" if number else re.match(r"注（(.+?)）", text)[1]
                row = dict(work=prefix, kind=kind, ids=[], pages=[], zh="",
                           number=number, anchor=anchor)
                if inline:
                    row["inline"] = inline
                heads[block.id] = row
            row["ids"].append(block.id)
            row["pages"].append(meta["gw-pages"])
            row["zh"] = (row["zh"] + "\n\n" + text).strip()
            row["original"] = (row.get("original", "") + "\n\n" + note_text(original)).strip()

        # 段内译注按引标混排，检索链接与页码仍属引注处。先收齐长注及其自身译注。
        anchors = {key: row["anchor"] for key, row in heads.items()}
        after = {}
        for key, zh in draft.items():
            if key in heads:
                notes.append(heads[key])
            if "> [注] " in zh.body:
                for slot, entry in translator_placements(key, zh.body, anchors):
                    args = (entry[0].removeprefix("> [注] "), "译注", key, zh.meta["gw-pages"])
                    if slot == key:
                        addition(*args)
                    else:
                        after.setdefault(heads[slot]["ids"][-1], []).append(args)
            for args in after.pop(key, []):
                addition(*args)
        if after:
            raise ValueError(f"{prefix} 译注顺序无法对应原注 {list(after)}")
        if len(notes) > start:
            works[prefix] = dict(name=re.sub(r"<a .*", "", header.splitlines()[0][2:]).strip(),
                                 volume=work.volume, zh="../" + quote(work.translation),
                                 source="../" + quote(work.source))
        for row in heads.values():
            if row["anchor"] and not row["anchor"].endswith("-title"):
                work.block(row["anchor"])
            if not row["zh"] or not row["original"]:
                raise ValueError(f"注释内容为空 {row['ids']}")
    return dict(works=works, notes=notes)


def collect():
    cards, problems = read_cards(ROOT)
    if not cards or audit(ROOT, cards, problems):
        raise ValueError("请先校验知识卡 " + str(problems))
    home = (HERE / "README.md").read_text(encoding="utf-8")
    if generated(cards) not in home:
        raise ValueError("请先预览并同步知识卡索引")
    order = {}
    for group, line in re.findall(r"^\| ([^|]+) \| (.*) \|$", home.split("<!-- BEGIN")[0], re.M):
        for file in re.findall(r"\]\(([^)]+\.md)\)", line):
            path = nfc("知识库/" + unquote(file))
            if path not in cards:
                raise ValueError("请检查阅读顺序中的卡名 " + path)
            order.setdefault(path, group)
    for key in cards:
        order.setdefault(key, "其他")
    rows, segments = [], {}
    for path, group in order.items():
        card = cards[path]
        refs = []
        section = card.text.split("## 来源\n", 1)[1].split("\n## 关联", 1)[0]
        for line in section.splitlines():
            for target, label in WIKI.findall(line):
                key = target.partition("#")[2]
                zh = key in card.translations
                if key not in segments or (zh and "chinese" not in segments[key]):
                    segments[key] = segment(key, zh)
                refs.append(dict(key=key, pages=label.split(" · ")[0],
                                 note=line.split("]]", 1)[-1].strip().removeprefix("（").removesuffix("）"),
                                 zh=zh))
        extra = re.findall(r"(?m)^- 对读 · \[([^\]]+)\]\((https://[^)]+)\)", section)
        rows.append(dict(extra=extra, title=card.title, group=group, body=card.body.strip(), tags=card.tags,
                         aliases=card.aliases, status=card.meta["verification"], date=card.meta["verified_at"],
                         href=quote(Path(path).name), refs=refs, peers=list(card.peers.values())))
    return dict(cards=rows, sources=segments, **annotations()), fingerprint([HERE / "README.md", *(ROOT / p for p in cards)])


def render(data, signature):
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c")
    return PAGE.replace("__SIGNATURE__", signature).replace("__PAYLOAD__", payload)


PAGE = r'''<!doctype html>
<html lang="zh-Hans">
<head>
<meta charset="utf-8">
<meta name="knowledge-revision" content="__SIGNATURE__">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<title>弗洛伊德知识库</title>
<style>
:root{--paper:#faf9f3;--fill:#f2efe5;--ink:#242d29;--muted:#646961;--line:#d7d4c7;--red:#923820;--accent:#224b41;--hi:#fae1aa;--serif:Baskerville,"Songti SC","Noto Serif CJK SC",serif}
@media(prefers-color-scheme:dark){:root{--paper:#1d211f;--fill:#272e29;--ink:#f1ede2;--muted:#b6b8ae;--line:#465049;--red:#ffa48a;--accent:#a7d7c5;--hi:#76511e}}
*{box-sizing:border-box}
body{margin:0 auto;background:var(--paper);color:var(--ink);font:15px/1.65 "PingFang SC","Microsoft Yahei",sans-serif;max-width:1440px;--pad:clamp(20px,4.7vw,76px)}
a,button{color:var(--red);cursor:pointer;text-underline-offset:4px}
button,input,select{font:inherit;background:none;border:none;padding:0}
input,select{color:var(--ink);min-width:0}
:focus-visible{outline:2px solid var(--red);outline-offset:2px}
header,main{margin:0 var(--pad)}
header{display:flex;align-items:center;justify-content:space-between;border-top:5px solid var(--accent);border-bottom:1px solid var(--ink);height:97px;gap:12px}
h1,h2,h3,p{margin:0}
h1{font:600 clamp(24px,2.7vw,38px)/1.3 var(--serif);letter-spacing:.07em}
.headnote{font:13px/1.6 var(--serif);letter-spacing:.17em;color:var(--red)}
#counts{font-size:14px;color:var(--muted);text-align:right}
main{display:grid;grid-template-columns:minmax(308px,31%) 1fr;height:calc(100dvh - 97px)}
aside{min-height:0;display:flex;flex-direction:column;border-right:1px solid var(--line);padding-right:clamp(18px,2vw,36px)}
#tools{padding:24px 0 12px}
#q{width:100%;border:1px solid var(--muted);padding:11px 12px;background:var(--paper);font-size:16px;border-radius:3px}
#scope{display:flex;margin-bottom:12px;border-bottom:1px solid var(--line);gap:20px}
#scope button{padding:0 2px 7px;color:var(--muted)}
#scope [aria-pressed=true]{color:var(--red);box-shadow:0 2px var(--red);font-weight:600}
#page>code{display:block;overflow-wrap:anywhere}
#page>code+#body{white-space:pre-wrap;margin-block:14px}
#filters{display:grid;grid-template-columns:1fr 42%;gap:9px;margin-top:9px}
select{border:1px solid var(--line);border-radius:3px;padding:8px 5px;font-size:14px}
#counter{margin-top:12px;display:flex;align-items:center;justify-content:space-between;font-size:13px;color:var(--muted)}
#list,article{overflow:auto;overscroll-behavior:contain;scrollbar-width:thin;overflow-wrap:anywhere}
#list{border-top:1px solid var(--line);padding-bottom:40px}
#list button{width:100%;text-align:left;display:block;padding:15px 12px;border-bottom:1px solid var(--line);color:var(--ink);line-height:1.5;font-size:16px}
#list button:focus-visible{outline-offset:-3px}
#list button:hover,summary:hover{background:var(--fill)}
#list button[aria-current=true]{box-shadow:inset 3px 0 var(--red);background:var(--fill);color:var(--red)}
#list small{display:block;color:var(--muted);font-size:12px;margin-bottom:5px}
article{padding:clamp(24px,3.2vw,50px) 8px 90px clamp(26px,4.5vw,76px)}
article>*{margin-inline:auto;max-width:790px}
#eyebrow{display:flex;justify-content:space-between;gap:12px;color:var(--red);font-size:14px}
#eyebrow span:last-child{color:var(--muted);font-size:13px}
h2{font:600 clamp(25px,2.27vw,35px)/1.45 var(--serif);margin-block:12px 20px;text-wrap:balance}
#body{font:18px/1.95 var(--serif);text-align:justify}
#body p{margin-bottom:.85em}
#body strong{color:var(--accent)}
#body ul{padding-left:1.2em}
#tags{color:var(--muted);font-size:13px;margin:15px auto;line-height:2}
#tags button{color:var(--muted);margin-right:1.2em}
#tags button:hover,.peer:hover{text-decoration:underline}
h3{font:600 19px/1.5 var(--serif);color:var(--accent);border-bottom:1px solid var(--ink);padding:10px 0;margin-top:20px}
details{border-bottom:1px solid var(--line)}
summary{list-style:none;cursor:pointer;padding:14px 28px 13px 0;position:relative;line-height:1.65}
summary::-webkit-details-marker{display:none}
summary:after{content:"＋";position:absolute;right:4px;top:15px;color:var(--red)}
details[open]>summary:after{content:"−"}
.loc{display:flex;flex-wrap:wrap;gap:3px 15px;align-items:baseline;color:var(--red);margin-bottom:3px;font-family:Georgia,serif}
code{font:12px/1.55 ui-monospace,monospace;color:var(--muted)}
.passage{font:17px/1.85 var(--serif);padding:18px;background:var(--fill);margin-bottom:12px;white-space:pre-wrap}
.passage a{display:block;font:13px/1.5 sans-serif;margin-bottom:10px}
img{display:block;max-width:100%;max-height:320px;margin:15px auto}
.peer{display:block;text-align:left;border-bottom:1px solid var(--line);width:100%;padding:11px 0;font-size:16px}
#links{margin-top:28px;display:flex;justify-content:space-between;gap:8px;font-size:13px}
mark{background:var(--hi);color:inherit}
#empty{padding:2em 0;color:var(--muted)}
#back{display:none}
[hidden]{display:none!important}
@media(max-width:760px){
body{--pad:18px}
header{height:79px;border-top-width:4px}.headnote{font-size:9px;letter-spacing:.08em}#counts{font-size:12px;white-space:nowrap}#counts .themes{display:none}
header h1{font-size:clamp(19px,5.7vw,28px);white-space:nowrap}
header .headnote{max-width:55vw;line-height:1.3}
#counts .passage-count{display:none}
main{display:block;height:auto}
aside{border:0;padding:0}#tools{padding-top:16px}#list,article{overflow:visible}
article{padding:0 0 50px}#body{font-size:17px}
body.reading aside,body:not(.reading) article{display:none}
#back{display:block;position:sticky;top:0;background:var(--paper);padding:13px 0;width:100%;text-align:left;border-bottom:1px solid var(--line);margin-bottom:20px;z-index:1}
#eyebrow{font-size:13px}
.passage{font-size:16px;padding:13px}
}
</style>
</head>
<body>
<header><div><div class="headnote">SIGMUND FREUD　/　GESAMMELTE WERKE</div><h1>弗洛伊德知识库</h1></div><div id="counts"></div></header>
<main>
<aside aria-label="检索">
<div id="tools">
<div id="scope" role="group" aria-label="检索范围"><button id="cardsTab">知识卡</button><button id="notesTab">全部注释</button></div>
<input type="search" id="q" aria-label="检索知识卡、引文或注释" placeholder="搜原词、中文、篇名或段号" autocomplete="off">
<div id="filters"><select id="topic" aria-label="阅读主题"><option value="">全部主题</option></select><select id="kind" aria-label="注释类型或所引篇目" hidden><option value="">全部类型和篇目</option></select><select id="volume" aria-label="来源卷"><option value="">全部卷次</option></select></div>
<div id="counter"><span role="status" id="status"></span><button id="reset">清除筛选</button></div>
</div>
<nav id="list" aria-label="知识卡目录"></nav>
</aside>
<article aria-label="阅读区">
<button id="back">← 返回目录</button>
<div id="page"></div>
</article>
</main>
<script id="data" type="application/json">__PAYLOAD__</script>
<script>
const $=s=>document.querySelector(s);
const {cards,sources,online,notes=[],works={}}=JSON.parse($('#data').textContent);
const q=$('#q'), topic=$('#topic'), volume=$('#volume'), list=$('#list'), page=$('#page');
const narrow=matchMedia('(max-width:760px)');
const el=(tag,text,cls)=>{const n=document.createElement(tag);if(text!=null)n.textContent=text;if(cls)n.className=cls;return n};
if(online){
 const back=el('a','← 返回阅读版知识库');back.href='index.html';$('.headnote').replaceChildren(back);
}
const byTitle=new Map(cards.map(c=>[c.title,c]));
const volumes=c=>c.tags.filter(s=>s.startsWith('GW/')).map(s=>s.slice(3));
const fold=s=>s.normalize('NFKC').toLowerCase().replaceAll('ß','ss').replace(/[ \n\t]+/g,' ');
const groups=[...new Set(cards.map(c=>c.group))];
groups.forEach(s=>topic.add(new Option(s,s)));
const order='I II-III IV V VI VII VIII IX X XI XII XIII XIV XV XVI XVII Nachtragsband'.split(' ');
[...new Set(cards.flatMap(volumes))].sort((a,b)=>order.indexOf(a)-order.indexOf(b)).forEach(v=>volume.add(new Option(v==='Nachtragsband'?'补遗卷':'GW '+v,v)));
const count=el('div',cards.length+' 张知识卡');
count.append(el('span','　'+groups.length+' 个主题','themes'));
const noteCount=el('div',notes.length+' 条注释');
noteCount.prepend(el('span',Object.keys(sources).length+' 个引文段落 · ','passage-count'));
$('#counts').append(count,noteCount);
for(const [key,s] of Object.entries(sources))s.search=fold([key,s.name,s.original,s.chinese].join(' '));
for(const c of cards){
 c.head=fold([c.title,...c.aliases,...c.tags].join(' '));
 c.info=fold([c.body.replaceAll('*',''),c.group,...c.refs.map(r=>[r.note,r.key,r.pages,sources[r.key].name].join(' '))].join(' '));
}
let shown=[],active=null,words=[],listY=0;
const cardsTab=$('#cardsTab'), notesTab=$('#notesTab'), kind=$('#kind');
const byNoteId=new Map();
const mentions=new Map(), notesFor=new Map();
for(const c of cards)for(const ref of c.refs){
 if(!mentions.has(ref.key))mentions.set(ref.key,[]);
 mentions.get(ref.key).push(c);
}
const bookNames=new Map();
for(const n of notes){
 const work=works[n.work];
 n.label=n.number?'原注 '+n.number:n.kind==='项目编者注'?(n.onOriginal?'原文篇首':'译稿篇首')+' · '+n.kind:n.kind;
 // 同段的第一条译注沿用原链接，其余按出现次序另编。
 const base='注释/'+(n.ids[0]||n.work)+'/'+n.kind+(n.onOriginal?'/原文':'');
 n.route=base;
 for(let i=2;byNoteId.has(n.route);i++){
   n.route=base+'/'+i;
   n.label=n.kind+' '+i;
 }
 byNoteId.set(n.route,n);
 n.books=[...new Set(Array.from(n.zh.matchAll(/《([^《》\n]+)》/gu),m=>m[1]))];
 for(const name of n.books)bookNames.set(name,(bookNames.get(name)||0)+1);
 n.search=fold([work.name,n.work,n.label,n.kind,n.anchor,...n.ids,n.zh,n.original].join(' '));
 for(const id of n.ids){
   if(!notesFor.has(id))notesFor.set(id,[]);
   notesFor.get(id).push(n);
 }
}
for(const name of new Set(notes.map(n=>n.kind)))kind.add(new Option(name,name));
const titles=el('optgroup');titles.label='按注中书名号检索（含篇名、刊名）';
for(const [title,number] of [...bookNames].sort((a,b)=>b[1]-a[1]||a[0].localeCompare(b[0],'zh'))){
 titles.append(new Option('《'+title+'》 · '+number,'书/'+title));
}
kind.append(titles);
let inNotes=false;
function mode(on){
 inNotes=on;topic.hidden=on;kind.hidden=!on;
 notesTab.setAttribute('aria-pressed',String(on));cardsTab.setAttribute('aria-pressed',String(!on));
 q.placeholder=on?'搜注释、书名、篇名或段号':'搜原词、中文、篇名或段号';
 list.setAttribute('aria-label',on?'注释目录':'知识卡目录');
}
function noteLink(path,id){
 if(!path)return null;
 return (online?path.replace(/\.md$/,'.html'):path)+(id?'#'+id:'');
}
function noteView(n){
 const w=works[n.work],pages=[...new Set(n.pages.flatMap(p=>p.split(',')))];
 const loc=w.volume==='Nachtragsband'?'补遗初稿，页码待核':'GW '+w.volume+(pages.length?'，'+pages.join('、'):'');
 const eyebrow=el('div');eyebrow.id='eyebrow';
 eyebrow.append(el('span',loc),el('span',n.label));
 const title=el('h2');marked(title,w.name);
 page.append(eyebrow,title,el('code',n.ids.join(' · ')||n.work));
 const box=el('div');box.id='body';marked(box,n.zh);page.append(box);
 if(n.original){const orig=el('div',null,'passage');marked(orig,n.original);page.append(orig)}
 const links=el('div');links.id='links';
 const target=n.inline||n.ids[0];
 if(!n.onOriginal)links.append(link('查看译稿 ↗',noteLink(w.zh,target)));
 if((n.original||n.onOriginal)&&w.source)links.append(link('查看原文 ↗',noteLink(w.source,target)));
 if(n.anchor&&n.anchor!==target)links.append(link('引注处 ↗',noteLink(w.zh,n.anchor.endsWith('-title')?'':n.anchor)));
 page.append(links);
 if(n.books.length){
   page.append(el('h3','注中书名、篇名与刊名'));
   for(const name of n.books){
     const b=el('button','《'+name+'》 · '+bookNames.get(name)+' 条','peer');
     b.onclick=()=>{reset();kind.value='书/'+name;update()};page.append(b);
   }
 }
 const related=[...new Set(n.ids.flatMap(id=>mentions.get(id)||[]))];
 if(related.length){
  page.append(el('h3','引用本段的知识卡'));
  for(const c of related){const b=el('button',c.title,'peer');b.onclick=()=>jump(c);page.append(b)}
 }
}
function noteList(target){
 shown=notes.filter(n=>(!volume.value||works[n.work].volume===volume.value)
  &&(!kind.value||n.kind===kind.value||(kind.value.startsWith('书/')&&n.books.includes(kind.value.slice(2))))
  &&words.every(w=>n.search.includes(w)));
 $('#status').textContent=shown.length+' / '+notes.length+' 条';
 if(!shown.length){
   const p=el('p','未找到匹配项。可缩短检索词或清除筛选。');p.id='empty';list.append(p);
 }
 let end=0;
 function more(){
  const stop=Math.min(shown.length,end+80);
  for(;end<stop;end++){
   const n=shown[end],w=works[n.work],b=el('button');
   b.card=n;b.append(el('small',(w.volume==='Nachtragsband'?'补遗':'GW '+w.volume)+' · '+n.label+' · '+w.name));
   let text=n.zh.replace(/^\[?注\d+\]?\s*/,'').replace(/\s+/g,' ');
   const term=words.find(w=>fold(text).includes(w))||words.find(w=>n.original&&fold(n.original).includes(w));
   if(term&&!fold(text).includes(term))text=n.original.replace(/\s+/g,' ');
   const from=term?Math.max(0,fold(text).indexOf(term)-15):0;
   marked(b,(from?'…':'')+text.slice(from,from+60)+(text.length>from+60?'…':''));
   b.onclick=()=>jump(n);list.append(b);
  }
 }
 do{more()}while(target&&shown.indexOf(target)>=end);
 if(end<shown.length){
  const b=el('button','显示更多注释 ↓');b.onclick=()=>{b.remove();more();if(end<shown.length)list.append(b)};list.append(b);
 }
 read(target||shown[0]);
 if(target)list.querySelector('[aria-current=true]')?.scrollIntoView({block:'nearest'});
}
cardsTab.onclick=()=>{mode(false);update()};
notesTab.onclick=()=>{mode(true);update()};
kind.onchange=update;
mode(false);

function marked(parent,s){
 const tokens=q.value.trim().split(/\s+/u).filter(Boolean);
 if(!tokens.length){parent.append(s);return}
 const rx=new RegExp(tokens.map(t=>t.replace(/[.*+?^\x24{}()|[\]\\]/g,'\\$&')).join('|'),'igu');
 let start=0;
 for(const match of s.matchAll(rx)){
   parent.append(s.slice(start,match.index),el('mark',match[0]));start=match.index+match[0].length;
 }
 parent.append(s.slice(start));
}
function link(label,href){
 const a=el('a',label);a.href=href;a.target='_blank';a.rel='noopener';return a
}
function jump(c){
 if(narrow.matches&&!document.body.classList.contains('reading'))listY=scrollY;
 const hash='#'+encodeURIComponent(c.work?c.route:c.title);
 if(Boolean(c.work)!==inNotes)mode(Boolean(c.work));
 if(location.hash!==hash)history.pushState(null,'',hash);
 if(!shown.includes(c)||!Array.from(list.children).some(b=>b.card===c)){reset();filter(c)}else read(c);
 if(!narrow.matches)list.querySelector('[aria-current=true]')?.scrollIntoView({block:'nearest'});
 document.body.classList.add('reading');
 if(narrow.matches)scrollTo(0,0);
}
function read(c){
 active=c;page.replaceChildren();$('article').scrollTop=0;
 for(const b of list.querySelectorAll('button'))b.setAttribute('aria-current',String(b.card===c));
 if(!c){page.append(el('h2',inNotes?'没有符合条件的注释':'没有符合条件的知识卡'),el('p','试试缩短检索词，或清除筛选。'));return}
 if(inNotes){noteView(c);return}
 const eyebrow=el('div');eyebrow.id='eyebrow';
 eyebrow.append(el('span',c.group),el('span',c.status+'　'+c.date));
 const heading=el('h2');marked(heading,c.title);page.append(eyebrow,heading);
 const body=el('div');body.id='body';
 function prose(n,s){
   for(const t of s.split(/(\*\*[^*]+\*\*|\*[^*]+\*)/g)){
     if(t.startsWith('*')){const v=el(t.startsWith('**')?'strong':'em');marked(v,t.replaceAll('*',''));n.append(v)}
     else marked(n,t);
   }
 }
 for(const chunk of c.body.split(/\n\n+/)){
  if(chunk.startsWith('- ')){const ul=el('ul');for(const t of chunk.split('\n')){const li=el('li');prose(li,t.replace(/^- /,''));ul.append(li)}body.append(ul)}
  else{const p=el('p');prose(p,chunk);body.append(p)}
 }
 page.append(body);
 const tags=el('div');tags.id='tags';
 for(const tag of c.tags.filter(t=>!t.startsWith('GW/'))){
   const b=el('button','#'+tag.split('/').slice(1).join('/'));
   b.title=tag;b.onclick=()=>{reset();q.value=tag;update()};tags.append(b);
 }
 if(c.aliases.length)tags.append(el('div',c.aliases.join('　·　')));
 page.append(tags,el('h3','原译对读　'+c.refs.length));
 const preferred=r=>words.length>0&&words.every(w=>fold(r.key).includes(w));
 const rank=r=>preferred(r)?0:words.some(w=>sources[r.key].search.includes(w))?1:2;
 for(const r of [...c.refs].sort((a,b)=>rank(a)-rank(b))){
  const s=sources[r.key],details=el('details'),summary=el('summary'),line=el('div',null,'loc');
  line.append(el('span',r.pages),el('code',r.key));summary.append(line);marked(summary,r.note);
  details.append(summary);
  if(rank(r)===1&&!words.some(w=>c.head.includes(w)||c.info.includes(w)))line.append(el('small','段内匹配'));
  function passage(title,href,text){
    const box=el('div',null,'passage');
    box.append(href?link(title+' ↗',href):el('div',title+'（节选）'));
    for(const part of text.split(/(<u>[\s\S]*?<\/u>)/g)){
      if(part.startsWith('<u>')){const u=el('u');marked(u,part.slice(3,-4));box.append(u)}
      else marked(box,part);
    }
    details.append(box);
  }
  passage('原文 · '+s.name,s.path,s.original);
  for(const [alt,png] of s.images||[]){const img=el('img');img.src='data:image/png;base64,'+png;img.alt=alt;details.append(img)}
  if(r.zh)passage('同段译稿',s.zhPath,s.chinese);
  for(const n of notesFor.get(r.key)||[]){
    const b=el('button','查看完整注释 · '+n.label,'peer');b.onclick=()=>jump(n);details.append(b);
  }
  details.open=preferred(r)&&words[0].length>=13;page.append(details);
 }
 if(c.extra?.length){
   page.append(el('h3','对读资料'));
   for(const [label,url] of c.extra){const a=link(label+' ↗',url);a.className='peer';page.append(a)}
 }
 if(c.peers.length)page.append(el('h3','关联阅读'));
 for(const name of c.peers){const b=el('button','→　'+name,'peer');b.onclick=()=>jump(byTitle.get(name));page.append(b)}
 const links=el('div');links.id='links';links.append(link(online?'在阅读版打开知识卡':'知识卡原件',c.href),link('术语总表','../术语表/弗洛伊德全集术语表.html'));page.append(links);
}
function filter(target){
 words=fold(q.value.trim()).split(' ').filter(Boolean);
 list.replaceChildren();list.scrollTop=0;
 if(inNotes){noteList(target);return}
 const score=c=>words.reduce((n,w)=>n+(c.head.includes(w)?3:c.info.includes(w)?2:0),0);
 shown=cards.filter(c=>(!topic.value||c.group===topic.value)&&(!volume.value||volumes(c).includes(volume.value))&&words.every(w=>c.head.includes(w)||c.info.includes(w)||c.refs.some(r=>sources[r.key].search.includes(w)))).sort((a,b)=>score(b)-score(a));
 $('#status').textContent=shown.length+' / '+cards.length+' 张';
 for(const c of shown){
   const b=el('button');b.card=c;b.append(el('small',c.group+'　·　'+volumes(c).map(v=>v==='Nachtragsband'?'补遗':v).join(' / ')));
   marked(b,c.title);b.onclick=()=>jump(c);list.append(b);
 }
 if(!shown.length){const p=el('p','未找到匹配项。可缩短检索词或清除筛选。');p.id='empty';list.append(p)}
 read(target||shown[0]);
}
function reset(){q.value=topic.value=kind.value=volume.value=''}
function update(){
 history.replaceState(null,'',location.href.split('#')[0]+(inNotes?'#注释':''));
 document.body.classList.remove('reading');filter();
 if(narrow.matches)scrollTo(0,0);
}
function restore(){
 let name='';try{name=decodeURIComponent(location.hash.slice(1))}catch{}
 const c=byTitle.get(name)||byNoteId.get(name);
 mode(Boolean(c?.work)||name==='注释');
 if(c)reset();
 filter(c);document.body.classList.toggle('reading',Boolean(c));
 if(narrow.matches)scrollTo(0,c?0:listY);
}
$('#back').onclick=()=>{document.body.classList.remove('reading');history.replaceState(null,'',location.href.split('#')[0]+(inNotes?'#注释':''));scrollTo(0,listY)};
$('#reset').onclick=()=>{reset();update();q.focus()};
q.oninput=update;volume.onchange=topic.onchange=update;
q.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing&&shown.length)jump(shown[0])};
window.addEventListener('popstate',restore);
restore();
</script>
</body>
</html>
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="只检查离线检索页是否与知识卡、原文和译稿同步")
    args = parser.parse_args()
    dest = HERE / "检索.html"
    if dest.is_symlink():
        raise SystemExit("请核实检索页的实际位置")
    result = render(*collect()).encode("utf-8")
    if dest.is_file() and dest.read_bytes() == result:
        print("离线检索页已同步")
    elif args.check:
        raise SystemExit("离线检索页待更新")
    else:
        dest.write_bytes(result)
        print("已生成", dest)


if __name__ == "__main__":
    main()
