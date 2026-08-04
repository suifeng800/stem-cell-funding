# -*- coding: utf-8 -*-
"""
pilot_compare.py — D1 试点门:人工 vs LLM 一致性报告(2026-07-24)
用法:人工完成标注后运行。标注来源(按优先级):
  1) pilot_d1_annotation_tool.html 导出的 pilot_d1_100_annotation_export.csv(推荐);
  2) 直接填写 pilot_d1_100_blind.csv 的 adj_label/stem_type 列。
门槛(筛选稿 v2.3 §6.1):三分类精确一致率 ≥90% → 启用缩减方案;<90% → 回退原案。
"""
import os, json, sys
import pandas as pd

GS = os.path.dirname(os.path.abspath(__file__))   # 本脚本即位于 gate_samples/
blind = pd.read_csv(os.path.join(GS, 'pilot_d1_100_blind.csv'))
sealed = json.load(open(os.path.join(GS, 'pilot_d1_100_llm_labels_sealed.json'), encoding='utf-8'))

# 标注来源:HTML 工具导出优先,其次盲标底表
exp_path = os.path.join(GS, 'pilot_d1_100_annotation_export.csv')
if os.path.exists(exp_path):
    exp = pd.read_csv(exp_path, dtype=str).fillna('')
    exp = exp[exp['adj_label'].astype(str).str.strip() != '']
    exp = exp.drop_duplicates(subset='pilot_id', keep='last')
    blind = blind.drop(columns=['adj_label', 'stem_type', 'notes']) \
        .merge(exp[['pilot_id', 'adj_label', 'stem_type', 'notes']],
               on='pilot_id', how='left')
    src = 'annotation_export(HTML 工具导出, %d 条)' % len(exp)
else:
    src = 'blind_csv(底表直填)'

lab = pd.DataFrame([{'pilot_id': k, 'llm_label': v[0], 'llm_type': v[1]}
                    for k, v in sealed['labels'].items()])
df = blind.merge(lab, on='pilot_id', how='left')
human = df['adj_label'].astype(str).str.strip().str.lower()
valid = human.isin(['focus', 'tool', 'borderline'])
n_done = int(valid.sum())
if n_done == 0:
    print('尚无人工标注(adj_label 全空,来源: %s)。请先完成盲标并导出 CSV。' % src); sys.exit(0)

d = df[valid].copy()
d['human'] = human[valid].values
d['exact'] = d['human'] == d['llm_label']
d['bin_human'] = (d['human'] == 'focus').astype(int)
d['bin_llm'] = (d['llm_label'] == 'focus').astype(int)
d['bin_match'] = d['bin_human'] == d['bin_llm']

def kappa(a, b):
    n = len(a); po = (a == b).mean()
    pa = a.value_counts(normalize=True); pb = b.value_counts(normalize=True)
    pe = sum(pa.get(k, 0) * pb.get(k, 0) for k in set(pa.index) | set(pb.index))
    return (po - pe) / (1 - pe) if pe < 1 else float('nan')

rep = {
    'n_annotated': n_done, 'n_total': len(df), 'annotation_source': src,
    'exact_3way': round(float(d['exact'].mean()), 4),
    'binary_focus_vs_nonfocus': round(float(d['bin_match'].mean()), 4),
    'kappa_3way': round(float(kappa(d['human'], d['llm_label'])), 4),
    'by_stratum': d.groupby('stratum').agg(
        n=('exact', 'size'), exact=('exact', 'mean'), binary=('bin_match', 'mean')
    ).round(3).to_dict('index'),
    'confusion': d.groupby(['human', 'llm_label']).size().unstack(fill_value=0).to_dict(),
    'llm_focus_calls_wrong': d[(d.llm_label == 'focus') & (~d.exact)][
        ['pilot_id', 'title', 'human']].to_dict('records'),
    'human_focus_llm_missed': d[(d.human == 'focus') & (~d.exact)][
        ['pilot_id', 'title', 'llm_label']].to_dict('records'),
}
gate = 'PASS' if rep['exact_3way'] >= 0.90 else ('FAIL' if rep['exact_3way'] < 0.85 else 'BORDERLINE(85–90%,需裁定)')
rep['gate_90pct'] = gate
out = os.path.join(GS, 'pilot_d1_100_compare_report.json')
json.dump(rep, open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
print(json.dumps(rep, ensure_ascii=False, indent=2)[:1500])
print('\n报告已存:', out)
