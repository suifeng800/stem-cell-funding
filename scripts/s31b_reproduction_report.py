# -*- coding: utf-8 -*-
"""S31B 复现报告(v3.3 敏感性臂终步,2026-08-17 设;原拟名 S31′)

两件事:①聚合 v3.3 链各步门布尔;②将各步新鲜产物与 qc/canonical_ledger_v33.json
逐值对账;inherited 步(ledger 标 inherited=v3.0)以 v3.0 正典值对账并在
chain_status 标记为 v3.0-inherited(不在本臂重跑,不判异常)。
输出 output/reports/s31b_reproduction_report.json。
退出码:0=全过;1=有 FAIL。
"""
import json
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
RPT = BASE / "output" / "reports"
LEDGER = BASE / "qc" / "canonical_ledger_v33.json"
STATE = BASE / "output" / "checkpoints" / "run_state.json"
OUT = RPT / "s31b_reproduction_report.json"


def resolve(d, dotted):
    if dotted.endswith('#len'):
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
    inherited = set(led['meta'].get('inherited_steps', []))
    steps_out = {}
    n_fail = 0
    for key, spec in led['steps'].items():
        entry = {'report': spec['report'], 'inherited': spec.get('inherited', 'v3.3'),
                 'exists': False, 'gates': [], 'mismatch': [], 'missing_value': [],
                 'n_values': 0, 'pass': False}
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

    chain = {}
    if STATE.exists():
        st = json.loads(STATE.read_text(encoding='utf-8'))['steps']
        chain = {k: v.get('status') for k, v in st.items()
                 if k not in ('S31', 'S31B')}
        for k in inherited:
            if k in chain:
                chain[k] = 'v3.0-inherited'
        not_ok = {k: v for k, v in chain.items()
                  if v != 'ok' and v != 'v3.0-inherited'
                  and not (k == 'S16' and v == 'not_implemented')}
    else:
        not_ok = {'run_state': 'missing'}
    all_pass = n_fail == 0 and not not_ok

    doc = {'generated_at': time.strftime('%Y-%m-%d %H:%M:%S'),
           'purpose': 'v3.3 敏感性臂复现验收:各步门布尔聚合 + canonical_ledger_v33 '
                      '逐值对账 + inherited 标记',
           'ledger': str(LEDGER), 'ledger_meta': led.get('meta'),
           'inherited_steps': sorted(inherited),
           'steps': steps_out, 'chain_status': chain, 'chain_not_ok': not_ok,
           'all_pass': all_pass}
    OUT.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding='utf-8')
    n_vals = sum(e['n_values'] for e in steps_out.values())
    n_gates = sum(len(e['gates']) for e in steps_out.values())
    print(f"[S31B] {len(steps_out)} 步(其中 inherited {len(inherited)}),{n_gates} 门布尔,"
          f"{n_vals} 值对账;链状态异常 {len(not_ok)};总判 "
          f"{'PASS' if all_pass else 'FAIL'} → {OUT}")
    for k, e in steps_out.items():
        if not e['pass']:
            print(f"  [FAIL] {k}: gates_bad={[g for g in e['gates'] if not g['pass']]}"
                  f" mismatch={len(e['mismatch'])} missing={len(e['missing_value'])}"
                  f" exists={e['exists']}")
    return 0 if all_pass else 1


if __name__ == '__main__':
    raise SystemExit(main())
