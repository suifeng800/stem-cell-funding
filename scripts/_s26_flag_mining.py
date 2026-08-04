# -*- coding: utf-8 -*-
"""S26 mining 探针(2026-07-30):21→22 旗标推导链全量落盘。

拓扑(用户裁定,2026-07-30):与 _s26_flag_audit.py **兄弟非父子**——
本脚本不消费 s26_flag_applicability_audit.json 作输入;代之以**交叉验证门**:
独立复算的塌缩 top3 与原规则 ≥50% 簇集合,断言 == audit.json 对应值。
规则单源:scripts/s26_genre_flags.build_flags(import,禁重写)。

输入:s0_corpus + s20_cells + s25_prog.json(冻结 k=200 标签)+ s21 桥
(import 复算)+ s26_genre_flags.parquet(计数交叉核对)。
目标簇来源声明:c191/c150/c22(S25 top_themes 签署体裁簇)、c169/c121
(塌缩题定位:developmental funds→c169,pilot projects program→c121)、
c135/c101/c179(S25 top_themes)、c48/c104(校准后新浮出)。

产物:output/reports/s26_flag_mining_report.json
  ①16 新规则 S3 计数+FP 抽验记录(抽样样题入报告,random_state 固定)
  ②原规则(union_0729)簇覆盖独立重算(对照臂)
  ③22 并集四级计数(全语料/S1/S2/S3 × 体系,与 parquet 交叉一致)
  ④终态簇覆盖(原规则 12 vs 校准 ≥50% 簇集)+体裁簇逐簇表
  ⑤盲区登记(c169 裸题组件)+塌缩 top10
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

WS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WS / "scripts"))
import s21_sw2 as s21  # noqa: E402
import s26_genre_flags as gf  # noqa: E402  规则单源

AUDIT_JSON = WS / "output" / "reports" / "s26_flag_applicability_audit.json"
OUT = WS / "output" / "reports" / "s26_flag_mining_report.json"

NEW_FLAGS = ["subproject_hyphen_ext", "program_prefix", "institute6_ext",
             "center_named_long", "center_mid_anchor", "network_long", "mech_suffix",
             "support_grant", "training_grant", "developmental_funds",
             "research_program_prefix", "spore_formula", "workshops_end",
             "study_group_end", "shared_resource_start", "progress_report_prefix"]
GENRE_CLUSTERS = {191: "S25 top_themes 签署(center 簇)", 150: "S25 top_themes(program 簇)",
                  22: "S25 top_themes(core/network 簇)", 121: "塌缩题定位(pilot projects program)",
                  135: "S25 top_themes(Core B/D 簇)", 101: "S25 top_themes(Core-010 簇)",
                  179: "S25 top_themes(Shared Resource 簇)", 169: "塌缩题定位(developmental funds)",
                  48: "校准后新浮出(core facility+training)", 104: "校准后新浮出(program/trials)"}

print("== 1. 载入+规则构建(单源 import) ==", flush=True)
s0 = pd.read_parquet(WS / "data" / "s0_corpus.parquet",
                     columns=["record_id", "system", "activity", "title"])
for c in s0.columns:
    if "str" in str(s0[c].dtype):
        s0[c] = s0[c].astype(object)
s20 = pd.read_parquet(WS / "data" / "s20_cells.parquet",
                      columns=["record_id", "system", "s1", "s2", "s3"])
for c in ["record_id", "system"]:
    if "str" in str(s20[c].dtype):
        s20[c] = s20[c].astype(object)
m = s20.merge(s0, on="record_id", how="left", suffixes=("", "_s0"))
F = gf.build_flags(m["title"], m["activity"])
nih = (m.system == "NIH").to_numpy()

rpt = {"generated": "2026-07-30", "topology": "audit/mining 兄弟;不消费 audit.json 作输入",
       "rule_source": "scripts/s26_genre_flags.build_flags(import 单源)",
       "genre_cluster_provenance": {str(k): v for k, v in GENRE_CLUSTERS.items()}}

print("== 2. 新规则计数+FP 抽验 ==", flush=True)
sec1 = {}
for fl in NEW_FLAGS:
    mask = F[fl].to_numpy()
    sub_n = int(mask[nih].sum())
    sub_c = int(mask[~nih].sum())
    hits = m.loc[nih & mask, "title"]
    samp = hits.sample(min(8, len(hits)), random_state=42).tolist() if len(hits) else []
    sec1[fl] = {"s3_nih": sub_n, "s3_cordis": sub_c, "fp_probe_titles": samp}
    print(f"  {fl:>26}: NIH {sub_n:>5} CORDIS {sub_c:>3}")
rpt["s1_new_flag_counts_fp"] = sec1

print("== 3. 并集四级计数(与 parquet 交叉) ==", flush=True)
u_stem = F["flag_union_stem"].to_numpy()
u_0729 = F["flag_union_0729"].to_numpy()
S = {"corpus": np.ones(len(m), bool)}
for s in ["s1", "s2", "s3"]:
    S[s] = m[s].to_numpy()
unions = {}
for uname, u in [("flag_union_stem", u_stem), ("flag_union_0729", u_0729)]:
    unions[uname] = {s: {"NIH": int(u[nih & S[s]].sum()),
                         "CORDIS": int(u[~nih & S[s]].sum())} for s in S}
rpt["s3_union_counts"] = unions
print(f"  stem 并集 S3: NIH {unions['flag_union_stem']['s3']['NIH']:,} "
      f"CORDIS {unions['flag_union_stem']['s3']['CORDIS']}")
print(f"  0729 并集 S3: NIH {unions['flag_union_0729']['s3']['NIH']:,} "
      f"CORDIS {unions['flag_union_0729']['s3']['CORDIS']}")
# parquet 交叉核对
pq = pd.read_parquet(WS / "data" / "s26_genre_flags.parquet",
                     columns=["record_id", "flag_union_stem"])
pq = s20[["record_id"]].merge(pq, on="record_id", how="left")
cross_pq = int(pq.loc[(m.system == "NIH").to_numpy() & m.s3.to_numpy(),
                     "flag_union_stem"].sum())
rpt["s3_union_counts"]["parquet_crosscheck"] = {
    "s3_nih_from_parquet": cross_pq,
    "equal": cross_pq == unions["flag_union_stem"]["s3"]["NIH"]}

print("== 4. 簇覆盖(原规则 vs 校准,独立重算) ==", flush=True)
rm = s21.build_rowmap()
keep = rm["hit"]
s20b = rm["s20"][keep].reset_index(drop=True)
rows = rm["rows"][keep]
uniq_rows, rec2uniq = np.unique(rows, return_inverse=True)
assert len(uniq_rows) == 36_343
prog = json.load(open(WS / "cache" / "s25_prog.json", encoding="utf-8"))
labels = np.array(prog["kmeans"]["k=200"]["labels"], dtype=np.int32)
rec_lab = labels[rec2uniq]
u_stem_map = dict(zip(m.record_id.to_numpy(), u_stem))
u_0729_map = dict(zip(m.record_id.to_numpy(), u_0729))
uu_s = s20b.record_id.map(u_stem_map).fillna(False).astype(bool).to_numpy()
uu_o = s20b.record_id.map(u_0729_map).fillna(False).astype(bool).to_numpy()

cov = []
for c in range(200):
    mk = rec_lab == c
    if mk.sum() >= 100:
        cov.append({"cluster": c, "mass": int(mk.sum()),
                    "share_0729": float(uu_o[mk].mean()),
                    "share_stem": float(uu_s[mk].mean())})
covdf = pd.DataFrame(cov)
ge50_old = sorted(covdf.loc[covdf.share_0729 >= .5, "cluster"].tolist())
ge50_new = sorted(covdf.loc[covdf.share_stem >= .5, "cluster"].tolist())
rpt["s4_cluster_coverage"] = {
    "big_clusters": int(len(covdf)),
    "ge50_union_0729": ge50_old, "ge50_union_stem": ge50_new,
    "genre_cluster_table": covdf[covdf.cluster.isin(GENRE_CLUSTERS)]
    .sort_values("cluster").to_dict("records"),
    "full_table": covdf.sort_values("share_stem", ascending=False).to_dict("records"),
}
print(f"  ≥50% 簇: 原规则 {len(ge50_old)} {ge50_old}")
print(f"           校准   {len(ge50_new)} {ge50_new}")
for r in rpt["s4_cluster_coverage"]["genre_cluster_table"]:
    print(f"  c{r['cluster']:>3} mass {r['mass']:>4}: 0729 {r['share_0729']:.2f} → stem {r['share_stem']:.2f}")

print("== 5. 盲区+塌缩 ==", flush=True)
norm = s21.norm_text
c4 = pd.read_parquet(WS / "data" / "title_corpus_v4.parquet", columns=["title_text"])
titles = c4["title_text"].fillna("").to_numpy()
rec_titles = titles[rows]
nt = pd.Series([norm(x) for x in rec_titles])
vc = nt.value_counts()
collapse_top10 = [(s, int(c)) for s, c in vc.iloc[:10].items()]
# c169 残余画像(裸题组件盲区)
mk169 = (rec_lab == 169) & (~uu_s)
resid169 = pd.Series([norm(x) for x in rec_titles[mk169]]).value_counts()
rpt["s5_blindspot_collapse"] = {
    "collapse_s3_top10": collapse_top10,
    "blindspot_c169_residual": {
        "n": int(mk169.sum()),
        "note": "裸题组件(P01 子项目无前缀题,机械不可与研究题区分)——归 short_title C 类披露,不追",
        "top_titles": [(s, int(c)) for s, c in resid169.iloc[:10].items()]},
}
print(f"  塌缩 top3: {collapse_top10[:3]}")
print(f"  c169 残余 {int(mk169.sum())} 裸题盲区登记")

# c48/c104 画像
for c in [48, 104]:
    mk = rec_lab == c
    tops = pd.Series([norm(x) for x in rec_titles[mk]]).value_counts()
    rpt["s5_blindspot_collapse"][f"c{c}_profile"] = {
        "mass": int(mk.sum()),
        "top_titles": [(s, int(n)) for s, n in tops.iloc[:10].items()]}

print("== 6. 交叉验证门(vs audit.json,独立复现) ==", flush=True)
audit = json.loads(AUDIT_JSON.read_text(encoding="utf-8"))
audit_collapse = audit["collapse_s3"]["top10"][:3]
audit_ge50 = sorted(x["cluster"] for x in audit["q3_cluster_audit"]["k200"]["top_flagged"]
                    if x["flag_share"] >= 0.5)
# 口径纪律:交叉验证必须复算 **audit 脚本的并集定义**(flag_union_AB =
# admin_core_v2|conference|procurement|capacity|uc7|subproject_generic|
# institution_name6|overall_component),与第三臂 union_0729(fam14 忠实重建)
# 是两个不同口径——本脚本两算并分别呈报(2026-07-30 门 FAIL 实证教训:
# 跨口径比较=同口径失配第五次同类)。
AUDIT_UNION = ["admin_core_v2", "conference", "procurement", "capacity", "uc7",
               "subproject_generic", "institution_name6", "overall_component"]
u_auditdef = F[AUDIT_UNION].any(axis=1).to_numpy()
uu_a = s20b.record_id.map(dict(zip(m.record_id.to_numpy(), u_auditdef))
                          ).fillna(False).astype(bool).to_numpy()
ge50_auditdef = sorted(c for c in range(200)
                       if (rec_lab == c).sum() >= 100 and uu_a[rec_lab == c].mean() >= .5)
x_collapse = collapse_top10[:3] == [tuple(x) for x in audit_collapse]
x_ge50 = ge50_auditdef == audit_ge50
rpt["cross_validation_gate"] = {
    "audit_union_definition": AUDIT_UNION,
    "collapse_top3_mine": collapse_top10[:3],
    "collapse_top3_audit": audit_collapse,
    "collapse_equal": x_collapse,
    "ge50_auditdef_mine": ge50_auditdef, "ge50_auditdef_audit": audit_ge50,
    "ge50_equal": x_ge50,
    "pass": x_collapse and x_ge50,
    "note": "mining 独立复算 vs audit 冻结值;断言相等=兄弟拓扑下独立复现,非链式消费。"
            "union_0729(fam14 忠实重建第三臂)与 audit 并集(v2 尾锚 admin)系两口径,"
            "分别呈报不混读",
}
print(f"  塌缩 top3 一致={x_collapse};audit 口径 ≥50% 簇集一致={x_ge50} {ge50_auditdef}")

all_pass = rpt["cross_validation_gate"]["pass"] and rpt["s3_union_counts"]["parquet_crosscheck"]["equal"]
rpt["all_pass"] = bool(all_pass)
OUT.write_text(json.dumps(rpt, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
print(f"[写出] {OUT}  all_pass={all_pass}", flush=True)
sys.exit(0 if all_pass else 5)
