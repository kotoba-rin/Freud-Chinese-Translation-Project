#!/usr/bin/env python3
"""从经过校验的知识卡、原文和译稿生成单文件离线检索页。"""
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
from freud_corpus import nfc, resolve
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
    return html.unescape(raw.strip().replace("**", "").strip("*"))


def segment(key, translated):
    work, draft = work_for(key.rsplit("-", 1)[0])
    b = work.block(key)
    result = dict(original=preview(b.body), name=preview(work.title),
                  path="../" + quote(work.source) + "#" + key)
    if translated:
        result.update(chinese=preview(draft[1][key].body),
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
        rows.append(dict(title=card.title, group=group, body=card.body.strip(), tags=card.tags,
                         aliases=card.aliases, status=card.meta["verification"], date=card.meta["verified_at"],
                         href=quote(Path(path).name), refs=refs, peers=list(card.peers.values())))
    return dict(cards=rows, sources=segments), fingerprint([HERE / "README.md", *(ROOT / p for p in cards)])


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
<input type="search" id="q" aria-label="检索知识卡和所引段落" placeholder="搜原词、中文、篇名或段号" autocomplete="off">
<div id="filters"><select id="topic" aria-label="阅读主题"><option value="">全部主题</option></select><select id="volume" aria-label="来源卷"><option value="">全部卷次</option></select></div>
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
const {cards,sources,online}=JSON.parse($('#data').textContent);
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
$('#counts').append(count,el('div',Object.keys(sources).length+' 个引文段落'));
for(const [key,s] of Object.entries(sources))s.search=fold([key,s.name,s.original,s.chinese].join(' '));
for(const c of cards){
 c.head=fold([c.title,...c.aliases,...c.tags].join(' '));
 c.info=fold([c.body.replaceAll('*',''),c.group,...c.refs.map(r=>[r.note,r.key,r.pages,sources[r.key].name].join(' '))].join(' '));
}
let shown=[],active=null,words=[],listY=0;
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
 const hash='#'+encodeURIComponent(c.title);
 if(location.hash!==hash)history.pushState(null,'',hash);
 if(!shown.includes(c)){reset();filter(c)}else read(c);
 if(!narrow.matches)list.querySelector('[aria-current=true]')?.scrollIntoView({block:'nearest'});
 document.body.classList.add('reading');
 if(narrow.matches)scrollTo(0,0);
}
function read(c){
 active=c;page.replaceChildren();$('article').scrollTop=0;
 for(const b of list.querySelectorAll('button'))b.setAttribute('aria-current',String(b.card===c));
 if(!c){page.append(el('h2','没有符合条件的知识卡'),el('p','试试缩短检索词，或清除主题和卷次筛选。'));return}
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
    marked(box,text);details.append(box);
  }
  passage('原文 · '+s.name,s.path,s.original);
  for(const [alt,png] of s.images||[]){const img=el('img');img.src='data:image/png;base64,'+png;img.alt=alt;details.append(img)}
  if(r.zh)passage('同段译稿',s.zhPath,s.chinese);
  details.open=preferred(r)&&words[0].length>=13;page.append(details);
 }
 if(c.peers.length)page.append(el('h3','关联阅读'));
 for(const name of c.peers){const b=el('button','→　'+name,'peer');b.onclick=()=>jump(byTitle.get(name));page.append(b)}
 const links=el('div');links.id='links';links.append(link(online?'在阅读版打开知识卡':'知识卡原件',c.href),link('术语总表','../术语表/弗洛伊德全集术语表.html'));page.append(links);
}
function filter(target){
 words=fold(q.value.trim()).split(' ').filter(Boolean);
 const score=c=>words.reduce((n,w)=>n+(c.head.includes(w)?3:c.info.includes(w)?2:0),0);
 shown=cards.filter(c=>(!topic.value||c.group===topic.value)&&(!volume.value||volumes(c).includes(volume.value))&&words.every(w=>c.head.includes(w)||c.info.includes(w)||c.refs.some(r=>sources[r.key].search.includes(w)))).sort((a,b)=>score(b)-score(a));
 $('#status').textContent=shown.length+' / '+cards.length+' 张';
 list.replaceChildren();list.scrollTop=0;
 for(const c of shown){
   const b=el('button');b.card=c;b.append(el('small',c.group+'　·　'+volumes(c).map(v=>v==='Nachtragsband'?'补遗':v).join(' / ')));
   marked(b,c.title);b.onclick=()=>jump(c);list.append(b);
 }
 if(!shown.length){const p=el('p','未找到匹配项。可缩短检索词或清除筛选。');p.id='empty';list.append(p)}
 read(target||shown[0]);
}
function reset(){q.value=topic.value=volume.value=''}
function update(){
 if(location.hash)history.replaceState(null,'',location.href.split('#')[0]);
 document.body.classList.remove('reading');filter();
 if(narrow.matches)scrollTo(0,0);
}
function restore(){
 let name='';try{name=decodeURIComponent(location.hash.slice(1))}catch{}
 const c=byTitle.get(name);
 if(c&&!shown.includes(c))reset();
 filter(c);document.body.classList.toggle('reading',Boolean(c));
 if(narrow.matches)scrollTo(0,c?0:listY);
}
$('#back').onclick=()=>{document.body.classList.remove('reading');history.replaceState(null,'',location.href.split('#')[0]);scrollTo(0,listY)};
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
