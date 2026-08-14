# -*- coding: utf-8 -*-
"""_l1_retest_kappa.py — 腿1 retest(round-2)intra-annotator κ 评分(2026-08-10 重标后运行)

输入:
  output/gate_samples/precision_400_annotation_export.csv        (round-1 冻结导出)
  output/gate_samples/precision_400_annotation_export_retest.csv (round-2 重标导出,pid 带 -r2)
  output/gate_samples/precision_400.csv                          (标题等,不符清单用)
  output/reports/l1_precision_report.json                        (读入,仅改写 retest 键)

口径(如实,与 _l1_precision.py 同风格):
  前 100 条(s18 工具 RETEST=ITEMS.slice(0,100),docstring 登记 L1-0001..0100);
  主口径=三分类(true/false/borderline)Cohen's κ;次口径=二分类(true vs not-true,
  与精度「剔 borderline」口径平行的敏感性);seed 固定 bootstrap(R=10000,percentile)
  95% CI。**κ 无预注册阈值**——按 E7' 单人协议设计作重测信度描述性证据,非门。

QC(硬断言,任一不过即退出非零):
  round-2 恰 100 行;pid 全带 -r2 后缀;基 pid 集 == round-1 导出前 100 个 pid 集;
  两轮 record_id 逐对一致;两轮标签全集 ⊆ {true,false,borderline} 且全已标;
  两轮导出 ts 间隔如实呈报(<14 天仅警示——工具端 14 天门禁/override 留痕为权威)。

产物:
  output/reports/l1_precision_report.json              (retest 键:占位串→结构化结果)
  output/gate_samples/precision_400_retest_discordance.csv (不符清单;全符时仅表头)

用法:
  python scripts/_l1_retest_kappa.py                    # 正式(8/10 重标导出就位后)
  python scripts/_l1_retest_kappa.py --retest S.csv --report-out T.json --discord-out D.csv
                                                        # 测试(合成件,不写正式产物)
"""
from __future__ import annotations

import argparse
import json
import os

import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GS = os.path.join(BASE, 'output', 'gate_samples')
SEED, R_BOOT = 20260810, 10000
LABELS = ('true', 'false', 'borderline')


def cohen_kappa(a, b, labels=LABELS):
    """a,b=等长标签序列(同序对齐)。返回 (po, pe, kappa)。"""
    a, b = list(a), list(b)
    n = len(a)
    po = sum(x == y for x, y in zip(a, b)) / n
    pe = sum((sum(x == l for x in a) / n) * (sum(y == l for y in b)) / n for l in labels)
    kappa = (po - pe) / (1 - pe) if pe < 1.0 else float('nan')
    return po, pe, kappa


def boot_ci(a, b, labels=LABELS):
    """对(label 对)行级重抽样,percentile 95% CI(seed 固定,确定性)。
    pe==1 的重抽样(两评分者均单类,κ 无定义)剔除并计数——偏态边际下罕见,如实登记。"""
    rng = np.random.default_rng(SEED)
    a, b = np.asarray(a), np.asarray(b)
    ks = np.empty(R_BOOT)
    n = len(a)
    for i in range(R_BOOT):
        idx = rng.integers(0, n, n)
        ks[i] = cohen_kappa(a[idx], b[idx], labels)[2]
    n_ex = int(np.isnan(ks).sum())
    ci = [round(float(np.nanquantile(ks, 0.025)), 4), round(float(np.nanquantile(ks, 0.975)), 4)]
    return (ci, n_ex)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--r1', default=os.path.join(GS, 'precision_400_annotation_export.csv'))
    ap.add_argument('--retest', default=os.path.join(GS, 'precision_400_annotation_export_retest.csv'))
    ap.add_argument('--sample', default=os.path.join(GS, 'precision_400.csv'))
    ap.add_argument('--report', default=os.path.join(BASE, 'output', 'reports', 'l1_precision_report.json'))
    ap.add_argument('--report-out', default=None, help='默认覆写 --report(仅改写 retest 键)')
    ap.add_argument('--discord-out', default=os.path.join(GS, 'precision_400_retest_discordance.csv'))
    args = ap.parse_args()
    report_out = args.report_out or args.report

    r1 = pd.read_csv(args.r1, dtype=str).fillna('')
    r2 = pd.read_csv(args.retest, dtype=str).fillna('')
    src = pd.read_csv(args.sample, dtype=str).fillna('')

    # ---- QC:结构 ----
    assert len(r2) == 100, f'round-2 行数 {len(r2)} != 100'
    assert r2['pid'].str.endswith('-r2').all(), '存在无 -r2 后缀的 round-2 pid'
    r2 = r2.copy()
    r2['base_pid'] = r2['pid'].str.replace(r'-r2$', '', regex=True)
    assert r2['base_pid'].is_unique, 'round-2 基 pid 存在重复'
    r1_100 = r1.head(100)
    assert set(r2['base_pid']) == set(r1_100['pid']), \
        'round-2 基 pid 集 != round-1 前 100 pid 集(前 100 定义不符)'
    m = r1_100[['pid', 'record_id', 'adj_label', 'ts']].merge(
        r2[['base_pid', 'record_id', 'adj_label', 'ts']],
        left_on='pid', right_on='base_pid', suffixes=('_r1', '_r2'))
    assert len(m) == 100, '对齐后行数 != 100'
    assert (m['record_id_r1'] == m['record_id_r2']).all(), '存在两轮 record_id 不一致(非同一样本)'
    for col in ('adj_label_r1', 'adj_label_r2'):
        assert (m[col] != '').all(), f'{col} 存在未标行'
        bad = set(m[col]) - set(LABELS)
        assert not bad, f'{col} 存在非法标签 {bad}'

    # ---- ts 间隔(如实呈报;工具端门禁为权威) ----
    t1 = pd.to_datetime(m['ts_r1'], errors='coerce', utc=True)
    t2 = pd.to_datetime(m['ts_r2'], errors='coerce', utc=True)
    gap_days = round(float((t2.min() - t1.max()).total_seconds()) / 86400, 2) \
        if t1.notna().all() and t2.notna().all() else None
    if gap_days is not None and gap_days < 14:
        print(f'[警示] 导出 ts 间隔 {gap_days} 天 < 14(工具端 override 留痕为权威,如实呈报)')

    # ---- κ ----
    a, b = m['adj_label_r1'], m['adj_label_r2']
    po3, pe3, k3 = cohen_kappa(a, b)
    ci3, ex3 = boot_ci(a, b)
    ab = a.ne('true').map({True: 'not_true', False: 'true'})
    bb = b.ne('true').map({True: 'not_true', False: 'true'})
    po2, pe2, k2 = cohen_kappa(ab, bb, ('true', 'not_true'))
    ci2, ex2 = boot_ci(ab, bb, ('true', 'not_true'))
    conf = {l1: {l2: int(((a == l1) & (b == l2)).sum()) for l2 in LABELS} for l1 in LABELS}
    dis = m[m['adj_label_r1'] != m['adj_label_r2']]
    lab_r1 = m['adj_label_r1'].value_counts().to_dict()
    lab_r2 = m['adj_label_r2'].value_counts().to_dict()
    print(f"[QC] 100 对全对齐:labels r1 {lab_r1} / r2 {lab_r2};不符 {len(dis)} 对")
    print(f"[κ 三分类] po={po3:.4f} pe={pe3:.4f} κ={k3:.4f} CI95 {ci3}")
    print(f"[κ 二分类(true vs not)] po={po2:.4f} pe={pe2:.4f} κ={k2:.4f} CI95 {ci2}")

    # ---- 不符清单 ----
    d = dis.merge(src[['record_id', 'system', 'fy', 'title']],
                  left_on='record_id_r1', right_on='record_id', how='left')
    out_d = d[['pid', 'record_id_r1', 'system', 'fy', 'adj_label_r1', 'adj_label_r2', 'title']]
    out_d.columns = ['pid', 'record_id', 'system', 'fy', 'round1_label', 'round2_label', 'title']
    out_d.to_csv(args.discord_out, index=False, encoding='utf-8-sig')
    print(f'[不符清单] {len(out_d)} 行 → {args.discord_out}')

    # ---- 改写报告 retest 键(round-1 各键逐字保留) ----
    rep = json.load(open(args.report, encoding='utf-8'))
    rep['retest'] = {
        'round': 2,
        'design': 'round-1 盲标前 100 条(L1-0001..0100)≥14 天后隐答案重标(s18 工具 retest 模式,'
                  '导出 pid 带 -r2;14 天门禁与 override 留痕在工具端)',
        'n_pairs': 100,
        'retest_export': os.path.basename(args.retest),
        'ts_round1_range': [str(m['ts_r1'].min()), str(m['ts_r1'].max())],
        'ts_retest_range': [str(m['ts_r2'].min()), str(m['ts_r2'].max())],
        'ts_gap_days_min_r2_minus_max_r1': gap_days,
        'labels_round1': {k: int(v) for k, v in lab_r1.items()},
        'labels_retest': {k: int(v) for k, v in lab_r2.items()},
        'confusion_3class_r1_rows_r2_cols': conf,
        'kappa_3class': {'po': round(po3, 4), 'pe': round(pe3, 4), 'point': round(k3, 4),
                         'ci95_boot': ci3, 'seed': SEED, 'R': R_BOOT,
                         'boot_pe1_excluded': ex3},
        'kappa_binary_true_vs_not': {'po': round(po2, 4), 'pe': round(pe2, 4), 'point': round(k2, 4),
                                     'ci95_boot': ci2, 'seed': SEED, 'R': R_BOOT,
                                     'boot_pe1_excluded': ex2},
        'discordance': {'n': int(len(dis)),
                        'file': os.path.relpath(args.discord_out, BASE) if len(dis) else None,
                        'note': '不符清单逐条列 pid/record_id/两轮标签/标题;全符时 file=null'},
        'threshold': '无预注册阈值(E7\' 单人协议:重测信度为一致性证据,描述性呈报非门)',
    }
    with open(report_out, 'w', encoding='utf-8') as f:
        json.dump(rep, f, ensure_ascii=False, indent=1)
    print('[报告] retest 键已写入 →', report_out)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
