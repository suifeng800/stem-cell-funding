# -*- coding: utf-8 -*-
"""s22_v31_probes.py — v3.1 备料三探针(2026-07-27;不改动任何冻结产物)
探针1 红线 L3 审计:EXCL_RED(plant+supplier,无条件排除 15,182)× S19 后验,
  逐规则词后验分布/假排除估计(Σpost)/t0 重算 → 降冲突轨候选;
探针2 BMT/移植族同义词复审:9 族标题模式全语料命中 × 组籍矩阵,
  OUT 漏网 Σpost → v3.1 候选词类与边际收益;
探针3 锚单测框架:vocab/anchor_unit_tests.json × s0 生产匹配器(import 同规),
  must_hit/must_reject/candidate_reject 三型,违规=v3.1 治理清单。
产物:output/reports/v31_probes_report.json(含治理清单,吸收腿1 FALSE 三守卫)
用法:python scripts/s22_v31_probes.py"""
import json, os, re, sys
import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(BASE, 'scripts'))
import s0_screening as S0   # 生产匹配器(锚单测与探针同规)

DATA = os.path.join(BASE, 'data')
RPT = os.path.join(BASE, 'output', 'reports')


# ---------------------------------------------------------------- 探针 1:红线 L3 审计
def probe1(post, corp, lex):
    red = lex[lex['excl_red']].merge(
        corp[['record_id', 'title']], on='record_id', validate='1:1') \
        .merge(post, on='record_id', validate='1:1')
    # 重算 T0(red 优先于 t0 存储,命中信息未落盘)
    t0hit = red['title'].map(
        lambda t: bool(any(p.search(str(t)) for p in S0.T0_GROUPS.values())
                       or any(p.search(str(t)) for p in S0.T0_ACRO.values())
                       or any(p.search(str(t)) for p in S0.T0_ML.values())))
    red['t0_recomputed'] = t0hit
    red['rule_word'] = red['excl_rule'].str.replace('red:', '', regex=False).str.lower()

    def block(x):
        return {'n': int(len(x)), 'post_sum': round(float(x['post_M1_era'].sum()), 1),
                'n_post_gt_0.5': int((x['post_M1_era'] > 0.5).sum()),
                'n_post_gt_0.1': int((x['post_M1_era'] > 0.1).sum()),
                'n_t0_title': int(x['t0_recomputed'].sum()),
                'post_q50': round(float(x['post_M1_era'].quantile(.5)), 4),
                'post_q90': round(float(x['post_M1_era'].quantile(.9)), 4)}

    by_rule = red.groupby('rule_word').apply(block, include_groups=False).to_dict()
    total = block(red)
    t0red = red[red['t0_recomputed']]
    top = red.nlargest(15, 'post_M1_era')[
        ['record_id', 'rule_word', 'post_M1_era', 'title']].to_dict('records')
    return {'n_red': int(len(red)), 'total': total,
            't0_recomputed_n': int(t0hit.sum()),
            't0_red_block': block(t0red),
            'by_rule_word': by_rule, 'top15_posterior': top,
            'note': 'red 无条件排除(先于 t0);t0_recomputed=标题自证重算;'
                    '高后验+t0 集=假排除主力候选,v3.1 降冲突轨评估对象'}


# ---------------------------------------------------------------- 探针 2:BMT/移植族
def probe2(post, corp, groups):
    FAM = {
        't0_transplant_class(现行词表)': None,  # 特殊:用生产 T0 组
        'bone marrow transplant': re.compile(r'\bbone marrow transplant', re.I),
        'BMT(裸缩写,cs)': re.compile(r'\bBMTs?\b'),
        'HSCT(cs)': re.compile(r'\bHSCT\b'),
        'HCT(cs)': re.compile(r'\bHCT\b'),
        'hematopoietic (stem) cell transplant': re.compile(
            r'ha?ematopoietic (?:stem )?cell transplant', re.I),
        'marrow transplant/graft': re.compile(r'\bmarrow transplant|\bmarrow graft', re.I),
        'cord blood transplant': re.compile(r'cord blood transplant', re.I),
        'allogeneic transplant(宽)': re.compile(r'allogeneic transplant', re.I),
        'stem cell transplant(对照,现行 G1 覆盖)': re.compile(r'stem[ -]?cell transplant', re.I),
    }
    titles = corp[['record_id', 'title']].copy()
    titles['title'] = titles['title'].astype(str)
    out = {}
    gmap = groups.set_index('record_id')['group_v3']
    pmap = post.set_index('record_id')['post_M1_era']
    for name, pat in FAM.items():
        if pat is None:
            hit = titles['title'].map(lambda t: bool(S0.T0_GROUPS['transplant'].search(t)))
        else:
            hit = titles['title'].map(lambda t: bool(pat.search(t)))
        sub = titles[hit].copy()
        sub['grp'] = sub['record_id'].map(gmap)
        sub['post'] = sub['record_id'].map(pmap)
        outrec = sub[sub['grp'] == 'OUT']
        out[name] = {
            'n_hit': int(len(sub)),
            'by_group': sub['grp'].value_counts().to_dict(),
            'out_n': int(len(outrec)),
            'out_post_sum': round(float(outrec['post'].sum()), 1),
            'out_n_post_gt_0.5': int((outrec['post'] > 0.5).sum()),
            'sample_out_titles': outrec.nlargest(5, 'post')['title'].tolist()}
    return {'families': out,
            't0_transplant_terms': json.load(open(os.path.join(BASE, 'vocab',
                'vocab_v3.1_2026-07-23.json'), encoding='utf-8'))['T0']['transplant'],
            'note': 'OUT 且高后验=现行词表漏网;候选进 v3.1(transplant 组扩词或 T1 移植类)'}


# ---------------------------------------------------------------- 探针 3:锚单测框架
def get_matcher(name):
    if name.startswith('T0_GROUPS['):
        return S0.T0_GROUPS[name[10:-1]]
    if name.startswith('T0_ACRO['):
        return S0.T0_ACRO[name[8:-1]]   # 08-10 修:原 name[9:-1] 偏移 1 位(前缀 8 字符),v1 无此匹配器未暴露
    if name.startswith('T0_ML['):
        return S0.T0_ML[name[6:-1]]
    if name.startswith('BARE_ACRO['):
        return S0.BARE_ACRO[name[10:-1]]
    if name == 'EXCL_ASTRO+PROG_PREC':
        return None  # 复合规则特判
    return getattr(S0, name)


def probe3():
    tests = json.load(open(os.path.join(BASE, 'vocab', 'anchor_unit_tests.json'),
                           encoding='utf-8'))
    results = []
    for t in tests['tests']:
        for s in t['strings']:
            if t['matcher'] == 'EXCL_ASTRO+PROG_PREC':
                hit = bool(S0.EXCL_ASTRO.search(s) and S0.PROG_PREC.search(s))
            elif t['matcher'] == 'T1_REPROG+REPROG_CTX':
                # 裁定①(08-10):reprog 命中须共现干词语境词
                hit = bool(S0.T1_REPROG.search(s) and S0.REPROG_CTX.search(s))
            elif t['matcher'] == 'EXCL_RULE':
                # hit=排除:植物/供应商无条件;微生物词须标题无干词命中(裁定② 语义复演)
                stem_hit = (bool(S0.SC_PHRASE.search(s))
                            or any(p.search(s) for p in S0.T0_GROUPS.values())
                            or any(p.search(s) for p in S0.T0_ACRO.values())
                            or any(p.search(s) for p in S0.T0_ML.values()))
                hit = bool(S0.EXCL_RED_HARD.search(s)
                           or (S0.EXCL_RED_MICRO.search(s) and not stem_hit))
            elif t['matcher'] == 'BARE_ACRO[NSC]_GUARDED':
                # NSC 裸缩写须先过化合物号守卫(07-26 登记规则)
                hit = bool(S0.BARE_ACRO['NSC'].search(s) and not S0.NSC_COMPOUND.search(s))
            else:
                m = get_matcher(t['matcher'])
                hit = bool(m.search(s))
            want = (t['type'] == 'must_hit')
            ok = (hit == want)
            results.append({'id': t['id'], 'type': t['type'], 'string': s[:80],
                            'hit': hit, 'pass': ok})
    viol = [r for r in results if not r['pass'] and r['type'] != 'candidate_reject']
    cand = [r for r in results if not r['pass'] and r['type'] == 'candidate_reject']
    return {'version': tests['version'], 'n_tests': len(results),
            'n_pass': sum(r['pass'] for r in results),
            'violations': viol, 'candidate_reject_fails': cand, 'all': results}


# ---------------------------------------------------------------- 主流程
def main():
    corp = pd.read_parquet(os.path.join(DATA, 's0_corpus.parquet'),
                           columns=['record_id', 'title'])
    for col in ['record_id', 'title']:
        corp[col] = corp[col].astype(object).fillna('')
    post = pd.read_parquet(os.path.join(DATA, 'era_post_s19.parquet'),
                           columns=['record_id', 'post_M1_era'])
    lex = pd.read_parquet(os.path.join(DATA, 's12_lexical.parquet'),
                          columns=['record_id', 'excl_red', 'excl_rule'])
    groups = pd.read_parquet(os.path.join(DATA, 'screening_groups_v3.parquet'),
                             columns=['record_id', 'group_v3'])

    p1 = probe1(post, corp, lex)
    print(f"[探针1] 红线 {p1['n_red']:,} 条:Σpost={p1['total']['post_sum']:,}"
          f"(post>0.5 {p1['total']['n_post_gt_0.5']},t0 重算中 {p1['t0_recomputed_n']})")
    p2 = probe2(post, corp, groups)
    p3 = probe3()
    print(f"[探针3] 锚单测 {p3['n_pass']}/{p3['n_tests']} PASS,"
          f"违规 {len(p3['violations'])} 项(现行),v3.1 决策项 {len(p3['candidate_reject_fails'])}")

    governance = [
        {'item': 'TIC case 守卫(added_v3.1)', 'evidence': '腿1 FALSE×3 + 锚单测违规×3',
         'action': 'v3.1 改 case-sensitive 或癌症上下文共现'},
        {'item': 'reprogramming T1 上下文守卫/降 flag', 'evidence': '腿1 FALSE×3(代谢/表观/EMT)',
         'action': 'v3.1 决策(candidate_reject 三条已入架)'},
        {'item': 'SCAP 裸缩写走 U9 双轨轨2', 'evidence': '腿1 FALSE×1(dental_sub T0 直中)',
         'action': 'v3.1 移出 T0 直中,通道级确认'},
        {'item': 'hematopoietic cell transplant 入 T0 transplant 组',
         'evidence': ('探针2:现行组词 hematopoietic transplant 不匹配插入 cell 的变体;'
                      '该变体 491 命中中 121 条 OUT 全为真 HSCT 研究(抽样实证:'
                      'KIR/HCT 结局/培训项目,RCDC=Transplantation 非 Stem Cell Research)'
                      '——L3 同通道结构性同盲(Σpost≈0 只证无通道,不证非干)'),
         'action': 'v3.1 加词 hematopoietic cell transplant(高特异,HSCT 同义)'},
        {'item': 'HCT/BMT 裸缩写 U9 双轨轨2', 'evidence': '探针2:HCT OUT 33 / BMT OUT 10;'
                  'HCT 有 hematocrit/hydrochlorothiazide 歧义,禁 T0 直中',
         'action': 'v3.1 通道级确认后纳入'},
        {'item': '红线 microbe 类降冲突轨评估', 'evidence': ('探针1:红线 15,182 中 98.6% '
                  '后验 ≤0.1(干净);假排除核=t0 重算命中 35 条(Σpost 31.4,'
                  '含植物干[域外,应排]与 yeast-model 生物医学[真误杀]两亚型,'
                  'v3.1 须先域分解再裁定);总假排除质量 Σpost=213.7'),
         'action': 'v3.1 域分解后按亚型裁定(降冲突轨=与干词共现时留集+冲突旗标)'}]
    report = {'created': pd.Timestamp.now().isoformat(),
              'probe1_redline_l3_audit': p1, 'probe2_bmt_transplant_families': p2,
              'probe3_anchor_unit_tests': p3,
              'l3_blindspot_note': ('L3 与词表共享证据通道(title/terms/rcdc/abstract/escv/topic),'
                  '对词表漏网的短语变体 L3 结构性同盲——OUT 的 Σpost≈0 只证「无通道」不证「非干」;'
                  '短语变体召回须独立证据(摘要/人工),不得以 L3 验证召回'),
              'v31_governance_list': governance}
    out = os.path.join(RPT, 'v31_probes_report.json')
    json.dump(report, open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
    print('written:', out)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
