# -*- coding: utf-8 -*-
"""
s9_pilot_html.py — 生成 D1 试点盲标 HTML 工具(2026-07-24)
风格沿用 fund/title_pipeline/output/reports/e7_annotation_tool.html;数据内嵌 pilot_d1_100_blind.csv;
盲标纪律:不含任何 LLM 标签。导出 CSV 供 pilot_compare.py 直接消费。
"""
import os, json, re
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GS = os.path.join(BASE, 'output', 'gate_samples')
df = pd.read_csv(os.path.join(GS, 'pilot_d1_100_blind.csv')).fillna('')

# 锚相关词提取(与 s0_screening.SC_PHRASE 同规):2026-07-25 修复——原 3000 字符截断
# 把按小写排序在后的命中词(如 cancer stem cell)切出显示区,14/100 条锚证据被隐藏。
SC_PHRASE = re.compile(r'\bstem[ -]?cell|pluripotent', re.I)

items = []
for _, r in df.iterrows():
    terms = str(r['anchor_text'])
    sc = sorted({t.strip('<> ') for t in re.split(r'><|,\s*', terms) if SC_PHRASE.search(t)})
    items.append({
        'pilot_id': r['pilot_id'], 'record_id': r['record_id'],
        'system': r['system'], 'fy': r['fy'], 'era': r['era'], 'tier': r['tier'],
        'stratum': r['stratum'], 'title': r['title'],
        'anchor_text': terms, 'sc_terms': sc, 'rcdc': str(r['rcdc'])[:400],
        'topic_title': str(r['topic_title'])[:300],
    })

HTML = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>D1 试点盲标工具(100 条)</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
  :root { --focus:#2b8a3e; --focus-bg:#d3f9d8; --tool:#868e96; --tool-bg:#e9ecef;
          --bor:#e8590c; --bor-bg:#ffe8cc; --line:#dee2e6; --grey:#868e96; }
  * { box-sizing: border-box; }
  body { font-family: "Segoe UI", "Microsoft YaHei", sans-serif; margin: 0;
         background: #f8f9fa; color: #212529; }
  header { background: #fff; border-bottom: 1px solid var(--line);
           padding: 10px 16px; position: sticky; top: 0; z-index: 5; }
  h1 { font-size: 17px; margin: 0 0 6px; }
  h1 small { color: var(--grey); font-weight: normal; font-size: 12px; }
  .row { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; }
  .prog { font-size: 12.5px; color: #495057; }
  .prog b { color: #212529; }
  button { cursor: pointer; border: 1px solid var(--line); background: #fff;
           border-radius: 6px; padding: 5px 12px; font-size: 13px; }
  button:hover { background: #f1f3f5; }
  button.primary { background: #1971c2; color: #fff; border-color: #1971c2; }
  nav { background: #fff; border-bottom: 1px solid var(--line);
        padding: 6px 16px; display: flex; gap: 6px; flex-wrap: wrap; }
  nav button.on { background: #212529; color: #fff; }
  main { max-width: 980px; margin: 14px auto; padding: 0 14px 70px; }
  .card { background: #fff; border: 1px solid var(--line); border-radius: 10px;
          padding: 16px; margin-bottom: 12px; }
  #meta { font-size: 12.5px; color: #495057; margin-bottom: 8px; }
  .badge { display: inline-block; border: 1px solid var(--line); border-radius: 4px;
           padding: 0 5px; margin-right: 5px; background: #f8f9fa; }
  #titleBox { font-size: 18px; line-height: 1.8; font-weight: 600;
              border: 1px dashed var(--line); border-radius: 8px; padding: 12px; }
  details { margin-top: 8px; font-size: 12.5px; color: #495057; }
  details summary { cursor: pointer; color: #1971c2; }
  details pre { white-space: pre-wrap; word-break: break-all; background: #f8f9fa;
                border-radius: 6px; padding: 8px; max-height: 200px; overflow: auto; }
  .labrow { display: flex; gap: 10px; margin-top: 12px; flex-wrap: wrap; }
  .labrow button { font-size: 15px; padding: 8px 22px; font-weight: 700; }
  #bFocus { background: var(--focus-bg); border-color: var(--focus); color: var(--focus); }
  #bFocus.sel { background: var(--focus); color: #fff; }
  #bTool { background: var(--tool-bg); border-color: var(--tool); color: #495057; }
  #bTool.sel { background: var(--tool); color: #fff; }
  #bBor { background: var(--bor-bg); border-color: var(--bor); color: var(--bor); }
  #bBor.sel { background: var(--bor); color: #fff; }
  select, input[type=text] { padding: 6px 9px; border: 1px solid var(--line);
           border-radius: 6px; font-size: 13px; }
  #notes { flex: 1; min-width: 220px; }
  #navrow { display: flex; gap: 8px; margin-top: 12px; align-items: center; }
  #msg { font-size: 12.5px; color: var(--bor); min-height: 17px; margin-top: 6px; }
  footer { position: fixed; bottom: 0; left: 0; right: 0; background: #fff;
           border-top: 1px solid var(--line); padding: 6px 16px;
           font-size: 12px; color: var(--grey); }
  .kbd { border: 1px solid var(--line); border-radius: 4px; padding: 0 4px;
         background: #f8f9fa; font-family: monospace; }
  .done-mark { color: var(--focus); font-weight: 700; }
</style>
</head>
<body>
<header>
  <h1>D1 判据试点盲标 <small>100 条 · 生成 2026-07-25(v2:全量锚文本+锚词直显) · E7' 单人协议 · 判读完成前勿开 LLM 密封文件</small></h1>
  <div class="row">
    <span class="prog" id="progAll"></span>
    <span class="prog" id="progStrat"></span>
  </div>
  <div class="row" style="margin-top:6px">
    <span style="font-size:13px">标注者</span>
    <input type="text" id="annotator" placeholder="姓名/缩写" size="10">
    <button id="btnExport" class="primary">导出 CSV</button>
    <button id="btnImport">导入续标</button>
    <input type="file" id="fileImport" accept=".csv" style="display:none">
    <button id="btnUnDone">跳到未标</button>
  </div>
</header>
<nav id="stratNav"></nav>
<main>
  <div class="card">
    <div id="meta"></div>
    <div id="titleBox"></div>
    <details><summary>官方锚信息(辅助判读,标题为主)</summary>
      <pre id="anchorBox"></pre>
    </details>
    <div class="labrow">
      <button id="bFocus">focus <span class="kbd">1</span></button>
      <button id="bTool">tool <span class="kbd">2</span></button>
      <button id="bBor">borderline <span class="kbd">3</span></button>
    </div>
    <div class="labrow">
      <select id="stemType">
        <option value="">stem_type…</option>
        <option>HSC</option><option>MSC</option><option>NSC</option><option>ESC</option>
        <option>iPSC</option><option>CSC</option><option>ADSC</option>
        <option>神经外其他</option><option>不适用</option>
      </select>
      <input type="text" id="notes" placeholder="notes(可选;borderline 建议注明卡点)">
    </div>
    <div id="navrow">
      <button id="btnPrev">← 上一 <span class="kbd">←</span></button>
      <button id="btnNext">下一 → <span class="kbd">→</span></button>
      <span id="msg"></span>
    </div>
  </div>
</main>
<footer>
  判据:focus=干细胞为研究终点 / tool=仅作工具 / borderline=拿不准 ·
  快捷键 <span class="kbd">1/2/3</span> 判级,<span class="kbd">←/→</span> 翻页 ·
  进度自动保存(localStorage)· 导出 CSV 后发给管线做一致性报告
</footer>
<script>
const ITEMS = __ITEMS__;
const LS = 'pilot_d1_v1';
let state = JSON.parse(localStorage.getItem(LS) || '{}');   // {pilot_id:{label,type,notes}}
let idx = 0, stratFilter = 'ALL';
const $ = id => document.getElementById(id);

function esc(s){ const d=document.createElement('div'); d.textContent=s??''; return d.innerHTML; }
function stratList(){ return ['ALL','UNDONE',...new Set(ITEMS.map(i=>i.stratum))]; }
function filtered(){ return ITEMS.map((it,i)=>({it,i})).filter(x=>
  stratFilter==='ALL' ? true : stratFilter==='UNDONE' ? !state[x.it.pilot_id]?.label : x.it.stratum===stratFilter); }
function curListItem(){ const f=filtered(); return f.length? f[Math.min(idx,f.length-1)] : null; }

function renderNav(){
  $('stratNav').innerHTML='';
  stratList().forEach(s=>{
    const b=document.createElement('button'); b.textContent=s;
    if(s===stratFilter) b.className='on';
    b.onclick=()=>{stratFilter=s; idx=0; render();};
    $('stratNav').appendChild(b);
  });
}
function render(){
  renderNav();
  const c=curListItem();
  if(!c){ $('meta').textContent='本筛选无条目'; $('titleBox').textContent=''; return; }
  idx = filtered().findIndex(x=>x.i===c.i);
  const it=c.it, st=state[it.pilot_id]||{};
  const g=filtered();
  $('meta').innerHTML = `<b>${it.pilot_id}</b> <span class="badge">${esc(it.stratum)}</span>`+
    `<span class="badge">${esc(it.system)}</span><span class="badge">${esc(it.era)}</span>`+
    `<span class="badge">${esc(it.tier)}</span><span class="badge">${esc(it.record_id)}</span>`+
    (st.label?` <span class="done-mark">✓ 已标 ${st.label}</span>`:'');
  $('titleBox').textContent = it.title;
  $('anchorBox').textContent =
    (it.sc_terms && it.sc_terms.length
      ? '锚相关词(官方词表内含的干细胞词组): '+it.sc_terms.join('; ')
      : '(官方词表未检出干细胞词组——锚来自其他通道或噪声,结合标题判断)')+'\\n\\n'+
    (it.rcdc? 'RCDC: '+it.rcdc+'\\n\\n':'')+
    (it.topic_title? 'TOPIC: '+it.topic_title+'\\n\\n':'')+
    (it.anchor_text? 'TERMS/KEYWORDS: '+it.anchor_text:'(无)');
  $('bFocus').className = st.label==='focus'?'sel':'';
  $('bTool').className  = st.label==='tool'?'sel':'';
  $('bBor').className   = st.label==='borderline'?'sel':'';
  $('stemType').value = st.type||'';
  $('notes').value = st.notes||'';
  const done = ITEMS.filter(i=>state[i.pilot_id]?.label).length;
  $('progAll').innerHTML = `总进度 <b>${done}</b>/100`;
  $('progStrat').textContent = `当前视图 ${g.length? idx+1:0}/${g.length}`;
  $('msg').textContent='';
}
function setLabel(l){
  const c=curListItem(); if(!c) return;
  const id=c.it.pilot_id;
  state[id]={label:l, type:$('stemType').value, notes:$('notes').value};
  save(); next();
}
function saveMeta(){
  const c=curListItem(); if(!c) return;
  const id=c.it.pilot_id, st=state[id]||{};
  st.type=$('stemType').value; st.notes=$('notes').value;
  if(st.label) state[id]=st; else if(st.type||st.notes) state[id]=st;
  save();
}
function save(){ localStorage.setItem(LS, JSON.stringify(state)); }
function next(){ const g=filtered(); if(idx<g.length-1) idx++; render(); }
function prev(){ if(idx>0) idx--; render(); }
function gotoUndone(){
  const f=filtered(); const j=f.findIndex(x=>!state[x.it.pilot_id]?.label);
  idx = j>=0? j : 0; stratFilter='UNDONE';
  const j2=filtered().findIndex(x=>!state[x.it.pilot_id]?.label);
  idx = j2>=0? j2 : 0; render();
}
$('bFocus').onclick=()=>setLabel('focus');
$('bTool').onclick =()=>setLabel('tool');
$('bBor').onclick  =()=>setLabel('borderline');
$('btnNext').onclick=next; $('btnPrev').onclick=prev; $('btnUnDone').onclick=gotoUndone;
$('stemType').onchange=saveMeta; $('notes').oninput=saveMeta;
document.addEventListener('keydown',e=>{
  if(['INPUT','SELECT','TEXTAREA'].includes(e.target.tagName)) return;
  if(e.key==='1') setLabel('focus'); else if(e.key==='2') setLabel('tool');
  else if(e.key==='3') setLabel('borderline');
  else if(e.key==='ArrowRight') next(); else if(e.key==='ArrowLeft') prev();
});
$('btnExport').onclick=()=>{
  const who=$('annotator').value||'anon';
  const rows=[['pilot_id','record_id','adj_label','stem_type','notes','annotator','ts']];
  ITEMS.forEach(it=>{
    const st=state[it.pilot_id]||{};
    rows.push([it.pilot_id,it.record_id,st.label||'',st.type||'',st.notes||'',who,
               new Date().toISOString()]);
  });
  const csv=rows.map(r=>r.map(x=>'"'+String(x).replaceAll('"','""')+'"').join(',')).join('\\n');
  const blob=new Blob(['\\ufeff'+csv],{type:'text/csv;charset=utf-8'});
  const a=document.createElement('a'); a.href=URL.createObjectURL(blob);
  a.download='pilot_d1_100_annotation_export.csv'; a.click();
  $('msg').textContent='已导出 '+rows.length-1+' 行';
};
$('btnImport').onclick=()=>$('fileImport').click();
$('fileImport').onchange=e=>{
  const f=e.target.files[0]; if(!f) return;
  const rd=new FileReader();
  rd.onload=()=>{
    const lines=rd.result.split(/\\r?\\n/).slice(1);
    let n=0;
    lines.forEach(l=>{
      const m=l.match(/^"((?:[^"]|"")*)","((?:[^"]|"")*)","((?:[^"]|"")*)","((?:[^"]|"")*)","((?:[^"]|"")*)"/);
      if(!m) return;
      const clean=s=>s.replaceAll('""','"');
      const pid=clean(m[1]);
      if(!ITEMS.find(i=>i.pilot_id===pid)) return;
      state[pid]={label:clean(m[3]),type:clean(m[4]),notes:clean(m[5])}; n++;
    });
    save(); render(); $('msg').textContent=`导入 ${n} 条`;
  };
  rd.readAsText(f,'utf-8');
};
render();
</script>
</body>
</html>
"""

html = HTML.replace('__ITEMS__', json.dumps(items, ensure_ascii=False))
out = os.path.join(GS, 'pilot_d1_annotation_tool.html')
with open(out, 'w', encoding='utf-8') as f:
    f.write(html)
print('written:', out, '| items:', len(items), '| size KB:', len(html)//1024)
