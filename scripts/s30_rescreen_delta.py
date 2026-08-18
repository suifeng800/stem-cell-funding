# -*- coding: utf-8 -*-
"""s30_rescreen_delta.py — v3.0→v3.3 重筛 delta 报告(2026-08-11,rescreen 分支)
比较协议(筛选稿 v3.0 §9 第5条b,R6 登记):
  同 estimand 可比 : π 潜涉率(全局+时代层)、记录级后验(两版共有记录);
  敏感性可比       : G1/G2/G3 校正计数、S1/S2/S3 格量、腿1 vs 腿1′(禁作同量两测);
  不可比           : title Se/Sp、跨版 LL;title 通道阳性率 delta 以「修订幅度」呈报;
  仪器稳定性       : 未变通道(NIH terms/rcdc/abstract;CORDIS escv/topic/objective)
                     Se/Sp 逐对呈报——证词表修订未污染其他通道。
  §9 第5条(R6)     : G1 计数变动 |Δ%|>5 → 「S1 对词表边界稳健」论断须修订。
读:主仓(v3.0 冻结基线,只读;可复现锚点=tag phase0-baseline-20260804/d1ded31)
   + 本 worktree(v3.3 产物)。
写:output/reports/rescreen_delta_v30_to_v33.json
2026-08-11 双轮发表级核实增补:C2 后验尾部构成/E2 t0 翻转分解/F2 组迁移机制归因/
H 勘误 11 行对照(全量运行时会算,禁手写);G 段 git-diff 守卫(worktree 内未重跑
的 s21_sw2_main.json 系 v3.0 提交冻结副本,不得充当 v3.3 产物,如实 PENDING)。
"""
import json
import os
import re

import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # worktree (v3.3)
# v3.0 冻结基线根:必须经环境变量 STEM_CELL_V30_ROOT 显式指向 DOI-3 提供的
# 冻结 v3.0 基线目录(output/reports 5 件 + data parquet 4 件 + vocab_v3.1)。
# 铸版(2026-08-18):已去本机默认值;缺 env 或缺件即非零退出。
V30 = os.environ.get('STEM_CELL_V30_ROOT')
if not V30:
    raise SystemExit("[s30] 必须设置 STEM_CELL_V30_ROOT(指向 DOI-3 的 v3.0 基线目录),见 REPRODUCTION §7。")
_req = [
    'output/reports/groups_v3_report.json',
    'output/reports/lca_report.json',
    'output/reports/era_lca_report.json',
    'output/reports/s20_cells_report.json',
    'output/reports/s21_sw2_main.json',
    'data/era_post_s19.parquet',
    'data/screening_set.parquet',
    'data/screening_groups_v3.parquet',
    'data/s0_corpus.parquet',
    'vocab/vocab_v3.1_2026-07-23.json',
]
_missing = [p for p in _req if not os.path.exists(os.path.join(V30, p))]
if _missing:
    raise SystemExit("[s30] STEM_CELL_V30_ROOT 缺件: " + ", ".join(_missing))
OUT = os.path.join(BASE, 'output', 'reports')
os.makedirs(OUT, exist_ok=True)


def jrpt(root, name):
    return json.load(open(os.path.join(root, 'output', 'reports', name), encoding='utf-8'))


def union_re(terms, ci=True, word=True):
    pats = sorted({t for t in terms}, key=len, reverse=True)
    body = '|'.join(re.escape(t) for t in pats)
    pat = rf'\b(?:{body})\b' if word else rf'(?:{body})'
    return re.compile(pat, re.I if ci else 0)


def joint_marginals(tests):
    """M1 联合对 q(1,2) 的通道边际(E6 教训:运行时自 z 模式求和)。
    z 序=[11,10,01,00]。返回 {ch1: {se,sp}, ch2: {se,sp}}。"""
    q = tests.get('q(1,2)')
    if not q:
        return {}
    z1, z0 = q['z1'], q['z0']
    return {'ch1': {'se': z1[0] + z1[1], 'sp': z0[2] + z0[3]},
            'ch2': {'se': z1[0] + z1[2], 'sp': z0[1] + z0[3]}}


def channel_block(lca, sysname):
    t = lca['structures']['M1_main'][sysname]['tests']
    m = joint_marginals(t)
    if sysname == 'NIH':
        return {'terms': m.get('ch1'), 'rcdc': m.get('ch2'),
                'abstract': {'se': t['t3']['se'], 'sp': t['t3']['sp']},
                'title_t0': {'se': t['t0']['se'], 'sp': t['t0']['sp']}}
    return {'escv': m.get('ch1'), 'topic': m.get('ch2'),
            'objective': {'se': t['t3']['se'], 'sp': t['t3']['sp']},
            'title_t0': {'se': t['t0']['se'], 'sp': t['t0']['sp']}}


def main():
    g30 = jrpt(V30, 'groups_v3_report.json')
    g33 = jrpt(BASE, 'groups_v3_report.json')
    l30 = jrpt(V30, 'lca_report.json')
    l33 = jrpt(BASE, 'lca_report.json')
    e30 = jrpt(V30, 'era_lca_report.json')
    e33 = jrpt(BASE, 'era_lca_report.json')
    s20_30 = jrpt(V30, 's20_cells_report.json')
    s20_33 = jrpt(BASE, 's20_cells_report.json')

    rep = {'created': pd.Timestamp.now().isoformat(),
           'protocol': '筛选稿 v3.0 §9 第5条(v3.1 重筛协议,R6 登记;冻结词表=v3.3_2026-08-10)',
           'v30_root': V30, 'v33_root': BASE,
           'v30_baseline_anchor': ('v3.0 基线可复现锚点=tag phase0-baseline-20260804'
               '(commit d1ded31;该树 s0/s17 读 vocab_v3.1_2026-07-23;v3.1↔v3.2 之 '
               'T0/T0_multilingual/T1/T2/exclusions/anchors 逐项同一,已验证)。'
               'master≥65d2bb4 起 s0/s17 读 v3.3,不能重产 v3.0 输出;'
               'v30_root 路径仅为冻结产物存放处。'),
           'known_issues': [
               {'id': 'KI-1', 'registered': '2026-08-11',
                'status': '已登记;修正随下一次公开同步落地',
                'text': '公开 master/v1.0.1(v3.3 词表 blob 4e0df90;主仓 master HEAD、'
                        'v1.0.1 tag 树、公开镜像 master 6611d27 及 Zenodo v1.0.1 归档树'
                        '均同一 blob)的 governance 字段保留冻结前草案措辞「未冻结草案」,'
                        '与 status=frozen(2026-08-10)并存。已铸发布件不重写(底线纪律);'
                        '修正文本见 rescreen 分支 884d5b6,随 S21′ 完成后的公开同步'
                        '(master 回合+镜像重建重推,若需再铸 v1.0.2)一并落地,'
                        '不单独触发 Phase B 重建。'},
               {'id': 'KI-2', 'registered': '2026-08-11',
                'status': '已闭合(2026-08-11):非讹字,项目术语',
                'text': 'governance 字段 v3.2 散文「路7 旗标层 2→5 组」之「路7」'
                        '非「§7」讹字——筛选稿 V2 文档(2026-07-23)U10 条目原文即'
                        '「路7 旗标层 2→5 组」(2026-07-24 登记,FULLCHAIN v2.7 '
                        '§4.1④/§4.6 同步);路7=项目第七路(富集旗标层)。'
                        '词表文本无需任何修改。'}]}

    # ---- A. 组籍计数(敏感性层)+ §9 第5条 ±5% 门 ----
    keys = ['G1', 'G2', 'G3', 'PURGED', 'OUT']
    c30, c33 = g30['counts'], g33['counts']
    grp = {k: {'v30': int(c30[k]), 'v33': int(c33[k]), 'delta': int(c33[k] - c30[k])}
           for k in keys}
    g1_pct = 100.0 * (c33['G1'] - c30['G1']) / c30['G1']
    grp['G1_delta_pct'] = round(g1_pct, 3)
    grp['s1_robustness_verdict'] = ('保持(|Δ|≤5%)' if abs(g1_pct) <= 5 else
                                    '论断须修订(|Δ|>5%,筛选稿 §9 第5条)')
    for cellkey in ('g2_cells', 'g3_cells'):
        cells = sorted(set(c30.get(cellkey, {})) | set(c33.get(cellkey, {})))
        grp[cellkey] = {c: {'v30': int(c30.get(cellkey, {}).get(c, 0)),
                            'v33': int(c33.get(cellkey, {}).get(c, 0))} for c in cells}
    rep['A_group_counts_sensitivity'] = grp

    # ---- B. π 潜涉率(同 estimand)----
    pi = {'global_M1': {}, 'era_M1': {}}
    for sysname in ('NIH', 'CORDIS'):
        a = l30['structures']['M1_main'][sysname]
        b = l33['structures']['M1_main'][sysname]
        pi['global_M1'][sysname] = {'v30': [a['pi'], a['pi_ci95']],
                                    'v33': [b['pi'], b['pi_ci95']],
                                    'delta': round(b['pi'] - a['pi'], 6)}
    for era in e30['layers']:
        a = e30['layers'][era]['structures']['M1_main']
        b = e33['layers'][era]['structures']['M1_main']
        pi['era_M1'][era] = {'v30': [a['pi'], a['pi_ci95']],
                             'v33': [b['pi'], b['pi_ci95']],
                             'delta': round(b['pi'] - a['pi'], 6)}
    rep['B_pi_latent_involvement_same_estimand'] = pi
    rep['B_note'] = ('v30 π 为冻结件存储精度(NIH 存 4 位小数),delta 基于存储值计算;'
                     'H2020/HE 点估计逐位不变而 CI 微移:s19 单一全局 RNG 流'
                     '(default_rng(SEED),层序 NIH→H2020→HE)被 NIH 侧计数向量变化牵连,'
                     'CORDIS 层 bootstrap 重抽样随之不同(重抽样伪影);CORDIS LCA 全部'
                     '输入列(title/anchor_text/escv/topic/objective 通道)逐位不变,'
                     '点估计不变与之自洽')

    # ---- C. 记录级后验(同 estimand,全语料共有记录)----
    p30 = pd.read_parquet(os.path.join(V30, 'data', 'era_post_s19.parquet'),
                          columns=['record_id', 'post_M1_era'])
    p33 = pd.read_parquet(os.path.join(BASE, 'data', 'era_post_s19.parquet'),
                          columns=['record_id', 'post_M1_era'])
    m = p30.merge(p33, on='record_id', suffixes=('_v30', '_v33'), validate='1:1')
    d = (m['post_M1_era_v33'] - m['post_M1_era_v30']).abs().to_numpy()
    rho = pd.Series(m['post_M1_era_v30']).corr(pd.Series(m['post_M1_era_v33']),
                                               method='spearman')
    rep['C_record_posteriors_same_estimand'] = {
        'n_matched': int(len(m)), 'spearman': round(float(rho), 6),
        'mean_abs_delta': round(float(d.mean()), 6),
        'median_abs_delta': round(float(np.median(d)), 6),
        'p_abs_delta_gt_0.1': round(float((d > 0.1).mean()), 6),
        'p_abs_delta_gt_0.5': round(float((d > 0.5).mean()), 6)}

    # ---- C2. 后验尾部构成(2026-08-11 双轮发表级核实定稿;全量运行时会算,禁手写)----
    # 两版 screening_set+组籍对照帧(C2/E2/F2 共用;v30 只读)
    _fc = ['record_id', 'system', 'title', 'cohort_layer', 'hit_t0', 'hit_t1',
           'anchorA', 'anchorB']
    _a = pd.read_parquet(os.path.join(V30, 'data', 'screening_set.parquet'), columns=_fc)
    _b = pd.read_parquet(os.path.join(BASE, 'data', 'screening_set.parquet'), columns=_fc)
    ss = _a.merge(_b, on='record_id', suffixes=('_30', '_33'), validate='1:1')
    g30p = pd.read_parquet(os.path.join(V30, 'data', 'screening_groups_v3.parquet'),
                           columns=['record_id', 'group_v3'])
    g33p = pd.read_parquet(os.path.join(BASE, 'data', 'screening_groups_v3.parquet'),
                           columns=['record_id', 'group_v3'])
    J = (ss.merge(g30p.rename(columns={'group_v3': 'g30'}), on='record_id', validate='1:1')
           .merge(g33p.rename(columns={'group_v3': 'g33'}), on='record_id', validate='1:1'))
    HCT_RE = r'hematopoietic cell transplant(?:ation)?'
    md = m[['record_id']].copy()
    md['d'] = (m['post_M1_era_v33'] - m['post_M1_era_v30']).to_numpy()
    md = md.merge(J, on='record_id', validate='1:1')
    hi = md[md.d.abs() > 0.5]
    band = md[(md.d.abs() > 0.1) & (md.d.abs() <= 0.5)]
    rep['C2_posterior_tail_composition'] = {
        'gt_0.5': {
            'n': int(len(hi)), 'n_up': int((hi.d > 0).sum()),
            'n_down': int((hi.d < 0).sum()),
            'max_abs_delta': round(float(hi.d.abs().max()), 4),
            'systems': {str(k): int(v) for k, v in hi.system_30.value_counts().items()},
            'v30_groups': {str(k): int(v) for k, v in hi.g30.value_counts().items()},
            'v33_groups': {str(k): int(v) for k, v in hi.g33.value_counts().items()},
            'hct_phrase_n': int(hi.title_30.fillna('').str.contains(HCT_RE, case=False).sum()),
            'v30_hit_t0_all_false': bool((~hi.hit_t0_30).all()),
            'note': '机制=title 通道扩容的预期捕获(v3.3 新增 T0 词组 '
                    'hematopoietic cell transplant(ation))'},
        'band_0.1_0.5': {
            'n': int(len(band)), 'n_up': int((band.d > 0).sum()),
            'n_down': int((band.d < 0).sum()),
            'scap_title_n': int(band.title_30.fillna('')
                                .str.contains(r'\bscap\b', case=False).sum()),
            'delta_values': [round(float(x), 4) for x in sorted(band.d)],
            'note': '全下翻且全为 SCAP 标题(SREBP 蛋白文献;v30 经 dental_sub 入 core,'
                    'v3.3 SCAP 出 T0 入轨2)= 修订的纠错方向证据'},
        'threshold_domain_note': '方向陈述按阈值域分层:|Δ|>0.5 域与 (0.1,0.5] 域分别呈报'}

    # ---- D. 仪器稳定性(未变通道 Se/Sp 逐对)----
    stab = {}
    for sysname, chans in (('NIH', ('terms', 'rcdc', 'abstract')),
                           ('CORDIS', ('escv', 'topic', 'objective'))):
        a, b = channel_block(l30, sysname), channel_block(l33, sysname)
        stab[sysname] = {c: {'v30': {k: round(v, 4) for k, v in a[c].items()},
                             'v33': {k: round(v, 4) for k, v in b[c].items()},
                             'max_abs_shift': round(max(abs(a[c]['se'] - b[c]['se']),
                                                        abs(a[c]['sp'] - b[c]['sp'])), 6)}
                         for c in chans}
    rep['D_instrument_stability_unchanged_channels'] = stab

    # ---- E. title 通道:阳性率 delta=修订幅度(不可比层,禁读作参数漂移)----
    v30v = json.load(open(os.path.join(V30, 'vocab', 'vocab_v3.1_2026-07-23.json'),
                          encoding='utf-8'))
    v33v = json.load(open(os.path.join(BASE, 'vocab', 'vocab_v3.3_2026-08-10.json'),
                          encoding='utf-8'))
    titles = pd.read_parquet(os.path.join(BASE, 'data', 's0_corpus.parquet'),
                             columns=['system', 'title'])
    titles['title'] = titles['title'].astype(object).fillna('')
    pos = {}
    for tag, voc in (('v30', v30v), ('v33', v33v)):
        t0 = union_re([t for g in voc['T0'].values() for t in g])
        ml = union_re([t for g in voc['T0_multilingual'].values() for t in g], word=False)
        hit = titles['title'].str.contains(t0) | titles['title'].str.contains(ml)
        pos[tag] = hit
    for sysname in ('NIH', 'CORDIS'):
        mask = (titles['system'] == sysname).to_numpy()
        r30 = float(pos['v30'][mask].mean()); r33 = float(pos['v33'][mask].mean())
        pos[sysname] = {'v30_positivity': round(r30, 6), 'v33_positivity': round(r33, 6),
                        'delta_revision_magnitude': round(r33 - r30, 6)}
    rep['E_title_channel_revision_magnitude_NOT_drift'] = {
        k: pos[k] for k in ('NIH', 'CORDIS')}
    rep['E_title_channel_revision_magnitude_NOT_drift']['note'] = (
        'title 检验定义随词表变,Se/Sp 跨版不可比(协议 §9 第5条b);此处为观测阳性率差,作修订幅度呈报')

    # ---- E2. NIH title 检验 t0 翻转分解(修订幅度的结构注记,运行时会算)----
    nih = J[J.system_30 == 'NIH']
    up = nih[~nih.hit_t0_30 & nih.hit_t0_33]
    dn = nih[nih.hit_t0_30 & ~nih.hit_t0_33]
    up_hct = up.title_30.fillna('').str.contains(HCT_RE, case=False)
    rep['E2_nih_t0_flip_decomposition'] = {
        'up': int(len(up)),
        'up_hct_phrase': int(up_hct.sum()),
        'up_parser_track_fix': int((~up_hct).sum()),
        'down': int(len(dn)),
        'down_scap_title': int(dn.title_30.fillna('')
                               .str.contains(r'\bscap\b', case=False).sum()),
        'note': '上翻≈HCT 词组增补+解析器/轨道修复(T0_ACRO 潜伏偏移/TIC 入大小写轨,'
                '65d2bb4/R7 登记);下翻=SCAP 出 T0 入轨2(dental_sub 假命中清除)'}

    # ---- F. S1/S2/S3 格量(敏感性层)----
    cells = {}
    for k in s20_30['cells_12']:
        a, b = s20_30['cells_12'][k], s20_33['cells_12'].get(k)
        if b:
            cells[k] = {'v30_n': a['n'], 'v33_n': b['n'],
                        'v30_post': a['post_sum'], 'v33_post': b['post_sum'],
                        'delta_post': round(b['post_sum'] - a['post_sum'], 1)}
    rep['F_s123_cells_sensitivity'] = cells

    # ---- F2. 组迁移矩阵与机制归因(全量运行时会算;2026-08-11 双轮核实定稿)----
    mig = {}
    for sysname in ('CORDIS', 'NIH'):
        sub = J[J.system_30 == sysname]
        ct = sub.groupby(['g30', 'g33']).size()
        mig[sysname] = {f'{a}->{b}': int(v) for (a, b), v in ct.items() if a != b}
    cor = J[J.system_30 == 'CORDIS']
    anc = cor[cor.anchorA_30 & ~cor.anchorA_33]
    casc = anc[anc.anchorB_33]
    lv = cor[(cor.g30 == 'G1') & (cor.g33 != 'G1')]
    org = cor[(cor.cohort_layer_30 == 'flag') & (cor.cohort_layer_33 == 'd1_pool')]
    c30n = cor.g30.value_counts().to_dict()
    c33n = cor.g33.value_counts().to_dict()
    dG = {g: int(c33n.get(g, 0) - c30n.get(g, 0)) for g in ('G1', 'G2', 'G3')}
    rep['F2_group_migration_mechanism'] = {
        'migration_CORDIS': mig['CORDIS'], 'migration_NIH': mig['NIH'],
        'mech1_topica_materialization': {
            'anchorA_flips_CORDIS': int(len(anc)),
            'to_OUT': int((anc.g33 == 'OUT').sum()),
            'ancB_cascade_to_G3': {'n': int(len(casc)),
                                   'record_ids': sorted(str(x) for x in casc.record_id)},
            'note': '旧 TOPIC_A 正则 stem 子串误燃 topic_title("Smart Cyber-Physical '
                    'Systems"/"…energy system" 类);词组级修复物化后 anchorA 消失,'
                    's0 anchors_abstract() 的 if-not-a 级联使 escv /21/37/167 激活 ancB → '
                    'G3 track_b;v3.0 已在 s13 清除层登记同量 1,857'},
        'mech2_reprog_narrowing': {
            't1_down_CORDIS': int((cor.hit_t1_30 & ~cor.hit_t1_33).sum()),
            't1_down_NIH': int((nih.hit_t1_30 & ~nih.hit_t1_33).sum()),
            'cordis_G1_leavers_by_dest': {str(k): int(v)
                                          for k, v in lv.g33.value_counts().items()},
            'note': '裁定① reprog 双通道守卫收窄(新 REPROG_CTX);CORDIS 5 条 core '
                    '迁出=T1 命中消失;NIH 侧 t1 下翻规模大一个量级——机制分解须限定体系'},
        'organoid_layer_only_24': {
            'n': int(len(org)),
            'organoid_title_n': int(org.title_30.fillna('')
                                    .str.contains('organoid', case=False).sum()),
            'anchorA_both_true': bool((org.anchorA_30 & org.anchorA_33).all()),
            'group_G2_unchanged': bool(((org.g30 == 'G2') & (org.g33 == 'G2')).all()),
            'note': '层 flag→d1_pool 而组零效应,不属机制①量子(①=1,855→OUT + 2→G3)'},
        'closure_CORDIS': {'dG1': dG['G1'], 'dG2': dG['G2'], 'dG3': dG['G3'],
                           'dS3': int(sum(dG.values())),
                           'note': '① 占 G3 +2;② 占 G1 −5/G2 +1/G3 +1;③ 勘误 0(见 H 块)'}}

    # ---- H. CORDIS 勘误 11 行:fy/金额前后对照(§9 第5条a 登记影响面;格量零贡献)----
    SRC = os.environ.get('STEM_CELL_SOURCES', r'D:\education\sources')
    err = json.load(open(os.path.join(SRC, r'cordis\annotations\field_shift_errata_11.json'),
                         encoding='utf-8'))['source_errata']
    eids = [str(e['record_id']) for e in err]
    _ec = ['record_id', 'fy', 'era', 'total_cost', 'award']
    e30 = pd.read_parquet(os.path.join(V30, 'data', 's0_corpus.parquet'),
                          columns=_ec).set_index('record_id')
    e33 = pd.read_parquet(os.path.join(BASE, 'data', 's0_corpus.parquet'),
                          columns=_ec).set_index('record_id')
    rows = []
    for e in eids:
        ra, rb = e30.loc[e], e33.loc[e]
        rows.append({'record_id': e, 'fy_v30': int(ra.fy), 'fy_v33': int(rb.fy),
                     'era_same': bool(str(ra.era) == str(rb.era)),
                     'total_cost_v30': float(ra.total_cost),
                     'total_cost_v33': float(rb.total_cost),
                     'award_v30': float(ra.award), 'award_v33': float(rb.award)})
    rep['H_cordis_errata_11_fy_amounts'] = {
        'rows': rows,
        'n_fy_changed': int(sum(r['fy_v30'] != r['fy_v33'] for r in rows)),
        'era_all_unchanged': bool(all(r['era_same'] for r in rows)),
        'impact_note': 'fy 伪值(1376–2571)→签名年(2015–2021,注 imputed);era 由 '
                       'frameworkProgramme 派生不受影响;影响面=FY 轨迹与金额,'
                       '格量/LCA 检验通道零贡献(07-27 登记件 impact 字段同规)',
        'registry_note': '登记漂移注记:筛选稿 v3.0 §9 第5条a 登记路径='
                         'stem_cell/output/reports/cordis_source_errata_11.json'
                         '(2026-07-27,rows 键);s0 实读=sources/cordis/annotations/'
                         'field_shift_errata_11.json(2026-07-29,source_errata 键);'
                         '11 个 record_id 两处同一(已逐 id 核对,Phase A 归档搬迁)'}

    # ---- G. s21 SW2 头版(s21′ 完成后填充)----
    p30 = os.path.join(V30, 'output', 'reports', 's21_sw2_main.json')
    p33 = os.path.join(BASE, 'output', 'reports', 's21_sw2_main.json')
    # 防误读(2026-08-11 两轮):worktree 内该文件若与 v3.0 基线件(主仓,只读)
    # 内容一致,即为继承的冻结副本(s21′ 未重跑),不得充当 v3.3 产物。
    # 与 v3.0 基线比对而非 git diff HEAD——v3.3 产物提交后 HEAD 恒同,会误判 PENDING。
    def _is_rerun(path33):
        if not os.path.exists(path33):
            return False
        try:
            a = json.load(open(path33, encoding='utf-8'))
            b = json.load(open(p30, encoding='utf-8'))
            return a != b
        except Exception:
            return False
    if _is_rerun(p33):
        w30, w33 = json.load(open(p30, encoding='utf-8')), json.load(open(p33, encoding='utf-8'))
        sw = {}
        for k in w30['comparisons']:
            a = w30['comparisons'][k].get('sw2', {})
            b = w33['comparisons'].get(k, {}).get('sw2', {})
            if a and b:
                sw[k] = {'v30_equal': a['equal']['value'], 'v33_equal': b['equal']['value'],
                         'delta_pct': round(100 * (b['equal']['value'] - a['equal']['value'])
                                            / a['equal']['value'], 2)}
        order30 = [w30['comparisons'][k]['sw2']['equal']['value']
                   for k in ('S1_all', 'S2_all', 'S3_all') if k in w30['comparisons']]
        order33 = [w33['comparisons'][k]['sw2']['equal']['value']
                   for k in ('S1_all', 'S2_all', 'S3_all') if k in w33['comparisons']]
        rep['G_sw2_headline'] = {
            'per_comparison': sw,
            'order_S1_lt_S2_lt_S3': {'v30': bool(order30[0] < order30[1] < order30[2]),
                                     'v33': bool(order33[0] < order33[1] < order33[2])},
        }
    else:
        rep['G_sw2_headline'] = 'PENDING (s21′ 未完成)'

    out = os.path.join(OUT, 'rescreen_delta_v30_to_v33.json')
    json.dump(rep, open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('delta 报告 →', out)
    print('G1:', c30['G1'], '→', c33['G1'], f'({g1_pct:+.2f}%)',
          '| §9 第5条:', grp['s1_robustness_verdict'])
    print('记录级后验 spearman:', rep['C_record_posteriors_same_estimand']['spearman'])


if __name__ == '__main__':
    main()
