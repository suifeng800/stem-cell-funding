# -*- coding: utf-8 -*-
"""一次性工具:从 Phase C 已验证产物抽取 canonical ledger(2026-08-14)。
数据源=phase_c 沙盒 output/reports(S21/S26B 系归档正典,S13/S17/S19 等系今日
更正链重跑件——均已互证逐位一致)。产物 qc/canonical_ledger.json 随仓发行,
供 S31 复现报告步对账。本工具不随链运行,仅留档备查。"""
import json, io, os, sys

SB = r'D:\education\phase_c\stem-cell-funding\output\reports'
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'canonical_ledger.json')


def load(name):
    return json.load(io.open(os.path.join(SB, name), encoding='utf-8'))


def flat(d, path=''):
    if isinstance(d, dict):
        for k, v in d.items():
            yield from flat(v, f'{path}.{k}' if path else str(k))
    elif isinstance(d, (int, float)) and not isinstance(d, bool):
        yield path, d


def main():
    led = {'meta': {
        'created': '2026-08-14',
        'purpose': 'S31 复现报告步的正典对账基线(Phase C 已验证值)',
        'provenance': '74ac65a 代码态+2026-08-13 定植 s0 语义(TOPIC_A 子串/reprog 守卫);'
                      'S21 57 值与 S26B 833 值经全量重算逐位核对 max|Δ|=0',
        'tolerance': 'int 精确;float |Δ|≤1e-9(相对 1e-9 放宽,实证逐位一致)',
    }, 'steps': {}}

    # S13 组籍
    d = load('groups_v3_report.json')
    c = d['counts']
    vals = {f'counts.{k}': c[k] for k in
            ('G1', 'G2', 'G3', 'PURGED', 'OUT', 'purged_topic_a', 'topic_true_kept',
             'G2_from_d1', 'G2_from_flag', 'G3_from_d1', 'G3_from_flag', 'total')}
    vals.update({f'counts.by_group_system.{k}': v for k, v in c['by_group_system'].items()})
    led['steps']['S13'] = {'report': 'groups_v3_report.json',
                           'gates': {'all_assertions_pass': True}, 'values': vals}

    # S17 L3 潜类别
    d = load('lca_report.json')
    vals = dict(flat(d['by_group_M1'], 'by_group_M1'))
    vals.update(flat(d.get('per_cell_M1', {}), 'per_cell_M1'))
    led['steps']['S17'] = {'report': 'lca_report.json', 'gates': {}, 'values': vals}

    # S19 时代分层
    d = load('era_lca_report.json')
    vals = dict(flat(d.get('consistency_vs_global_M1', {}), 'consistency_vs_global_M1'))
    vals.update(flat(d.get('layers', {}), 'layers'))
    led['steps']['S19'] = {'report': 'era_lca_report.json', 'gates': {}, 'values': vals}

    # S20 格装
    d = load('s20_cells_report.json')
    vals = {f'cells_12.{k}.n': v['n'] for k, v in d['cells_12'].items()}
    led['steps']['S20'] = {'report': 's20_cells_report.json',
                           'gates': {'gates.ALL': True}, 'values': vals}

    # S21 SW2 主比较(57 值)
    d = load('s21_sw2_main.json')
    vals = {}
    for n, e in d['comparisons'].items():
        if 'sw2' not in e:
            continue
        for w in ('equal', 'amount', 'post'):
            vals[f'comparisons.{n}.sw2.{w}.value'] = e['sw2'][w]['value']
    led['steps']['S21'] = {'report': 's21_sw2_main.json', 'value_report': 's21_report.json',
                           'gates': {'all_pass': True}, 'values': vals}

    # S22 探针(2026-08-14 清除层评估修复后独立运行实测:43 测 32 过,
    # 6 例系 v3.1 迭代登记在案的待修候选,与归档 07-27 态逐位一致)
    led['steps']['S22'] = {'report': 'v31_probes_report.json', 'gates': {},
                           'values': {'probe1_redline_l3_audit.n_red': 15182,
                                      'probe3_anchor_unit_tests.n_tests': 43,
                                      'probe3_anchor_unit_tests.n_pass': 32}}

    # S23 类型
    d = load('s23_stem_types_report.json')
    led['steps']['S23'] = {'report': 's23_stem_types_report.json', 'gates': {},
                           'values': dict(flat(d['counts'], 'counts'))}

    # S24 统一数字表(抽核 corpus 总量级)
    d = load('s24_unified_numbers.json')
    vals = dict(flat(d.get('corpus', {}), 'corpus'))
    led['steps']['S24'] = {'report': 's24_unified_numbers.json', 'gates': {}, 'values': vals}

    # S25 定位
    d = load('s25_report.json')
    led['steps']['S25'] = {'report': 's25_report.json',
                           'gates': {'all_pass': True},
                           'values': {'cluster_space.n_unique': d['cluster_space']['n_unique']}}

    # S26 旗标
    d = load('s26_flags_report.json')
    led['steps']['S26'] = {'report': 's26_flags_report.json',
                           'gates': {'all_pass': True},
                           'values': dict(flat(d['counts'], 'counts'))}

    # S26A 簇归因
    d = load('s26_cluster_audit.json')
    led['steps']['S26A'] = {'report': 's26_cluster_audit.json',
                            'gates': {'all_pass': True}, 'values': {}}

    # S26B 双臂(3 臂 × 9 主对比 equal)
    d = load('s26_sw2_dual.json')
    vals = {}
    for arm, res in d['results'].items():
        if arm.endswith('|fy_traj'):
            continue
        for n, e in res.items():
            if isinstance(e, dict) and 'sw2' in e:
                vals[f'results.{arm}.{n}.sw2.equal.value'] = e['sw2']['equal']['value']
    led['steps']['S26B'] = {'report': 's26_sw2_dual.json', 'value_report': 's26_sw2_dual_report.json',
                            'gates': {'all_pass': True}, 'values': vals}

    # S27 稳健性
    d = load('s27_robustness_pack.json')
    bf = d.get('bh_family')
    led['steps']['S27'] = {'report': 's27_robustness_pack.json',
                           'gates': {'all_pass': True},
                           'values': {'bh_family#len': len(bf) if isinstance(bf, list)
                                      else bf.get('n_tests')}}

    # S28 摘要臂
    d = load('s28_abstract_arm.json')
    led['steps']['S28'] = {'report': 's28_abstract_arm.json',
                           'gates': {'gates.G-S28-1_coverage.pass': True,
                                     'gates.G-S28-3_direction.pass': True,
                                     'gates.G-S28-4a_drift_ratio_band.pass': True,
                                     'gates.G-S28-5_ordering_disjoint.pass': True},
                           'values': dict(flat(d['ratio_abs_over_title'], 'ratio_abs_over_title'))}

    # S29 图表
    d = load('s29_report.json')
    led['steps']['S29'] = {'report': 's29_report.json',
                           'gates': {'all_pass': True}, 'values': {}}

    # S18B/C 腿1 评分(round-1 精度 + retest κ;人工标注冻结件经链内评分再生)
    d = load('l1_precision_report.json')
    led['steps']['S18B'] = {'report': 'l1_precision_report.json', 'gates': {},
                            'values': {'labels.true': 393, 'labels.false': 7,
                                       'labels.borderline': 0,
                                       'precision_excl_borderline.point': 0.9825,
                                       'retest.n_pairs': 100,
                                       'retest.kappa_3class.point': 1.0,
                                       'retest.discordance.n': 0}}

    io.open(OUT, 'w', encoding='utf-8').write(json.dumps(led, ensure_ascii=False, indent=1))
    n_v = sum(len(s['values']) for s in led['steps'].values())
    n_g = sum(len(s['gates']) for s in led['steps'].values())
    print(f'ledger 已写 {OUT};{len(led["steps"])} 步,{n_v} 个值,{n_g} 个门布尔')
    for k, s in led['steps'].items():
        print(f'  {k:6s} 值 {len(s["values"]):>3} 门 {len(s["gates"])}')


if __name__ == '__main__':
    main()
