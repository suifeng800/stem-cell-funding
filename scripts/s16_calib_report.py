# -*- coding: utf-8 -*-
# SUPERSEDED(2026-07-26,v3.0 R4):人标校准废止,由 s17_lca.py(L1+L3)取代;留痕不删。
"""
s16_calib_report.py — v3.0 校准报告(2026-07-26)
读 calib_v3_annotation_export.csv → 各格 focus 比例(Wilson 95% CI)+ 序贯截断状态 +
G2/G3 校正值(delta 法 SE)。非门:无阈值判定,纯测量呈报。
用法:python scripts/s16_calib_report.py

桩协议(run_all 退出码约定):R4(2026-07-26)已废止人标校准,正常复现流程不会生成
calib_v3_annotation_export.csv;此时本步以退出码 3 宣告「未实现(桩)」,run_all
记 not_implemented 并继续 S17。若冻结样本日后用于备援 PPI 且存在标注导出,本脚本
仍可离线手工运行以产出 legacy 报告。
"""
import os, json, sys
import numpy as np
import pandas as pd

EXIT_NOT_IMPLEMENTED = 3  # run_all 约定:桩模块退出码

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GS = os.path.join(BASE, 'output', 'gate_samples')
RPT = os.path.join(BASE, 'output', 'reports')

CELL_POOL = {  # 来源格池量(s13 groups_v3 实测)
    'cal_double': ('G2', 'channel_double', 36138),
    'cal_terms': ('G2', 'channel_terms_only', 41662),
    'cal_cls': ('G2', 'channel_cls_only', 3228),
    'cal_trackb': ('G3', 'track_b', 19798),
    'cal_t2': ('G3', 't2_only', 2011),
    'cal_acro': ('G3', 'acro_residue', 33),
    'cal_topic': ('G3', 'topic_phrase+topic_tag', 25),
}
CI_TARGET = {'cal_terms': 0.12, 'cal_trackb': 0.12}   # 其余抽样层 0.15;全量层不设


def wilson(k, n, z=1.96):
    if n == 0:
        return (np.nan, np.nan, np.nan)
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return p, max(0.0, c - h), min(1.0, c + h)


def main():
    exp_path = os.path.join(GS, 'calib_v3_annotation_export.csv')
    blind = pd.read_csv(os.path.join(GS, 'calib_v3_blind.csv'), dtype=str).fillna('')
    if not os.path.exists(exp_path):
        print('尚无标注导出(calib_v3_annotation_export.csv);R4 已废止人标校准,'
              'S16 按桩处理(由 S17 L3 取代)。')
        sys.exit(EXIT_NOT_IMPLEMENTED)
    exp = pd.read_csv(exp_path, dtype=str).fillna('')
    exp = exp[exp['adj_label'].str.strip() != ''].drop_duplicates(subset='calib_id', keep='last')
    df = blind.drop(columns=['adj_label', 'stem_type', 'notes']) \
        .merge(exp[['calib_id', 'adj_label']], on='calib_id', how='inner')
    df['human'] = df['adj_label'].str.strip().str.lower()
    df = df[df['human'].isin(['focus', 'tool', 'borderline'])]

    rows, corr, var = [], {}, 0.0
    for st, (grp, cell, pool) in CELL_POOL.items():
        x = df[df.stratum == st]
        n, k, b = len(x), int((x.human == 'focus').sum()), int((x.human == 'borderline').sum())
        p, lo, hi = wilson(k, n)
        hw = (hi - lo) / 2 if n else np.nan
        full = st in ('cal_acro', 'cal_topic')
        tgt = CI_TARGET.get(st, 0.15)
        status = ('全量层' if full else
                  ('无标注' if n == 0 else
                   ('可停(CI达标)' if (n >= 20 and hw <= tgt) else
                    ('续标(目标±%.0f%%)' % (tgt * 100)))))
        rows.append({'stratum': st, 'group': grp, 'cell': cell, 'pool': pool,
                     'n': n, 'focus': k, 'borderline': b,
                     'focus_rate': round(p, 4) if n else None,
                     'ci95': [round(lo, 4), round(hi, 4)] if n else None,
                     'ci_halfwidth': round(hw, 4) if n else None, 'status': status})
        if n and not full:
            corr[cell] = {'pool': pool, 'p': p, 'est': pool * p,
                          'var': pool * pool * p * (1 - p) / n}
        elif n and full:  # 全量层:比例即总体(仍有标注自身不确定性,按二项计)
            corr[cell] = {'pool': pool, 'p': p, 'est': pool * p, 'var': 0.0}

    g2_est = sum(v['est'] for k, v in corr.items() if k.startswith('channel_'))
    g3_est = sum(v['est'] for k, v in corr.items() if not k.startswith('channel_'))
    se = float(np.sqrt(sum(v['var'] for v in corr.values())))
    rep = {
        'created': pd.Timestamp.now().isoformat(), 'n_annotated': len(df),
        'by_stratum': rows,
        'corrected_focus_estimates': {
            'G2_focus_est': round(g2_est), 'G3_focus_est': round(g3_est),
            'G2G3_focus_est': round(g2_est + g3_est), 'SE_delta': round(se, 1),
            'note': '校正值=Σ 格池量×格 focus 率;SE 为 delta 法(格间独立);'
                    'G1 精度另由腿1 precision_400 承担,不在此校正',
        },
    }
    out = os.path.join(RPT, 'calib_v3_report.json')
    json.dump(rep, open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
    for r in rows:
        print('%-11s n=%3d focus=%3d (%.1f%%) CI=%s %s' % (
            r['stratum'], r['n'], r['focus'],
            100 * (r['focus_rate'] or 0), r['ci95'], r['status']))
    print('\nG2 校正 focus 估计: %s | G3: %s | 合计: %s ± %s' % (
        f"{g2_est:,.0f}", f"{g3_est:,.0f}", f"{g2_est+g3_est:,.0f}", f"{se:,.0f}"))
    print('报告已存:', out)


if __name__ == '__main__':
    main()
