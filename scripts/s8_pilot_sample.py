# -*- coding: utf-8 -*-
"""
s8_pilot_sample.py — D1 判据 LLM-人工一致性试点:100 条分层抽样(2026-07-24)
依据:筛选稿 v2.3 §6.1 试点门;从既有标注包内抽样(试点条目计入正式标注量,不重复工作)。
分层:轨A锚-only(非RCDC) 55 / RCDC-only 15 / 轨B 15 / acro 15(出自 d1_acro_full 68)。
seed=42(与既有抽样一致)。产物:
  output/gate_samples/pilot_d1_100_blind.csv   —— 盲标包(人工判读用)
  output/gate_samples/pilot_d1_100_manifest.json —— 抽样留档
"""
import os, json
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GS = os.path.join(BASE, 'output', 'gate_samples')

d1 = pd.read_csv(os.path.join(GS, 'd1_anchor_400.csv'))
acro = pd.read_csv(os.path.join(GS, 'd1_acro_full.csv'))

rcdc_stem = d1['rcdc'].astype(str).str.contains('Stem Cell Research', case=False, na=False)
pool_a_terms = d1[d1.anchorA & ~rcdc_stem]          # 轨A锚-only(terms/keywords/euroSciVoc 路)
pool_a_rcdc = d1[d1.anchorA & rcdc_stem]            # RCDC-only
pool_b = d1[d1.anchorB]                             # 轨B

s_a = pool_a_terms.sample(n=55, random_state=42).assign(stratum='A_anchor_terms')
s_r = pool_a_rcdc.sample(n=15, random_state=42).assign(stratum='A_rcdc_only')
s_b = pool_b.sample(n=15, random_state=42).assign(stratum='B_anchor')
s_c = acro.sample(n=15, random_state=42).assign(stratum='acro_bare')

keep = ['record_id', 'system', 'fy', 'era', 'tier', 'stratum', 'title',
        'anchor_text', 'rcdc', 'topic_title']
sample = pd.concat([s_a, s_r, s_b, s_c], ignore_index=True)
for c in keep:
    if c not in sample.columns:
        sample[c] = ''
sample = sample[keep].reset_index(drop=True)
sample.insert(0, 'pilot_id', [f'P{i+1:03d}' for i in range(len(sample))])
sample['adj_label'] = ''; sample['stem_type'] = ''; sample['notes'] = ''

sample.to_csv(os.path.join(GS, 'pilot_d1_100_blind.csv'), index=False, encoding='utf-8-sig')
manifest = {
    'created': '2026-07-24', 'seed': 42, 'n': len(sample),
    'strata': sample['stratum'].value_counts().to_dict(),
    'systems': sample['system'].value_counts().to_dict(),
    'source': 'd1_anchor_400.csv + d1_acro_full.csv(既有标注包子集,计入正式标注量)',
    'note': '盲标纪律:LLM 标签密封于 pilot_d1_100_llm_labels_sealed.json,人工判读完成前勿开',
}
json.dump(manifest, open(os.path.join(GS, 'pilot_d1_100_manifest.json'), 'w', encoding='utf-8'),
          ensure_ascii=False, indent=2)
print('n =', len(sample))
print(sample['stratum'].value_counts().to_dict())
print(sample['system'].value_counts().to_dict())
