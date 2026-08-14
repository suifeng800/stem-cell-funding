# -*- coding: utf-8 -*-
"""Phase C 变体鉴别:s0 生产语义 = ?(reprog bare/guarded × TOPIC_A substr/fixed)
只读仓内与 sources;产物写 _diag/out_<variant>/(scratch)。
目标向量=归档 screening_report(2026-07-23 12:42)+正本 screening_set(08-04)的 hit_t2。
用法:python diag_variant.py <bare|guarded> <substr|fixed>
"""
import importlib.util, json, os, sys, types
import pandas as pd

SB = r'D:\education\phase_c\stem-cell-funding'
HERE = os.path.dirname(os.path.abspath(__file__))


def load_variant(reprog: str, topic: str):
    src = open(os.path.join(SB, 'scripts', 's0_screening.py'), encoding='utf-8').read()
    if topic == 'substr':
        old = r"TOPIC_A = re.compile(r'\bstem[ -]?cell|stemness|pluripotent|regenerative medicine|cell therap|organoid', re.I)"
        new = r"TOPIC_A = re.compile(r'stem|regenerative|cell therap|organoid', re.I)"
        assert src.count(old) == 1, 'TOPIC_A anchor missing'
        src = src.replace(old, new)
    if reprog == 'guarded':
        old = "elif T1_REPROG.search(tt): t1 = True"
        new = "elif T1_REPROG.search(tt) and STEM_CTX.search(tt) and not METAB_REPROG.search(tt): t1 = True"
        assert src.count(old) == 1, 'reprog anchor missing'
        src = src.replace(old, new)
    name = f's0v_{reprog}_{topic}'
    mod = types.ModuleType(name)
    mod.__file__ = os.path.join(SB, 'scripts', 's0_screening.py')  # ROOT→仓根,vocab 正确加载
    out = os.path.join(HERE, 'out_' + name)
    os.makedirs(out, exist_ok=True)
    exec(compile(src, mod.__file__, 'exec'), mod.__dict__)
    mod.OUT_D = out   # classify/anchors_abstract 的 to_parquet 落 scratch
    mod.OUT_R = out
    return mod


def main():
    reprog, topic = sys.argv[1], sys.argv[2]
    mod = load_variant(reprog, topic)
    df = mod.build_corpus()          # 与生产同表示(object df);写 scratch s0_corpus
    df = mod.classify(df)            # 写 scratch s12_lexical
    df = mod.anchors_abstract(df)    # 扫 SRC 摘要;写 scratch screening_set
    nih = df.system == 'NIH'
    cap = df.anchorA & (df.hit_t0 | df.hit_acro1 | df.hit_ml | df.hit_t1)
    res = {
        'variant': f'{reprog}+{topic}',
        'hit_t0': int(df.hit_t0.sum()),
        'union_t0_acro_ml': int((df.hit_t0 | df.hit_acro1 | df.hit_ml).sum()),
        'hit_t1': int(df.hit_t1.sum()),
        'hit_t2': int(df.hit_t2.sum()),
        'hit_bare_acro': int(df.hit_bare_acro.sum()),
        'excl_red': int(df.excl_red.sum()),
        'cordis_trackA_total': int((~nih & df.anchorA).sum()),
        'cordis_captured': int((~nih & cap).sum()),
        'nih_captured': int((nih & cap).sum()),
        'abstract_hit': int(df.abstract_hit.sum()),
        'out_with_abstract_hit': int(((df.cohort_layer == 'out') & df.abstract_hit).sum()),
        'layers': {f'{s}|{l}': int(n) for (s, l), n in df.groupby(['system', 'cohort_layer']).size().items()},
    }
    with open(os.path.join(HERE, f'result_{reprog}_{topic}.json'), 'w', encoding='utf-8') as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    print('RESULT ' + json.dumps(res, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
