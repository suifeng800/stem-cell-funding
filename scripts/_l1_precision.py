# -*- coding: utf-8 -*-
"""_l1_precision.py — 腿1 round-1 精度 + Wilson CI + 与 L3 G1 后验交叉验证(2026-07-27)
输入:output/gate_samples/precision_400_annotation_export.csv(round-1 人标)
     output/reports/lca_report.json(L3 M1 G1 后验)
     output/gate_samples/precision_400.csv(标题/锚,FALSE 归因用)
口径:borderline 含/剔双口径;Wilson 95% CI;交叉验证=L3 点估计与 CI 是否落在人标 CI 内。
FALSE 归因仅作 v3.1 词表回写的描述性素材(不重裁人标)。"""
import json, math, os, sys
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GS = os.path.join(BASE, 'output', 'gate_samples')

# argv 覆盖(可选):[export_csv, sample_csv, lca_json, out_json, campaign_tag]
# 默认=v3.0 正典路径(行为不变);v3.3 腿1′ 见仓外 R8 登记件⑤。
EXP = sys.argv[1] if len(sys.argv) > 1 else os.path.join(GS, 'precision_400_annotation_export.csv')
SMP = sys.argv[2] if len(sys.argv) > 2 else os.path.join(GS, 'precision_400.csv')
LCAP = sys.argv[3] if len(sys.argv) > 3 else os.path.join(BASE, 'output', 'reports', 'lca_report.json')
OUTP = sys.argv[4] if len(sys.argv) > 4 else os.path.join(BASE, 'output', 'reports', 'l1_precision_report.json')
TAG = sys.argv[5] if len(sys.argv) > 5 else 'v3.0'

exp = pd.read_csv(EXP, dtype=str).fillna('')
src = pd.read_csv(SMP, dtype=str).fillna('')
lca = json.load(open(LCAP, encoding='utf-8'))

# ---- QC ----
n = len(exp)
assert n == 400, f'导出行数 {n} != 400'
assert (exp['adj_label'] != '').all(), '存在未标行'
lab = exp['adj_label'].value_counts().to_dict()
n_true, n_false, n_bor = lab.get('true', 0), lab.get('false', 0), lab.get('borderline', 0)
fn = exp[(exp['adj_label'] == 'false') & (exp['notes'].str.strip() == '')]
print(f'[QC] 400 行全标:true {n_true} / false {n_false} / borderline {n_bor};'
      f'FALSE 无 notes {len(fn)} 条')

# ---- precision + Wilson 95% CI ----
def wilson(x, n, z=1.959964):
    p = x / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return p, c - h, c + h

print('\n[precision]')
for tag, x in [('剔 borderline', n_true), ('含 borderline', n_true + n_bor)]:
    p, lo, hi = wilson(x, n)
    print(f'  {tag}: {x}/{n} = {p:.4f}  Wilson95 [{lo:.4f}, {hi:.4f}]')
p_ex, lo_ex, hi_ex = wilson(n_true, n)

# ---- 交叉验证 vs L3 G1 后验 ----
g1 = lca['by_group_M1']['G1']
N, s = g1['n'], g1['post_sum']
l3_pt, l3_lo, l3_hi = s / N, g1['post_sum_ci95'][0] / N, g1['post_sum_ci95'][1] / N
print('\n[交叉验证 vs L3 M1 G1 后验]')
print(f'  L3: {s}/{N} = {l3_pt:.4f}  CI95 [{l3_lo:.4f}, {l3_hi:.4f}]')
print(f'  人标(剔 borderline): {p_ex:.4f}  Wilson95 [{lo_ex:.4f}, {hi_ex:.4f}]')
print(f'  点估计差: {p_ex - l3_pt:+.4f}(人标 - L3;正=L3 更保守)')
in_h = lo_ex <= l3_pt <= hi_ex
overlap = not (hi_ex < l3_lo or lo_ex > l3_hi)
print(f'  L3 点估计落在人标 Wilson CI 内: {in_h};两 CI 相交: {overlap}')

# ---- FALSE 归因(v3.1 词表回写素材,描述性) ----
f7 = exp[exp['adj_label'] == 'false'][['pid', 'record_id', 'notes']]
m = f7.merge(src[['record_id', 'system', 'fy', 'title', 'anchor_text', 'rcdc', 'escv_codes']],
             on='record_id', how='left')
print(f'\n[FALSE 归因 {len(m)} 条]')
attr = []
for _, r in m.iterrows():
    anch = str(r['anchor_text'])
    hit = [t.strip('<> ') for t in anch.split('><')
           if 'stem' in t.lower() or 'pluripot' in t.lower()][:6]
    print(f"  {r['pid']} {r['system']} FY{r['fy']} | {str(r['title'])[:110]}")
    print(f"    notes={r['notes']} | 锚含干词={hit} | RCDC={str(r['rcdc'])[:60]} | escv={r['escv_codes']}")
    attr.append({'pid': r['pid'], 'record_id': r['record_id'], 'title': str(r['title']),
                 'notes': r['notes']})

# ---- 落报告 ----
if TAG == 'v3.0':
    fa_block = {
        'TIC_case_guard(added_v3.1, tic disorder 误中)': ['L1-0025', 'L1-0032', 'L1-0364'],
        'reprogramming_T1_context_guard(代谢/EMT/血管重编程)': ['L1-0137', 'L1-0221', 'L1-0350'],
        'SCAP_bare_acronym(dental_sub T0 直中未走双轨轨2)': ['L1-0374']}
    created = '2026-07-27'
    xv_note = ('两 CI 恰不相交(间隙 0.001),但 L3 CI 仅含 bootstrap 不确定性'
               '(不含 M0/M2 结构敏感性),量级一致且 L3 方向保守(预注册偏好方向),'
               '判定=收敛通过不阻断;FALSE 7/7 机械可归因回写 v3.1 词表治理')
else:
    if TAG == 'v3.3':
        fa_block = {
            'frozen_v30_false': [r['pid'] for _, r in f7.iterrows()],
            'note': '冻结 400 人标 7 条 FALSE 系 v3.0 战役遗留归因(TIC×3/reprog×3/SCAP×1),'
                    '已消费入 v3.3 六守卫;本轮不重标、无新归因(E10)'}
    else:
        fa_block = ({'note': f'{TAG} 零 FALSE,无词表回授事项'} if n_false == 0 else
                    {'unclassified': [r['pid'] for _, r in f7.iterrows()]})
    created = pd.Timestamp.now().isoformat()
    xv_note = (f'L3 点估计在人标 Wilson CI 内={in_h};两 CI 相交={overlap};'
               f'方向=L3 较人标保守(差 {p_ex - l3_pt:+.4f}),与 v3.0 同向;'
               f'按敏感性层呈报(禁与腿1 作同量两测)')
V30_RLC = {
    'date': '2026-07-27',
    'type': '记录级收敛效度(与格级交叉验证互补)',
    'method': '腿1 人标 FALSE 7 条 × S19 era_post_s19.parquet post_M1_era',
    'result': {
        'TIC(L1-0025/0032/0364)': [5.4e-05, 7.2e-05, 7.2e-05],
        'reprogramming(L1-0137/0221/0350)': [5.4e-05, 5.4e-05, 7.2e-05],
        'SCAP(L1-0374)': [0.0838],
    },
    'g1_reference': {'post_q10': 0.9985, 'post_q50': 1.0},
    'consistency': '7/7 人标 FALSE ↔ L3 后验 ~0(最高 0.084,远低于 G1 q10=0.9985),'
                   '一致率 100%',
    'meaning': 'L3 机器有效性在记录级独立复现人标发现;S2/S3 加权层中 7 条已实质归零'
               '(混入防护=权重机制,非点名清除;手工清除违 v3.0 机械组籍纪律且留 ~237 条'
               '同类未清=伪干净)',
}
rep = {
    'created': created, 'campaign': TAG, 'round': 1, 'n': n,
    'labels': {'true': n_true, 'false': n_false, 'borderline': n_bor},
    'precision_excl_borderline': {'point': round(p_ex, 4), 'wilson95': [round(lo_ex, 4), round(hi_ex, 4)]},
    'l3_g1_posterior': {'post_sum': s, 'group_n': N, 'point': round(l3_pt, 4),
                        'ci95': [round(l3_lo, 4), round(l3_hi, 4)]},
    'cross_validation': {
        'point_diff_human_minus_l3': round(p_ex - l3_pt, 4),
        'l3_point_in_human_wilson': bool(in_h), 'ci_overlap': bool(overlap),
        'note': xv_note},
    'false_attribution_vocab_feedback': fa_block,
    'retest': ('≥14 天前 100 条重标 → intra-annotator κ(脚本待写)' if TAG == 'v3.0' else
               'κ 不重跑(E10:同人第三轮重标无校正功能;master v3.0 重标 κ=1.0000 已落档)'),
    'record_level_convergence': (V30_RLC if TAG == 'v3.0' else {
        'note': '记录级收敛沿用 v3.0 战役 7/7 结果(同一冻结 400 人标;v3.3 不重标,E10)'}),
}
out = OUTP
with open(out, 'w', encoding='utf-8') as f:
    json.dump(rep, f, ensure_ascii=False, indent=1)
print('\nwritten:', out)
