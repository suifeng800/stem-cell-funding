# -*- coding: utf-8 -*-
"""校准预飞诊断(2026-07-26,用户批准后跑;机器侧零污染,不碰 266 样本标签)。
测量:G2/G3 各格(全格)摘要/objective 的 ①可得率 ②SC_PHRASE 命中率
③命中位置/aims 语境启发式;并抽非样本例生成目检页。
依据:用户质疑「摘要背景化、非完整浓缩」——把争论变成数据。
口径:SC_PHRASE 与 s0_screening.py 摘要通道同规(\bstem[ -]?cell|pluripotent)。
产物:控制台表 + output/gate_samples/calib_preflight_examples.md +
      output/reports/calib_preflight.json"""
import csv, glob, json, os, re, sys
import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.environ.get('STEM_CELL_SOURCES', r'D:\education\sources')  # sources 正本库根(归档复现:设环境变量指向 DOI-2 解包目录)
GS = os.path.join(BASE, 'output', 'gate_samples')
RPT = os.path.join(BASE, 'output', 'reports')
SC_PHRASE = re.compile(r'\bstem[ -]?cell|pluripotent', re.I)
AIM_RE = re.compile(r'we (will|propose|aim|hypothesize|test|seek)|specific aim|'
                    r'(our|the) (goal|objective)|aim [0-9]|to test the hypothesis', re.I)
CELLS = ['channel_terms_only', 'channel_double', 'channel_cls_only',
         'track_b', 't2_only', 'acro_residue', 'topic_phrase', 'abstract_only']


def main():
    g = pd.read_parquet(os.path.join(BASE, 'data', 'screening_groups_v3.parquet'),
                        columns=['record_id', 'system', 'group_v3', 'cell_v3', 'title'])
    c = pd.read_parquet(os.path.join(BASE, 'data', 's0_corpus.parquet'),
                        columns=['record_id', 'anchor_text', 'rcdc', 'topic_title'])
    g = g.merge(c, on='record_id', how='left')
    sub = g[g.cell_v3.isin(CELLS)].copy()
    print(f'G2/G3 格记录 {len(sub):,}')

    nih_need = set(sub.loc[sub.system == 'NIH', 'record_id'])
    cor_need = set(sub.loc[sub.system == 'CORDIS', 'record_id'])
    texts = {}
    for sdir in ['abstracts_2014_2016', 'abstracts_2017_2026']:
        for f in glob.glob(os.path.join(SRC, r'nih\backfill_applid_24fields', sdir, 'batch_*.jsonl')):
            with open(f, encoding='utf-8') as fh:
                for line in fh:
                    i = line.find('"appl_id"')
                    if i < 0:
                        continue
                    r = json.loads(line)
                    a = str(r.get('appl_id'))
                    if a in nih_need:
                        texts[a] = r.get('abstract_text') or ''
    print(f'NIH 摘要回收 {len(texts):,}/{len(nih_need):,}')
    for p in [r'cordis\h2020_extracted\project.csv', r'cordis\horizon_extracted\project.csv']:
        for r in csv.DictReader(open(os.path.join(SRC, p), encoding='utf-8', errors='replace', newline=''), delimiter=';'):
            if r['id'] in cor_need:
                texts[r['id']] = r.get('objective') or ''
    print(f'文本总计 {len(texts):,}')

    rows = []
    for cell in CELLS:
        x = sub[sub.cell_v3 == cell]
        for sysname in ['NIH', 'CORDIS', 'ALL']:
            y = x if sysname == 'ALL' else x[x.system == sysname]
            if not len(y):
                continue
            ids = y.record_id.tolist()
            have = [i for i in ids if texts.get(i)]
            hits, pos_rel, aim_ctx = [], [], []
            for i in have:
                m = SC_PHRASE.search(texts[i])
                if m:
                    hits.append(i)
                    pos_rel.append(m.start() / max(1, len(texts[i])))
                    lo, hi = max(0, m.start() - 150), m.end() + 150
                    aim_ctx.append(bool(AIM_RE.search(texts[i][lo:hi])))
            n, nh = len(y), len(have)
            rows.append({
                'cell': cell, 'system': sysname, 'n': n,
                'text_avail': nh, 'avail_rate': round(nh / n, 4) if n else None,
                'sc_hit': len(hits),
                'hit_rate_of_avail': round(len(hits) / nh, 4) if nh else None,
                'hit_pos_median_rel': round(float(np.median(pos_rel)), 3) if pos_rel else None,
                'hit_aim_ctx_rate': round(float(np.mean(aim_ctx)), 3) if aim_ctx else None,
            })
            y = y.assign(sc_hit=y.record_id.isin(hits))
            sub.loc[y.index, 'sc_hit'] = y.sc_hit
    rep = pd.DataFrame(rows)
    pd.set_option('display.width', 200)
    print(rep.to_string(index=False))

    # ---- 目检例(排除 266 校准样本)
    blind_ids = set(pd.read_csv(os.path.join(GS, 'calib_v3_blind.csv'),
                                dtype=str)['record_id'])
    pool = sub[~sub.record_id.isin(blind_ids)]
    lines = ['# 校准预飞目检页(非样本例,2026-07-26)',
             '',
             '每格抽 ≤3 条**不在 266 校准样本内**的记录:标题+锚通道+摘要/objective',
             '(SC_PHRASE 命中处以【】标出;无命中者截首 500 字符)。供裁定:',
             '摘要证据是否足以判 focus/tool。',
             '']
    rng = np.random.RandomState(20260726)
    for cell in CELLS:
        y = pool[pool.cell_v3 == cell]
        if not len(y):
            continue
        take = y.iloc[rng.choice(len(y), size=min(3, len(y)), replace=False)]
        lines.append(f'\n## {cell}(格量 {len(sub[sub.cell_v3 == cell]):,})')
        for _, r in take.iterrows():
            t = texts.get(r.record_id, '')
            m = SC_PHRASE.search(t) if t else None
            if m:
                lo, hi = max(0, m.start() - 260), min(len(t), m.end() + 260)
                exc = t[lo:hi].replace('\n', ' ')
                exc = SC_PHRASE.sub(lambda mm: '【' + mm.group(0) + '】', exc)
                exc = '…' + exc + '…'
            else:
                exc = (t[:500].replace('\n', ' ') + ('…' if len(t) > 500 else '')) or '(无摘要文本)'
            anch = (r.anchor_text or '')[:200]
            lines += [f'\n### {r.record_id}({r.system}, FY{r.fy if hasattr(r, "fy") else "?"})',
                      f'**标题**: {r.title}',
                      f'**锚通道**: terms={anch} | rcdc={(r.rcdc or "")[:120]} | topic={(r.topic_title or "")[:120]}',
                      f'**摘要{"(命中)" if m else "(无命中)"}**: {exc}']
    out_md = os.path.join(GS, 'calib_preflight_examples.md')
    open(out_md, 'w', encoding='utf-8').write('\n'.join(lines))
    out_js = os.path.join(RPT, 'calib_preflight.json')
    json.dump({'created': pd.Timestamp.now().isoformat(),
               'note': 'SC_PHRASE 同 s0 摘要通道;aim_ctx 为 ±150 字符启发式,粗略指标',
               'by_cell': rows}, open(out_js, 'w', encoding='utf-8'),
              ensure_ascii=False, indent=2)
    print('目检页:', out_md)
    print('JSON:', out_js)


if __name__ == '__main__':
    sys.exit(main())
