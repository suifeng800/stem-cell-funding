# -*- coding: utf-8 -*-
# SUPERSEDED(2026-07-26,v3.0 R4):人标校准废止,由 s17_lca.py(L1+L3)取代;留痕不删。
"""
s14_calib_sample.py — v3.0 校准样本抽样(2026-07-26,用户确认 ~250)
====================================================================================
用途:三组结构的格级构成测量(各格 focus 比例+CI)——两阶段验证设计的第二阶段,
非门、无 LLM、单人标注;标注不生成逐记录金标,仅用于格级比例估计与错分校正。
分层与分配(非均匀,按决策关键性;小层全量):
  cal_double  40  G2 channel_double  (36,138;预期高 focus,方差小)
  cal_terms   60  G2 channel_terms_only(41,662;最大格,校正值方差主导)
  cal_cls     25  G2 channel_cls_only  (3,228;小格)
  cal_trackb  60  G3 track_b         (19,798;召回代价主测量)
  cal_t2      25  G3 t2_only         (2,015;次要)
  cal_acro    33  G3 acro_residue    (全量 33)
  cal_topic   25  topic_tag          (全量 25;保留真锚首次质检)
合计 268(≈250 目标,含两个小层全量 58);序贯截断协议见 CALIBRATION_README。
seed=20260726(登记制)。产物:
  output/gate_samples/calib_v3_blind.csv     —— 盲标底表(工具数据源)
  output/gate_samples/calib_v3_manifest.json —— 抽样留档
"""
import os, json
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GS = os.path.join(BASE, 'output', 'gate_samples')
SEED = 20260726

g = pd.read_parquet(os.path.join(BASE, 'data', 'screening_groups_v3.parquet'))
corpus = pd.read_parquet(os.path.join(BASE, 'data', 's0_corpus.parquet'),
                         columns=['record_id', 'anchor_text', 'topic_title'])
ss = pd.read_parquet(os.path.join(BASE, 'data', 'screening_set.parquet'),
                     columns=['record_id', 'rcdc'])
for c in ['anchor_text', 'topic_title']:
    corpus[c] = corpus[c].astype(object)
ss['rcdc'] = ss['rcdc'].astype(object)
g = g.merge(corpus, on='record_id', how='left', validate='1:1') \
     .merge(ss, on='record_id', how='left', validate='1:1')

ALLOC = [
    ('cal_double', (g.group_v3 == 'G2') & (g.cell_v3 == 'channel_double'), 40),
    ('cal_terms', (g.group_v3 == 'G2') & (g.cell_v3 == 'channel_terms_only'), 60),
    ('cal_cls', (g.group_v3 == 'G2') & (g.cell_v3 == 'channel_cls_only'), 25),
    ('cal_trackb', (g.group_v3 == 'G3') & (g.cell_v3 == 'track_b'), 60),
    ('cal_t2', (g.group_v3 == 'G3') & (g.cell_v3 == 't2_only') & (~g.topic_tag), 25),
    ('cal_acro', (g.group_v3 == 'G3') & (g.cell_v3 == 'acro_residue'), None),   # 全量
    ('cal_topic', g.topic_tag, None),                                          # 全量
]

parts = []
for name, mask, k in ALLOC:
    pool = g[mask]
    take = pool if k is None else pool.sample(n=k, random_state=SEED)
    parts.append(take.assign(stratum=name))
    print(f'{name}: 池 {len(pool):,} → 抽 {len(take)}')

s = pd.concat(parts, ignore_index=True)
# 序贯截断要求固定标注顺序:层内按 record_id 排序稳定,层间随机顺序已固定
s = s.sample(frac=1, random_state=SEED).reset_index(drop=True)   # 整体打乱(顺序固定)
s.insert(0, 'calib_id', [f'C{i+1:03d}' for i in range(len(s))])
keep = ['calib_id', 'record_id', 'system', 'fy', 'era', 'tier', 'stratum', 'title',
        'anchor_text', 'rcdc', 'topic_title', 'group_v3', 'cell_v3']
s = s[keep]
for c in ['adj_label', 'stem_type', 'notes']:
    s[c] = ''
s.to_csv(os.path.join(GS, 'calib_v3_blind.csv'), index=False, encoding='utf-8-sig')

manifest = {
    'created': '2026-07-26', 'seed': SEED, 'n': len(s),
    'design': '筛选稿 v3.0 校准样本(两阶段验证第二阶段;非门、无 LLM、单人)',
    'strata': s['stratum'].value_counts().to_dict(),
    'systems': s['system'].value_counts().to_dict(),
    'allocation_basis': '非均匀按决策关键性;acro/topic 小层全量;序贯截断协议见 CALIBRATION_README',
    'note': '标注导出 calib_v3_annotation_export.csv → s16_calib_report.py 出格级比例+CI',
}
json.dump(manifest, open(os.path.join(GS, 'calib_v3_manifest.json'), 'w', encoding='utf-8'),
          ensure_ascii=False, indent=2)
print('n =', len(s), '| manifest written')
