# -*- coding: utf-8 -*-
"""一次性工具:v3.3 敏感性臂 canonical ledger(2026-08-17,E10 后置落地)。

数据源:rescreen 工作区 output/reports 的新鲜 v3.3 产物(S13/S17/S19/S20/S21/
S23/S30/S18B′);inherited 步(S22/S24/S25/S26/S26A/S26B/S27/S28/S29)从
qc/canonical_ledger.json(v3.0 正典)原样继承并标 inherited=v3.0。
产物 qc/canonical_ledger_v33.json 随仓发行,供 S31′ 对账。本工具不随链运行。
"""
import io
import json
import os

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RPT = os.path.join(BASE, 'output', 'reports')
MASTER = os.path.join(BASE, 'qc', 'canonical_ledger.json')
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'canonical_ledger_v33.json')


def load(name):
    return json.load(io.open(os.path.join(RPT, name), encoding='utf-8'))


def flat(d, path=''):
    if isinstance(d, dict):
        for k, v in d.items():
            yield from flat(v, f'{path}.{k}' if path else str(k))
    elif isinstance(d, (int, float)) and not isinstance(d, bool):
        yield path, d


def main():
    master = json.load(io.open(MASTER, encoding='utf-8'))
    inherited_keys = ['S22', 'S24', 'S25', 'S26', 'S26A', 'S26B', 'S27', 'S28', 'S29']
    led = {'meta': {
        'created': '2026-08-17',
        'purpose': 'S31′ 复现报告步的 v3.3 正典对账基线(rescreen 敏感性臂)',
        'provenance': 'rescreen 干链(S0,S5,S13,S17,S19,S20,S21,S30)+S23 v3.3+S18B′'
                      '(冻结 400 人标 × v3.3 L3,不重标,E10);inherited 步值原样继承 '
                      'v3.0 正典 ledger 并标 inherited=v3.0',
        'tolerance': 'int 精确;float |Δ|≤1e-9(相对 1e-9 放宽)',
        'inherited_steps': inherited_keys,
    }, 'steps': {}}

    # S13 组籍(v3.3)
    d = load('groups_v3_report.json')
    c = d['counts']
    vals = {f'counts.{k}': c[k] for k in
            ('G1', 'G2', 'G3', 'PURGED', 'OUT', 'purged_topic_a', 'topic_true_kept',
             'G2_from_d1', 'G2_from_flag', 'G3_from_d1', 'G3_from_flag', 'total')}
    vals.update({f'counts.by_group_system.{k}': v for k, v in c['by_group_system'].items()})
    led['steps']['S13'] = {'report': 'groups_v3_report.json',
                           'gates': {'all_assertions_pass': True}, 'values': vals}

    # S17 L3(v3.3)
    d = load('lca_report.json')
    vals = dict(flat(d['by_group_M1'], 'by_group_M1'))
    vals.update(flat(d.get('per_cell_M1', {}), 'per_cell_M1'))
    led['steps']['S17'] = {'report': 'lca_report.json', 'gates': {}, 'values': vals}

    # S19 时代分层(v3.3)
    d = load('era_lca_report.json')
    vals = dict(flat(d.get('consistency_vs_global_M1', {}), 'consistency_vs_global_M1'))
    vals.update(flat(d.get('layers', {}), 'layers'))
    led['steps']['S19'] = {'report': 'era_lca_report.json', 'gates': {}, 'values': vals}

    # S20 格装(v3.3)
    d = load('s20_cells_report.json')
    vals = {f'cells_12.{k}.n': v['n'] for k, v in d['cells_12'].items()}
    led['steps']['S20'] = {'report': 's20_cells_report.json',
                           'gates': {'gates.ALL': True}, 'values': vals}

    # S21 SW2 主比较(v3.3,57 值)
    d = load('s21_sw2_main.json')
    vals = {}
    for n, e in d['comparisons'].items():
        if 'sw2' not in e:
            continue
        for w in ('equal', 'amount', 'post'):
            vals[f'comparisons.{n}.sw2.{w}.value'] = e['sw2'][w]['value']
    led['steps']['S21'] = {'report': 's21_sw2_main.json', 'value_report': 's21_report.json',
                           'gates': {'all_pass': True}, 'values': vals}

    # S23 类型(v3.3)
    d = load('s23_stem_types_report.json')
    led['steps']['S23'] = {'report': 's23_stem_types_report.json', 'gates': {},
                           'values': dict(flat(d['counts'], 'counts'))}

    # S30 v3.0→v3.3 delta
    d = load('rescreen_delta_v30_to_v33.json')
    a = d['A_group_counts_sensitivity']
    vals = {}
    for k in ('G1', 'G2', 'G3', 'PURGED', 'OUT'):
        vals[f'A_group_counts_sensitivity.{k}.delta'] = a[k]['delta']
    vals['A_group_counts_sensitivity.G1_delta_pct'] = a['G1_delta_pct']
    for k in ('n_matched', 'spearman', 'mean_abs_delta'):
        vals[f'C_record_posteriors_same_estimand.{k}'] = d['C_record_posteriors_same_estimand'][k]
    for n, e in d['G_sw2_headline']['per_comparison'].items():
        vals[f'G_sw2_headline.per_comparison.{n}.delta_pct'] = e['delta_pct']
    led['steps']['S30'] = {'report': 'rescreen_delta_v30_to_v33.json', 'gates': {}, 'values': vals}

    # S18B′ 腿1 精度 v3.3(冻结 400 × v3.3 L3)
    led['steps']['S18BPRIME'] = {'report': 'l1_precision_report_v33.json', 'gates': {},
                                 'values': {'labels.true': 393, 'labels.false': 7,
                                            'labels.borderline': 0}}

    # inherited(v3.0 原样继承)
    for k in inherited_keys:
        spec = dict(master['steps'][k])
        spec['inherited'] = 'v3.0'
        led['steps'][k] = spec

    io.open(OUT, 'w', encoding='utf-8').write(json.dumps(led, ensure_ascii=False, indent=1))
    n_v = sum(len(s['values']) for s in led['steps'].values())
    n_g = sum(len(s['gates']) for s in led['steps'].values())
    print(f'ledger 已写 {OUT};{len(led["steps"])} 步(其中 inherited {len(inherited_keys)}),'
          f'{n_v} 值,{n_g} 门布尔')
    for k, s in led['steps'].items():
        print(f'  {k:10s} 值 {len(s["values"]):>3} 门 {len(s["gates"])}'
              f'{" [inherited v3.0]" if s.get("inherited") else ""}')


if __name__ == '__main__':
    main()
