# -*- coding: utf-8 -*-
"""s18_precision_html.py — 生成腿1 precision_400 标注 HTML 工具(2026-07-27)
沿用 s15/s9 模板(含 2026-07-25 idx/截断两修复);数据源 precision_400.csv。
任务语义(R4 对齐):TRUE=确为干细胞研究(involvement 真,任何角色)/
FALSE=词法误中(必填 notes 归因)/borderline=拿不准(含/剔双口径)。
盲标纪律:无 LLM 标签内嵌;hit_* 为机械特征不入显示;进度 localStorage。

v2(2026-07-27,round-1 完成后补)——对齐指南「重测:首标 ≥14 天后前 100 条
隐去答案重标 → intra-annotator κ」(ANNOTATION_GUIDELINE.md §流程):
- 冻结计时:round-1 满 400 后可「冻结」,冻结时刻落 localStorage 并显示
  距今天数/retest 解冻日;冻结后 round-1 只读(解冻须输入确认,留痕);
- retest 模式:前 100 条(L1-0001..0100),独立 store,round-1 答案隐去;
  门禁=冻结满 14 天,不足可强制进入(confirm 留痕 retestOverride);
- 导出:main 模式 schema 不变(文件名带战役后缀,如 v33:precision_400_annotation_export_v33.csv);
   retest 模式 pid 加 -r2 后缀(如 -retest_v33.csv;E10 后 v3.3 战役不再启用,
   保留工具能力);
  localStorage 存槽键=precision400_<战役>_<样本指纹8位>,跨版本/跨样本零串槽;
- 导入:通用 CSV 解析,向后兼容 v1 导出;-r2 行进 retest store;
- state v2 {v,annotator,rows,retest,frozenAt,retestOverride,ui},
  v1 平铺格式自动迁移(用户浏览器内已完成 400 条不丢)。

产物:output/gate_samples/precision_400_annotation_tool.html
回归:qc/_l1tool_regression.js"""
import os, json, re
import hashlib
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GS = os.path.join(BASE, 'output', 'gate_samples')
df = pd.read_csv(os.path.join(GS, 'precision_400.csv'), dtype=str).fillna('')

# 存槽/导出文件名隔离(2026-08-11 重筛教训):file:// 在浏览器中视同源,
# 不同版本工具共用 localStorage 键会互相串答(答案按 pid 存,样本不同则错配
# 且破坏盲标)。CAMPAIGN 显式战役标签 + 样本指纹双保险(忘改标签指纹仍隔离)。
CAMPAIGN = 'v33'
FP = hashlib.sha256('|'.join(sorted(df.record_id.astype(str))).encode()).hexdigest()[:8]
LSKEY = f'precision400_{CAMPAIGN}_{FP}'
EXPORT_MAIN = f'precision_400_annotation_export_{CAMPAIGN}.csv'
EXPORT_RETEST = f'precision_400_annotation_export_retest_{CAMPAIGN}.csv'

SC_PHRASE = re.compile(r'\bstem[ -]?cell|pluripotent', re.I)   # 与 s0_screening 同规

items = []
for n, (_, r) in enumerate(df.iterrows(), 1):
    terms = str(r['anchor_text'])
    sc = sorted({t.strip('<> ') for t in re.split(r'><|,\s*', terms) if SC_PHRASE.search(t)})
    items.append({
        'pid': f'L1-{n:04d}', 'record_id': str(r['record_id']),
        'system': r['system'], 'fy': str(r['fy']), 'era': r['era'], 'tier': r['tier'],
        'title': r['title'], 'anchor_text': terms, 'sc_terms': sc,
        'rcdc': str(r['rcdc']), 'escv': str(r['escv_codes']),
        'topic_title': str(r['topic_title'])[:300],
    })

HTML = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>腿1 G1 精度标注工具(precision_400)</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
  :root { --true:#2b8a3e; --true-bg:#d3f9d8; --false:#c92a2a; --false-bg:#ffe3e3;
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
  button:disabled { opacity: .45; cursor: not-allowed; }
  nav { background: #fff; border-bottom: 1px solid var(--line);
        padding: 6px 16px; display: flex; gap: 6px; flex-wrap: wrap; }
  nav button.on { background: #212529; color: #fff; }
  main { max-width: 980px; margin: 14px auto; padding: 0 14px 70px; }
  .card { background: #fff; border: 1px solid var(--line); border-radius: 10px;
          padding: 16px; margin-bottom: 12px; }
  #meta { font-size: 12.5px; color: #495057; margin-bottom: 8px; }
  .badge { display: inline-block; border: 1px solid var(--line); border-radius: 4px;
           padding: 0 5px; margin-right: 5px; background: #f8f9fa; }
  .badge.rt { color: #d9480f; border-color: #d9480f; }
  .badge.lk { color: #d9480f; }
  #titleBox { font-size: 18px; line-height: 1.8; font-weight: 600;
              border: 1px dashed var(--line); border-radius: 8px; padding: 12px; }
  details { margin-top: 8px; font-size: 12.5px; color: #495057; }
  details summary { cursor: pointer; color: #1971c2; }
  details pre { white-space: pre-wrap; word-break: break-all; background: #f8f9fa;
                border-radius: 6px; padding: 8px; max-height: 260px; overflow: auto; }
  .labrow { display: flex; gap: 10px; margin-top: 12px; flex-wrap: wrap; }
  .labrow button { font-size: 15px; padding: 8px 22px; font-weight: 700; }
  #bTrue { background: var(--true-bg); border-color: var(--true); color: var(--true); }
  #bTrue.sel { background: var(--true); color: #fff; }
  #bFalse { background: var(--false-bg); border-color: var(--false); color: var(--false); }
  #bFalse.sel { background: var(--false); color: #fff; }
  #bBor { background: var(--bor-bg); border-color: var(--bor); color: var(--bor); }
  #bBor.sel { background: var(--bor); color: #fff; }
  select, input[type=text] { padding: 6px 9px; border: 1px solid var(--line);
           border-radius: 6px; font-size: 13px; }
  #notes { flex: 1; min-width: 220px; }
  #navrow { display: flex; gap: 8px; margin-top: 12px; align-items: center; }
  #msg { font-size: 12.5px; color: var(--false); min-height: 17px; margin-top: 6px; }
  #freezeWrap { font-size: 12.5px; color: #495057; }
  footer { position: fixed; bottom: 0; left: 0; right: 0; background: #fff;
           border-top: 1px solid var(--line); padding: 6px 16px;
           font-size: 12px; color: var(--grey); }
  .kbd { border: 1px solid var(--line); border-radius: 4px; padding: 0 4px;
         background: #f8f9fa; font-family: monospace; }
  .done-mark { color: var(--true); font-weight: 700; }
</style>
</head>
<body>
<header>
  <h1>腿1 G1 精度标注 <small>400 条 · v2 生成 2026-07-27 · round-1 盲标 → 冻结计时 → ≥14 天 retest 前 100 条(κ)</small></h1>
  <div class="row">
    <span class="prog" id="progAll"></span>
    <span class="prog" id="progStrat"></span>
    <span id="freezeWrap"></span>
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
    <details open><summary>官方锚信息(每行必扫——词法陷阱多只在通道词显形)</summary>
      <pre id="anchorBox"></pre>
    </details>
    <div class="labrow">
      <button id="bTrue">TRUE 确为干研究 <span class="kbd">1</span></button>
      <button id="bFalse">FALSE 词法误中 <span class="kbd">2</span></button>
      <button id="bBor">borderline <span class="kbd">3</span></button>
    </div>
    <div class="labrow">
      <select id="stemType">
        <option value="">stem_type…</option>
        <option>HSC</option><option>MSC</option><option>NSC</option><option>ESC</option>
        <option>iPSC</option><option>CSC</option><option>ADSC</option>
        <option>神经外其他</option><option>不适用</option>
      </select>
      <input type="text" id="notes" placeholder="FALSE 必填误中类型(植物/天文/供应商/教育/脑干/化合物号…);borderline 写卡点">
    </div>
    <div id="navrow">
      <button id="btnPrev">← 上一 <span class="kbd">←</span></button>
      <button id="btnNext">下一 → <span class="kbd">→</span></button>
      <span id="msg"></span>
    </div>
  </div>
</main>
<footer>
  判据(R4 对齐):<b>TRUE=确为干细胞研究(involvement 真,任何角色:聚焦或工具性使用皆可)</b> /
  <b>FALSE=词法误中(非干细胞语境,必填 notes 归因)</b> / borderline=拿不准(含/剔双口径) ·
  快捷键 <span class="kbd">1/2/3</span> 判级,<span class="kbd">←/→</span> 翻页 ·
  流程:round-1 满 400 → <b>冻结</b>(计时起点,round-1 转只读)→ ≥14 天 → <b>RETEST</b> 前 100 条盲重标 →
  导出 retest CSV 算 κ · 进度自动保存
</footer>
<script>
const ITEMS = __ITEMS__;
const RETEST = ITEMS.slice(0, 100);          // 指南:前 100 条重标
const LS = '__LSKEY__';
function fresh(){ return {v:2, annotator:'', rows:{}, retest:{},
                          frozenAt:null, retestOverride:false, ui:null}; }
function loadState(){
  let s;
  try { s = JSON.parse(localStorage.getItem(LS)) || fresh(); }
  catch(e){ s = fresh(); }
  if(!s.rows){                                 // v1 平铺格式迁移
    const rows = {};
    Object.keys(s).forEach(k=>{
      if(/^L1-\\d{4}$/.test(k) && s[k] && typeof s[k]==='object') rows[k]=s[k];
    });
    s = Object.assign(fresh(), {rows});
  }
  return s;
}
let S = loadState();
let mode = 'main', stratFilter = 'ALL', idx = 0;
if(S.ui){ mode = S.ui.mode||'main'; stratFilter = S.ui.strat||'ALL'; idx = S.ui.idx||0; }
const $ = id => document.getElementById(id);

function esc(s){ const d=document.createElement('div'); d.textContent=s??''; return d.innerHTML; }
function store(){ return mode==='retest' ? S.retest : S.rows; }
function listItems(){ return mode==='retest' ? RETEST : ITEMS; }
function stratList(){ return ['ALL','UNDONE',...new Set(listItems().map(i=>i.system))]; }
function filtered(){ return listItems().map((it,i)=>({it,i})).filter(x=>
  stratFilter==='ALL' ? true :
  stratFilter==='UNDONE' ? !store()[x.it.pid]?.label :
  x.it.system===stratFilter); }
function curListItem(){ const f=filtered(); return f.length? f[Math.min(idx,f.length-1)] : null; }
function locked(){ return mode==='main' && !!S.frozenAt; }   // 冻结后 round-1 只读
function save(){ S.ui={mode,strat:stratFilter,idx};
                 localStorage.setItem(LS, JSON.stringify(S)); }
function doneCount(st,list){ return list.filter(i=>st[i.pid]?.label).length; }

function renderNav(){
  $('stratNav').innerHTML='';
  stratList().forEach(s=>{
    const b=document.createElement('button'); b.textContent=s;
    if(s===stratFilter) b.className='on';
    b.onclick=()=>{stratFilter=s; idx=0; save(); render();};
    $('stratNav').appendChild(b);
  });
  const sep=document.createElement('span'); sep.textContent='│';
  $('stratNav').appendChild(sep);
  const rt=document.createElement('button'); rt.textContent='RETEST 前100';
  if(mode==='retest') rt.className='on';
  rt.onclick=()=> (mode==='retest') ? (mode='main', stratFilter='ALL', idx=0, save(), render())
                                    : enterRetest();
  $('stratNav').appendChild(rt);
}
function renderFreeze(){
  const w=$('freezeWrap'); w.innerHTML='';
  const done=doneCount(S.rows, ITEMS);
  if(S.frozenAt){
    const days=(Date.now()-Date.parse(S.frozenAt))/864e5;
    const due=new Date(Date.parse(S.frozenAt)+14*864e5).toISOString().slice(0,10);
    w.innerHTML=`round-1 已冻结(${S.frozenAt.slice(0,10)})· 距今 <b>${days.toFixed(1)}</b> 天 · `+
      `retest 解冻日 <b>${due}</b>`+(days>=14?' · ✅ 可 retest':` · 还差 ${(14-days).toFixed(1)} 天`)+' ';
    const u=document.createElement('button'); u.textContent='解冻';
    u.onclick=()=>{ if(prompt('输入「解冻」确认解除 round-1 冻结(留痕)')==='解冻'){
      S.frozenAt=null; S.retestOverride=false; save(); render(); } };
    w.appendChild(u);
  } else if(done===ITEMS.length){
    const f=document.createElement('button'); f.className='primary';
    f.textContent=`冻结 round-1(${done}/${ITEMS.length} 已完成)`;
    f.onclick=()=>{ if(confirm('冻结后 round-1 变为只读,retest 计时(≥14 天)自此开始。确认?')){
      S.frozenAt=new Date().toISOString(); save(); render(); } };
    w.appendChild(f);
  } else {
    w.textContent=`round-1 完成 ${done}/${ITEMS.length} 后可冻结(retest 计时起点)`;
  }
}
function render(){
  renderNav(); renderFreeze();
  const c=curListItem();
  if(!c){ $('meta').textContent='本筛选无条目'; $('titleBox').textContent=''; return; }
  idx = filtered().findIndex(x=>x.i===c.i);
  const it=c.it, st=store()[it.pid]||{};
  const g=filtered(), lk=locked();
  $('meta').innerHTML = `<b>${it.pid}</b> <span class="badge">${esc(it.system)}</span>`+
    `<span class="badge">${esc(it.era)}</span><span class="badge">FY${esc(it.fy)}</span>`+
    `<span class="badge">${esc(it.tier)}</span><span class="badge">${esc(it.record_id)}</span>`+
    (mode==='retest'?` <span class="badge rt">RETEST · round=2 · 首标已隐去</span>`:'')+
    (lk?` <span class="badge lk">🔒 round-1 已冻结(只读)</span>`:'')+
    (st.label?` <span class="done-mark">✓ 已标 ${st.label}</span>`:'');
  $('titleBox').textContent = it.title;
  $('anchorBox').textContent =
    (it.sc_terms && it.sc_terms.length
      ? '锚相关词(官方词表内含的干细胞词组): '+it.sc_terms.join('; ')
      : '(官方词表未检出干细胞词组——命中来自其他通道,结合标题判断)')+'\\n\\n'+
    (it.rcdc? 'RCDC: '+it.rcdc+'\\n\\n':'')+
    (it.escv? 'euroSciVoc: '+it.escv+'\\n\\n':'')+
    (it.topic_title? 'TOPIC: '+it.topic_title+'\\n\\n':'')+
    (it.anchor_text? 'TERMS/KEYWORDS: '+it.anchor_text:'(无)');
  $('bTrue').className = st.label==='true'?'sel':'';
  $('bFalse').className = st.label==='false'?'sel':'';
  $('bBor').className   = st.label==='borderline'?'sel':'';
  $('stemType').value = st.type||'';
  $('notes').value = st.notes||'';
  $('stemType').disabled = lk; $('notes').disabled = lk;
  $('bTrue').disabled = lk; $('bFalse').disabled = lk; $('bBor').disabled = lk;
  if(mode==='retest')
    $('progAll').innerHTML = `retest 进度 <b>${doneCount(S.retest,RETEST)}</b>/${RETEST.length}`;
  else
    $('progAll').innerHTML = `总进度 <b>${doneCount(S.rows,ITEMS)}</b>/${ITEMS.length}`;
  $('progStrat').textContent = `当前视图 ${g.length? idx+1:0}/${g.length}`;
  $('msg').textContent='';
}
function setLabel(l){
  const c=curListItem(); if(!c) return;
  if(locked()){ $('msg').textContent='round-1 已冻结(只读),如需修改请先解冻'; return; }
  if(l==='false' && !$('stemType').value) $('stemType').value='不适用';
  if(l==='true' && $('stemType').value==='不适用') $('stemType').value='';
  const id=c.it.pid;
  store()[id]={label:l, type:$('stemType').value, notes:$('notes').value};
  save(); next();
}
function saveMeta(){
  const c=curListItem(); if(!c) return;
  if(locked()) return;
  const id=c.it.pid, st=store()[id]||{};
  st.type=$('stemType').value; st.notes=$('notes').value;
  if(st.label) store()[id]=st; else if(st.type||st.notes) store()[id]=st;
  save();
}
function next(){ const g=filtered(); if(idx<g.length-1) idx++; save(); render(); }
function prev(){ if(idx>0) idx--; save(); render(); }
function gotoUndone(){
  stratFilter='UNDONE';
  const f=filtered(); const j=f.findIndex(x=>!store()[x.it.pid]?.label);
  idx = j>=0? j : 0; save(); render();
}
function enterRetest(){
  if(!S.frozenAt){ alert('须先完成 round-1 400 条并点击「冻结 round-1」。'); return; }
  const days=(Date.now()-Date.parse(S.frozenAt))/864e5;
  if(days<14 && !S.retestOverride){
    if(!confirm(`距 round-1 冻结仅 ${days.toFixed(1)} 天(设计 ≥14 天)。\\n确认已满 14 天并进入 retest?(强制进入将留痕)`)) return;
    S.retestOverride=true;
  }
  mode='retest'; stratFilter='ALL'; idx=0; save(); render();
}
$('bTrue').onclick=()=>setLabel('true');
$('bFalse').onclick =()=>setLabel('false');
$('bBor').onclick  =()=>setLabel('borderline');
$('btnNext').onclick=next; $('btnPrev').onclick=prev; $('btnUnDone').onclick=gotoUndone;
$('stemType').onchange=saveMeta; $('notes').oninput=saveMeta;
$('annotator').oninput=function(){ S.annotator=this.value; save(); };
document.addEventListener('keydown',e=>{
  if(['INPUT','SELECT','TEXTAREA'].includes(e.target.tagName)) return;
  if(e.key==='1') setLabel('true'); else if(e.key==='2') setLabel('false');
  else if(e.key==='3') setLabel('borderline');
  else if(e.key==='ArrowRight') next(); else if(e.key==='ArrowLeft') prev();
});
function parseCSV(text){
  if(text.charCodeAt(0)===0xFEFF) text=text.slice(1);
  const out=[]; let row=[], field='', inQ=false;
  for(let i=0;i<text.length;i++){
    const c=text[i];
    if(inQ){
      if(c==='"'){ if(text[i+1]==='"'){ field+='"'; i++; } else inQ=false; }
      else field+=c;
    } else {
      if(c==='"') inQ=true;
      else if(c===','){ row.push(field); field=''; }
      else if(c==='\\n'){ row.push(field); out.push(row); row=[]; field=''; }
      else if(c!=='\\r') field+=c;
    }
  }
  if(field!==''||row.length){ row.push(field); out.push(row); }
  return out;
}
function importCSV(text){
  const rows=parseCSV(text); if(!rows.length) return 0;
  const head=rows[0], ci=n=>head.indexOf(n);
  let nM=0,nR=0,nSkip=0;
  rows.slice(1).forEach(r=>{
    const pid=(r[ci('pid')]||'').trim(); if(!pid) return;
    const base=pid.endsWith('-r2')? pid.slice(0,-3):pid;
    if(!ITEMS.find(i=>i.pid===base)) return;
    const ent={label:r[ci('adj_label')]||'', type:r[ci('stem_type')]||'',
               notes:r[ci('notes')]||''};
    if(!ent.label && !ent.type && !ent.notes){ nSkip++; return; }
    if(pid.endsWith('-r2')){ S.retest[base]=ent; nR++; }
    else { S.rows[base]=ent; nM++; }
  });
  save(); render();
  $('msg').textContent=`导入 round-1 ${nM} 条 / retest ${nR} 条(空行跳过 ${nSkip})`;
  return nM+nR;
}
$('btnExport').onclick=()=>{
  const who=$('annotator').value||S.annotator||'anon';
  const isR = mode==='retest';
  const list = isR? RETEST : ITEMS;
  const st = isR? S.retest : S.rows;
  const rows=[['pid','record_id','adj_label','stem_type','notes','annotator','ts']];
  list.forEach(it=>{
    const e=st[it.pid]||{};
    rows.push([isR? it.pid+'-r2' : it.pid, it.record_id, e.label||'', e.type||'',
               e.notes||'', who, new Date().toISOString()]);
  });
  const csv=rows.map(r=>r.map(x=>'"'+String(x).replaceAll('"','""')+'"').join(',')).join('\\n');
  const blob=new Blob(['\\ufeff'+csv],{type:'text/csv;charset=utf-8'});
  const a=document.createElement('a'); a.href=URL.createObjectURL(blob);
  a.download=isR? '__EXPORT_RETEST__'
                : '__EXPORT_MAIN__';
  a.click();
  const badFalse=list.filter(it=>{const e=st[it.pid];return e?.label==='false'&&!(e.notes||'').trim();}).length;
  const badTrue=list.filter(it=>{const e=st[it.pid];return e?.label==='true'&&(!e.type||e.type==='不适用');}).length;
  $('msg').textContent='已导出 '+(rows.length-1)+' 行'+(isR?'(retest,-r2)':'')
    +(badFalse?`;警示:FALSE 无 notes ${badFalse} 条`:'')
    +(badTrue?`;警示:TRUE 未定类型 ${badTrue} 条`:'');
};
$('btnImport').onclick=()=>$('fileImport').click();
$('fileImport').onchange=e=>{
  const f=e.target.files[0]; if(!f) return;
  const rd=new FileReader();
  rd.onload=()=>importCSV(String(rd.result));
  rd.readAsText(f,'utf-8');
  e.target.value='';
};
render();
</script>
</body>
</html>
"""

html = HTML.replace('__ITEMS__', json.dumps(items, ensure_ascii=False))
html = (html.replace('__LSKEY__', LSKEY)
            .replace('__EXPORT_MAIN__', EXPORT_MAIN)
            .replace('__EXPORT_RETEST__', EXPORT_RETEST))
assert 'llm_' not in html.lower(), 'LLM 字段泄漏检查失败'
out = os.path.join(GS, 'precision_400_annotation_tool.html')
with open(out, 'w', encoding='utf-8') as f:
    f.write(html)
print('written:', out, '| items:', len(items), '| size KB:', len(html) // 1024)
