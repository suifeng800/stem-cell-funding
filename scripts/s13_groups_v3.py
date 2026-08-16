# -*- coding: utf-8 -*-
"""
s13_groups_v3.py — 三组结构物化(筛选稿 v3.0,2026-07-26 用户确认四清单+四条件)
====================================================================================
旧五层(core/flag/d1_pool/out + acro/轨B 子类)→ 新三组 + tag 覆盖 + 清除注册表。
一条机械规则统辖:标题级干词自证 → G1;标题沉默但 ≥1 官方通道(terms/RCDC/euroSciVoc)
含干词 → G2;仅弱锚/T2 标题 → G3;其余 OUT。已证实假证据类级清除(PURGED):
  ① TOPIC_A 子串假锚(CORDIS,'stem' 子串误燃;s0 代码已修,产物冻结,本脚本按修复版
     词组级正则复核:真命中 18 条保留入 G3 挂 topic_tag,假锚 1,857 清除);
  ② acro 误中类(EPC/ESC/HSC/CSC/NSC 已录假模式,pilot 人工 notes 实证;
     守卫仅作用于「裸缩写为唯一证据」的记录——有其他通道证据者不受影响)。
依据:筛选稿 v3.0 修订页;留痕链见该文档 §0。本脚本产物即 v3.0 规则的唯一权威物化。
产物:
  data/screening_groups_v3.parquet      —— 全语料 992,378 行,逐记录组籍+tag+证据路径
  output/reports/groups_v3_report.json  —— 全量计数+构造断言核验
  output/reports/purge_registry_v3.json —— 清除注册表(计数+规则+留痕)
  output/gate_samples/purge_registry_v3.csv —— 逐记录清除清单
"""
import os, re, json
import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(BASE, 'data')
GS = os.path.join(BASE, 'output', 'gate_samples')
RPT = os.path.join(BASE, 'output', 'reports')

# ---- 通道规则(与 s0_screening 锚定义逐位一致;TOPIC_A 用修复版词组级) ----
SC_PHRASE = re.compile(r'\bstem[ -]?cell|pluripotent', re.I)
RCDC_STEM = re.compile(r'Stem Cell Research', re.I)
ESCV_STEM = '/21/37/163/657'          # euroSciVoc stem cells 节点
TOPIC_FIXED = re.compile(
    r'\bstem[ -]?cell|stemness|pluripotent|regenerative medicine|cell therap|organoid', re.I)

# ---- acro 误中守卫(pilot round-1 人工 notes 实证模式;仅作用于裸缩写唯一证据记录) ----
ACRO_FALSE = [
    ('HSC=hepatic_stellate', re.compile(r'hepatic stellate', re.I)),
    ('HSC=liver_context', re.compile(r'\bHSCs?\b', re.I)),
    # HSC∧肝/纤维化语境(P093/P096 标题无 hepatic stellate 字面,靠语境守卫)
    ('EPC=enhanced_patient_care', re.compile(r'enhanced patient care', re.I)),
    ('EPC=energy_building', re.compile(r'\bEPCs?\b', re.I)),
    ('NSC=compound_number', re.compile(r'\bNSC[-\s#]*[\dX]', re.I)),  # 2026-07-26 用户裁定:连字符变体并入(NSC-XX)
    ('ESC=methods_core', re.compile(r'epidemiological and statistical methods core', re.I)),
    ('CSC=survival_calculator', re.compile(r'cancer survival calculator', re.I)),
]
HSC_LIVER = re.compile(r'fibro|hepat|liver|NASH|stellate', re.I)
EPC_BUILD = re.compile(r'condominium|energy performance|building', re.I)


def acro_false_reason(title):
    """返回误中原因名或空串。守卫设计:仅标量级、保守、宁留勿杀(残留进校准层)。"""
    for name, pat in ACRO_FALSE:
        if not pat.search(title):
            continue
        if name == 'HSC=liver_context' and not HSC_LIVER.search(title):
            continue
        if name == 'EPC=energy_building' and not EPC_BUILD.search(title):
            continue
        return name
    return ''


def main():
    ss = pd.read_parquet(os.path.join(DATA, 'screening_set.parquet'))
    corpus = pd.read_parquet(os.path.join(DATA, 's0_corpus.parquet'),
                             columns=['record_id', 'anchor_text', 'escv_codes', 'topic_title'])
    for c in ['anchor_text', 'escv_codes', 'topic_title']:
        corpus[c] = corpus[c].astype(object)
    df = ss.merge(corpus, on='record_id', how='left', validate='1:1')
    # Phase C shim:fastparquet 2026.5 读回 arrow 字符串列,一律归一 object(值不变),
    # 防下游比较/掩码产 bool[pyarrow]/ArrowExtensionArray(pandas 3.0.3 行为与生产期不同)
    for c in df.columns:
        if 'Arrow' in type(df[c].values).__name__:
            df[c] = df[c].astype(object)
    n = len(df)

    at = df['anchor_text'].fillna('').astype(str)
    rc = df['rcdc'].fillna('').astype(str)
    escv = df['escv_codes'].fillna('').astype(str)
    topic = df['topic_title'].fillna('').astype(str)
    title = df['title'].fillna('').astype(str)
    is_nih = np.asarray(df['system'] == 'NIH', dtype=bool)  # Phase C shim:fastparquet 2026.5 读回 arrow 字符串,比较得 bool[pyarrow],须归一 numpy(值不变)

    terms_stem = at.str.contains(SC_PHRASE).values
    cls_stem = np.where(is_nih,
                        rc.str.contains(RCDC_STEM).values,
                        escv.str.contains(ESCV_STEM, regex=False).values)
    ch_pos = terms_stem | cls_stem                       # ≥1 官方通道含干词

    layer = df['cohort_layer'].values
    t2 = df['hit_t2'].values
    bare = df['hit_bare_acro'].values
    ancA = df['anchorA'].values
    ancB = df['anchorB'].values
    absh = df['abstract_hit'].values
    topic_true = (~is_nih) & ancA & ~terms_stem & ~cls_stem & \
        topic.str.contains(TOPIC_FIXED).values           # TOPIC_A 真命中(保留)

    # ---------------- 组籍 ----------------
    group = np.full(n, 'OUT', dtype=object)
    group[layer == 'core'] = 'G1'
    mid = (layer == 'd1_pool') | (layer == 'flag')
    group[mid & ch_pos] = 'G2'
    g3c = mid & ~ch_pos
    group[g3c] = 'G3'

    # ---------------- 清除(仅 G3 候选内) ----------------
    purge_reason = np.full(n, '', dtype=object)
    # ① TOPIC_A 子串假锚:CORDIS ∧ anchorA ∧ 双无 ∧ 修复版正则不中
    topA_false = g3c & (~is_nih) & ancA & ~topic_true
    purge_reason[topA_false] = 'topic_a_substring'
    # ② acro 误中:裸缩写为唯一证据(无轨A/轨B/T2)且标题中守卫
    acro_only = g3c & bare & ~ancA & ~ancB & ~t2
    reasons = [acro_false_reason(t) if m else '' for t, m in zip(title.values, acro_only)]
    acro_purge = np.array([bool(r) for r in reasons])
    for i in np.where(acro_purge)[0]:
        purge_reason[i] = 'acro_false:' + reasons[i]
    purged = purge_reason != ''
    group[purged] = 'PURGED'

    # ---------------- tag(组籍无关,随记录走) ----------------
    out = pd.DataFrame({
        'record_id': df['record_id'], 'system': df['system'], 'fy': df['fy'],
        'era': df['era'], 'tier': df['tier'], 'title': df['title'],
        'src_layer': layer, 'group_v3': group, 'purge_reason': purge_reason,
        'track_b_tag': ancB, 't2_tag': t2, 'acro_tag': bare,
        'abstract_tag': absh, 'topic_tag': topic_true & ~purged,
    })

    # ---------------- cell 与证据路径 ----------------
    # 优先级按来源层分派:flag 来源的 G3 全为 hit_t2(实证非T2=0)→ t2_only(即使兼 ancB,
    # 保证「T2-only 2,015」与注册路由数逐位一致);d1 来源按 ancB/bare/topic/abstract 分派。
    cell = np.full(n, '', dtype=object)
    g2 = group == 'G2'
    cell[g2 & terms_stem & cls_stem] = 'channel_double'
    cell[g2 & terms_stem & ~cls_stem] = 'channel_terms_only'
    cell[g2 & ~terms_stem & cls_stem] = 'channel_cls_only'
    g3 = group == 'G3'
    g3_flag = g3 & (layer == 'flag')
    g3_d1 = g3 & (layer == 'd1_pool')
    cell[g3_flag] = 't2_only'
    cell[g3_d1 & ancB] = 'track_b'
    cell[g3_d1 & ~ancB & bare] = 'acro_residue'
    cell[g3_d1 & ~ancB & ~bare & out['topic_tag'].values] = 'topic_phrase'
    cell[g3_d1 & ~ancB & ~bare & ~out['topic_tag'].values & absh] = 'abstract_only'
    cell[g3 & (cell == '')] = 'other_weak'
    out['cell_v3'] = cell

    ev = np.full(n, '', dtype=object)
    ev[group == 'G1'] = 'title_self_declared'
    ev[g2 & terms_stem & cls_stem] = 'terms+classifier'
    ev[g2 & terms_stem & ~cls_stem] = 'terms_only'
    ev[g2 & ~terms_stem & cls_stem] = 'classifier_only'
    ev[g3_flag] = 'T2_title_only'
    ev[g3_d1 & ancB] = 'trackB_lowspec'
    ev[g3_d1 & ~ancB & bare] = 'acro_residue'
    ev[g3_d1 & ~ancB & ~bare & out['topic_tag'].values] = 'topic_phrase_kept'
    ev[g3_d1 & ~ancB & ~bare & ~out['topic_tag'].values & absh] = 'abstract_only'
    ev[group == 'PURGED'] = 'purged'
    ev[group == 'OUT'] = 'background'
    out['evidence_path'] = ev

    out.to_parquet(os.path.join(DATA, 'screening_groups_v3.parquet'),
                   engine='fastparquet', index=False)

    # ---------------- 计数与构造断言 ----------------
    g = pd.Series(group).value_counts().to_dict()
    cnt = {
        'G1': int((group == 'G1').sum()),
        'G2': int((group == 'G2').sum()),
        'G2_from_d1': int((g2 & (layer == 'd1_pool')).sum()),
        'G2_from_flag': int((g2 & (layer == 'flag')).sum()),
        'G3': int((group == 'G3').sum()),
        'G3_from_d1': int((g3 & (layer == 'd1_pool')).sum()),
        'G3_from_flag': int((g3 & (layer == 'flag')).sum()),
        'PURGED': int(purged.sum()),
        'purged_topic_a': int(topA_false.sum()),
        'purged_acro': int(acro_purge.sum()),
        'topic_true_kept': int((out['topic_tag']).sum()),
        'OUT': int((group == 'OUT').sum()),
        'total': n,
        'by_group_system': {f'{k[0]}|{k[1]}': int(v) for k, v in
                            out.groupby(['group_v3', 'system']).size().items()},
        'g2_cells': pd.Series(cell[g2]).value_counts().to_dict(),
        'g3_cells': pd.Series(cell[g3]).value_counts().to_dict(),
        'acro_purge_reasons': pd.Series([r for r in reasons if r]).value_counts().to_dict(),
        'flag_routing': {'to_G2': int((g2 & (layer == 'flag')).sum()),
                         'to_G3': int((g3 & (layer == 'flag')).sum())},
    }
    checks = {
        # 重筛模式(rescreen 分支,v3.3 冻结词表):v3.0 硬编码计数值退役为 baseline_v30
        # 信息块(词表修订即预期改变计数);断言只保留结构性门。
        'closure==992378': cnt['G1'] + cnt['G2'] + cnt['G3'] + cnt['PURGED'] + cnt['OUT'] == 992378,
        'g2_routing_sum==G2': cnt['G2_from_d1'] + cnt['G2_from_flag'] == cnt['G2'],
        'g3_routing_sum==G3': cnt['G3_from_d1'] + cnt['G3_from_flag'] == cnt['G3'],
        # v3.3 建设性零清除:s0 端 TOPIC_A 已是词组级,CORDIS anchorA∧双无 ⟹ topic 必为真命中
        # ⟹ 子串假锚类在 v3.3 构造性为空;非零即 s0/s13 正则失配,须查。
        'topic_purge_constructive_zero': cnt['purged_topic_a'] == 0,
    }
    baseline_v30 = {'G1': 13949, 'G2': 81028, 'G3': 21863, 'PURGED': 1892, 'OUT': 873646,
                    'flag_to_G2': 2593, 'flag_to_G3': 2015,
                    'topic_purged': 1857, 'topic_kept': 25}
    delta_vs_v30 = {
        'G1': cnt['G1'] - baseline_v30['G1'], 'G2': cnt['G2'] - baseline_v30['G2'],
        'G3': cnt['G3'] - baseline_v30['G3'], 'PURGED': cnt['PURGED'] - baseline_v30['PURGED'],
        'OUT': cnt['OUT'] - baseline_v30['OUT'],
        'flag_to_G2': cnt['flag_routing']['to_G2'] - baseline_v30['flag_to_G2'],
        'flag_to_G3': cnt['flag_routing']['to_G3'] - baseline_v30['flag_to_G3'],
        'topic_purged': cnt['purged_topic_a'] - baseline_v30['topic_purged'],
        'topic_kept': cnt['topic_true_kept'] - baseline_v30['topic_kept'],
        'G1_pct_of_baseline': round(100.0 * (cnt['G1'] - baseline_v30['G1']) / baseline_v30['G1'], 3),
        # 筛选稿 v3.0 §9 第5条(R6):G1 变动 |%|>5 → 「S1 对词表边界稳健」论断须修订
    }
    report = {'created': pd.Timestamp.now().isoformat(), 'design_frozen': '2026-07-26',
              'design': '筛选稿 v3.0 三组结构',
              'rescreen': {'vocab': 'vocab_v3.3_2026-08-10(冻结)', 'run_date': '2026-08-11',
                           'note': 'v3.0 计数断言退役为 baseline 信息块;结构性断言见 assertions'},
              'counts': cnt, 'assertions': checks,
              'baseline_v30': baseline_v30, 'delta_vs_v30': delta_vs_v30,
              'all_assertions_pass': all(checks.values())}
    json.dump(report, open(os.path.join(RPT, 'groups_v3_report.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=2)

    preg = out[group == 'PURGED'][['record_id', 'system', 'fy', 'title', 'purge_reason']]
    preg.to_csv(os.path.join(GS, 'purge_registry_v3.csv'), index=False, encoding='utf-8-sig')
    registry = {
        'created': pd.Timestamp.now().isoformat(), 'design_frozen': '2026-07-26',
        'basis': '筛选稿 v3.0 四清单第①项(用户确认)',
        'classes': {
            'topic_a_substring': {'rule': "CORDIS 双无 ∧ anchorA ∧ 修复版词组级正则不中",
                                  'n': int(topA_false.sum()),
                                  'kept_true_hits': int((out['topic_tag']).sum())},
            'acro_false': {'rule': '裸缩写为唯一证据 ∧ 标题中误中守卫(pilot 人工 notes 实证模式)',
                           'n': int(acro_purge.sum()),
                           'by_reason': report['counts']['acro_purge_reasons'],
                           'acro_only_pool': int(acro_only.sum())},
        },
        'note': '类级清除双向误差已登记:TOPIC_A 清除类含 18 真锚(已保留);acro 残留未中守卫者'
                '留 G3 由校准样本覆盖(如 P100 型:用户判定非干但无标题级模式)。',
    }
    json.dump(registry, open(os.path.join(RPT, 'purge_registry_v3.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=2)

    print(json.dumps(report, ensure_ascii=False, indent=2))
    # v2 结构性修复(08-13 教训):断言失败必须非零退出——静默 exit 0 曾致 run_all 将
    # 错组标记 ok,下游 10h 白跑;质量门 2.0 纪律=不放行。
    return 0 if report['all_assertions_pass'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
