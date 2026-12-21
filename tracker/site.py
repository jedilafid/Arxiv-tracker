"""Publish a searchable index while preserving the historical HTML archive."""
from pathlib import Path
from .pipeline import TOPICS

PAGE = """<!doctype html>
<html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>电离层与短波通信 · 论文速递</title>
<style>
body{margin:0 auto;padding:32px 5%;max-width:1000px;background:#f6f8fb;color:#15334b;font:16px/1.65 system-ui}
header,article{border-bottom:1px solid #c6d5e1;padding:18px 0}a{color:#005b78}h1{font-size:1.65em}h2{font-size:1.12em;margin:6px 0}
input,select,button{font:inherit;padding:7px;margin:4px 6px 4px 0;border:1px solid #a9bdca;border-radius:5px;background:white}
small,summary{color:#496480}summary,button{cursor:pointer}article{overflow-wrap:anywhere}p{margin:.45em 0}
</style>
<header><small>arXiv · 更新至 DATESTAMP（UTC，元数据日期）</small>
<h1>电离层与短波通信 · 论文速递</h1>
<input id="query" type="search" placeholder="查找题名、作者或编号" aria-label="搜索">
<select id="topic" aria-label="专题"><option value="">全部专题</option>OPTIONS</select>
<select id="grade" aria-label="等级"><option value="">全部等级</option><option>S</option><option>A</option><option>B</option></select>
<p><a href="datasets.html">数据资源</a> · <a href="history.html">历史日报</a> · <a href="https://github.com/jedilafid/Arxiv-tracker/tree/main/data">下载研究数据</a></p></header>
<p id="status" aria-live="polite">正在载入论文…</p><main></main><button hidden>显示更多</button>
<script>
const el=s=>document.querySelector(s), add=(p,t,s)=>{let n=document.createElement(t);n.textContent=s;p.append(n);return n};
let rows=[],visible=[],size=0;
function more(){
 for(let r of visible.slice(size,size+30)){
  const a=add(el('main'),'article','');
  add(a,'small',[r.published.slice(0,10),r.grade,...r.labels].join(' · '));
  add(add(a,'h2',''),'a',r.title).href=r.url;
  add(a,'small',r.authors+' · '+r.id+'v'+r.version);
  if(r.note)add(a,'p',r.note);
  let d=add(a,'details','');add(d,'summary','原文摘要与资源');add(d,'p',r.abstract);
  for(let u of r.resources)add(d,'a',u+' ').href=u;
 }
 size+=30;el('button').hidden=size>=visible.length;
}
function filter(){
 const q=el('#query').value.toLowerCase(),t=el('#topic').value,g=el('#grade').value;
 visible=rows.filter(r=>(!t||r.topics.includes(t))&&(!g||r.grade===g)&&[r.title,r.authors,r.id,r.doi].join(' ').toLowerCase().includes(q));
 el('#status').textContent=visible.length+' 篇，按首次提交日期排列';el('main').replaceChildren();size=0;more();
}
el('button').onclick=more;
for(let node of document.querySelectorAll('input,select'))node.oninput=filter;
fetch('catalog.json').then(r=>r.json()).then(x=>{rows=x;filter()}).catch(()=>el('#status').textContent='无法读取目录，请稍后重试。');
</script></html>"""


def render(rows, end, save):
    root = Path("docs")
    root.mkdir(exist_ok=True)
    links = [f'<li><a href="archive/{p.name}">{p.stem}</a></li>'
             for p in sorted((root / "archive").glob("*.html"), reverse=True) if p.stem.replace("_", "").isdigit()]
    (root / "history.html").write_text('<!doctype html><meta charset="utf-8"><title>历史日报</title>'
        '<a href="index.html">返回论文速递</a><h1>历史日报</h1><ul>' + "".join(links) + "</ul>", encoding="utf8")
    options = "".join(f'<option value="{k}">{v}</option>' for k, v in TOPICS.items())
    (root / "index.html").write_text(PAGE.replace("DATESTAMP", end).replace("OPTIONS", options), encoding="utf8")
    save(root / "catalog.json", rows)
