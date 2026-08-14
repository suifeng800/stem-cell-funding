# -*- coding: utf-8 -*-
"""S31 复现报告(全链终步,2026-08-14 设)
=============================
两件事:①聚合各步报告的门布尔;②将各步新鲜产物与 qc/canonical_ledger.json
(Phase C 已验证正典值)逐值对账。输出 output/reports/s31_reproduction_report.json
——一页 PASS/FAIL 即「一键跑通且复现正典」的验收证据。
容差:int 精确相等;float |Δ| ≤ max(1e-9, 1e-9·|正典|)(实证逐位一致,见 ledger meta)。
退出码:0=全过;1=有 FAIL。
"""
import json, os, sys, time
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
RPT = BASE / "output" / "reports"
LEDGER = BASE / "qc" / "canonical_ledger.json"
STATE = BASE / "output" / "checkpoints" / "run_state.json"
OUT = RPT / "s31_reproduction_report.json"


def resolve(d, dotted):
    if dotted.endswith('#len'):          # 列表长度约定(如 s27 bh_family 为 list)
        val, ok = resolve(d, dotted[:-4])
        return (len(val), True) if ok and isinstance(val, list) else (None, False)
    for k in dotted.split('.'):
        if not isinstance(d, dict) or k not in d:
            return None, False
        d = d[k]
    return d, True


def close(a, b):
    if isinstance(b, bool) or isinstance(a, bool):
        return a == b
    if isinstance(b, int) and isinstance(a, int):
        return a == b
    try:
        return abs(float(a) - float(b)) <= max(1e-9, 1e-9 * abs(float(b)))
    except (TypeError, ValueError):
        return False


def main() -> int:
    led = json.loads(LEDGER.read_text(encoding='utf-8'))
    steps_out = {}
    n_fail = 0
    for key, spec in led['steps'].items():
        entry = {'report': spec['report'], 'exists': False, 'gates': [], 'mismatch': [],
                 'missing_value': [], 'n_values': 0, 'pass': False}
        fp = RPT / spec['report']
        if not fp.exists():
            steps_out[key] = entry
            n_fail += 1
            continue
        entry['exists'] = True
        fresh = json.loads(fp.read_text(encoding='utf-8'))
        vr = None
        if spec.get('value_report') and (RPT / spec['value_report']).exists():
            vr = json.loads((RPT / spec['value_report']).read_text(encoding='utf-8'))
        for gpath, want in spec['gates'].items():
            got, ok = resolve(fresh, gpath)
            if not ok and vr is not None:
                got, ok = resolve(vr, gpath)
            gok = ok and got == want
            entry['gates'].append({'path': gpath, 'want': want, 'got': got, 'pass': gok})
        for vpath, want in spec['values'].items():
            got, ok = resolve(fresh, vpath)
            if not ok:
                entry['missing_value'].append(vpath)
            elif not close(got, want):
                entry['mismatch'].append({'path': vpath, 'want': want, 'got': got})
            entry['n_values'] += 1
        entry['pass'] = (all(g['pass'] for g in entry['gates'])
                         and not entry['mismatch'] and not entry['missing_value'])
        if not entry['pass']:
            n_fail += 1
        steps_out[key] = entry

    # 无 ledger 条目的链步(S0/S4/S4B/S4B2/S5/P0E/P1E/P2E/S14/S16/S18)以 run_state 为准
    chain = {}
    if STATE.exists():
        st = json.loads(STATE.read_text(encoding='utf-8'))['steps']
        # S31 自身的 run_state 在本步运行期间恒为 running,不参与链状态判定;
        # S16 系 R4 废止的人标校准桩(not_implemented=预期终态),不计异常。
        chain = {k: v.get('status') for k, v in st.items() if k != 'S31'}
        not_ok = {k: v for k, v in chain.items()
                  if v != 'ok' and not (k == 'S16' and v == 'not_implemented')}
    else:
        not_ok = {'run_state': 'missing'}
    all_pass = n_fail == 0 and not not_ok

    doc = {'generated_at': time.strftime('%Y-%m-%d %H:%M:%S'),
           'purpose': '一键全链复现验收:各步门布尔聚合 + canonical ledger 逐值对账',
           'ledger': str(LEDGER), 'ledger_meta': led.get('meta'),
           'steps': steps_out, 'chain_status': chain, 'chain_not_ok': not_ok,
           'all_pass': all_pass}
    OUT.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding='utf-8')
    n_vals = sum(e['n_values'] for e in steps_out.values())
    n_gates = sum(len(e['gates']) for e in steps_out.values())
    print(f"[S31] 复现报告:{len(steps_out)} 步,{n_gates} 门布尔,{n_vals} 值对账;"
          f"链状态异常 {len(not_ok)};总判 {'PASS' if all_pass else 'FAIL'} → {OUT}")
    for k, e in steps_out.items():
        if not e['pass']:
            print(f"  [FAIL] {k}: gates_bad={[g for g in e['gates'] if not g['pass']]}"
                  f" mismatch={len(e['mismatch'])} missing={len(e['missing_value'])}"
                  f" exists={e['exists']}")
    return 0 if all_pass else 1


if __name__ == '__main__':
    raise SystemExit(main())
