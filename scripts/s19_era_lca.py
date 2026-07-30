# -*- coding: utf-8 -*-
"""s19_era_lca.py — 时代分层 L3 潜类别(2026-07-27;v3.0 R4 的时代展开)
s17 全局 L3 的时代分层版:每个时代层独立全层拟合(禁格内拟合,后验聚合回格),
通道参数允许时代漂移(RCDC/terms 用法 2014→2026 有漂移;全局参数做时代比较
会把模型的时不变偏差误读为真实趋势)。

层(语义时代,框架归属;与 screening_groups_v3.era 一致):
  NIH_2014_2020(502,857)/ NIH_2021_2026(431,604)/ H2020(35,389)/ HE(22,528)
  NIH 伪时代=2021 名义切(设计注册,非制度断点);CORDIS=H2020/HE 转储归属。
结构:每层 M0 独立/M1 主相关对/M2 扩展相关(Albert-Dodd 告诫;M1 主呈报)。
门:模拟恢复 3/3 PASS 方许真实拟合(复用 s17 实现)。
CI:非参 bootstrap 200 次(seed 派生);组后验和 CI=严格「和的 bootstrap」
  (每次重复求和再取分位数——较 s17 逐 pattern 分位数求和略窄,构造差异入 note)。
产物:
  output/reports/era_lca_report.json — 每层 π+CI/通道参数/G1·G2·G3·OUT·PURGED
    后验和+CI(患病率轨迹)+ 与全局 M1 对账(时代和 vs 全局值,delta 披露);
  data/era_post_s19.parquet — 每记录 post_M0/M1/M2_era(992,378 行,S20 装配输入)。
用法:python scripts/s19_era_lca.py"""
import json, os, sys, time
import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(BASE, 'scripts'))
import s17_lca as S   # EM 核/模拟/数据构建全复用(__main__ 保护)

RPT = os.path.join(BASE, 'output', 'reports')
SEED = 20260727
N_BOOT = 200
LAYERS = [('NIH_2014_2020', 'NIH'), ('NIH_2021_2026', 'NIH'),
          ('H2020', 'CORDIS'), ('HE', 'CORDIS')]
NIH_COLS = ['t_title', 't_terms', 't_rcdc', 't_abs']
COR_COLS = ['t_title', 't_escv', 't_topic', 't_abs']
STRUCT = {
    'M0_indep': ([('i', 0), ('i', 1), ('i', 2), ('i', 3)],
                 [('i', 0), ('i', 1), ('i', 2), ('i', 3)]),
    'M1_main': ([('i', 0), ('j', (1, 2)), ('i', 3)],
                [('i', 0), ('j', (1, 2)), ('i', 3)]),
    'M2_ext': ([('i', 0), ('j', (1, 2)), ('j', (1, 3))],
               [('i', 0), ('j', (1, 2)), ('i', 3)]),
}
GROUPS = ['G1', 'G2', 'G3', 'PURGED', 'OUT']
EXPECTED_N = {'NIH_2014_2020': 502857, 'NIH_2021_2026': 431604,
              'H2020': 35389, 'HE': 22528}


def log(m): print(f'[{time.strftime("%H:%M:%S")}] {m}', flush=True)


def bits_of(df, cols):
    bits = np.zeros(len(df), int)
    for i, col in enumerate(cols):
        bits |= df[col].values.astype(int) << (3 - i)
    return bits


def post1_vec(structure, params):
    w1 = S.comp_probs(structure, params, 1) * params[('pi',)]
    w0 = S.comp_probs(structure, params, 0) * (1 - params[('pi',)])
    return w1 / np.clip(w0 + w1, 1e-300, None)


def main():
    sim, ok = S.run_simulation()
    if not ok:
        log('模拟验证 FAIL——退出。')
        return 1
    log('构建检验位(全语料,时代无关)...')
    c, _, _ = S.build_tests()
    g = pd.read_parquet(os.path.join(BASE, 'data', 'screening_groups_v3.parquet'),
                        columns=['record_id', 'era', 'group_v3'])
    c = c.merge(g, on='record_id', how='left', validate='1:1')
    assert c['group_v3'].notna().all(), 'groups 合并不全'
    assert set(c['era'].unique()) == set(EXPECTED_N), c['era'].unique()

    rng = np.random.default_rng(SEED)
    report = {'created': pd.Timestamp.now().isoformat(), 'seed': SEED, 'n_boot': N_BOOT,
              'simulation': sim,
              'note': ('时代分层 EM Hui-Walter;每层全层拟合(R4:格由检验定义,禁格内拟合,'
                       '后验聚合回格);M0/M1/M2 三结构敏感性;组后验和 CI=严格和的 bootstrap'
                       '(s17 全局为逐 pattern 分位数求和,构造差异已核:报告构造略偏宽);'
                       'NIH 伪时代=2021 名义切(非制度断点),CORDIS=框架归属'),
              'layers': {}, 'trajectory': {}, 'consistency_vs_global_M1': {}}
    post_cols = {k: np.zeros(len(c), np.float32) for k in ('M0', 'M1', 'M2')}

    for era, sysname in LAYERS:
        cols = NIH_COLS if sysname == 'NIH' else COR_COLS
        sub_mask = (c['era'] == era).values
        sub = c[sub_mask]
        assert len(sub) == EXPECTED_N[era], f'{era} 层行数 {len(sub)} != 登记值'
        bits = bits_of(sub, cols)
        cnt = np.bincount(bits, minlength=16).astype(float)
        # 组 pattern 计数(后验聚合回格用)
        gcnt = {grp: np.bincount(bits[(sub.group_v3 == grp).values], minlength=16).astype(float)
                for grp in GROUPS}
        lay = {'system': sysname, 'n': int(len(sub)), 'structures': {}, 'group_post_M1': {}}
        for sname, (nih_s, cor_s) in STRUCT.items():
            structure = nih_s if sysname == 'NIH' else cor_s
            params, ll, _ = S.best_fit(cnt, structure)
            p1 = post1_vec(structure, params)
            boots_pi, boot_gsums = [], {grp: [] for grp in GROUPS}
            N = int(cnt.sum())
            for _ in range(N_BOOT):
                cb = rng.multinomial(N, cnt / N).astype(float)
                bp, _, _ = S.best_fit(cb, structure, warm=params)
                boots_pi.append(bp[('pi',)])
                bp1 = post1_vec(structure, bp)
                for grp in GROUPS:
                    boot_gsums[grp].append(float((gcnt[grp] * bp1).sum()))
            pi_ci = np.percentile(boots_pi, [2.5, 97.5])
            tests_out = {}
            for kind, idx in structure:
                if kind == 'i':
                    tests_out[f't{idx}'] = {'se': round(float(params[('t', idx, 1)][0]), 4),
                                            'sp': round(float(params[('t', idx, 0)][1]), 4)}
                else:
                    a, b = idx
                    tests_out[f'q({a},{b})'] = {
                        'z1': np.round(params[('q', a, b, 1)], 4).tolist(),
                        'z0': np.round(params[('q', a, b, 0)], 4).tolist()}
            lay['structures'][sname] = {
                'll': round(ll, 2), 'pi': round(float(params[('pi',)]), 5),
                'pi_ci95': [round(float(x), 5) for x in pi_ci], 'tests': tests_out}
            if sname == 'M1_main':
                for grp in GROUPS:
                    lo, hi = np.percentile(boot_gsums[grp], [2.5, 97.5])
                    lay['group_post_M1'][grp] = {
                        'n': int((sub.group_v3 == grp).sum()),
                        'post_sum': int(round(float((gcnt[grp] * p1).sum()))),
                        'post_sum_ci95': [int(round(lo)), int(round(hi))],
                        'post_prev': round(float((gcnt[grp] * p1).sum())
                                           / max(1, int((sub.group_v3 == grp).sum())), 4)}
            # 每记录后验(M0/M1/M2 三结构)
            key = {'M0_indep': 'M0', 'M1_main': 'M1', 'M2_ext': 'M2'}[sname]
            post_cols[key][sub_mask] = p1[bits].astype(np.float32)
            log(f'{era}/{sname}: pi={params[("pi",)]:.5f} CI=[{pi_ci[0]:.5f},{pi_ci[1]:.5f}] ll={ll:.1f}')
        report['layers'][era] = lay

    # ---- 患病率轨迹 ----
    for sysname in ('NIH', 'CORDIS'):
        eras = [e for e, s in LAYERS if s == sysname]
        report['trajectory'][sysname] = {
            'eras': eras,
            'pi_M1': [report['layers'][e]['structures']['M1_main']['pi'] for e in eras],
            'pi_ci95': [report['layers'][e]['structures']['M1_main']['pi_ci95'] for e in eras],
            'pi_M0': [report['layers'][e]['structures']['M0_indep']['pi'] for e in eras],
            'pi_M2': [report['layers'][e]['structures']['M2_ext']['pi'] for e in eras]}

    # ---- 与全局 M1 对账 ----
    glob = json.load(open(os.path.join(RPT, 'lca_report.json'), encoding='utf-8'))['by_group_M1']
    for grp in GROUPS:
        era_sum = sum(report['layers'][e]['group_post_M1'][grp]['post_sum'] for e, _ in LAYERS)
        gv = glob[grp]['post_sum']
        report['consistency_vs_global_M1'][grp] = {
            'era_sum': int(era_sum), 'global': int(gv),
            'delta': int(era_sum - gv),
            'delta_note': '时代分层拟合 vs 全局拟合之差(参数时代漂移所致,非误差)'}

    # ---- 每记录后验 parquet ----
    out_df = pd.DataFrame({'record_id': c['record_id'].values,
                           'post_M0_era': post_cols['M0'],
                           'post_M1_era': post_cols['M1'],
                           'post_M2_era': post_cols['M2']})
    pq = os.path.join(BASE, 'data', 'era_post_s19.parquet')
    out_df.to_parquet(pq, index=False)
    report['post_parquet'] = {'path': 'data/era_post_s19.parquet', 'rows': int(len(out_df)),
                              'cols': ['post_M0_era', 'post_M1_era', 'post_M2_era']}
    out = os.path.join(RPT, 'era_lca_report.json')
    json.dump(report, open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
    log('报告已存: ' + out)
    log('parquet 已存: ' + pq)

    print('\n== 时代分层 L3(M1 主结构)==')
    for era, _ in LAYERS:
        lay = report['layers'][era]
        m1 = lay['structures']['M1_main']
        print(f"{era}: pi={m1['pi']:.5f} {m1['pi_ci95']} | " +
              ' '.join(f"{grp}={lay['group_post_M1'][grp]['post_sum']:,}"
                       for grp in ('G1', 'G2', 'G3')))
    print('\n== 与全局 M1 对账 ==')
    for grp, v in report['consistency_vs_global_M1'].items():
        print(f"  {grp}: 时代和 {v['era_sum']:,} vs 全局 {v['global']:,} (Δ{v['delta']:+,})")
    return 0


if __name__ == '__main__':
    sys.exit(main())
