# -*- coding: utf-8 -*-
"""S4b-2 类型级修正(2026-07-23):按命中类型分层,纠正 flag 概念错误升 core。
core 概念 CUI → 轨A锚确认升 core、out 集命中入 d1_pool(entity_candidate,人工抽核);
flag 概念(organoid/regenerative_medicine)→ 仅入 flag,不升 core。
分层逻辑整体重算(确定性,可复跑)。"""
import json, os, re, sys, time
from collections import Counter
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent   # 仓库根(克隆目录)
DATA = str(ROOT / 'data')
REPS = str(ROOT / 'output' / 'reports')
DICT_P = str(ROOT / 'cache' / 's4b_umls_dict.json')
def log(m): print(f'[{time.strftime("%H:%M:%S")}] {m}', flush=True)

CORE_TYPES = {'ESC','iPSC','MSC','HSC','NSC','CSC','ADSC','limbal','spermatogonial','dental_pulp',
              'endothelial_prog','hepatic','hemogenic_endo','bone_marrow_stem','cord_blood_stem',
              'generic_stem_cells','ISC_process','germline_process','mammary_process',
              'renal_process','epidermal_process','cardiac_approx'}
FLAG_TYPES = {'organoid', 'regenerative_medicine'}

d = json.load(open(DICT_P, encoding='utf-8'))
core_terms, flag_terms = [], []
for v in d.values():
    for n in v['names']:
        if re.fullmatch(r"[a-z0-9][a-z0-9 \-\+/()\']*", n):
            (core_terms if v['type'] in CORE_TYPES else flag_terms).append(n)
core_re = re.compile(r'\b(' + '|'.join(re.escape(t) for t in sorted(set(core_terms), key=len, reverse=True)) + r')\b', re.I)
flag_re = re.compile(r'\b(' + '|'.join(re.escape(t) for t in sorted(set(flag_terms), key=len, reverse=True)) + r')\b', re.I)
log(f'core 词典 {len(set(core_terms))} | flag 词典 {len(set(flag_terms))}')

df = pd.read_parquet(os.path.join(DATA, 'screening_set.parquet'), engine='fastparquet')
t = df['title'].astype(str)
df['dict_core_hit'] = t.map(lambda x: bool(core_re.search(x)))
df['dict_flag_hit'] = t.map(lambda x: bool(flag_re.search(x)))

# ---- 分层整体重算(与 s0+s4 规则一致,叠字典修正) ----
layer = np.full(len(df), 'out', dtype=object)
layer[df.hit_t2.values] = 'flag'
layer[(df.hit_t1 | df.hit_acro1 | df.hit_ml | df.hit_t0).values] = 'core'
acro_conf = df.hit_bare_acro.values & (df.anchorA.values | df.abstract_hit.values)
layer[acro_conf] = 'core'
d1 = (df.hit_bare_acro.values & ~acro_conf) \
     | (df.anchorA.values & (layer == 'out')) | (df.anchorB.values & (layer == 'out'))
layer[d1] = 'd1_pool'
# 字典:轨A锚 d1 + core 概念 → core;+ flag 概念 → flag
conv = (layer == 'd1_pool') & df.anchorA.values & df.dict_core_hit.values
layer[conv] = 'core'
conv_flag = (layer == 'd1_pool') & df.anchorA.values & ~df.dict_core_hit.values & df.dict_flag_hit.values
layer[conv_flag] = 'flag'
# out + core 概念 → d1_pool(entity_candidate,人工抽核)
ecand = (layer == 'out') & df.dict_core_hit.values
layer[ecand] = 'd1_pool'
# hit_classes 标注
df['cohort_layer'] = layer
hc = df['hit_classes'].astype(str)
df.loc[conv, 'hit_classes'] = hc[conv].replace('', 'anchor_entity') + ';entity_dict'
df.loc[ecand, 'hit_classes'] = 'entity_candidate'
df.to_parquet(os.path.join(DATA, 'screening_set.parquet'), engine='fastparquet', index=False)

# out 集 core 概念命中样本(供人工抽核)
cand = df[ecand]
tot_names = sum(len(v['names']) for v in d.values())
kept_names = len(set(core_terms)) + len(set(flag_terms))
rep = {'generated': time.strftime('%F %T'),
       'correction': 'S4b v1 错误:flag 概念(organoid/regenerative_medicine)经字典确认被误升 core;本版按命中类型分层',
       'dict_names_total': tot_names,
       'dict_names_used_core': len(set(core_terms)),
       'dict_names_used_flag': len(set(flag_terms)),
       'dict_names_filtered_out': tot_names - kept_names,
       'filter_note': '丢弃=UMLS 逗号倒装名(如 "cells, embryonic stem"),自然标题不可见,对匹配无害;计数口径=使用词条数(非 CUI 概念数)',
       'conv_d1_to_core': int(conv.sum()), 'conv_by_system': df.loc[conv].groupby('system').size().to_dict(),
       'conv_d1_to_flag': int(conv_flag.sum()),
       'out_entity_candidates': int(ecand.sum()),
       'cand_by_system': df.loc[ecand].groupby('system').size().to_dict(),
       'layer_after': pd.Series(layer).value_counts().to_dict()}
cand[['record_id', 'system', 'fy', 'era', 'tier', 'title']].to_csv(
    os.path.join(REPS, '..', 'gate_samples', 's4b_out_dict_candidates.csv'), index=False)
json.dump(rep, open(os.path.join(REPS, 's4b_report.json'), 'w', encoding='utf-8'),
          ensure_ascii=False, indent=1, default=str)
log(json.dumps(rep, ensure_ascii=False, default=str)[:500])
