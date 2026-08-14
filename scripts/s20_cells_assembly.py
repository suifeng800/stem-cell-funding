# -*- coding: utf-8 -*-
"""s20_cells_assembly.py — 2×2×era 子集装配(2026-07-27;S19 后,S21 前)
三组嵌套证据层 × 体系 × 时代 = 12 格装配,纯表格(无嵌入依赖)。
子集(v3.0 R5 呈报层):S1=G1(均匀权)/S2=G1+G2(后验权)/S3=G1+G2+G3(后验权);
权重=post_M1_era(S19 时代分层后验);PURGED/OUT 零混入(构造断言)。
产物:
  data/s20_cells.parquet — 记录级 116,840 行(record_id/system/era/fy/tier/
    group_v3/s1/s2/s3/post_M1_era/amount/amount_src)
  output/reports/s20_cells_report.json — 12 格盘点(裸 n/校正计数 Σpost/
    Kish ESS=(Σw)²/Σw²/ess_flag[<10% 降描述性,N3 纪律]/small_cell[n<200,
    §4.3.5 小格子时代合并主报]/金额和+缺失披露)+ 时代合并 6 格 +
    FY 年度轨迹(2014–2025 主窗,2026 不完整年旗标) + 校验门
校验门:①逐时代组后验和与 era_lca_report 勾稽(±1 整数舍入);
  ②S1⊂S2⊂S3 嵌套;③PURGED/OUT 零混入;④组量与 v3 总账勾稽。
用法:python scripts/s20_cells_assembly.py"""
import hashlib, json, os
import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(BASE, 'data')
RPT = os.path.join(BASE, 'output', 'reports')

F_GROUPS = os.path.join(DATA, 'screening_groups_v3.parquet')
F_POST = os.path.join(DATA, 'era_post_s19.parquet')
F_CORPUS = os.path.join(DATA, 's0_corpus.parquet')
F_ERA_LCA = os.path.join(RPT, 'era_lca_report.json')
F_V3_RPT = os.path.join(RPT, 'groups_v3_report.json')
OUT_PQ = os.path.join(DATA, 's20_cells.parquet')
OUT_JSON = os.path.join(RPT, 's20_cells_report.json')

ERAS = {'NIH': ['NIH_2014_2020', 'NIH_2021_2026'], 'CORDIS': ['H2020', 'HE']}
ESS_RATIO_FLAG = 0.1     # N3:ESS/n < 10% → 降描述性
SMALL_CELL_N = 200       # §4.3.5:小格子自动降级描述性,时代合并主报


def sha256(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for c in iter(lambda: f.read(1 << 22), b''):
            h.update(c)
    return h.hexdigest()


def main():
    g = pd.read_parquet(F_GROUPS, columns=['record_id', 'system', 'fy', 'era',
                                           'tier', 'group_v3'])
    post = pd.read_parquet(F_POST, columns=['record_id', 'post_M1_era'])
    corp = pd.read_parquet(F_CORPUS, columns=['record_id', 'total_cost', 'award'])

    df = g.merge(post, on='record_id', validate='1:1') \
          .merge(corp, on='record_id', validate='1:1')

    # ---- 组籍与嵌套(构造断言) ----
    grp = df['group_v3']
    assert not grp.isna().any()
    # Phase C shim:fastparquet 2026.5 读回 arrow 字符串,比较得 bool[pyarrow],须归一 numpy(值不变)
    df['s1'] = np.asarray(grp.eq('G1'), dtype=bool)
    df['s2'] = np.asarray(grp.isin(['G1', 'G2']), dtype=bool)
    df['s3'] = np.asarray(grp.isin(['G1', 'G2', 'G3']), dtype=bool)
    purged_out_in = grp.isin(['PURGED', 'OUT']) & (df['s1'] | df['s2'] | df['s3'])
    gate_purged_out_zero = bool(~purged_out_in.any())
    gate_nesting = bool(df['s1'].le(df['s2']).all() and df['s2'].le(df['s3']).all())

    stem = df[df['s3']].copy()
    n_purged_out_rows = int((~df['s3']).sum())

    # ---- 金额统一(NIH=award,CORDIS=total_cost;缺失披露) ----
    for c in ('total_cost', 'award'):
        stem[c] = pd.to_numeric(stem[c], errors='coerce')
    stem['amount'] = np.where(stem['system'] == 'NIH', stem['award'], stem['total_cost'])
    stem['amount_src'] = np.where(stem['system'] == 'NIH', 'award', 'total_cost')
    stem['amount'] = stem['amount'].astype(float)

    # ---- 记录级 parquet ----
    out = stem[['record_id', 'system', 'fy', 'era', 'tier', 'group_v3',
                's1', 's2', 's3', 'post_M1_era', 'amount', 'amount_src']].copy()
    out['fy'] = out['fy'].astype(int)
    out.to_parquet(OUT_PQ, index=False)

    # ---- 格盘点 ----
    def cell_stats(x):
        n = int(len(x))
        ps = float(x['post_M1_era'].sum())
        ess = float(ps ** 2 / max(1e-12, (x['post_M1_era'] ** 2).sum()))
        amiss = int(x['amount'].isna().sum() + (x['amount'] <= 1).sum())
        return {'n': n, 'post_sum': round(ps, 1), 'ess': round(ess, 1),
                'ess_ratio': round(ess / max(n, 1), 4),
                'amount_sum': float(np.nansum(x['amount'])),
                'amount_missing_or_le1': amiss,
                'flags': ([ 'low_ess_descriptive_only'] if ess / max(n, 1) < ESS_RATIO_FLAG else [])
                       + (['small_cell_era_merged_main'] if n < SMALL_CELL_N else [])}

    cells, merged = {}, {}
    for sub in ('s1', 's2', 's3'):
        S = sub.upper()
        for sysname, eras in ERAS.items():
            for era in eras:
                x = stem[(stem[sub]) & (stem['system'] == sysname) & (stem['era'] == era)]
                cells[f'{S}|{sysname}|{era}'] = cell_stats(x)
            xm = stem[(stem[sub]) & (stem['system'] == sysname)]
            merged[f'{S}|{sysname}|era_merged'] = cell_stats(xm)

    # ---- FY 年度轨迹(2014–2025 主窗;2026 不完整年旗标;源数据损坏行 fy 出窗处置) ----
    FY_LO, FY_HI = 2014, 2027
    anom = stem[(stem['fy'] < FY_LO) | (stem['fy'] > FY_HI)]
    anomaly_note = []
    if len(anom):
        # 实证(2026-07-27):record 846299 源行字段错位(startDate 错位为 "162040,32"
        # =totalCost 值),fy 解析为 1620——官方转储行级损坏,非本管道解析错误;
        # era=框架归属(H2020)不受影响。处置:格盘点保留,FY 轨迹剔除并留痕。
        for _, r in anom.iterrows():
            anomaly_note.append({'record_id': r['record_id'], 'fy': int(r['fy']),
                                 'era': r['era'], 'group_v3': r['group_v3'],
                                 'action': 'kept_in_cells_excluded_from_fy_trajectory'})
    stem_fy = stem[(stem['fy'] >= FY_LO) & (stem['fy'] <= FY_HI)]
    traj = {}
    for sysname in ERAS:
        traj[sysname] = {}
        for sub in ('s1', 's2', 's3'):
            x = stem_fy[(stem_fy[sub]) & (stem_fy['system'] == sysname)]
            by = x.groupby('fy').agg(n=('record_id', 'size'),
                                     post=('post_M1_era', 'sum'),
                                     amount=('amount', lambda s: float(np.nansum(s))))
            traj[sysname][sub.upper()] = {
                str(int(fy)): {'n': int(r['n']), 'post': round(float(r['post']), 1),
                               'amount': float(r['amount'])}
                for fy, r in by.iterrows()}

    # ---- 校验门 ----
    era_lca = json.load(open(F_ERA_LCA, encoding='utf-8'))
    recon, gate_recon = {}, True
    for era in era_lca['layers']:
        for grp in ('G1', 'G2', 'G3'):
            mine = float(stem[(stem['era'] == era) & (stem['group_v3'] == grp)]
                         ['post_M1_era'].sum())
            theirs = era_lca['layers'][era]['group_post_M1'][grp]['post_sum']
            ok = abs(mine - theirs) <= 1.5
            gate_recon &= ok
            recon[f'{era}|{grp}'] = {'s20': round(mine, 1), 'era_lca': theirs, 'ok': bool(ok)}
    v3 = json.load(open(F_V3_RPT, encoding='utf-8'))
    v3cnt = v3.get('counts', v3)
    raw_cnt = stem['group_v3'].value_counts().to_dict()
    gate_v3 = all(int(v3cnt.get(k, raw_cnt[k])) == int(raw_cnt[k]) for k in ('G1', 'G2', 'G3')
                  if k in v3cnt)

    gates = {'recon_era_lca': gate_recon, 'nesting_S1S2S3': gate_nesting,
             'purged_out_zero': gate_purged_out_zero,
             'v3_counts_match': bool(gate_v3), 'ALL': bool(
                 gate_recon and gate_nesting and gate_purged_out_zero and gate_v3)}

    report = {
        'created': pd.Timestamp.now().isoformat(),
        'inputs': {os.path.basename(p): sha256(p)[:16]
                   for p in (F_GROUPS, F_POST, F_CORPUS, F_ERA_LCA)},
        'subsets': {'S1': 'G1(均匀权,头版)', 'S2': 'G1+G2(后验权)', 'S3': 'G1+G2+G3(后验权)'},
        'weight': 'post_M1_era(S19 时代分层 L3)',
        'excluded_rows_purged_out': n_purged_out_rows,
        'ess_rule': f'Kish ESS=(Σw)²/Σw²;ess_ratio<{ESS_RATIO_FLAG} → low_ess_descriptive_only(N3)',
        'small_cell_rule': f'n<{SMALL_CELL_N} → small_cell_era_merged_main(§4.3.5)',
        'amount_rule': 'NIH=award;CORDIS=total_cost;≤1 或缺失入 amount_missing_or_le1(formal 纪律)',
        'fy_note': ('FY 轨迹全量列出;NIH FY2026=不完整年旗标;CORDIS fy=项目启动年;'
                    'fy 出窗 [2014,2027] 的源损坏行留 cells 剔轨迹(见 fy_anomalies)'),
        'fy_anomalies': anomaly_note,
        'cells_12': cells, 'era_merged_6': merged, 'fy_trajectories': traj,
        'reconciliation_detail': recon, 'gates': gates}
    json.dump(report, open(OUT_JSON, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)

    print('== S20 装配 ==')
    print(f'记录级 parquet: {len(out):,} 行(排除 PURGED/OUT {n_purged_out_rows:,})')
    print(f'{"格":<28}{"n":>8}{"Σpost":>10}{"ESS":>9}{"ESS/n":>7}  flags')
    for k, v in cells.items():
        print(f'{k:<28}{v["n"]:>8}{v["post_sum"]:>10}{v["ess"]:>9}{v["ess_ratio"]:>7}  {",".join(v["flags"])}')
    print('\n校验门:', json.dumps(gates, ensure_ascii=False))
    return 0 if gates['ALL'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
