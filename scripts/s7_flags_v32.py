# -*- coding: utf-8 -*-
"""
s7_flags_v32.py — 路7 富集旗标层 v3.2 增量重标(2026-07-24)
依据:FULLCHAIN v2.7 §4.1④ / 筛选稿 v2.3 §4.6(U10)——旗标层 2→5 组。
纪律:旗标不参与召回,仅增量重标,不重筛;core/flag/d1_pool/out 分层不变。
产物:
  vocab/vocab_v3.2_2026-07-24.json(在 v3.1 上增 enrichment_flags 节)
  data/screening_set.parquet(增 3 列 + 重算 flag_gene_edit)
  output/reports/screening_report.json(enrichment_flags 节更新)
"""
import os, re, json, datetime
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(BASE, 'data'); VOC = os.path.join(BASE, 'vocab')
REP = os.path.join(BASE, 'output', 'reports', 'screening_report.json')
LOG = os.path.join(BASE, 'output', 'logs', 's7_flags_v32.log')

def log(m):
    line = f"[{datetime.datetime.now():%H:%M:%S}] {m}"
    print(line)
    with open(LOG, 'a', encoding='utf-8') as f: f.write(line + '\n')

# ---------- 1) 词表 v3.2 ----------
with open(os.path.join(VOC, 'vocab_v3.1_2026-07-23.json'), encoding='utf-8') as f:
    v = json.load(f)
v['version'] = 'vocab_v3.2_2026-07-24'
v['frozen_at'] = '2026-07-24'
v['approved'] = 'FULLCHAIN v2.7 §4.1④ / 筛选稿 v2.3 §4.6(U10,2026-07-24)'
v['governance'] = ('任何修订 → 版本号+1(登记制);旗标不参与召回,其修订仅增量重标不触发重筛。'
                   'v3.2 = v3.1 + 路7 旗标层 2→5 组(PASTE 入基因编辑组;化学重编程/外泌体/通用型免疫隐身新增)。')
v['enrichment_flags'] = {
    'note': '后检索富集旗标层(仅已检出集内部打标,不参与召回);标题-only 下界,完整分层延至 B1 全文层',
    'gene_edit': ['CRISPR', 'Cas9', 'Cas12', 'base editing', 'prime editing', 'PASTE',
                  'TALEN', 'zinc finger nuclease', 'gene editing', 'genome editing'],
    'reprog_method': {'terms': ['Sendai', 'episomal', 'mRNA reprogramming', 'integration-free',
                                'non-integrating', 'retroviral', 'lentiviral'],
                      'cooccur': 'iPSC/iPS cell/pluripotent/reprogramm'},
    'chem_reprog': {'terms': ['chemical reprogramming', 'chemically induced pluripotent',
                              'CiPSC', 'small-molecule reprogramming'],
                    'cooccur': '同 reprog_method(评审裁定:独立第三组)'},
    'exosome': {'terms': ['exosome', 'exosomal', 'extracellular vesicle', 'secretome'],
                'ev_bare': 'EV/EVs 仅词边界大写,抽样复核精度'},
    'universal_hypoimmune': {'terms': ['off-the-shelf', 'universal donor', 'universal cell',
                                       'hypoimmune', 'hypoimmunogenic', 'immune-cloaked',
                                       'HLA knockout', 'HLA-edited'],
                             'b2m_ciita': '仅与 iPSC/universal/off-the-shelf/HLA 编辑共现'},
}
with open(os.path.join(VOC, 'vocab_v3.2_2026-07-24.json'), 'w', encoding='utf-8') as f:
    json.dump(v, f, ensure_ascii=False, indent=2)
log('vocab_v3.2_2026-07-24.json 已冻结(enrichment_flags 五组)')

# ---------- 2) 旗标模式(与 s5 既有实现同构 + 新增三组) ----------
GE = re.compile(r'\bCRISPR\b|\bCas9\b|\bCas12\b|base editing|prime editing|\bPASTE\b|\bTALEN|zinc finger nuclease|gene editing|genome editing', re.I)
RM = re.compile(r'\bSendai\b|episomal|mRNA reprogramming|integration-free|non-integrating|retroviral|lentiviral', re.I)
CR = re.compile(r'chemical reprogramming|chemically induced pluripotent|\bCiPSC|small[- ]molecule reprogramming', re.I)
IPSC_CTX = re.compile(r'iPSC|iPS cell|pluripotent|reprogramm', re.I)
EXO = re.compile(r'exosom|extracellular vesicle|secretome', re.I)
EV_BARE = re.compile(r'\bEVs?\b')  # 大小写敏感,仅大写
UNI = re.compile(r'off-the-shelf|universal donor|universal cell|hypoimmune|hypoimmunogenic|immune[- ]cloaked|HLA knockout|HLA-edited', re.I)
B2M = re.compile(r'\bB2M\b|\bCIITA\b')
UNI_CTX = re.compile(r'iPSC|universal|off-the-shelf|HLA|hypoimmune|immune-cloaked', re.I)

df = pd.read_parquet(os.path.join(DATA, 'screening_set.parquet'))
sel = df.cohort_layer.isin(['core', 'flag'])  # 主口径与 s5 一致;d1_pool 计数作补充
t = df['title'].astype(str)

old_ge = df['flag_gene_edit'].copy() if 'flag_gene_edit' in df.columns else pd.Series(False, index=df.index)
old_rm = df['flag_reprog_method'].copy() if 'flag_reprog_method' in df.columns else pd.Series(False, index=df.index)

df['flag_gene_edit'] = False; df['flag_reprog_method'] = False
df['flag_chem_reprog'] = False; df['flag_exosome'] = False; df['flag_universal'] = False
df.loc[sel, 'flag_gene_edit'] = t[sel].map(lambda x: bool(GE.search(x)))
df.loc[sel, 'flag_reprog_method'] = t[sel].map(lambda x: bool(RM.search(x)) and bool(IPSC_CTX.search(x)))
df.loc[sel, 'flag_chem_reprog'] = t[sel].map(lambda x: bool(CR.search(x)) and bool(IPSC_CTX.search(x)))
df.loc[sel, 'flag_exosome'] = t[sel].map(lambda x: bool(EXO.search(x)) or bool(EV_BARE.search(x)))
df.loc[sel, 'flag_universal'] = t[sel].map(
    lambda x: bool(UNI.search(x)) or (bool(B2M.search(x)) and bool(UNI_CTX.search(x))))

df['vocab_version'] = 'vocab_v3.2_2026-07-24'
df.to_parquet(os.path.join(DATA, 'screening_set.parquet'), engine='fastparquet', index=False)

# ---------- 3) 报告更新 ----------
def by_layer(col):
    return {ly: int(df.loc[df.cohort_layer == ly, col].sum()) for ly in ['core', 'flag', 'd1_pool', 'out']}

rep = json.load(open(REP, encoding='utf-8'))
new_ge = df['flag_gene_edit']
rep['enrichment_flags'] = {
    'vocab_version': 'vocab_v3.2_2026-07-24',
    'gene_edit':          {'core+flag': int(new_ge[sel].sum()), 'delta_vs_v31': int((new_ge & ~old_ge)[sel].sum()), 'by_layer': by_layer('flag_gene_edit')},
    'reprog_method':      {'core+flag': int(df.loc[sel, 'flag_reprog_method'].sum()), 'delta_vs_v31': int((df.flag_reprog_method & ~old_rm)[sel].sum()), 'by_layer': by_layer('flag_reprog_method')},
    'chem_reprog':        {'core+flag': int(df.loc[sel, 'flag_chem_reprog'].sum()), 'by_layer': by_layer('flag_chem_reprog')},
    'exosome':            {'core+flag': int(df.loc[sel, 'flag_exosome'].sum()), 'by_layer': by_layer('flag_exosome')},
    'universal_hypoimmune': {'core+flag': int(df.loc[sel, 'flag_universal'].sum()), 'by_layer': by_layer('flag_universal')},
    'note': 'v3.2 五组(筛选稿 §4.6);标题-only 下界,完整分层延至 B1 全文层;PASTE 大小写敏感(大写词边界);EV/B2M/CIITA 按共现/大写守卫',
}
rep['vocab_version'] = 'vocab_v3.2_2026-07-24'
json.dump(rep, open(REP, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)

log(f"旗标重标完成: gene_edit {int(new_ge[sel].sum())}(+{int((new_ge & ~old_ge)[sel].sum())}) "
    f"reprog {int(df.loc[sel,'flag_reprog_method'].sum())} chem {int(df.loc[sel,'flag_chem_reprog'].sum())} "
    f"exo {int(df.loc[sel,'flag_exosome'].sum())} universal {int(df.loc[sel,'flag_universal'].sum())} (core+flag 口径)")
print(json.dumps(rep['enrichment_flags'], ensure_ascii=False, indent=2)[:900])
