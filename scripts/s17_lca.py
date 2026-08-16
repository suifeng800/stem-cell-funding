# -*- coding: utf-8 -*-
"""s17_lca.py — L3 潜类别机器有效性(2026-07-26,v3.0 修订 R4)。
通道=不完美检验,Bayesian/EM Hui-Walter 传统;零金标。
  检验(NIH):title(T0 族)/terms(SC_PHRASE)/rcdc(RCDC_STEM)/abstract(SC_PHRASE)
  检验(CORDIS):title/escv(/21/37/163/657)/topic(修复版 TOPIC_A)/objective(SC_PHRASE)
纪律(R4):①全语料拟合(含 OUT;格由检验定义,禁格内拟合,后验聚合回格);
  ②条件相关对联合参数化(NIH terms∧rcdc;CORDIS escv∧topic),M0 独立/M1 主相关/
  M2 扩展相关 三结构敏感性(Albert & Dodd 告诫);③模拟恢复实验先于真实拟合,
  FAIL 即退出;④非参 bootstrap CI(200 次,seed 20260726);⑤多起点 EM 取最优 LL。
用法:python scripts/s17_lca.py  → output/reports/lca_report.json"""
import csv, glob, json, os, re, sys, time
import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.environ.get('STEM_CELL_SOURCES', r'D:\education\sources')  # sources 正本库根(归档复现:设环境变量指向 DOI-2 解包目录)
RPT = os.path.join(BASE, 'output', 'reports')
CACHE = os.path.join(BASE, 'cache')
VOCAB = json.load(open(os.path.join(BASE, 'vocab', 'vocab_v3.3_2026-08-10.json'), encoding='utf-8'))
# 重筛(2026-08-11,rescreen 分支):v3.1→v3.3 冻结词表;title 检验=T0_PHRASE∪T0_ML,
# v3.3 的 T0 增补(hematopoietic cell transplant 等)由此进入检验——协议 §9.5 第一接触面。
# 未变通道(terms/rcdc/abstract/escv/topic 正则不随词表)Se/Sp 逐对呈报=仪器稳定性检验。
SEED = 20260726
def log(m): print(f'[{time.strftime("%H:%M:%S")}] {m}', flush=True)

def union_re(terms, ci=True, word=True):
    pats = sorted({t for t in terms}, key=len, reverse=True)
    body = '|'.join(re.escape(t) for t in pats)
    return re.compile(rf'\b(?:{body})\b' if word else rf'(?:{body})', re.I if ci else 0)

T0_PHRASE = union_re([t for g in VOCAB['T0'].values() for t in g])
T0_ACRO = union_re([t for g in VOCAB['T0_acro_case_sensitive'].values() for t in g], ci=False)
T0_ML = union_re([t for g in VOCAB['T0_multilingual'].values() for t in g], word=False)
SC_PHRASE = re.compile(r'\bstem[ -]?cell|pluripotent', re.I)
RCDC_STEM = re.compile(r'Stem Cell Research', re.I)
TOPIC_A = re.compile(r'\bstem[ -]?cell|stemness|pluripotent|regenerative medicine|cell therap|organoid', re.I)
ESCV_STEM = '/21/37/163/657'
HITS_CACHE = os.path.join(CACHE, 'lca_abs_hits.json')

# ---------------------------------------------------------------- EM 核
def comp_probs(structure, params, z):
    """structure: list of ('i', j) 独立检验 | ('j', (a,b)) 联合对。
    返回 16 个 pattern 在 Z=z 下的概率(检验位序固定 title,a2,a3,a4)。"""
    out = np.ones(16)
    for kind, idx in structure:
        if kind == 'i':
            p1, p0 = params[('t', idx, z)]  # [P(T=1|Z=z), P(T=0|Z=z)]
            bits = (np.arange(16) >> (3 - idx)) & 1
            out *= np.where(bits == 1, p1, p0)
        else:
            a, b = idx
            q = params[('q', a, b, z)]  # 序: 11,10,01,00
            ba = (np.arange(16) >> (3 - a)) & 1
            bb = (np.arange(16) >> (3 - b)) & 1
            out *= q[ba * 2 + bb]
    return out

def em_fit(counts, structure, init, tol=1e-13, maxit=5000):
    params = {k: np.array(v, float) for k, v in init.items()}
    N = counts.sum(); ll_old = -np.inf
    p1_cache = {}
    for it in range(maxit):
        w1 = comp_probs(structure, params, 1) * params[('pi',)]
        w0 = comp_probs(structure, params, 0) * (1 - params[('pi',)])
        tot = np.clip(w0 + w1, 1e-300, None)
        ll = float((counts * np.log(tot)).sum())
        post1 = w1 / tot
        N1 = float((counts * post1).sum()); N0 = N - N1
        for kind, idx in structure:
            if kind == 'i':
                bits = (np.arange(16) >> (3 - idx)) & 1
                p1_z1 = float((counts * post1 * bits).sum()) / max(N1, 1e-12)
                p1_z0 = float((counts * (1 - post1) * bits).sum()) / max(N0, 1e-12)
                params[('t', idx, 1)] = [np.clip(p1_z1, 1e-6, 1 - 1e-6), 0]
                params[('t', idx, 0)] = [np.clip(p1_z0, 1e-6, 1 - 1e-6), 0]
                params[('t', idx, 1)][1] = 1 - params[('t', idx, 1)][0]
                params[('t', idx, 0)][1] = 1 - params[('t', idx, 0)][0]
            else:
                a, b = idx
                ba = (np.arange(16) >> (3 - a)) & 1
                bb = (np.arange(16) >> (3 - b)) & 1
                k = ba * 2 + bb
                q1 = np.array([(counts * post1 * (k == kk)).sum() for kk in range(4)]) / max(N1, 1e-12)
                q0 = np.array([(counts * (1 - post1) * (k == kk)).sum() for kk in range(4)]) / max(N0, 1e-12)
                params[('q', a, b, 1)] = np.clip(q1, 1e-9, 1)
                params[('q', a, b, 0)] = np.clip(q0, 1e-9, 1)
                params[('q', a, b, 1)] /= params[('q', a, b, 1)].sum()
                params[('q', a, b, 0)] /= params[('q', a, b, 0)].sum()
        params[('pi',)] = N1 / N
        if abs(ll - ll_old) < tol * max(1, abs(ll)):
            break
        ll_old = ll
    return params, ll, post1

def make_init(structure, pi, se_level, rng=None):
    p = {('pi',): pi}
    for kind, idx in structure:
        if kind == 'i':
            se = np.clip(se_level + (rng.uniform(-0.05, 0.05) if rng else 0), 0.05, 0.95)
            p[('t', idx, 1)] = [se, 1 - se]
            p[('t', idx, 0)] = [0.01, 0.99]
        else:
            a, b = idx
            p[('q', a, b, 1)] = np.array([se_level**2, se_level*(1-se_level), se_level*(1-se_level), (1-se_level)**2]) + 0.01
            p[('q', a, b, 1)] /= p[('q', a, b, 1)].sum()
            p[('q', a, b, 0)] = np.array([0.0001, 0.005, 0.005, 0.9899])
    return p

def canonicalize(structure, params, post1):
    """方向规整(潜类标签不可识别性):P(t_title=1|Z=1) ≥ P(t_title=1|Z=0),
    即 title 检验对 Z=1 正信息;否则交换类标签(似然不变,确定性)。
    主拟合与每个 bootstrap 重复均须调用(否则 CI 混合两种朝向)。"""
    if params[('t', 0, 1)][0] >= params[('t', 0, 0)][0]:
        return params, post1
    new = {('pi',): 1 - params[('pi',)]}
    for kind, idx in structure:
        if kind == 'i':
            new[('t', idx, 1)] = params[('t', idx, 0)]
            new[('t', idx, 0)] = params[('t', idx, 1)]
        else:
            a, b = idx
            new[('q', a, b, 1)] = params[('q', a, b, 0)]
            new[('q', a, b, 0)] = params[('q', a, b, 1)]
    return new, 1 - post1

def best_fit(counts, structure, warm=None):
    cands = [make_init(structure, pi, se) for pi in (0.01, 0.03) for se in (0.4, 0.6)]
    if warm is not None:
        cands.insert(0, warm)
    best, bll = None, -np.inf
    for init in cands:
        params, ll, post1 = em_fit(counts, structure, init)
        if ll > bll:
            best, bll, bpost = params, ll, post1
    best, bpost = canonicalize(structure, best, bpost)
    return best, bll, bpost

# ---------------------------------------------------------------- 模拟验证
def simulate(true_params, structure, N, rng):
    p1 = comp_probs(structure, true_params, 1) * true_params[('pi',)]
    p0 = comp_probs(structure, true_params, 0) * (1 - true_params[('pi',)])
    probs = p0 + p1
    return rng.multinomial(N, probs / probs.sum())

def run_simulation():
    log('模拟恢复实验(3 场景 × 2 重复)...')
    rng = np.random.default_rng(SEED)
    N = 992378
    scen = {}
    # A: 独立,NIH 式参数
    sA = [('i', 0), ('i', 1), ('i', 2), ('i', 3)]
    tA = make_init(sA, 0.015, 0)
    for j, se in zip(range(4), [0.5, 0.55, 0.45, 0.6]):
        tA[('t', j, 1)] = [se, 1 - se]
        tA[('t', j, 0)] = [0.002, 0.998]
    scen['A_indep'] = (sA, tA)
    # B: terms∧rcdc 相关(联合 q)
    sB = [('i', 0), ('j', (1, 2)), ('i', 3)]
    tB = make_init(sB, 0.02, 0)
    tB[('t', 0, 1)] = [0.5, 0.5]; tB[('t', 0, 0)] = [0.001, 0.999]
    tB[('t', 3, 1)] = [0.6, 0.4]; tB[('t', 3, 0)] = [0.02, 0.98]
    tB[('q', 1, 2, 1)] = np.array([0.50, 0.05, 0.05, 0.40])
    tB[('q', 1, 2, 0)] = np.array([0.0005, 0.005, 0.005, 0.9895])
    scen['B_deppair'] = (sB, tB)
    # C: 极低患病率
    tC = make_init(sA, 0.003, 0)
    for j, se in zip(range(4), [0.5, 0.55, 0.45, 0.6]):
        tC[('t', j, 1)] = [se, 1 - se]
        tC[('t', j, 0)] = [0.002, 0.998]
    scen['C_lowprev'] = (sA, tC)
    results = {}
    for name, (structure, truth) in scen.items():
        errs_pi, errs_se, errs_sp = [], [], []
        for rep in range(2):
            counts = simulate(truth, structure, N, rng)
            est, _, _ = best_fit(counts, structure)
            errs_pi.append(abs(est[('pi',)] - truth[('pi',)]) / truth[('pi',)])
            for kind, idx in structure:
                if kind == 'i':
                    errs_se.append(abs(est[('t', idx, 1)][0] - truth[('t', idx, 1)][0]))
                    errs_sp.append(abs(est[('t', idx, 0)][1] - truth[('t', idx, 0)][1]))
        mpi, mse, msp = max(errs_pi), max(errs_se), max(errs_sp)
        ok = bool(mpi < 0.15 and mse < 0.05 and msp < 0.005)
        results[name] = {'pi_rel_err': round(float(mpi), 5), 'se_abs_err': round(float(mse), 5),
                         'sp_abs_err': round(float(msp), 6), 'pass': ok}
        log(f'  {name}: pi_rel_err={mpi:.4f} se_err={mse:.4f} sp_err={msp:.5f} → {"PASS" if ok else "FAIL"}')
    return results, all(r['pass'] for r in results.values())

# ---------------------------------------------------------------- 数据
def build_tests():
    log('载入语料并构建检验位...')
    c = pd.read_parquet(os.path.join(BASE, 'data', 's0_corpus.parquet'),
                        columns=['record_id', 'system', 'title', 'anchor_text', 'rcdc',
                                 'escv_codes', 'topic_title'])
    for col in ['record_id', 'system', 'title', 'anchor_text', 'rcdc', 'escv_codes', 'topic_title']:
        c[col] = c[col].astype(object).fillna('')  # pandas 3.0 Arrow→object(本机 ArrowMemoryError 先例)
    c['t_title'] = (c.title.str.contains(T0_PHRASE) | c.title.str.contains(T0_ML))
    # 注:T0_ACRO 裸缩写不入 title 检验——该通道本身需守卫确认(NSC/HSC 等假命中),
    # 免把 PURGED 噪声注入检验(acro 通道 66 条,量小,舍弃保精度)
    nih = (c.system == 'NIH').to_numpy()
    # 全列计算(每系统只取用各自检验,见 NIH_COLS/COR_COLS)
    c['t_terms'] = c['anchor_text'].str.contains(SC_PHRASE)
    c['t_rcdc'] = c['rcdc'].str.contains(RCDC_STEM)
    c['t_escv'] = c['escv_codes'].str.contains(ESCV_STEM, regex=False)
    c['t_topic'] = c['topic_title'].str.contains(TOPIC_A)
    # 摘要/objective 命中(带缓存)
    if os.path.exists(HITS_CACHE):
        hits = json.load(open(HITS_CACHE, encoding='utf-8'))
        nih_hit, cor_hit = set(hits['nih']), set(hits['cordis'])
        log(f'摘要命中缓存载入(NIH {len(nih_hit):,} / CORDIS {len(cor_hit):,})')
    else:
        need_nih = set(c['record_id'].to_numpy()[nih])
        nih_hit, seen = set(), set()
        files = glob.glob(os.path.join(SRC, r'nih\backfill_applid_24fields', 'abstracts_*', 'batch_*.jsonl'))
        files.append(os.path.join(SRC, r'nih\backfill_applid_24fields', 'cit_2014_2021.jsonl'))
        for f in files:
            with open(f, encoding='utf-8') as fh:
                for line in fh:
                    if '"appl_id"' not in line and 'appl_id' not in line:
                        continue
                    r = json.loads(line)
                    a = str(r.get('appl_id'))
                    if a in need_nih:
                        seen.add(a)
                        if SC_PHRASE.search(r.get('abstract_text') or ''):
                            nih_hit.add(a)
        cor_hit = set()
        for p in [r'cordis\h2020_extracted\project.csv', r'cordis\horizon_extracted\project.csv']:
            for r in csv.DictReader(open(os.path.join(SRC, p), encoding='utf-8', errors='replace', newline=''), delimiter=';'):
                if SC_PHRASE.search(r.get('objective') or ''):
                    cor_hit.add(r['id'])
        json.dump({'nih': sorted(nih_hit), 'cordis': sorted(cor_hit),
                   'nih_seen': len(seen)}, open(HITS_CACHE, 'w', encoding='utf-8'))
        log(f'摘要扫描完成:NIH 命中 {len(nih_hit):,}(有摘要 {len(seen):,}/{len(need_nih):,}),CORDIS 命中 {len(cor_hit):,}')
    c['t_abs'] = np.array([r in nih_hit or r in cor_hit
                           for r in c['record_id'].to_numpy()])
    return c, len(nih_hit), len(cor_hit)

def pattern_counts(df, cols):
    bits = np.zeros(len(df), int)
    for i, col in enumerate(cols):
        bits |= df[col].values.astype(int) << (3 - i)
    return np.bincount(bits, minlength=16).astype(float)

# ---------------------------------------------------------------- 主流程
def main():
    sim, ok = run_simulation()
    if not ok:
        log('模拟验证 FAIL——不真实拟合,先修实现。')
        json.dump({'simulation': sim, 'status': 'SIM_FAIL'},
                  open(os.path.join(RPT, 'lca_report.json'), 'w', encoding='utf-8'),
                  ensure_ascii=False, indent=2)
        return 1
    c, nh, ch = build_tests()
    nih_df = c[c.system == 'NIH']; cor_df = c[c.system == 'CORDIS']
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
    counts = {'NIH': pattern_counts(nih_df, NIH_COLS), 'CORDIS': pattern_counts(cor_df, COR_COLS)}
    fits, report = {}, {'created': pd.Timestamp.now().isoformat(), 'seed': SEED,
                        'simulation': sim, 'structures': {}, 'note':
                        'EM Hui-Walter;全语料拟合(格由检验定义,禁格内拟合);'
                        'M0 独立/M1 主相关对/M2 扩展相关对;CI=非参 bootstrap 200 次'}
    rng = np.random.default_rng(SEED + 1)
    for sname, (nih_s, cor_s) in STRUCT.items():
        fits[sname] = {}
        for sysname, cnt, structure in [('NIH', counts['NIH'], nih_s), ('CORDIS', counts['CORDIS'], cor_s)]:
            params, ll, post1 = best_fit(cnt, structure)
            boots_pi, boots_post = [], []
            N = int(cnt.sum())
            for rep in range(200):
                cb = rng.multinomial(N, cnt / N).astype(float)
                bp, _, bpost = best_fit(cb, structure, warm=params)
                boots_pi.append(bp[('pi',)]); boots_post.append(bpost)
            boots_pi = np.array(boots_pi); boots_post = np.array(boots_post)
            pi_ci = np.percentile(boots_pi, [2.5, 97.5])
            tests_out = {}
            for kind, idx in structure:
                if kind == 'i':
                    se = params[('t', idx, 1)][0]; sp = params[('t', idx, 0)][1]
                    tests_out[f't{idx}'] = {'se': round(se, 4), 'sp': round(sp, 4)}
                else:
                    a, b = idx
                    tests_out[f'q({a},{b})'] = {'z1': np.round(params[('q', a, b, 1)], 4).tolist(),
                                                'z0': np.round(params[('q', a, b, 0)], 4).tolist()}
            fits[sname][sysname] = {'params': params, 'll': ll, 'post1': post1,
                                    'pi_ci': pi_ci, 'post_boot': boots_post}
            report['structures'].setdefault(sname, {})[sysname] = {
                'll': round(ll, 2), 'pi': round(params[('pi',)], 5),
                'pi_ci95': [round(float(x), 5) for x in pi_ci], 'tests': tests_out}
            log(f'{sname}/{sysname}: pi={params[("pi",)]:.4f} CI=[{pi_ci[0]:.4f},{pi_ci[1]:.4f}] ll={ll:.1f}')
    # ---- 后验聚合回格(主结构 M1)
    g = pd.read_parquet(os.path.join(BASE, 'data', 'screening_groups_v3.parquet'),
                        columns=['record_id', 'system', 'group_v3', 'cell_v3'])
    post_frames = []
    for sysname, df, cols in [('NIH', nih_df, NIH_COLS), ('CORDIS', cor_df, COR_COLS)]:
        bits = np.zeros(len(df), int)
        for i, col in enumerate(cols):
            bits |= df[col].values.astype(int) << (3 - i)
        post = fits['M1_main'][sysname]['post1'][bits]
        post_lo = np.percentile(fits['M1_main'][sysname]['post_boot'], 2.5, axis=0)[bits]
        post_hi = np.percentile(fits['M1_main'][sysname]['post_boot'], 97.5, axis=0)[bits]
        post_frames.append(pd.DataFrame({'record_id': df.record_id.values,
                                         'post': post, 'post_lo': post_lo, 'post_hi': post_hi}))
    pf = pd.concat(post_frames)
    g = g.merge(pf, on='record_id', how='left')
    # 摘要确认率(描述层,来自预飞)
    abs_rate = {}
    pj = os.path.join(RPT, 'calib_preflight.json')
    if os.path.exists(pj):
        for r in json.load(open(pj, encoding='utf-8'))['by_cell']:
            if r['system'] == 'ALL':
                abs_rate[r['cell']] = r['hit_rate_of_avail']
    cells = []
    for (grp, cell), x in g.groupby(['group_v3', 'cell_v3']):
        if grp in ('OUT',) or cell == '':
            cells.append({'group': grp, 'cell': '(group)', 'n': int(len(x)),
                          'post_sum': int(round(x.post.sum())),
                          'post_prev': round(float(x.post.mean()), 4),
                          'post_sum_ci95': [int(round(x.post_lo.sum())), int(round(x.post_hi.sum()))],
                          'abs_conf_rate': None})
        else:
            cells.append({'group': grp, 'cell': cell, 'n': int(len(x)),
                          'post_sum': int(round(x.post.sum())),
                          'post_prev': round(float(x.post.mean()), 4),
                          'post_sum_ci95': [int(round(x.post_lo.sum())), int(round(x.post_hi.sum()))],
                          'abs_conf_rate': abs_rate.get(cell)})
    report['per_cell_M1'] = cells
    gg = g.groupby('group_v3')
    report['by_group_M1'] = {grp: {'n': int(len(x)), 'post_sum': int(round(x.post.sum())),
                                   'post_sum_ci95': [int(round(x.post_lo.sum())), int(round(x.post_hi.sum()))]}
                             for grp, x in gg}
    out = os.path.join(RPT, 'lca_report.json')
    json.dump(report, open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
    log('报告已存: ' + out)
    print('\n== L3 潜类别:格级后验(M1 主结构)==')
    for r in cells:
        print(f"{r['group']:>6} {r['cell']:>20} n={r['n']:>7,} post_sum={r['post_sum']:>7,} "
              f"prev={r['post_prev']:.3f} CI={r['post_sum_ci95']} abs={r['abs_conf_rate']}")
    return 0

if __name__ == '__main__':
    sys.exit(main())
