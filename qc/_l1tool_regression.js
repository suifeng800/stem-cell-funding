// 腿1 precision_400 标注工具 DOM 交互回归(2026-07-27 v2;沿用 _d1tool_regression.js 桩法)
// v2 新增:冻结计时 / retest 模式(≥14 天门禁、首标隐去、独立 store、-r2 导出)/ v1 迁移
// 用法:node qc/_l1tool_regression.js(须于仓库根目录运行:以相对路径读 output/gate_samples/precision_400_annotation_tool.html)
const fs = require('fs');
const lsMap = new Map();
function makeEl(id) {
  return { id, innerHTML:'', textContent:'', value:'', className:'', style:{},
    disabled:false, children:[], onclick:null, onchange:null, oninput:null, files:[],
    appendChild(c){ this.children.push(c); },
    click(){ this.onclick && this.onclick({target:this}); } };
}
const elements = {};
['stratNav','meta','titleBox','anchorBox','bTrue','bFalse','bBor','stemType','notes',
 'btnNext','btnPrev','btnUnDone','progAll','progStrat','msg','annotator','btnExport',
 'btnImport','fileImport','freezeWrap'].forEach(i => elements[i] = makeEl(i));
global.localStorage = { getItem: k => lsMap.get(k) ?? null, setItem: (k,v) => lsMap.set(k,v) };
global.document = {
  getElementById: id => elements[id] || null,
  createElement: tag => { const e = makeEl(tag); e.textContent=''; return e; },
  addEventListener: (ev,fn) => { global.__keydown = fn; },
};
let lastBlob = null;
global.URL = { createObjectURL: () => 'blob:x' };
global.Blob = class { constructor(parts){ lastBlob = parts.join(''); } };
global.FileReader = class {};
global.__cf = true;                                    // confirm 返回值开关
global.confirm = () => global.__cf;
global.prompt = () => '解冻';
global.alert = () => {};

const html = fs.readFileSync('output/gate_samples/precision_400_annotation_tool.html','utf8');
const LSKEY = (html.match(/const LS = '([^']+)'/) || [])[1];
if (!LSKEY) throw new Error('HTML 中未找到 const LS 存槽键');
const js = html.match(/<script>([\s\S]*)<\/script>/)[1];
let pass = 0, fail = 0;
function chk(name, cond){ cond ? pass++ : fail++; console.log((cond?'PASS':'FAIL')+' | '+name); }
const boot = js + `
;globalThis.__T = { get idx(){return idx}, filtered, get strat(){return stratFilter},
  get mode(){return mode}, setMode:m=>{mode=m}, S, ITEMS, RETEST,
  setLabel, render, enterRetest, importCSV, save };
`;
global.window = global;
eval(boot);
const T = globalThis.__T;

chk('01 无 llm_ 字段泄漏', !html.toLowerCase().includes('llm_'));
const firstTitle = elements.titleBox.textContent;
chk('02 初始渲染首条标题非空', firstTitle.length > 0);
chk('03 初始 idx=0', T.idx === 0);
chk('04 初始视图 1/400', elements.progStrat.textContent.includes('1/400'));
chk('05 锚信息首行为锚相关词/提示', /锚相关词|官方词表未检出/.test(elements.anchorBox.textContent.split('\n')[0]));

elements.bTrue.click();            // 条1 TRUE → 前进条2
chk('06 TRUE 后进度 1/400', elements.progAll.innerHTML.includes('<b>1</b>'));
chk('07 TRUE 后前进到第 2 条', T.idx === 1 && elements.titleBox.textContent !== firstTitle);
chk('08 localStorage 已写入 true', (lsMap.get(LSKEY)||'').includes('"true"'));

elements.bFalse.click();           // 条2 FALSE(stemType 空)→ 自动「不适用」
// 点击后已前进到条3,可见控件被 render 重置;自动置值须断言存态非可见控件
chk('09 FALSE 自动置 stemType=不适用(存态)', T.S.rows['L1-0002']?.type === '不适用');

elements.stemType.value='不适用';   // 条3:手动放回「不适用」再点 TRUE → 应清空
elements.bTrue.click();
chk('10 TRUE 清空误置的「不适用」', elements.stemType.value === '');

global.__keydown({key:'3', target:{tagName:'BODY'}});   // 条4 borderline
chk('11 键盘 3 后进度 4/400', elements.progAll.innerHTML.includes('<b>4</b>'));

elements.btnPrev.click();
chk('12 上一 回到第 4 条', T.idx === 3);
elements.btnNext.click();
chk('13 下一 回到第 5 条', T.idx === 4);

const navBtns = elements.stratNav.children;
const nihBtn = navBtns.find(b => b.textContent === 'NIH');
nihBtn.onclick();
chk('14 筛选 NIH 后视图非空且 idx=0', T.filtered().length > 0 && T.idx === 0);

elements.btnUnDone.click();
chk('15 跳未标:UNDONE 视图当前条未标', T.strat === 'UNDONE' && !T.S.rows[T.filtered()[T.idx].it.pid]?.label);

elements.btnExport.click();
let lines = lastBlob.replace(/^﻿/, '').split('\n');
chk('16 导出 401 行(头+400)', lines.length === 401);
chk('17 导出含 L1-0001 与 adj_label 头', lastBlob.includes('L1-0001') && lines[0].includes('adj_label'));
chk('18 警示:FALSE 无 notes 1 条', elements.msg.textContent.includes('FALSE 无 notes 1 条'));
chk('19 警示:TRUE 未定类型 2 条(条1/条3)', elements.msg.textContent.includes('TRUE 未定类型 2 条'));

// ---------- v2:冻结计时 ----------
chk('20 未完成时显示冻结前提(无冻结按钮)',
  elements.freezeWrap.textContent.includes('后可冻结') &&
  !elements.freezeWrap.children.some(b => (b.textContent||'').includes('冻结 round-1')));

T.ITEMS.forEach(it => { T.S.rows[it.pid] = {label:'true', type:'HSC', notes:''}; });
T.S.rows['L1-0001'].notes = 'R1笔记';           // 供 retest 隔离性断言
T.setMode('main'); T.render();
const frzBtn = elements.freezeWrap.children.find(b => (b.textContent||'').includes('冻结 round-1'));
chk('21 400/400 后出现冻结按钮', !!frzBtn);
global.__cf = true; frzBtn && frzBtn.click();
// 冻结分支写 innerHTML(浏览器会自动反映到 textContent,桩两属性独立须查 innerHTML)
chk('22 冻结落戳+计时显示(距今/解冻日)', !!T.S.frozenAt &&
  elements.freezeWrap.innerHTML.includes('已冻结') &&
  elements.freezeWrap.innerHTML.includes('距今') &&
  elements.freezeWrap.innerHTML.includes('解冻日'));

elements.stratNav.children.find(b => b.textContent==='ALL').onclick();
elements.bFalse.click();                        // 冻结后试图改条1 → 应被拦
chk('23 冻结后 round-1 只读(label 不变+提示)', T.S.rows['L1-0001'].label === 'true' &&
  elements.msg.textContent.includes('只读'));
chk('24 冻结后判级按钮 disabled', elements.bTrue.disabled === true &&
  elements.bFalse.disabled === true && elements.bBor.disabled === true);

// ---------- v2:retest 门禁(<14 天) ----------
global.__cf = false; T.enterRetest();
chk('25 <14 天且确认取消 → 拒入 retest', T.mode === 'main');
global.__cf = true;  T.enterRetest();
chk('26 强制进入 retest(留痕 override)', T.mode === 'retest' && T.S.retestOverride === true);
chk('27 retest 徽标+进度 0/100', elements.meta.innerHTML.includes('RETEST') &&
  elements.progAll.innerHTML.includes('retest 进度 <b>0</b>/100'));
chk('28 首标已隐去(条1 round-1 已标但无「已标」标记)', !elements.meta.innerHTML.includes('已标'));

elements.bTrue.click();                         // retest 标条1
chk('29 retest 写独立 store', T.S.retest['L1-0001']?.label === 'true');
chk('30 round-1 数据不受影响', T.S.rows['L1-0001'].label === 'true' &&
  T.S.rows['L1-0001'].notes === 'R1笔记');
chk('31 retest 判级按钮可用', elements.bTrue.disabled === false);

elements.btnExport.click();
lines = lastBlob.replace(/^﻿/, '').split('\n');
chk('32 retest 导出 101 行(头+100)且 pid 带 -r2',
  lines.length === 101 && lines[1].includes('L1-0001-r2'));
chk('33 retest 导出提示含 retest', elements.msg.textContent.includes('retest'));

// ---------- v2:导入(混合 round-1/-r2,向后兼容 v1 schema) ----------
const nImp = T.importCSV(
  'pid,record_id,adj_label,stem_type,notes,annotator,ts\n' +
  '"L1-0002-r2","9326403","false","不适用","r2植物","WT","2026-08-10T00:00:00Z"\n' +
  '"L1-0399","x","borderline","","卡点","WT","2026-07-27T00:00:00Z"');
chk('34 importCSV 混合导入返回 2', nImp === 2);
chk('35 -r2 行入 retest store', T.S.retest['L1-0002']?.label === 'false' &&
  T.S.retest['L1-0002'].notes === 'r2植物');
chk('36 普通行入 round-1 store', T.S.rows['L1-0399']?.label === 'borderline');

// ---------- v2:≥14 天免确认直进 ----------
T.setMode('main'); T.S.retestOverride = false;
T.S.frozenAt = new Date(Date.now() - 20*864e5).toISOString();
global.__cf = false;                            // 若调 confirm 会拒入;不应被调
T.enterRetest();
chk('37 ≥14 天免确认直进 retest', T.mode === 'retest' && T.S.retestOverride === false);

// ---------- v2:v1 平铺格式迁移 ----------
lsMap.set(LSKEY, JSON.stringify({
  'L1-0007': {label:'false', type:'不适用', notes:'植物'},
  'L1-0008': {label:'true', type:'HSC', notes:''}
}));
eval(boot);
const T2 = globalThis.__T;
chk('38 v1 平铺格式自动迁移到 rows', T2.S.rows['L1-0007']?.label === 'false' &&
  T2.S.rows['L1-0008']?.label === 'true' && T2.S.v === 2);
chk('39 迁移后冻结/retest 初态干净', T2.S.frozenAt === null &&
  Object.keys(T2.S.retest).length === 0);

console.log(`\n== ${pass} PASS / ${fail} FAIL ==`);
process.exit(fail ? 1 : 0);
