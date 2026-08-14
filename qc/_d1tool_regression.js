const fs = require('fs');
const store = new Map();
function makeEl(id) {
  return { id, innerHTML:'', textContent:'', value:'', className:'', style:{},
    children:[], onclick:null, onchange:null, oninput:null, files:[],
    appendChild(c){ this.children.push(c); },
    click(){ this.onclick && this.onclick({target:this}); } };
}
const elements = {};
['stratNav','meta','titleBox','anchorBox','bFocus','bTool','bBor','stemType','notes',
 'btnNext','btnPrev','btnUnDone','progAll','progStrat','msg','annotator','btnExport',
 'btnImport','fileImport'].forEach(i => elements[i] = makeEl(i));
global.localStorage = { getItem: k => store.get(k) ?? null, setItem: (k,v) => store.set(k,v) };
global.document = {
  getElementById: id => elements[id] || null,
  createElement: tag => { const e = makeEl(tag); e.textContent=''; return e; },
  addEventListener: (ev,fn) => { global.__keydown = fn; },
};
let lastBlob = null;
global.URL = { createObjectURL: () => 'blob:x' };
global.Blob = class { constructor(parts){ lastBlob = parts.join(''); } };
global.FileReader = class {};

const html = fs.readFileSync('output/gate_samples/pilot_d1_annotation_tool.html','utf8');
const js = html.match(/<script>([\s\S]*)<\/script>/)[1];
let pass = 0, fail = 0;
function chk(name, cond){ cond ? pass++ : fail++; console.log((cond?'PASS':'FAIL')+' | '+name); }
const boot = js + `
;globalThis.__T = { get idx(){return idx}, filtered, get strat(){return stratFilter},
  state, setLabel, render };
`;
global.window = global;
eval(boot);
const T = globalThis.__T;
const firstTitle = elements.titleBox.textContent;

chk('初始渲染首条标题非空', firstTitle.length > 0);
chk('初始 idx=0', T.idx === 0);
chk('初始视图 1/100', elements.progStrat.textContent.includes('1/100'));

elements.bFocus.click();           // 标 P001=focus,应自动跳第 2 条
chk('点击 focus 后进度 1/100', elements.progAll.innerHTML.includes('<b>1</b>'));
chk('点击后前进到第 2 条', T.idx === 1 && elements.titleBox.textContent !== firstTitle);
chk('localStorage 已写入', (store.get('pilot_d1_v1')||'').includes('"focus"'));

global.__keydown({key:'2', target:{tagName:'BODY'}});   // 键盘 tool
chk('键盘 2 后进度 2/100', elements.progAll.innerHTML.includes('<b>2</b>'));
global.__keydown({key:'3', target:{tagName:'BODY'}});   // borderline
chk('键盘 3 后进度 3/100', elements.progAll.innerHTML.includes('<b>3</b>'));

elements.btnPrev.click();
chk('上一 回到第 3 条', T.idx === 2);
elements.btnNext.click();
chk('下一 回到第 4 条', T.idx === 3);

// 分层筛选:选一个 stratum
const navBtns = elements.stratNav.children;
const someStrat = navBtns[navBtns.length-1].textContent;
navBtns[navBtns.length-1].onclick();
chk('筛选 '+someStrat+' 后视图非空且 idx=0', T.filtered().length>0 && T.idx===0);

elements.btnUnDone.click();        // 跳未标(应落在 UNDONE 视图)
chk('跳未标后 stratFilter=UNDONE', T.strat === 'UNDONE');
chk('跳未标后当前条无标签', !T.filtered()[T.idx] || !T.state[T.filtered()[T.idx].it.pilot_id]);

// 导出
elements.btnExport.onclick();
const rows = (lastBlob||'').replace(/^﻿/,'').split(/\r?\n/);
chk('导出 CSV 101 行(头+100)', rows.length === 101);
chk('CSV 含 3 条已标', (lastBlob.match(/"(focus|tool|borderline)"/g)||[]).length === 3);
console.log(`\n== ${pass} PASS / ${fail} FAIL ==`);
process.exit(fail?1:0);
