# -*- coding: utf-8 -*-
"""S4 路4 实体复核(STEM_CELL_2x2_SCREENING_V2 §5):对 core∪d1_pool∪flag 候选标题
跑 bc5cdr NER → UTS search + SapBERT 重排 → CUI 白名单复核。
复用 title_pipeline P5 仪器(UtsClient/SapBertReranker/桩注入);cache 播种自 P5 后独立追加。
断点:ner/search/rerank/merge 四段。读 sources+screening_set,写 stem_cell/data+reports。
"""
import json, os, re, sys, time
from concurrent.futures import ThreadPoolExecutor, as_completed
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent   # 仓库根(克隆目录)
sys.path.insert(0, str(ROOT / 'external' / 'title_pipeline' / 'scripts'))
import p5_entities as p5                     # 复用仪器(vendored 字节拷贝,external/title_pipeline/)
cfg = p5.config

DATA = str(ROOT / 'data')
REPS = str(ROOT / 'output' / 'reports')
CACHE = str(ROOT / 'cache')
CKPT = str(ROOT / 'output' / 'checkpoints')
for d in (DATA, REPS, CKPT):
    os.makedirs(d, exist_ok=True)
def log(m): print(f'[{time.strftime("%H:%M:%S")}] {m}', flush=True)
def done(tag): open(os.path.join(CKPT, tag), 'w').write(time.strftime('%F %T'))
def has(tag): return os.path.exists(os.path.join(CKPT, tag))

# ---------------- CUI 白名单(设计 §4.1;过程/近似单独标记;satellite 禁路由) ----------------
WL_DIRECT = {
    'C0596508': 'ESC', 'C2717959': 'iPSC', 'C1257975': 'MSC', 'C0018956': 'HSC',
    'C1113654': 'NSC', 'C1956422': 'CSC', 'C1636199': 'ADSC', 'C5690765': 'limbal',
    'C5554940': 'spermatogonial', 'C5401596': 'dental_pulp', 'C3850017': 'endothelial_prog',
    'C1517917': 'hepatic', 'C2350249': 'hemogenic_endo', 'C0029250': 'organoid',
    'C1257974': 'regenerative_medicine', 'C1511246': 'bone_marrow_stem', 'C1636284': 'cord_blood_stem'}
WL_PROCESS = {'C3549197': 'ISC_homeostasis', 'C3893686': 'germline_division',
              'C3154916': 'mammary_prolif', 'C2755200': 'renal_diff', 'C3549198': 'epidermal_homeo'}
WL_APPROX = {'C4084729': 'cardiac_approx'}
WL_BANNED = {'C0205868'}   # satellite glial——禁路由(设计 §4.1 注)
WL_ALL = {**WL_DIRECT, **WL_PROCESS, **WL_APPROX}

def norm_ent(s): return re.sub(r'\s+', ' ', s.strip().lower())

def load_jsonl_robust(path):
    rows = []
    if os.path.exists(path):
        for l in open(path, encoding='utf-8'):
            try:
                rows.append(json.loads(l))
            except json.JSONDecodeError:
                pass
    return rows

S_CACHE = os.path.join(CACHE, 's4_search_cache.jsonl')
C_CACHE = os.path.join(CACHE, 's4_cui_cache.jsonl')
ENT_OUT = os.path.join(CACHE, 's4_entities.jsonl')

# 播种:复制 P5 cache(仅首次)
if not os.path.exists(S_CACHE) and os.path.exists(str(cfg.CACHE_DIR / 'p5_search_cache.jsonl')):
    import shutil
    shutil.copy(str(cfg.CACHE_DIR / 'p5_search_cache.jsonl'), S_CACHE)
    shutil.copy(str(cfg.CACHE_DIR / 'p5_cui_cache.jsonl'), C_CACHE)
    log('cache 已播种自 P5')

# ---------------- 候选与去重标题 ----------------
def candidates():
    df = pd.read_parquet(os.path.join(DATA, 'screening_set.parquet'), engine='fastparquet')
    m = df.cohort_layer.isin(['core', 'd1_pool', 'flag'])
    sub = df.loc[m, ['record_id', 'title']].copy()
    sub['norm_title'] = sub['title'].map(lambda t: norm_ent(str(t)))
    uniq = sorted(set(sub['norm_title']))
    log(f'候选记录 {m.sum():,} → 唯一标题 {len(uniq):,}')
    return df, sub, uniq

def stage_ner(uniq):
    p5._patch_blocked_spacy_dll()
    import spacy
    nlp = spacy.load('en_ner_bc5cdr_md', disable=['lemmatizer'])
    t0 = time.time()
    with open(ENT_OUT, 'w', encoding='utf-8') as out:
        docs = list(nlp.pipe(uniq, batch_size=256))
        n_ent = 0
        for t, doc in zip(uniq, docs):
            ents = [{'text': e.text, 'label': e.label_} for e in doc.ents]
            n_ent += len(ents)
            out.write(json.dumps({'norm_title': t, 'entities': ents}, ensure_ascii=False) + '\n')
    log(f'NER 完成 {len(uniq):,} 标题,{n_ent} 实体 ({time.time()-t0:.0f}s)')

def stage_normalize(uniq_entities):
    search_cache = {r['entity']: r['candidates'] for r in load_jsonl_robust(S_CACHE)}
    cui_cache = {r['entity']: r for r in load_jsonl_robust(C_CACHE)}
    todo = [s for s in uniq_entities if s not in search_cache]
    log(f'UTS search 待做 {len(todo):,}(cache 命中 {len(uniq_entities)-len(todo):,})')
    if todo:
        # 缓存未覆盖才需要 UMLS 联网查询;全命中(冻结种子路径)无需 API key
        key = cfg.get_secret('UMLS_API_KEY')
        if not key:
            raise SystemExit('缺 UMLS_API_KEY(存在未缓存实体,需 UTS 联网查询)')
        uts = p5.UtsClient(key)
        with open(S_CACHE, 'a', encoding='utf-8') as sf:
            with ThreadPoolExecutor(max_workers=10) as pool:
                futs = {pool.submit(uts.search, s): s for s in todo}
                for j, fut in enumerate(as_completed(futs)):
                    s = futs[fut]
                    try:
                        cands = fut.result()
                    except Exception:
                        cands = []
                    search_cache[s] = cands
                    sf.write(json.dumps({'entity': s, 'candidates': cands}, ensure_ascii=False) + '\n')
                    if (j + 1) % 500 == 0:
                        sf.flush()
                        log(f'  search {j+1}/{len(todo)}')
    need_rr = []
    with open(C_CACHE, 'a', encoding='utf-8') as cf:
        for s in uniq_entities:
            if s in cui_cache:
                continue
            cands = search_cache.get(s, [])
            exact = next((c for c in cands if norm_ent(c.get('name', '')) == s), None)
            if exact:
                rec = {'cui': exact.get('ui', ''), 'cui_name': exact.get('name', ''),
                       'link_score': 1.0, 'link_method': 'exact'}
            elif not cands:
                rec = {'cui': '', 'cui_name': '', 'link_score': 0.0, 'link_method': 'no_candidate'}
            else:
                need_rr.append((s, cands))
                continue
            rec['entity'] = s
            cui_cache[s] = rec
            cf.write(json.dumps(rec, ensure_ascii=False) + '\n')
        if need_rr:
            log(f'SapBERT 批量重排 {len(need_rr):,}')
            rr = p5.SapBertReranker()
            for s, rec in rr.batch_rerank(need_rr).items():
                rec['entity'] = s
                cui_cache[s] = rec
                cf.write(json.dumps(rec, ensure_ascii=False) + '\n')
    return cui_cache

def stage_merge(df, sub, cui_cache):
    # 标题→实体→白名单
    title2wl = {}
    wl_hits = Counter()
    for r in load_jsonl_robust(ENT_OUT):
        types = set(); proc = False
        for e in r['entities']:
            rec = cui_cache.get(norm_ent(e['text']), {})
            cui = rec.get('cui', '')
            if cui in WL_BANNED:
                continue
            if cui in WL_DIRECT or cui in WL_APPROX:
                types.add(WL_ALL[cui])
            elif cui in WL_PROCESS:
                proc = True
        if types:
            title2wl[r['norm_title']] = (sorted(types), proc)
            for t in types:
                wl_hits[t] += 1
    sub['wl'] = sub['norm_title'].map(lambda t: title2wl.get(t, ([], False)))
    ent_map = dict(zip(sub['record_id'].astype(str), sub['wl']))
    df['entity_types'] = df['record_id'].astype(str).map(lambda i: ';'.join(ent_map.get(i, ([], False))[0]))
    df['entity_stem'] = df['entity_types'] != ''
    df['entity_process'] = df['record_id'].astype(str).map(lambda i: ent_map.get(i, ([], False))[1])
    # 层转化:d1_pool + 轨A锚 + 实体确认 → core
    conv = (df.cohort_layer == 'd1_pool') & df.anchorA & df.entity_stem
    df.loc[conv, 'cohort_layer'] = 'core'
    df.loc[conv, 'hit_classes'] = df.loc[conv, 'hit_classes'].astype(str).replace('', 'anchor_entity') + ';entity_confirmed'
    df.to_parquet(os.path.join(DATA, 'screening_set.parquet'), engine='fastparquet', index=False)
    # 实体明细表
    rows = []
    for r in load_jsonl_robust(ENT_OUT):
        for e in r['entities']:
            rec = cui_cache.get(norm_ent(e['text']), {})
            rows.append((r['norm_title'], e['text'], rec.get('cui', ''), rec.get('cui_name', ''),
                         WL_ALL.get(rec.get('cui', ''), '')))
    pd.DataFrame(rows, columns=['norm_title', 'entity', 'cui', 'cui_name', 'wl_type']).to_parquet(
        os.path.join(DATA, 's4_entities.parquet'), engine='fastparquet', index=False)
    rep = {'generated': time.strftime('%F %T'),
           'candidates': int(len(sub)),
           'unique_titles': int(sub.norm_title.nunique()),
           'wl_hit_titles': len(title2wl),
           'wl_type_dist': dict(wl_hits),
           'entity_stem_records': int(df.entity_stem.sum()),
           'converted_d1_to_core': int(conv.sum()),
           'converted_by_system': df.loc[conv].groupby('system').size().to_dict(),
           'layer_after': df.cohort_layer.value_counts().to_dict(),
           'd1_acro_entity': int((df.hit_bare_acro & df.entity_stem).sum())}
    json.dump(rep, open(os.path.join(REPS, 's4_report.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1, default=str)
    log('S4 报告: ' + json.dumps({k: rep[k] for k in ('wl_hit_titles', 'converted_d1_to_core', 'layer_after')}, ensure_ascii=False, default=str))
    return rep

if __name__ == '__main__':
    df, sub, uniq = candidates()
    if not has('s4_ner.done'):
        stage_ner(uniq); done('s4_ner.done')
    else:
        log('NER 复用')
    ent_rows = load_jsonl_robust(ENT_OUT)
    uniq_ent = sorted({norm_ent(e['text']) for r in ent_rows for e in r['entities']})
    log(f'唯一实体串 {len(uniq_ent):,}')
    if not has('s4_norm.done'):
        stage_normalize(uniq_ent); done('s4_norm.done')
    else:
        log('归一化复用')
    cui_cache = {r['entity']: r for r in load_jsonl_robust(C_CACHE)}
    df = pd.read_parquet(os.path.join(DATA, 'screening_set.parquet'), engine='fastparquet')
    rep = stage_merge(df, sub, cui_cache)
    done('s4.done')
    log('ALL DONE')
