# -*- coding: utf-8 -*-
"""
P1-E 语料扩展(NIH 2014–2016 并入)【难度:低 | 无外部依赖】
================================================================

设计依据:STEM_CELL_FULLCHAIN_DESIGN_2026-07-22 §3.4 第 1 条——
「NIH 2014–2016 标题并入语料(风格特征同步重算增量);CORDIS 侧无需动作」。

内容
----
1. 自 analytical_dataset_v4 取新 NIH 行(row_id 大于 v3 NIH 最大值者),
   按母管道 P1 完全同构规则构建语料行(纯标题,不拼 acronym——N4 教训;
   doc_id = system:row_id)。
2. **行位兼容布局(断言)**:title_corpus_v4 的前 len(v3 语料) 行与母管道
   title_corpus 逐行一致(doc_id 序列 + title_text)——P2-E 的「虚拟拼接」
   嵌入布局依赖此断言:旧行嵌入直接用母管道 memmap,新行用本工作区增量。
3. is_text_dup 全量重算(system|norm_text 判键,keep=first;新行追加在尾,
   旧行旗标不变——断言复验,计数入报告)。
4. 风格特征增量:新行的词数/字符/词长/acronym 式;langdetect(seed=0)
   仅对**新唯一归一化文本**检出(旧行风格特征原样继承)。

产物
----
- data/title_corpus_v4.parquet   (v3 语料原序 + 新行追加)
- data/style_features_v4.parquet (v3 风格原样 + 新行特征)
- output/reports/p1e_report.json

前置:P0-E 完成(analytical_dataset_v4.parquet)。退出码:0=成功;1=失败。
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import sc_config as config  # noqa: E402

tp_p0 = config.tp_p0
norm_text = tp_p0.norm_text
atomic_write_parquet = tp_p0.atomic_write_parquet
atomic_write_json = tp_p0.atomic_write_json

from langdetect import detect, DetectorFactory  # noqa: E402

DetectorFactory.seed = 0

import re  # noqa: E402

DATASET_V4   = config.DATA_DIR / "analytical_dataset_v4.parquet"
CORPUS_V4    = config.DATA_DIR / "title_corpus_v4.parquet"
STYLE_V4     = config.DATA_DIR / "style_features_v4.parquet"
REPORT_PATH  = config.REPORT_DIR / "p1e_report.json"

V3_CORPUS = config.READONLY_INPUTS["tp_title_corpus"]
V3_STYLE  = config.READONLY_INPUTS["tp_style_features"]

CORPUS_COLS = ["doc_id", "system", "row_id", "year", "title_text", "title_raw",
               "acronym", "ic", "tier", "subclass", "cluster_id",
               "amount_annual", "currency", "is_intramural", "is_incomplete_year",
               "in_main_analysis", "is_text_dup"]

CAPS_RE = re.compile(r"^[A-Z0-9][A-Z0-9\-&']+$")


def is_acronym_style(title: str) -> bool:
    if not title:
        return False
    first = title.split()[0].rstrip(":")
    return len(first) >= 2 and bool(CAPS_RE.match(first))


def quantiles(s: pd.Series) -> dict:
    return {q: float(s.quantile(float(q))) for q in ("0.05", "0.25", "0.5", "0.75", "0.95")}


def main() -> int:
    config.ensure_dirs()
    t0 = time.time()
    if not DATASET_V4.exists():
        print("[P1-E][FATAL] 缺 P0-E 产物 analytical_dataset_v4.parquet", file=sys.stderr)
        return 1

    v4 = pd.read_parquet(DATASET_V4, engine="fastparquet")
    c3 = pd.read_parquet(V3_CORPUS, engine="fastparquet")
    s3 = pd.read_parquet(V3_STYLE, engine="fastparquet")
    n3 = len(c3)

    # ---- 新行:v4 中 doc_id 不在 v3 语料中的行(即新 NIH 2014–2016)
    v4 = v4.copy()
    v4["doc_id"] = v4["system"] + ":" + v4["row_id"].astype(str)
    new_mask = ~v4["doc_id"].isin(c3["doc_id"])
    new_ds = v4[new_mask].reset_index(drop=True)
    systems = new_ds["system"].value_counts().to_dict()
    years = sorted(int(y) for y in new_ds["year"].dropna().unique())
    if set(systems) != {"nih"} or years != [2014, 2015, 2016]:
        print(f"[P1-E][FATAL] 新行构成异常:systems={systems}, years={years}"
              "(预期仅 nih × 2014–2016)", file=sys.stderr)
        return 1

    # ---- 布局断言:v4 前 n3 行(按 v3 顺序)与 v3 语料逐行一致
    v4_head = v4[v4["doc_id"].isin(c3["doc_id"])]
    order = v4_head["doc_id"].map({d: i for i, d in enumerate(c3["doc_id"])})
    v4_head = v4_head.loc[order.sort_values().index]
    head_titles = v4_head["title"].fillna("").str.strip().to_numpy()
    ok_layout = (len(v4_head) == n3
                 and (v4_head["doc_id"].to_numpy() == c3["doc_id"].to_numpy()).all()
                 and (head_titles == c3["title_text"].to_numpy()).all())
    if not ok_layout:
        print("[P1-E][FATAL] 行位兼容断言失败:v4 旧段与 v3 语料不一致"
              "(P2-E 虚拟拼接布局不可用)", file=sys.stderr)
        return 1
    print(f"[P1-E] 布局断言通过:v3 段 {n3:,} 行逐行一致;新行 {len(new_ds):,}", flush=True)

    # ---- 新行语料构建(P1 同构)
    corpus_new = pd.DataFrame({
        "doc_id": new_ds["doc_id"],
        "system": new_ds["system"],
        "row_id": new_ds["row_id"],
        "year": new_ds["year"],
        "title_text": new_ds["title"].fillna("").str.strip(),
        "title_raw": new_ds["title"],
        "acronym": new_ds["acronym"].fillna("").str.strip(),
        "ic": new_ds["ic"],
        "tier": new_ds["tier"],
        "subclass": new_ds["subclass"],
        "cluster_id": new_ds["cluster_id"],
        "amount_annual": new_ds["amount_annual"],
        "currency": new_ds["currency"],
        "is_intramural": new_ds["is_intramural"].astype(bool),
        "is_incomplete_year": new_ds["is_incomplete_year"].astype(bool),
        "in_main_analysis": new_ds["in_main_analysis"].astype(bool),
    })
    corpus = pd.concat([c3, corpus_new], ignore_index=True)

    # is_text_dup 全量重算(旧行应不变——断言)
    tkey = corpus["system"] + "|" + corpus["title_text"].map(norm_text)
    dup_new_flags = tkey.duplicated(keep="first")
    old_flips = int((dup_new_flags.to_numpy()[:n3] != c3["is_text_dup"].to_numpy()).sum())
    corpus["is_text_dup"] = dup_new_flags
    corpus["_tkey"] = tkey

    # ---- 风格特征:旧行原样继承,新行计算(langdetect 仅新唯一文本)
    words = corpus_new["title_text"].str.split()
    style_new = pd.DataFrame({
        "doc_id": corpus_new["doc_id"],
        "n_words": words.map(len),
        "n_chars": corpus_new["title_text"].str.len(),
        "mean_word_len": corpus_new["title_text"].map(
            lambda t: (sum(len(w) for w in t.split()) / max(1, len(t.split())))),
        "is_acronym_style": corpus_new["title_text"].map(is_acronym_style),
        "has_acronym_field": False,
    })
    tkey_new = corpus_new["system"] + "|" + corpus_new["title_text"].map(norm_text)
    uniq_new = corpus_new.assign(_tkey=tkey_new.to_numpy()) \
        .drop_duplicates("_tkey")[["_tkey", "title_text"]]
    lang_map = {}
    for k, t in zip(uniq_new["_tkey"], uniq_new["title_text"]):
        if len(t.strip()) < 3:
            lang_map[k] = "unk"
            continue
        try:
            lang_map[k] = detect(t)
        except Exception:
            lang_map[k] = "unk"
    style_new["lang"] = tkey_new.map(lang_map).to_numpy()
    style = pd.concat([s3, style_new], ignore_index=True)

    atomic_write_parquet(corpus[CORPUS_COLS], CORPUS_V4)
    atomic_write_parquet(style, STYLE_V4)

    # ---- 报告
    m_new = corpus_new.merge(style_new, on="doc_id", validate="1:1")
    old_dup_rate = float(c3["is_text_dup"].mean())
    new_unique_texts = int(uniq_new.shape[0])
    # 供 P2-E 规划:判键与母管道 P2 同构(norm_text,无体系前缀)——
    # 新行唯一文本中未出现在 v3 唯一文本空间者即 P2-E 实际嵌入量
    v3_tkeys = set(c3["title_text"].fillna("").map(norm_text).unique())
    new_text_keys = uniq_new["title_text"].map(norm_text)
    new_only_texts = int((~new_text_keys.isin(v3_tkeys)).sum())
    report = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "elapsed_min": round((time.time() - t0) / 60, 1),
        "design_ref": "STEM_CELL_FULLCHAIN_DESIGN_2026-07-22 §3.4 (P1-E)",
        "layout": {
            "v3_rows": n3, "new_rows": int(len(corpus_new)),
            "total_rows": int(len(corpus)),
            "head_assertion_pass": True,
            "is_text_dup_old_row_flips": old_flips,
            "note": "新行追加在尾,旧行 is_text_dup 不变(keep=first 语义);"
                    "P2-E 嵌入虚拟拼接:行 [0, v3_rows) 用母管道 memmap,"
                    "行 [v3_rows, total) 用本工作区 emb_ext_* 增量",
        },
        "new_docs": {
            "docs": int(len(m_new)),
            "by_year": {int(k): int(v) for k, v
                        in m_new.groupby("year").size().items()},
            "title_missing": int((m_new["title_text"].str.len() == 0).sum()),
            "n_words_quantiles": quantiles(m_new["n_words"]),
            "n_chars_quantiles": quantiles(m_new["n_chars"]),
            "is_acronym_style_rate": float(m_new["is_acronym_style"].mean()),
            "non_english_rate": float((m_new["lang"] != "en").mean()),
            "lang_top5": {k: int(v) for k, v
                          in m_new["lang"].value_counts().head(5).items()},
            "is_text_dup_rows": int(m_new["doc_id"].map(
                dict(zip(corpus["doc_id"], corpus["is_text_dup"]))).sum()),
            "is_text_dup_rate": float(m_new["doc_id"].map(
                dict(zip(corpus["doc_id"], corpus["is_text_dup"]))).mean()),
        },
        "corpus_dup_rate": {"v3_corpus": old_dup_rate,
                            "v4_total": float(corpus["is_text_dup"].mean())},
        "p2e_planning": {
            "new_unique_norm_texts": new_unique_texts,
            "new_only_texts_not_in_v3": new_only_texts,
            "note": "P2-E 实际嵌入量 = new_only_texts_not_in_v3"
                    "(与 v3 唯一文本空间求差后)——设计 §3.4 估 60–80K",
        },
        "notes": [
            "langdetect seed=0;仅新唯一文本检出,旧行风格特征原样继承",
            "CORDIS 侧无动作(2014–2027 已在库,设计 §3.4)",
            "非英语率作协变量不作结论(母管道 N6:短医学标题检出双向不稳)",
        ],
    }
    atomic_write_json(report, REPORT_PATH)
    print(f"[P1-E] 语料 v4 {len(corpus):,} 行(新增 {len(corpus_new):,});"
          f"旧行旗标翻转 {old_flips};新唯一文本 {new_unique_texts:,},"
          f"其中 v3 未见 {new_only_texts:,}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
