# -*- coding: utf-8 -*-
"""S5 质量门机器预备包(2026-07-23):腿7 阴性对照 + 腿6 多语种(langdetect)+ 腿2/3 锚被捕率终值
+ 路7 富集旗标 + topics 人工标注备料 + 标注工作包。人工判读部分(标注)不在此。
读 screening_set.parquet;写 reports/ 与 gate_samples/。"""
import csv, glob, json, os, re, time
from collections import Counter
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent   # 仓库根(克隆目录)
DATA = str(ROOT / 'data')
REPS = str(ROOT / 'output' / 'reports')
GATE = str(ROOT / 'output' / 'gate_samples')
SRC = os.environ.get('STEM_CELL_SOURCES', r'D:\education\sources')  # sources 正本库根(归档复现:设环境变量指向 DOI-2 解包目录)
os.makedirs(REPS, exist_ok=True); os.makedirs(GATE, exist_ok=True)
def log(m): print(f'[{time.strftime("%H:%M:%S")}] {m}', flush=True)

COLS = ['record_id', 'system', 'fy', 'era', 'tier', 'title', 'cohort_layer',
        'anchorA', 'anchorB', 'hit_t0', 'hit_acro1', 'hit_ml', 'hit_t1', 'hit_t2',
        'hit_bare_acro', 'abstract_hit', 'hit_classes', 'rcdc']
df = pd.read_parquet(os.path.join(DATA, 'screening_set.parquet'), engine='fastparquet', columns=COLS)
df['title'] = df['title'].astype(object)   # Arrow str → object,防大块 take 分配
log(f'语料 {len(df):,}')
rep = {'generated': time.strftime('%F %T')}

# ---------------- 腿7 阴性对照 ----------------
# (a) CORDIS 非健康 euroSciVoc 域(物理/工程/数学等)T0 命中率
esc = {}
for p in [os.path.join(SRC, r'cordis\h2020_extracted\euroSciVoc.csv'),
          os.path.join(SRC, r'cordis\horizon_extracted\euroSciVoc.csv')]:
    for row in csv.DictReader(open(p, encoding='utf-8', errors='replace', newline=''), delimiter=';'):
        esc.setdefault(row['projectID'], []).append(row['euroSciVocPath'].lower())
HEALTH = ('/21', '/23/43/513', '/29/101')  # /21=medical & health sciences
c = df[df.system == 'CORDIS']
nonhealth_ids = {pid for pid, paths in esc.items()
                 if paths and not any(p.startswith('/21') for p in paths)}
nh = c[c.record_id.isin(nonhealth_ids)]
t0_hit_nh = nh[nh.hit_t0 | nh.hit_acro1 | nh.hit_ml]
rep['leg7_cordis_nonhealth'] = {'n': len(nh), 't0_hits': len(t0_hit_nh),
                                'hit_rate': round(len(t0_hit_nh) / max(len(nh), 1), 5),
                                'note': 'euroSciVoc 路径不含 /21(medical)的项目;命中=candidate FP,待人工归因'}
t0_hit_nh[['record_id', 'era', 'title']].to_csv(os.path.join(GATE, 'leg7_nonhealth_hits.csv'), index=False)
# (b) NIH RCDC 各类目命中率(探索性精度地板;取底层 15 类)
nih = df[df.system == 'NIH']
cat_stat = {}
for cats, hit in zip(nih['rcdc'].fillna(''), nih.hit_t0 | nih.hit_acro1 | nih.hit_ml):
    if not cats: continue
    for cat in cats.split(';'):
        cat = cat.strip()
        if not cat: continue
        a, b = cat_stat.get(cat, (0, 0))
        cat_stat[cat] = (a + 1, b + int(hit))
bottom = sorted(((b / a, cat, a, b) for cat, (a, b) in cat_stat.items() if a >= 1000))[:15]
rep['leg7_nih_rcdc_bottom15'] = [{'cat': c, 'n': a, 'hits': b, 'rate': round(r, 5)} for r, c, a, b in bottom]
log(f"腿7: CORDIS 非健康域 {len(nh):,} 命中 {len(t0_hit_nh)};NIH 底 15 类已算")

# ---------------- 腿6 多语种(langdetect) ----------------
from langdetect import detect_langs, DetectorFactory
DetectorFactory.seed = 0
def lang_of(t):
    try:
        return detect_langs(t)[0].lang
    except Exception:
        return 'err'
core_flag = df[df.cohort_layer.isin(['core', 'flag'])].copy()
rng = np.random.default_rng(42)
out_idx = df.index[df.cohort_layer == 'out'].to_numpy()
out_samp = df.loc[rng.choice(out_idx, min(400, len(out_idx)), replace=False)].copy()
core_flag = core_flag.assign(_lang=core_flag['title'].astype(str).map(lang_of))
out_samp = out_samp.assign(_lang=out_samp['title'].astype(str).map(lang_of))
non_en_cf = core_flag[core_flag._lang != 'en']
non_en_out = out_samp[out_samp._lang != 'en']
ml_caught = non_en_cf[non_en_cf.hit_ml]
rep['leg6_multilingual'] = {
    'core_flag_n': len(core_flag), 'non_en': len(non_en_cf), 'non_en_rate': round(len(non_en_cf) / max(len(core_flag), 1), 5),
    'non_en_lang_dist': dict(Counter(non_en_cf._lang)),
    'ml_caught': int(ml_caught.hit_ml.sum()), 'ml_caught_rate_in_non_en': round(float(ml_caught.hit_ml.sum()) / max(len(non_en_cf), 1), 4),
    'out400_non_en': int(len(non_en_out)), 'out400_lang_dist': dict(Counter(non_en_out._lang)),
    'note': 'langdetect 短标题双向不稳(N6);out400 非英语检出率仅作上界参考;ML 捕获率=多语 T0 在 core+flag 非英语标题中的命中占比'}
non_en_cf[['record_id', 'system', 'fy', 'era', 'tier', 'title', '_lang', 'hit_classes']].to_csv(
    os.path.join(GATE, 'multilingual_100.csv'), index=False)
non_en_out[['record_id', 'system', 'fy', 'era', 'title', '_lang']].to_csv(
    os.path.join(GATE, 'leg6_out_non_en.csv'), index=False)
log(f"腿6: core+flag 非英语 {len(non_en_cf)}/{len(core_flag)}, ML 捕 {int(ml_caught.hit_ml.sum())}")

# ---------------- 腿2/3 锚被捕率(终态) ----------------
cap = {}
for sys_tag, g in df.groupby('system'):
    for era_tag, gg in g.groupby('era'):
        tot = int(gg.anchorA.sum())
        if tot == 0: continue
        got = int((gg.anchorA & (df.cohort_layer == 'core')).sum())
        cap[f'{sys_tag}|{era_tag}'] = {'anchorA_total': tot, 'captured_core': got,
                                       'capture_rate': round(got / tot, 4)}
rep['legs23_anchor_capture'] = cap
log('腿2/3: ' + json.dumps(cap, ensure_ascii=False)[:300])

# ---------------- 路7 富集旗标 ----------------
GE = re.compile(r'\bCRISPR\b|\bCas9\b|\bCas12\b|base editing|prime editing|\bTALEN|zinc finger nuclease|gene editing|genome editing', re.I)
RM = re.compile(r'\bSendai\b|episomal|mRNA reprogramming|integration-free|non-integrating|retroviral|lentiviral', re.I)
IPSC_CTX = re.compile(r'iPSC|iPS cell|pluripotent|reprogramm', re.I)
sel = df.cohort_layer.isin(['core', 'flag'])
df['flag_gene_edit'] = False; df['flag_reprog_method'] = False
df.loc[sel, 'flag_gene_edit'] = df.loc[sel, 'title'].astype(str).map(lambda t: bool(GE.search(t)))
df.loc[sel, 'flag_reprog_method'] = df.loc[sel, 'title'].astype(str).map(
    lambda t: bool(RM.search(t)) and bool(IPSC_CTX.search(t)))
df.to_parquet(os.path.join(DATA, 'screening_set.parquet'), engine='fastparquet', index=False)
rep['enrichment_flags'] = {'gene_edit': int(df.flag_gene_edit.sum()),
                           'reprog_method': int(df.flag_reprog_method.sum()),
                           'note': '标题-only,预期下界(方法细节多在摘要);完整分层延至 B1 全文层(FULLCHAIN §4.1④)'}
log(f"路7: 基因编辑 {int(df.flag_gene_edit.sum())} / 重编程方法 {int(df.flag_reprog_method.sum())}")

# ---------------- topics 人工标注备料(U4) ----------------
top = Counter()
for p in [os.path.join(SRC, r'cordis\h2020_extracted\topics.csv'),
          os.path.join(SRC, r'cordis\horizon_extracted\topics.csv')]:
    for row in csv.DictReader(open(p, encoding='utf-8', errors='replace', newline=''), delimiter=';'):
        top[(row.get('topic') or '', row.get('title') or '')] += 1
PROV = re.compile(r'stem|regenerative|cell therap|organoid|tissue engineer', re.I)
with open(os.path.join(GATE, 'u4_topics_for_manual.csv'), 'w', encoding='utf-8', newline='') as f:
    w = csv.writer(f)
    w.writerow(['topic', 'title', 'n_projects', 'provisional_track', 'manual_label'])
    for (t, ti), n in sorted(top.items(), key=lambda x: -x[1]):
        w.writerow([t, ti, n, 'A' if PROV.search(ti or '') else '', ''])
rep['u4_topics'] = {'distinct': len(top), 'provisional_A': sum(1 for (t, ti) in top if PROV.search(ti or ''))}
log(f"topics 备料: distinct {len(top)}")

# ---------------- 标注工作包(E7' 协议) ----------------
guideline = """# 干细胞筛选标注指南(E7' 单人协议,2026-07-23)

## 判级
- **focus(聚焦)**:干细胞生物学/移植/治疗是研究**终点**(endpoint)。
  例:「Mechanisms of HSC mobilization」「iPSC-derived cardiomyocyte maturation」
- **tool(工具性使用)**:干细胞/类器官等仅作模型/工具,非研究终点。
  例:「Role of CD44 in Cancer Metastasis」(CD44 为机制对象)
- **borderline**:拿不准。单列,不进主口径;翻转披露。

## 辅助判据
标题/标注中干细胞相关词 ≥2 个独立命中(不同类)→ focus 倾向;单一弱命中 → tool 倾向。

## 各类样本的特殊说明
- precision_400/core:判 T/F(是否真干聚焦)+ 类型
- recall_400/out:判是否漏网 focus
- false_excl_200:判排除是否正当(正当/误伤)
- abstract_200:读摘要判 focus/tool/borderline
- multilingual_100:判语言+是否聚焦
- d1_acro_full(68)/d1_anchor_400:判 focus/tool/borderline
- s4b_out_dict_candidates(1):判 focus/tool/borderline
- leg7_nonhealth_hits:判命中是否假阳性
- u4_topics_for_manual:判 topic 是否干细胞相关招标(A/B/否)

## 协议
盲标(不看管线初判)→ ≥14 天后隐去答案重标(前 100)→ 报 intra-annotator κ。
标注列:adj_label(focus/tool/borderline/true/false), stem_type, notes。
"""
open(os.path.join(GATE, 'ANNOTATION_GUIDELINE.md'), 'w', encoding='utf-8').write(guideline)
rep['workbook'] = {'guideline': 'gate_samples/ANNOTATION_GUIDELINE.md',
                   'legs': ['precision_400', 'recall_400', 'false_excl_200', 'abstract_200',
                            'multilingual_100', 'd1_acro_full', 'd1_anchor_400',
                            's4b_out_dict_candidates', 'leg7_nonhealth_hits', 'u4_topics_for_manual']}
json.dump(rep, open(os.path.join(REPS, 's5_gates_prep.json'), 'w', encoding='utf-8'),
          ensure_ascii=False, indent=1, default=str)
log('ALL DONE → s5_gates_prep.json')
