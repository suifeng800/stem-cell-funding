# -*- coding: utf-8 -*-
"""S26 前置核查(2026-07-30,用户裁定触发):07-29 全医学语料旗标在干细胞三组语料的
适用性严格核查 + 密簇驱动旗标重定。

三问:
  Q1 原旗标在 stem 三组存活几何?(筛选排除矩阵:全语料→S1/S2/S3 逐级,分体系)
  Q2 原旗标在 stem 标题上 FP 是否仍≈0?(抽验)
  Q3 S25 实见密簇被原旗标覆盖几何?未覆盖密簇=新旗标候选(登记册纪律④)

读盘纪律: s20/s19=pyarrow 写(large_string)禁 fastparquet;s0/v4=fastparquet 写可 auto。
"""
import json, re, sys, collections
from pathlib import Path

import numpy as np
import pandas as pd

WS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WS / "scripts"))
import s21_sw2 as s21  # noqa: E402

DATA = WS / "data"
OUT = WS / "output" / "reports" / "s26_flag_applicability_audit.json"

# ---------------------------------------------------------------- 旗标规则(实现级)
TAIL = re.compile(r"\b(core|facility|shared resources?)[\).:;\-]*$", re.I)
LESION_GUARD = re.compile(r"\blesion core[\).:;\-]*$", re.I)   # FP=1 唯一题守卫
FAM14 = re.compile(r"^(administrative|admin|core|biostatistics|bioinformatics|shared|"
                   r"tissue|clinical|data|animal|molecular|imaging|flow|pathology)\b", re.I)
SUBPROJ = re.compile(r"^(project|component|core|subproject|aim)\s*"
                     r"([0-9]{1,2}|[ivx]{1,4}|[a-z])\s*([-–:].*)?$", re.I)
INST6 = re.compile(r"\b(center|centre|program|programme|initiative|network|consortium|"
                   r"alliance|partnership)\.?$", re.I)
OVERALL = re.compile(r"^\s*overall\b", re.I)

def build_flags(title: pd.Series, activity: pd.Series) -> pd.DataFrame:
    t = title.fillna("").astype(str).str.strip()
    wc = t.str.split().str.len()
    f = pd.DataFrame(index=t.index)
    f["admin_core_v2"] = t.str.contains(TAIL) & ~t.str.contains(LESION_GUARD)
    f["admin_core_v1fam14"] = t.str.contains(TAIL) & t.str.contains(FAM14)
    f["subproject_generic"] = t.str.contains(SUBPROJ)
    f["institution_name6"] = (wc <= 6) & t.str.contains(INST6)
    f["overall_component"] = t.str.contains(OVERALL)
    a = activity.fillna("").astype(str).str.strip()
    f["conference"] = a.isin({"R13", "U13", "G13"})
    f["procurement"] = a.isin({"C06", "G20", "S10", "S15"})
    f["capacity"] = a.isin({"S06", "S21"})
    f["uc7"] = a.str == "UC7"
    A = ["admin_core_v2", "conference", "procurement", "capacity", "uc7"]
    B = ["subproject_generic", "institution_name6", "overall_component"]
    f["flag_union_AB"] = f[A + B].any(axis=1)
    return f

print("== 1. 载入语料 ==", flush=True)
s0 = pd.read_parquet(DATA / "s0_corpus.parquet",
                     columns=["record_id", "system", "activity", "title"])
for c in s0.columns:
    if "str" in str(s0[c].dtype):
        s0[c] = s0[c].astype(object)
s20 = pd.read_parquet(DATA / "s20_cells.parquet",
                      columns=["record_id", "system", "s1", "s2", "s3"])
for c in ["record_id", "system"]:
    if "str" in str(s20[c].dtype):
        s20[c] = s20[c].astype(object)

# 全语料旗标
F_all = build_flags(s0["title"], s0["activity"])
s0k = pd.concat([s0[["record_id", "system"]].reset_index(drop=True),
                 F_all.reset_index(drop=True)], axis=1)
m = s20.merge(s0k, on="record_id", how="left", suffixes=("", "_s0"))
assert m["system_s0"].eq(m["system"]).all()

report = {"generated": "2026-07-30", "purpose": "S26 前置:07-29 旗标 stem 适用性核查",
          "q1_applicability": {}, "q3_cluster_audit": {}, "q4_new_flag_candidates": {}}

print("== 2. Q1 适用性矩阵(全语料→S1/S2/S3,分体系) ==", flush=True)
flag_cols = ["admin_core_v2", "admin_core_v1fam14", "subproject_generic",
             "institution_name6", "overall_component", "conference",
             "procurement", "capacity", "uc7", "flag_union_AB"]
for sysname in ["NIH", "CORDIS"]:
    blk = {}
    all_sys = s0k[s0k.system == sysname]
    blk["corpus_n"] = int(len(all_sys))
    for fl in flag_cols:
        blk[fl] = {"corpus": int(all_sys[fl].sum())}
    for s in ["s1", "s2", "s3"]:
        sub = m[(m.system == sysname) & m[s]]
        blk[f"{s}_n"] = int(len(sub))
        for fl in flag_cols:
            blk[fl][s] = int(sub[fl].sum())
    report["q1_applicability"][sysname] = blk
    print(f"--- {sysname} (corpus {blk['corpus_n']:,}) ---")
    for fl in flag_cols:
        r = blk[fl]
        print(f"  {fl:>20}: 全语料 {r['corpus']:>7,} | S1 {r['s1']:>6,} S2 {r['s2']:>6,} S3 {r['s3']:>6,}")

# ---------------------------------------------------------------- 3. S25 桥重建+簇指派
print("== 3. S25 桥重建 ==", flush=True)
rm = s21.build_rowmap()
keep = rm["hit"]
s20b = rm["s20"][keep].reset_index(drop=True)
rows = rm["rows"][keep]
uniq_rows, rec2uniq = np.unique(rows, return_inverse=True)
assert len(uniq_rows) == 36_343
prog = json.load(open(WS / "cache" / "s25_prog.json", encoding="utf-8"))

# 记录级旗标(与 s20b 对齐:merge by record_id)
fb = s20b[["record_id", "system", "s1", "s2", "s3"]].merge(
    s0k.drop(columns=["system"]), on="record_id", how="left")
assert len(fb) == len(s20b)

for K in [200]:
    labels = np.array(prog["kmeans"][f"k={K}"]["labels"], dtype=np.int32)
    rec_lab = labels[rec2uniq]
    fb["cluster"] = rec_lab
    # 每簇: 记录质量(equal)、旗标并集质量、NIH/CORDIS 质量
    audit = []
    for c in range(K):
        sub = fb[fb.cluster == c]
        if not len(sub):
            continue
        w = len(sub)
        nih = int((sub.system == "NIH").sum())
        audit.append({
            "cluster": int(c), "mass": int(w), "nih": nih, "cordis": w - nih,
            "flag_share": float(sub.flag_union_AB.mean()),
            "admin_core": float(sub.admin_core_v2.mean()),
            "subproject": float(sub.subproject_generic.mean()),
            "inst6": float(sub.institution_name6.mean()),
            "conference": float(sub.conference.mean()),
        })
    ad = pd.DataFrame(audit)
    # 大簇(mass>=100)按旗标占比分桶
    big = ad[ad.mass >= 100].sort_values("flag_share", ascending=False)
    report["q3_cluster_audit"][f"k{K}"] = {
        "n_clusters": int(len(ad)),
        "big_clusters_ge100": int(len(big)),
        "flag_share_ge50": int((big.flag_share >= .5).sum()),
        "flag_share_lt10": int((big.flag_share < .1).sum()),
        "top_flagged": big.head(15).to_dict("records"),
        "top_unflagged": big.tail(15).to_dict("records"),
    }
    print(f"k={K}: 簇 {len(ad)}; 大簇(>=100 记录) {len(big)}; "
          f"旗标占比>=50% {int((big.flag_share>=.5).sum())}; <10% {int((big.flag_share<.1).sum())}")
    print("--- 旗标占比 top10 大簇 ---")
    for _, r in big.head(10).iterrows():
        print(f"  c{r.cluster:>3} mass {r.mass:>5} NIH {r.nih:>5} flag {r.flag_share:.2f} "
              f"(admin {r.admin_core:.2f}/subp {r.subproject:.2f}/inst {r.inst6:.2f})")
    print("--- 旗标占比<10% 的最大簇 top10(未覆盖密簇=新旗标候选池) ---")
    unc = big[big.flag_share < .1].sort_values("mass", ascending=False)
    for _, r in unc.head(10).iterrows():
        print(f"  c{r.cluster:>3} mass {r.mass:>5} NIH {r.nih:>5} CORDIS {int(r.mass-r.nih):>4} flag {r.flag_share:.2f}")

# 未覆盖大簇的标题样例(新旗标挖掘)
print("== 4. 未覆盖密簇标题抽样(新旗标候选) ==", flush=True)
unc_clusters = unc.head(12).cluster.tolist() if len(unc) else []
cand_mine = {}
titles_by_rec = dict(zip(s0k.record_id, s0k.title if "title" in s0k.columns else []))
# s0k 没带 title,从 s0 取
tmap = dict(zip(s0.record_id, s0.title))
for c in unc_clusters:
    sub = fb[fb.cluster == c]
    ts = [tmap.get(r, "") for r in sub.record_id.head(400)]
    cnt = collections.Counter(t.strip() for t in ts)
    cand_mine[int(c)] = {"mass": int(len(sub)), "top_titles": cnt.most_common(10)}
    print(f"--- c{c} (mass {len(sub)}) ---")
    for t, n in cnt.most_common(6):
        print(f"  {n:>4} {t[:100]}")

report["q4_new_flag_candidates"] = cand_mine

# ---------------------------------------------------------------- 5. 塌缩点(stem 三组)
print("== 5. stem 三组塌缩点 ==", flush=True)
norm = s21.norm_text
nt = pd.Series([norm(tmap.get(r, "")) for r in fb.record_id])
vc = nt.value_counts()
report["collapse_s3"] = {"top10": [(s, int(c)) for s, c in vc.iloc[:10].items()]}
print("S3 记录级同标题 top10:")
for s, c in vc.iloc[:10].items():
    print(f"  {c:>6} {s[:80]}")

OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
print(f"[写出] {OUT}")
