# -*- coding: utf-8 -*-
"""S0–S3 干细胞筛选(vocab_v3.1_2026-07-23,§10 全确认后实施)。
读:sources 正本库(只读)。写:stem_cell/data + output。断点:s0/s12/s3b/out 四段。
阶段:S0 语料装配 → S1 排除 → S2 词法(T0/acro1/多语/T1/T2) → S3 锚双轨+acro2+摘要旗标 → 产物+门样本。
"""
import csv, glob, json, os, re, sys, time
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent   # 仓库根(克隆目录)
VOCAB = json.load(open(ROOT / 'vocab' / 'vocab_v3.3_2026-08-10.json', encoding='utf-8'))
# v3.3 切换(2026-08-10,重筛协议 R6):v3.1(07-23)/v3.2(07-24)为 v3.0 生产冻结件;
# v3.3=六项守卫修订(见词表 v33_guard_amendments),2026-08-10 已冻结(锚单测 53/53)。
SRC = os.environ.get('STEM_CELL_SOURCES', r'D:\education\sources')  # sources 正本库根(归档复现:设环境变量指向 DOI-2 解包目录)
# CORDIS 勘误补丁(筛选稿 v3.0 §9 第5条a,R6 登记,同时间点应用):11 行 MSCA-IF/WF 官方转储字段左移
# (startDate 位=真 totalCost、totalCost 位=masterCall、ecMaxContribution 位=签名日期)。
# 修复值取自 sources 登记件(剥离版);fy 取签名年(注 imputed),金额取修复值。
ERRATA_PATH = os.path.join(SRC, 'cordis', 'annotations', 'field_shift_errata_11.json')
ERRATA = {e['record_id']: e for e in
          json.load(open(ERRATA_PATH, encoding='utf-8'))['source_errata']}
OUT_D = str(ROOT / 'data')
OUT_R = str(ROOT / 'output' / 'reports')
OUT_G = str(ROOT / 'output' / 'gate_samples')
CKPT = str(ROOT / 'output' / 'checkpoints')
for d in (OUT_D, OUT_R, OUT_G, CKPT):
    os.makedirs(d, exist_ok=True)
def log(m): print(f'[{time.strftime("%H:%M:%S")}] {m}', flush=True)
def done(tag): open(os.path.join(CKPT, tag), 'w').write(time.strftime('%F %T'))
def has(tag): return os.path.exists(os.path.join(CKPT, tag))

# ---------------------------------------------------------------- 正则编译
def union_re(terms, ci=True, word=True):
    pats = sorted({t for t in terms}, key=len, reverse=True)
    body = '|'.join(re.escape(t) for t in pats)
    pat = rf'\b(?:{body})\b' if word else rf'(?:{body})'
    return re.compile(pat, re.I if ci else 0)

T0_GROUPS = {g: union_re(t) for g, t in VOCAB['T0'].items()}
T0_ACRO = {g: union_re(t, ci=False) for g, t in VOCAB['T0_acro_case_sensitive'].items()}
T0_ML = {l: union_re(t, word=False) for l, t in VOCAB['T0_multilingual'].items()}
T1_CTX_NEED = union_re(VOCAB['T1']['yamanaka'] + VOCAB['T1']['surface'] + VOCAB['T1']['tertiary'], ci=False)
T1_DIRECT = union_re(VOCAB['T1']['functional'] + VOCAB['T1']['progenitor'] + VOCAB['T1']['added_v3.1'])
T1_REPROG = union_re(VOCAB['T1']['reprogramming'])
T2_RE = union_re(VOCAB['T2'])
STEM_CTX = re.compile(r'stem|pluripotent|progenitor|haematopoietic|hematopoietic|mesenchymal|regenerative|transplant|marrow', re.I)
# 裁定①(2026-08-10):reprog 标题命中须共现干词语境词(SC_PHRASE∪stemness);
# 旧 STEM_CTX 过宽(mesenchymal 单独即过,EMT 误中 L1-0350)弃用于此支,METAB_REPROG 反卫冗余删除。
REPROG_CTX = re.compile(r'\bstem[ -]?cell|pluripotent|stemness', re.I)
# 裁定②(2026-08-10):红线域分解——植物+供应商词无条件排除;微生物 6 词在标题有
# 干词命中(T0/acro/多语)时豁免(EXCL_RED_MICRO,见 classify 红分支)。
EXCL_RED_HARD = union_re(VOCAB['exclusions']['plant'] + VOCAB['exclusions']['supplier'])
EXCL_RED_MICRO = union_re(VOCAB['exclusions']['microbe_exemptible'])
EXCL_RED = union_re(VOCAB['exclusions']['plant'] + VOCAB['exclusions']['supplier']
                    + VOCAB['exclusions']['microbe_exemptible'])  # 兼容别名(锚单测等)
EXCL_BRAIN = union_re(VOCAB['exclusions']['brainstem'])
EXCL_STEMED = union_re(VOCAB['exclusions']['stem_education'], ci=False)
EXCL_NSCLC = union_re(VOCAB['exclusions']['nsclc'])
EXCL_NONBIO = union_re(VOCAB['exclusions']['non_bio'])
EXCL_RNA = union_re(VOCAB['exclusions']['rna_structure'])
EXCL_ASTRO = union_re(VOCAB['exclusions']['astro_context'])
PROG_PREC = re.compile(r'progenitor|precursor', re.I)
MSC_GUARD = re.compile(r'\bMSc\b|master of science', re.I)
ESC_GUARD = re.compile(r'European Society of Cardiology', re.I)
CSC_GUARD = re.compile(r'cervical spinal cord', re.I)
BARE_ACRO = {k: re.compile(rf'\b{k}s?\b') for k in VOCAB['acronym_track2_bare']}
# 轨2 单源化(2026-08-10):键表改读词表 acronym_track2_bare(基形,复数由 s? 派生),
# 新增 SCAP/HCT/BMT 入轨2(通道级确认);NSC 化合物号守卫(07-26 登记)入下方裸缩写支。
NSC_COMPOUND = re.compile(r'\bNSC[-\s#]*[\dX]')
SC_PHRASE = re.compile(r'\bstem[ -]?cell|pluripotent', re.I)
RCDC_STEM = re.compile(r'Stem Cell Research', re.I)
LOW_SPEC = re.compile(r'organoid|cell therap|regenerative medicine|tissue engineering', re.I)
# TOPIC_A(2026-07-25 修,v3.1 迭代环预置):原 r'stem|regenerative|cell therap|organoid'
# 无词边界,"system/ecosystem" 子串误燃轨A锚——CORDIS topic 锚 1,882 中 1,850 假(98.3%),
# 全落 d1_pool(core/flag 零污染,实体复核拦截);试点 P037/P047 即此。改词组级,
# 与方案 v2「锚匹配一律词组级」一致;裸 regenerative(6)/bare stem(1)边界命中一并
# 降级,终审归 v3.1 登记。注意:现有产物(s0_corpus/screening_set/d1 样本)系修复前
# 生成,冻结至 v3.1 重筛再生。探针:cache/_topic_a_substring_probe.py
TOPIC_A = re.compile(r'\bstem[ -]?cell|stemness|pluripotent|regenerative medicine|cell therap|organoid', re.I)
NONASCII = re.compile(r'[^\x00-\x7f]')
TIER1_ACT = set(VOCAB['tier1_activity_codes_nih'])

def core_num(pn):
    if not pn: return ''
    m = re.match(r'^\d?([A-Z]\d[A-Z0-9]{2,})', pn.replace('-', ''))
    if m: return m.group(1)
    m = re.match(r'^\d([A-Z]+\d+[A-Z]*\d*)', pn)
    return m.group(1) if m else pn.split('-')[0].lstrip('0123456789')

def num(x):
    """CORDIS 数字含欧洲小数逗号('1329689211,5');统一转 float。"""
    if x is None: return 0.0
    s = str(x).strip()
    if not s: return 0.0
    try:
        return float(s.replace(',', '.'))
    except ValueError:
        return 0.0

def cordis_tier(scheme):
    su = (scheme or '').upper()
    if not su or 'POC' in su: return 'tier2'
    for p in VOCAB['cordis_tier1_patterns']:
        if p.upper() in su:
            if p.upper() == 'RIA':
                if re.search(r'\bRIA\b', su): return 'tier1'
                continue
            return 'tier1'
    return 'tier2'

# ---------------------------------------------------------------- S0 装配
def build_corpus():
    recs = []
    for d, era_fn in [(os.path.join('nih', 'reporter_universe_2014_2016', '*.jsonl'), 'e14_16'),
                      (os.path.join('nih', 'reporter_universe_2017_2026', '*.jsonl'), 'e17_26')]:
        seen = set()
        for f in glob.glob(os.path.join(SRC, d)):
            with open(f, encoding='utf-8') as fh:
                for line in fh:
                    r = json.loads(line)
                    a = r['appl_id']
                    if a in seen: continue
                    seen.add(a)
                    fy = int(r['fiscal_year'])
                    recs.append((str(a), 'NIH', fy, 'NIH_2021_2026' if fy >= 2021 else 'NIH_2014_2020',
                                 (r.get('agency_ic_admin') or {}).get('abbreviation', ''),
                                 r.get('activity_code') or '',
                                 'tier1' if r.get('activity_code') in TIER1_ACT else 'tier2',
                                 (r.get('project_title') or '').strip(),
                                 r.get('terms') or '', r.get('spending_categories_desc') or '',
                                 '', '', 0.0, float(r.get('award_amount') or 0),
                                 core_num(r.get('project_num') or '')))
    with open(os.path.join(SRC, 'nih', 'backfill_applid_24fields', 'cit_2014_2021.jsonl'), encoding='utf-8') as fh:
        for line in fh:
            r = json.loads(line)
            fy = int(r['fiscal_year'])
            recs.append((str(r['appl_id']), 'NIH', fy, 'NIH_2021_2026' if fy >= 2021 else 'NIH_2014_2020', 'CIT',
                         r.get('activity_code') or '',
                         'tier1' if r.get('activity_code') in TIER1_ACT else 'tier2',
                         (r.get('project_title') or '').strip(), r.get('terms') or '',
                         r.get('spending_categories_desc') or '', '', '', 0.0,
                         float(r.get('award_amount') or 0), core_num(r.get('project_num') or '')))
    # CORDIS
    esc_map = {}
    for p in [os.path.join('cordis', 'h2020_extracted', 'euroSciVoc.csv'), os.path.join('cordis', 'horizon_extracted', 'euroSciVoc.csv')]:
        for row in csv.DictReader(open(os.path.join(SRC, p), encoding='utf-8', errors='replace', newline=''), delimiter=';'):
            esc_map.setdefault(row['projectID'], set()).add(row['euroSciVocCode'])
    topic_map = {}
    for p in [os.path.join('cordis', 'h2020_extracted', 'topics.csv'), os.path.join('cordis', 'horizon_extracted', 'topics.csv')]:
        for row in csv.DictReader(open(os.path.join(SRC, p), encoding='utf-8', errors='replace', newline=''), delimiter=';'):
            topic_map[row['projectID']] = (row.get('topic') or '', row.get('title') or '')
    for p in [os.path.join('cordis', 'h2020_extracted', 'project.csv'), os.path.join('cordis', 'horizon_extracted', 'project.csv')]:
        for r in csv.DictReader(open(os.path.join(SRC, p), encoding='utf-8', errors='replace', newline=''), delimiter=';'):
            pid = r['id']
            codes = esc_map.get(pid, set())
            tcode, ttitle = topic_map.get(pid, ('', ''))
            if pid in ERRATA:   # 勘误补丁:字段左移行,fy 取签名年(imputed),金额取修复值
                e = ERRATA[pid]
                fy = int(e['repair_ecSignatureDate'][:4])
                total_cost = float(e['repair_totalCost_eur'])
                ec_max = float(e['repair_ecMaxContribution_eur'])
            else:
                fy = int((r.get('startDate') or '0000')[:4] or 0)
                total_cost = num(r.get('totalCost'))
                ec_max = num(r.get('ecMaxContribution'))
            fp = (r.get('frameworkProgramme') or '').upper()
            era_c = 'HE' if fp.startswith('HORIZON') else 'H2020'  # 12 条误植 call 码记录按前缀归位
            recs.append((pid, 'CORDIS', fy, era_c,
                         (r.get('fundingScheme') or ''), '', cordis_tier(r.get('fundingScheme')),
                         (r.get('title') or '').strip(),
                         r.get('keywords') or '', '',
                         ';'.join(sorted(codes)), ttitle, total_cost,
                         ec_max, pid))
    cols = ['record_id', 'system', 'fy', 'era', 'ic', 'activity', 'tier', 'title',
            'anchor_text', 'rcdc', 'escv_codes', 'topic_title', 'total_cost', 'award', 'project_key']
    df = pd.DataFrame(recs, columns=cols)
    df.to_parquet(os.path.join(OUT_D, 's0_corpus.parquet'), engine='fastparquet', index=False)
    log(f'S0 装配 {len(df):,} 行 (NIH {int((df.system=="NIH").sum()):,} / CORDIS {int((df.system=="CORDIS").sum()):,})')
    return df

# ---------------------------------------------------------------- S1+S2 词法
def classify(df, write_path=None):   # write_path=None=只算不写(默认安全);主流程显式传 s12 路径
    n = len(df)
    out = {k: np.zeros(n, dtype=bool) for k in
           ['hit_t0', 'hit_acro1', 'hit_ml', 'hit_t1', 'hit_t2', 'hit_bare_acro',
            'excl_red', 'excl_other', 'conflict', 'nonascii']}
    hit_class = np.empty(n, dtype=object); hit_class[:] = ''
    excl_rule = np.empty(n, dtype=object); excl_rule[:] = ''
    t0_cls = np.empty(n, dtype=object); t0_cls[:] = ''
    for i, t in enumerate(df['title'].values):
        tt = ' '.join(str(t).split())
        if not tt: continue
        red = EXCL_RED_HARD.search(tt)
        red_micro = EXCL_RED_MICRO.search(tt)
        t0 = [g for g, p in T0_GROUPS.items() if p.search(tt)]
        ac = [g for g, p in T0_ACRO.items() if p.search(tt)]
        ml = [l for l, p in T0_ML.items() if p.search(tt)]
        if red:
            out['excl_red'][i] = True; excl_rule[i] = 'red:' + red.group(0)[:30]
            continue
        if red_micro and not (t0 or ac or ml):   # 裁定②:微生物词×干词共现豁免
            out['excl_red'][i] = True; excl_rule[i] = 'red_micro:' + red_micro.group(0)[:30]
            continue
        other = None
        for p, nm in [(EXCL_BRAIN, 'brainstem'), (EXCL_STEMED, 'stem_edu'), (EXCL_NSCLC, 'nsclc'),
                      (EXCL_NONBIO, 'non_bio'), (EXCL_RNA, 'rna_loop')]:
            if p.search(tt): other = nm; break
        if other is None and EXCL_ASTRO.search(tt) and PROG_PREC.search(tt):
            other = 'astro'
        if t0 or ac or ml:
            out['hit_t0'][i] = bool(t0); out['hit_acro1'][i] = bool(ac); out['hit_ml'][i] = bool(ml)
            t0_cls[i] = ';'.join(t0 + ['acro_' + g for g in ac] + ['ml_' + l for l in ml])
            if other: out['conflict'][i] = True; excl_rule[i] = 'conflict:' + other
            continue
        if other:
            out['excl_other'][i] = True; excl_rule[i] = other
            continue
        # T1
        t1 = False
        if T1_CTX_NEED.search(tt) and STEM_CTX.search(tt): t1 = True
        elif T1_DIRECT.search(tt): t1 = True
        elif T1_REPROG.search(tt) and REPROG_CTX.search(tt): t1 = True   # 裁定①:标题须共现干语境
        if t1:
            out['hit_t1'][i] = True; t0_cls[i] = 'T1'
            continue
        bare = [k for k, p in BARE_ACRO.items() if p.search(tt)]
        if bare:
            ok = True
            if 'MSC' in bare and MSC_GUARD.search(tt): ok = False
            if 'ESC' in bare and ESC_GUARD.search(tt): ok = False
            if 'NSC' in bare and (EXCL_NSCLC.search(tt) or NSC_COMPOUND.search(tt)): ok = False
            if 'CSC' in bare and CSC_GUARD.search(tt): ok = False
            if ok:
                out['hit_bare_acro'][i] = True; t0_cls[i] = 'bare:' + ';'.join(bare)
                continue
        if T2_RE.search(tt):
            out['hit_t2'][i] = True; t0_cls[i] = 'T2'
            continue
        if len(tt) > 8 and len(NONASCII.findall(tt)) / len(tt) > 0.3:
            out['nonascii'][i] = True
    df['hit_t0'] = out['hit_t0']; df['hit_acro1'] = out['hit_acro1']; df['hit_ml'] = out['hit_ml']
    df['hit_t1'] = out['hit_t1']; df['hit_t2'] = out['hit_t2']; df['hit_bare_acro'] = out['hit_bare_acro']
    df['excl_red'] = out['excl_red']; df['excl_other'] = out['excl_other']
    df['conflict'] = out['conflict']; df['nonascii'] = out['nonascii']
    df['hit_classes'] = t0_cls; df['excl_rule'] = excl_rule
    if write_path is not None:   # 2026-08-10 事故修复:写盘从 classify 内移出为显式参数——
        df.to_parquet(write_path, engine='fastparquet', index=False)  # 此前任何试探性调用 classify 都会覆盖生产件
    log(f'S1+S2 词法: T0 {int(df.hit_t0.sum()):,} acro1 {int(df.hit_acro1.sum()):,} ml {int(df.hit_ml.sum()):,} '
        f'T1 {int(df.hit_t1.sum()):,} T2 {int(df.hit_t2.sum()):,} bare {int(df.hit_bare_acro.sum()):,} '
        f'排除red {int(df.excl_red.sum()):,} 排除other {int(df.excl_other.sum()):,} 冲突 {int(df.conflict.sum()):,}')
    return df

# ---------------------------------------------------------------- S3 锚+摘要
def anchors_abstract(df):
    nih = df.system == 'NIH'
    at = df['anchor_text'].fillna('').values
    rcdc = df['rcdc'].fillna('').values
    escv = df['escv_codes'].fillna('').values
    topic = df['topic_title'].fillna('').values
    ancA = np.zeros(len(df), bool); ancB = np.zeros(len(df), bool)
    for i in np.where(nih.values)[0]:
        a = bool(SC_PHRASE.search(at[i])) or bool(RCDC_STEM.search(rcdc[i]))
        ancA[i] = a
        if not a and LOW_SPEC.search(at[i]): ancB[i] = True
    for i in np.where((~nih).values)[0]:
        a = bool(SC_PHRASE.search(at[i])) or '/21/37/163/657' in escv[i] or bool(TOPIC_A.search(topic[i]))
        ancA[i] = a
        if not a and ('/21/37/167' in escv[i]): ancB[i] = True
    df['anchorA'] = ancA; df['anchorB'] = ancB
    # 摘要旗标:无 T0 且无轨A锚 的记录(NIH 扫摘要批次;CORDIS 用 objective→anchor_text 已含 keywords,objective 需另读)
    need = set(df.loc[(~df.hit_t0) & (~df.hit_acro1) & (~df.hit_ml) & (~df.hit_t1) & (~df.hit_bare_acro) & (~ancA) & nih, 'record_id'])
    log(f'S3 摘要旗标:待扫 NIH 记录 {len(need):,}')
    abs_hit = set()
    for sub in ['abstracts_2014_2016', 'abstracts_2017_2026']:
        for f in glob.glob(os.path.join(SRC, 'nih', 'backfill_applid_24fields', sub, 'batch_*.jsonl')):
            with open(f, encoding='utf-8') as fh:
                for line in fh:
                    r = json.loads(line)
                    a = str(r.get('appl_id'))
                    if a in need and SC_PHRASE.search(r.get('abstract_text') or ''):
                        abs_hit.add(a)
    obj_hit = set()
    for p in [os.path.join('cordis', 'h2020_extracted', 'project.csv'), os.path.join('cordis', 'horizon_extracted', 'project.csv')]:
        for r in csv.DictReader(open(os.path.join(SRC, p), encoding='utf-8', errors='replace', newline=''), delimiter=';'):
            if SC_PHRASE.search(r.get('objective') or ''):
                obj_hit.add(r['id'])
    df['abstract_hit'] = df['record_id'].isin(abs_hit | obj_hit)
    log(f'S3 摘要含全称(无T0无锚集): {len(abs_hit):,} NIH + {len(obj_hit):,} CORDIS')
    # 分层
    layer = np.full(len(df), 'out', dtype=object)
    layer[df.hit_t2.values] = 'flag'
    layer[(df.hit_t1 | df.hit_acro1 | df.hit_ml | df.hit_t0).values] = 'core'
    acro_conf = df.hit_bare_acro.values & (ancA | df.abstract_hit.values)
    layer[acro_conf] = 'core'
    df.loc[acro_conf, 'hit_classes'] = 'acro_confirmed'
    d1 = (df.hit_bare_acro.values & ~acro_conf) | (ancA & (layer == 'out')) | (ancB & (layer == 'out'))
    layer[d1] = 'd1_pool'
    layer[(layer == 'out') & df.abstract_hit.values & ancA] = 'flag'  # 摘要∧轨A(U2③;轨A已含anchorA,此处补充无T0者)
    df['cohort_layer'] = layer
    df['vocab_version'] = VOCAB['version']
    df.to_parquet(os.path.join(OUT_D, 'screening_set.parquet'), engine='fastparquet', index=False)
    log('S3 分层: ' + str(df.cohort_layer.value_counts().to_dict()))
    return df

# ---------------------------------------------------------------- 报告+样本
def report(df):
    by_sel = {str(k): int(v) for k, v in df.groupby(['system', 'era', 'cohort_layer']).size().items()}
    rep = {'vocab_version': VOCAB['version'], 'generated': time.strftime('%F %T'),
           'era_def': {'NIH_2014_2020': 'NIH 伪时代1 = FY2014–2020(对齐 H2020 时代;含 2014–2016 全段)',
                       'NIH_2021_2026': 'NIH 伪时代2 = FY2021–2026(对齐 Horizon Europe 时代;2022 规模化作敏感性)',
                       'H2020/HE': 'CORDIS 框架归属(project.csv frameworkProgramme 字段归一;12 条误植 call 码记录已归位)'},
           'n_total': len(df),
           'by_system_layer': {str(k): int(v) for k, v in df.groupby(['system', 'cohort_layer']).size().items()},
           'by_system_era_layer': by_sel,
           't0_class_top': df.loc[df.hit_t0, 'hit_classes'].value_counts().head(20).to_dict(),
           'conflict_n': int(df.conflict.sum()),
           'excl_rules': df.loc[df.excl_rule != '', 'excl_rule'].str.split(':').str[0].value_counts().to_dict(),
           'anchor_capture': {
               'nih_trackA_captured_by_title': int((df.anchorA & (df.system == 'NIH') & (df.hit_t0 | df.hit_acro1 | df.hit_ml | df.hit_t1)).sum()),
               'nih_trackA_total': int((df.anchorA & (df.system == 'NIH')).sum()),
               'cordis_trackA_captured_by_title': int((df.anchorA & (df.system == 'CORDIS') & (df.hit_t0 | df.hit_acro1 | df.hit_ml | df.hit_t1)).sum()),
               'cordis_trackA_total': int((df.anchorA & (df.system == 'CORDIS')).sum())},
           'abstract_channel': {'out_with_abstract_hit': int(((df.cohort_layer == 'out') & df.abstract_hit).sum())},
           'cordis_errata_11': {'applied': True, 'n': len(ERRATA),
                                'rule': 'fy=repair_ecSignatureDate 年(imputed);total_cost/ecMaxContribution=修复值',
                                'source': 'sources/cordis/annotations/field_shift_errata_11.json'},
           'nonascii_candidates': int(df.nonascii.sum())}
    json.dump(rep, open(os.path.join(OUT_R, 'screening_report.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1, default=str)
    # 单一真相源修复(2026-07-23 审计):本文件按当前 parquet 终态再生,并附 S4b 摘要
    s4b_p = os.path.join(OUT_R, 's4b_report.json')
    if os.path.exists(s4b_p):
        s4b = json.load(open(s4b_p, encoding='utf-8'))
        rep['s4b_entity_channel'] = {k: s4b.get(k) for k in
            ('conv_d1_to_core', 'conv_d1_to_flag', 'out_entity_candidates',
             'dict_names_total', 'dict_names_used_core', 'dict_names_used_flag',
             'dict_names_filtered_out', 'layer_after')}
        json.dump(rep, open(os.path.join(OUT_R, 'screening_report.json'), 'w', encoding='utf-8'),
                  ensure_ascii=False, indent=1, default=str)
    g = df[df.cohort_layer == 'core']
    g.sample(min(400, len(g)), random_state=42).to_csv(os.path.join(OUT_G, 'precision_400.csv'), index=False)
    o = df[df.cohort_layer == 'out']
    o.sample(min(400, len(o)), random_state=42).to_csv(os.path.join(OUT_G, 'recall_400.csv'), index=False)
    e = df[df.excl_rule != '']
    e.sample(min(200, len(e)), random_state=42).to_csv(os.path.join(OUT_G, 'false_excl_200.csv'), index=False)
    ah = df[(df.cohort_layer == 'out') & df.abstract_hit]
    ah.sample(min(200, len(ah)), random_state=42).to_csv(os.path.join(OUT_G, 'abstract_200.csv'), index=False)
    na = df[df.nonascii]
    na.sample(min(100, len(na)), random_state=42).to_csv(os.path.join(OUT_G, 'multilingual_100.csv'), index=False)
    d1a = df[(df.cohort_layer == 'd1_pool') & df.hit_bare_acro]
    d1a.to_csv(os.path.join(OUT_G, 'd1_acro_full.csv'), index=False)
    d1p = df[(df.cohort_layer == 'd1_pool') & ~df.hit_bare_acro]
    d1p.sample(min(400, len(d1p)), random_state=42).to_csv(os.path.join(OUT_G, 'd1_anchor_400.csv'), index=False)
    log(f'门样本: core400/out400/excl200/abs200/ml100/d1acro {len(d1a)}/d1anchor400')
    return rep

if __name__ == '__main__':
    if has('s0.done') and os.path.exists(os.path.join(OUT_D, 's0_corpus.parquet')):
        df = pd.read_parquet(os.path.join(OUT_D, 's0_corpus.parquet'), engine='fastparquet')
        log('S0 复用')
    else:
        df = build_corpus(); done('s0.done')
    if has('s12.done'):
        df = pd.read_parquet(os.path.join(OUT_D, 's12_lexical.parquet'), engine='fastparquet')
        log('S1+S2 复用')
    else:
        df = classify(df, write_path=os.path.join(OUT_D, 's12_lexical.parquet')); done('s12.done')
    if has('s3.done'):
        df = pd.read_parquet(os.path.join(OUT_D, 'screening_set.parquet'), engine='fastparquet')
        log('S3 复用')
    else:
        df = anchors_abstract(df); done('s3.done')
    rep = report(df); done('out.done')
    log('ALL DONE ' + json.dumps(rep['by_system_layer'], ensure_ascii=False))
