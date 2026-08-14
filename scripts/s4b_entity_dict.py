# -*- coding: utf-8 -*-
"""S4b 路4-b UMLS 同义词字典直配(补丁,2026-07-23):
对 24 白名单 CUI + C0036266(Stem Cells)取 UMLS atoms 同义词 → 词组级直配全部标题。
用途:①标题层同义词级召回闭包(发表级完整性论证);②轨A锚-only 实体确认(d1→core 转化)。
bc5cdr 结构性失配留档(实体空间=疾病/化学品,不覆盖细胞概念)。只读 sources+screening_set。"""
import json, os, re, sys, time
from collections import Counter
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent   # 仓库根(克隆目录)
sys.path.insert(0, str(ROOT / 'external' / 'title_pipeline' / 'scripts'))
import p5_entities as p5                     # vendored 字节拷贝,external/title_pipeline/
cfg = p5.config

DATA = str(ROOT / 'data')
REPS = str(ROOT / 'output' / 'reports')
CACHE = str(ROOT / 'cache')
os.makedirs(REPS, exist_ok=True)
def log(m): print(f'[{time.strftime("%H:%M:%S")}] {m}', flush=True)

WL = {'C0596508': 'ESC', 'C2717959': 'iPSC', 'C1257975': 'MSC', 'C0018956': 'HSC',
      'C1113654': 'NSC', 'C1956422': 'CSC', 'C1636199': 'ADSC', 'C5690765': 'limbal',
      'C5554940': 'spermatogonial', 'C5401596': 'dental_pulp', 'C3850017': 'endothelial_prog',
      'C1517917': 'hepatic', 'C2350249': 'hemogenic_endo', 'C0029250': 'organoid',
      'C1257974': 'regenerative_medicine', 'C1511246': 'bone_marrow_stem', 'C1636284': 'cord_blood_stem',
      'C3549197': 'ISC_process', 'C3893686': 'germline_process', 'C3154916': 'mammary_process',
      'C2755200': 'renal_process', 'C3549198': 'epidermal_process', 'C4084729': 'cardiac_approx',
      'C0036266': 'generic_stem_cells'}
DICT_P = os.path.join(CACHE, 's4b_umls_dict.json')

def build_dict():
    key = cfg.get_secret('UMLS_API_KEY')
    uts = p5.UtsClient(key)
    out = {}
    for cui, typ in WL.items():
        try:
            d = uts.get_json(f'/content/current/CUI/{cui}/atoms?language=ENG&pageSize=200')
            names = {a.get('name', '').strip().lower() for a in d.get('result', []) if a.get('name')}
            names = {n for n in names if len(n) >= 4 and not n.startswith('(')}
            out[cui] = {'type': typ, 'names': sorted(names)}
        except Exception as e:
            log(f'  {cui} atoms 失败: {e}')
            out[cui] = {'type': typ, 'names': []}
    json.dump(out, open(DICT_P, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    return out

if os.path.exists(DICT_P):
    d = json.load(open(DICT_P, encoding='utf-8'))
else:
    d = build_dict()
log('词典: ' + ', '.join(f"{v['type']}:{len(v['names'])}" for v in d.values()))

# 编译:单一大正则(词边界,CI)
all_terms = []
term2type = {}
for v in d.values():
    for n in v['names']:
        if re.fullmatch(r'[a-z0-9][a-z0-9 \-\+/()\']*', n):
            all_terms.append(n)
            term2type.setdefault(n, v['type'])
all_terms = sorted(set(all_terms), key=len, reverse=True)
log(f'词典词条 {len(all_terms):,}')
BIG = re.compile(r'\b(' + '|'.join(re.escape(t) for t in all_terms) + r')\b', re.I)

df = pd.read_parquet(os.path.join(DATA, 'screening_set.parquet'), engine='fastparquet')
hits = df['title'].astype(str).map(lambda t: bool(BIG.search(t)))
df['entity_dict_hit'] = hits
# 转化:轨A锚-only + 字典命中 → core
conv = (df.cohort_layer == 'd1_pool') & df.anchorA & hits
df.loc[conv, 'cohort_layer'] = 'core'
df.loc[conv, 'hit_classes'] = df.loc[conv, 'hit_classes'].astype(str).replace('', 'anchor_entity') + ';entity_dict'
df.to_parquet(os.path.join(DATA, 'screening_set.parquet'), engine='fastparquet', index=False)

rep = {'generated': time.strftime('%F %T'),
       'finding_bc5cdr_mismatch': 'bc5cdr 实体空间=疾病/化学品,不覆盖细胞概念;S4 NER 路白名单命中仅 18 唯一标题(结构性失配,留档)',
       'dict_terms': len(all_terms),
       'dict_hit_records_total': int(hits.sum()),
       'dict_hit_by_layer_before': {'core': None},
       'converted_d1_to_core': int(conv.sum()),
       'converted_by_system': df.loc[conv].groupby('system').size().to_dict(),
       'out_set_dict_hit': int((hits & (df.cohort_layer == 'out')).sum()),
       'layer_after': df.cohort_layer.value_counts().to_dict()}
# 命中按层(转化前无法重放,用现层近似披露)
rep['note'] = 'out 集字典命中者:若存在,系标题含白名单同义词但未中 T0 词表——入 D1 候选(人工抽核)'
out_hits = df[(df.cohort_layer == 'out') & hits]
out_hits[['record_id', 'system', 'fy', 'era', 'title']].to_csv(
    os.path.join(REPS, '..', 'gate_samples', 's4b_out_dict_candidates.csv'), index=False)
json.dump(rep, open(os.path.join(REPS, 's4b_report.json'), 'w', encoding='utf-8'),
          ensure_ascii=False, indent=1, default=str)
log('S4b: ' + json.dumps(rep, ensure_ascii=False, default=str)[:400])
print('out 候选:', len(out_hits))
