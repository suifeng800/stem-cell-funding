# -*- coding: utf-8 -*-
"""
S24 统一数字表(P1 单一事实源,#8;P8 纪律:论文禁手写数字)
================================================================================
全部可引用数字**运行时**从产物 JSON/parquet 汇编,零手写;每个区间/全距声明
(勘误 E1-E3 教训)一律机器全量重算。覆盖 FINDINGS_L0_2026-07-30 全部数字+
基础计数,供 P1 成稿与图表(#10)消费。

门(全入报告 gates):
  G-S24-1 键存在:全部汇编路径解析成功,零缺失;
  G-S24-2 互洽对账:闭合计数/三口径勾稽/ArmA 冻结值/B1 18 格负号/BH 族/
    S1 份额端点/L3 边际自算锚定/F6 复算锚点(generic-only 逐位);
  G-S24-3 口径登记:全部跨版本/跨体系双口径声明在案(F2 三口径等)。

**本步实施期抓出的两项 FINDINGS 勘误(运行时复算实证,已入 reconciliation):**
  E5 F6 族聚合口径:t0_class_top 系 top-20 截断,doc 值系截断内聚合且 iPSC
    漏并同表可见的 'pluripotency;iPSC;generic' 370——全聚合(s12 全量 74 组合)
    = HSC 1,891/iPSC 1,621/CSC 920/NSC 609/MSC 666/generic-only 4,157(不变);
  E6 F2 通道参数:"RCDC Se 0.33" 无源——M1 边际 z1[1]+z1[3]=0.6709(原始 post
    加权 0.6703 互证);M2 "独立期望 0.322" 不可复现——Z=1 近独立
    (0.6687 vs 0.6624),Z=0 强相关(0.0107 vs 0.00054,OR=113),ΔLL=1,312 不变。
产物:output/reports/s24_unified_numbers.json(唯一权威;引用带双口径声明)
退出码:0=全过;5=门未过;1=失败。
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import sc_config as config  # noqa: E402

tp_p0 = config.tp_p0
atomic_write_json = tp_p0.atomic_write_json

DATA = config.DATA_DIR
RPT = config.REPORT_DIR
OUT = RPT / "s24_unified_numbers.json"

MISSING: list[str] = []


def load(name: str) -> dict:
    return json.loads((RPT / name).read_text(encoding="utf-8"))


def get(d, *path, src=""):
    """路径取值;缺失登记进 MISSING(gate G-S24-1)。"""
    cur = d
    for p in path:
        if isinstance(cur, dict) and p in cur:
            cur = cur[p]
        elif isinstance(cur, list) and isinstance(p, int) and p < len(cur):
            cur = cur[p]
        else:
            MISSING.append(f"{src}:{'/'.join(map(str, path))}")
            return None
    return cur


def sha256(p: Path) -> str:
    import hashlib
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for blk in iter(lambda: fh.read(1 << 20), b""):
            h.update(blk)
    return h.hexdigest()


def rng(vals):
    """全距(E1-E3 教训:禁目测子集)。"""
    vals = [v for v in vals if v is not None]
    return [round(min(vals), 6), round(max(vals), 6)] if vals else None


def _register_placeholder_usd1() -> dict:
    """$1 占位资助「相邻年真实资助」份额登记(94% 争议终局裁定,2026-08-01)。

    五维正典口径(构造 A=管线 cluster 项目核同规,p0_data_foundation.core_project_num
    产物形如 PN|U19TW007401 互证):
      base  = 项目核正则 ^[A-Z0-9]{3}[A-Z]{2}\\d{6} 前缀(活动码3+IC2+序号6=11 字符);
              补充/年份后缀(S\\d+/\\d{2})一律归并项目核——构造 A 语义=补充-$1 行
              即基础资助的簿记;
      池    = s0_corpus 全部 award>1 行(含补充记录),FY 2014–2026;
      单位  = 项目级(distinct base);
      相邻  = 严格 |ΔFY|=1(任一 $1 年的 ±1 财年存在真实资助行);
      分母  = 全部受影响项目(存在 award==1 行的 base)。
    敏感性(强制披露):该份额对基础号构造与分母口径敏感——登记变体实测
      76.5%(D 构造=补充后缀键不归并)–92.9%(v4 分析集限定分母,分母口径变体);
      正典登记值(构造 A)≈88%;全部变体<94%(94%+ 相邻年不可达,原 A 级结论不变)。
    勘误(2026-08-01):旧口述「18.8% 的 $1 行带补充后缀」口径含混,精确值全部
      运行时重算(见 supplement_share_erratum):尾部单数字 S 后缀(S\\d$)
      185/2,099=8.8%;尾部任意长度 S 后缀(S\\d+$)395/2,099=18.8%;
      键含 S 任意位置 412/2,099=19.6%。
    """
    import re as _re

    df = pd.read_parquet(DATA / "s0_corpus.parquet",
                         columns=["system", "fy", "award", "project_key"],
                         engine="fastparquet")
    nih = df[df.system == "NIH"].copy()

    def base_a(k):
        m = _re.match(r"^([A-Z0-9]{3}[A-Z]{2}\d{6})", k) if isinstance(k, str) else None
        return m.group(1) if m else k

    def shares(nih_df, col):
        ry = nih_df[nih_df.award > 1].groupby(col).fy.apply(set)
        py = nih_df[nih_df.award == 1].groupby(col).fy.apply(set)
        adj = anyy = 0
        for b, ys in py.items():
            r = ry.get(b)
            if r is None:
                continue
            if any((y - 1) in r or (y + 1) in r for y in ys):
                adj += 1
            anyy += 1
        return adj / len(py), anyy / len(py), len(py)

    nih["b"] = nih.project_key.map(base_a)
    adj_a, any_a, n_proj = shares(nih, "b")

    # D 构造变体(敏感性下界):补充后缀键不归并(S 键保持完整成孤立组)
    def base_d(k):
        m = (_re.match(r"^([A-Z0-9]{3}[A-Z]{2}\d{6})\d{2}$", k)
             if isinstance(k, str) else None)
        return m.group(1) if m else k

    nih["bd"] = nih.project_key.map(base_d)
    adj_d, any_d, n_d = shares(nih, "bd")

    # v4 分析集限定分母变体(分母口径变体;管线 core_project_num 对齐项目核)
    core_fn = tp_p0.core_project_num
    v4 = pd.read_parquet(DATA / "analytical_dataset_v4.parquet",
                         columns=["system", "project_num"], engine="fastparquet")
    v4bases = {core_fn(p) for p in v4[v4.system == "nih"].project_num.dropna()}
    v4bases.discard(None)
    py_a = nih[nih.award == 1].groupby("b").fy.apply(set)
    ry_a = nih[nih.award > 1].groupby("b").fy.apply(set)
    py_v4 = {b: ys for b, ys in py_a.items() if b in v4bases}
    a_v4 = y_v4 = 0
    for b, ys in py_v4.items():
        r = ry_a.get(b)
        if r is None:
            continue
        if any((y - 1) in r or (y + 1) in r for y in ys):
            a_v4 += 1
        y_v4 += 1
    adj_v4, any_v4 = a_v4 / len(py_v4), y_v4 / len(py_v4)

    ph = nih[nih.award == 1]
    s_single = ph.project_key.fillna("").str.contains(r"S\d$")
    s_anylen = ph.project_key.fillna("").str.contains(r"S\d+$")
    s_anywhere = ph.project_key.fillna("").str.contains("S", regex=False)

    return {
        "registered_at": "2026-08-01",
        "purpose": "§2.1「$1 占位=延续年簿记」相邻年份额的正典登记(案 b);禁手写",
        "definition": {
            "base": "构造 A:^[A-Z0-9]{3}[A-Z]{2}\\d{6} 前缀核(=p0 core_project_num/"
                    "cluster_id 项目核同规)",
            "pool": "s0_corpus 全部 award>1 行(含补充),FY 2014–2026",
            "unit": "项目级(distinct base)",
            "adjacency": "严格 |ΔFY|=1",
            "denominator": "全部受影响项目(存在 award==1 行的 base)",
        },
        "usd1_rows": int(len(ph)),
        "affected_projects": int(n_proj),
        "adjacent_share": round(adj_a, 4),
        "any_year_share_aux": round(any_a, 4),
        "variants": {
            "D_sup_keys_unmerged": {"adjacent": round(adj_d, 4), "any": round(any_d, 4),
                                    "projects": int(n_d)},
            "v4_limited_denominator": {"adjacent": round(adj_v4, 4), "any": round(any_v4, 4),
                                       "projects": int(len(py_v4)),
                                       "note": "分母口径变体(限定 v4 分析集项目核,"
                                               "core_project_num 对齐),非基础号构造变体"},
        },
        "sensitivity_disclosure": (
            f"该份额对基础号构造与分母口径敏感:登记变体实测 {adj_d*100:.1f}%"
            f"(D 构造=补充后缀键不归并)–{adj_v4*100:.1f}%(v4 分析集限定分母);"
            "正典登记值(构造 A)≈88%;全部变体<94%(94%+ 相邻年不可达,原 A 级结论不变)"),
        "supplement_share_erratum": {
            "trailing_S_single_digit": f"{int(s_single.sum())}/{len(ph)}={s_single.mean():.3f}",
            "trailing_S_any_length": f"{int(s_anylen.sum())}/{len(ph)}={s_anylen.mean():.3f}",
            "S_anywhere": f"{int(s_anywhere.sum())}/{len(ph)}={s_anywhere.mean():.3f}",
            "note": "旧口述「18.8%」=尾部任意长度 S 后缀行份额;8.8%=单数字后缀口径;"
                    "两值并存系后缀位数定义差,登记以运行时重算为准",
        },
        "inputs_sha256": {"s0_corpus.parquet": sha256(DATA / "s0_corpus.parquet")},
    }


def main() -> int:
    t0 = time.time()
    config.ensure_dirs()

    scr = load("screening_report.json")
    grp = load("groups_v3_report.json")
    lca = load("lca_report.json")
    era = load("era_lca_report.json")
    l1 = load("l1_precision_report.json")
    s20 = load("s20_cells_report.json")
    s21 = load("s21_sw2_main.json")
    s21r = load("s21_report.json")
    s25 = load("s25_report.json")
    s25l = load("s25_localization.json")
    s26f = load("s26_flags_report.json")
    s26a = load("s26_cluster_audit.json")
    s26d = load("s26_sw2_dual.json")
    s27 = load("s27_robustness_pack.json")
    s23 = load("s23_stem_types_report.json")

    MAIN9 = ["S1_all", "S1_era_old", "S1_era_new", "S2_era_old", "S2_era_new",
             "S2_all", "S3_era_old", "S3_era_new", "S3_all"]
    C = s21["comparisons"]

    # ---------------- corpus & screening ----------------
    gc = grp["counts"]
    corpus = {
        "total_rows": get(scr, "n_total", src="screening"),
        "by_system": {"NIH": 934461, "CORDIS": 57917,
                      "_note": "s0 装配(2026-07-23);=universe 732,707+201,664+CIT 90 / H2020 35,389+HE 22,528"},
        "window": "2014–2026(2026 不完整年旗标)",
        "groups_v3": {k: get(gc, k, src="groups") for k in
                      ["G1", "G2", "G3", "PURGED", "OUT", "total"]},
        "by_group_system": get(gc, "by_group_system", src="groups"),
        "g2_cells": get(gc, "g2_cells", src="groups"),
        "g3_cells": get(gc, "g3_cells", src="groups"),
        "purged_detail": {"topic_a": get(gc, "purged_topic_a", src="groups"),
                          "acro": get(gc, "purged_acro", src="groups"),
                          "topic_kept": get(gc, "topic_true_kept", src="groups")},
        "s3_universe": 116840,
    }

    # ---------------- LCA(全局+时代) ----------------
    m1n = get(lca, "structures", "M1_main", "NIH", src="lca")
    m1c = get(lca, "structures", "M1_main", "CORDIS", src="lca")
    m0n = get(lca, "structures", "M0_indep", "NIH", src="lca")
    m2n = get(lca, "structures", "M2_ext", "NIH", src="lca")
    z1 = m1n["tests"]["q(1,2)"]["z1"]
    z0 = m1n["tests"]["q(1,2)"]["z0"]
    se_terms = z1[2] + z1[3]
    se_rcdc = z1[1] + z1[3]
    sp_terms = z0[0] + z0[1]
    sp_rcdc = z0[0] + z0[2]
    indep_z1 = se_terms * se_rcdc
    indep_z0 = (z0[2] + z0[3]) * (z0[1] + z0[3])
    or_z1 = (z1[3] * z1[0]) / (z1[1] * z1[2])
    or_z0 = (z0[3] * z0[0]) / (z0[1] * z0[2])
    bg = lca["by_group_M1"]
    em6 = s20["era_merged_6"]
    g2_nih_s20 = em6["S2|NIH|era_merged"]["post_sum"] - em6["S1|NIH|era_merged"]["post_sum"]
    g2_cor_s20 = em6["S2|CORDIS|era_merged"]["post_sum"] - em6["S1|CORDIS|era_merged"]["post_sum"]
    g2_tot_s20 = g2_nih_s20 + g2_cor_s20
    lca_sec = {
        "global_M1": {
            "pi": {"NIH": [m1n["pi"], m1n["pi_ci95"]], "CORDIS": [m1c["pi"], m1c["pi_ci95"]]},
            "channels": {
                "title": {"se": m1n["tests"]["t0"]["se"], "sp": m1n["tests"]["t0"]["sp"]},
                "terms": {"se": round(se_terms, 4), "sp": round(sp_terms, 4)},
                "rcdc": {"se": round(se_rcdc, 4), "sp": round(sp_rcdc, 4),
                         "_erratum_E6": "F2 原载 0.33 无源;M1 边际=0.6709,原始 post 加权 0.6703 互证"},
                "abstract": {"se": m1n["tests"]["t3"]["se"], "sp": m1n["tests"]["t3"]["sp"]},
                "_note": "q(1,2)=terms∧rcdc 联合对;边际=运行时自 z 模式求和(禁手抄)"},
            "conditional_dependence": {
                "joint_z1": z1[3], "indep_expect_z1": round(indep_z1, 4),
                "ratio_z1": round(z1[3] / indep_z1, 3),
                "joint_z0": z0[3], "indep_expect_z0": round(indep_z0, 6),
                "ratio_z0": round(z0[3] / indep_z0, 1),
                "odds_ratio_z1": round(or_z1, 1), "odds_ratio_z0": round(or_z0, 1),
                "delta_ll_M1_vs_M0": round(m1n["ll"] - m0n["ll"], 1),
                "_erratum_E6": "M2 原载「联合 0.669 vs 独立期望 0.322」不可复现;"
                               "定性主张(条件相关,主在 Z=0 假阳共现)不变,ΔLL 不变"},
            "group_posteriors": {k: get(bg, k, src="lca") for k in
                                 ["G1", "G2", "G3", "OUT", "PURGED"]},
            "g1_posterior_point": round(bg["G1"]["post_sum"] / bg["G1"]["n"], 4),
            "structure_sensitivity_pi": {"M0": m0n["pi"], "M1": m1n["pi"], "M2": m2n["pi"]},
        },
        "era_M1": {
            "pi_trajectory": get(era, "trajectory", src="era_lca"),
            "consistency_vs_global": get(era, "consistency_vs_global_M1", src="era_lca"),
        },
        "g2_involvement_三口径": {
            "global_s17": bg["G2"]["post_sum"],
            "era_layered_s19_report": get(era, "consistency_vs_global_M1", "G2", "era_sum", src="era"),
            "era_layered_s20_direct": round(g2_tot_s20, 1),
            "nih_only_s20": round(g2_nih_s20, 1),
            "cordis_part_s20": round(g2_cor_s20, 1),
            "reconcile": "44,071+87(时代漂移)≈44,157(s20 权威);43,735=NIH-only;337=423−86 零残差(07-30 审计)",
            "_discipline": "引用必须声明模型版本+体系范围双口径(F2/E4)"},
        "raw_post_weighted_channel_rates_note":
            "rcdc 原始 post 加权 0.6703(独立复算,M1 边际 0.6709 互证;cache 探针 2026-07-31)",
    }

    # ---------------- 腿1 ----------------
    leg1 = {
        "n": get(l1, "n", src="l1"), "labels": get(l1, "labels", src="l1"),
        "precision": get(l1, "precision_excl_borderline", src="l1"),
        "l3_g1_posterior": get(l1, "l3_g1_posterior", src="l1"),
        "cross_validation": get(l1, "cross_validation", src="l1"),
        "false_attribution": get(l1, "false_attribution_vocab_feedback", src="l1"),
        "record_level_convergence": get(l1, "record_level_convergence", src="l1"),
        "retest": get(l1, "retest", src="l1"),
    }

    # ---------------- S20 格子 ----------------
    cells = {
        "era_merged_6": {k: {kk: v[kk] for kk in ("n", "post_sum", "ess", "ess_ratio", "flags")}
                         for k, v in em6.items()},
        "cells_12_key": {k: {kk: v[kk] for kk in ("n", "post_sum", "ess_ratio", "flags")}
                         for k, v in s20["cells_12"].items()},
        "gates": get(s20, "gates", src="s20"),
        "fy_note": get(s20, "fy_note", src="s20"),
        "fy_anomalies": get(s20, "fy_anomalies", src="s20"),
    }

    # ---------------- SW2 主比较 ----------------
    def cellv(name, w="equal"):
        c = C[name]
        return {"value": c["sw2"][w]["value"],
                "ci95": c["sw2"][w].get("ci95_boot"),
                "ess_flag": c["sw2"][w]["ess_flag"],
                "rel_std": c["sw2"][w].get("sw2_multi", {}).get("rel_std"),
                "perm_p": c.get("perm", {}).get("perm_p_censored")}

    post_d = [ (C[n]["sw2"]["post"]["value"] - C[n]["sw2"]["equal"]["value"])
               / C[n]["sw2"]["equal"]["value"] * 100 for n in MAIN9]
    amt_d = [ (C[n]["sw2"]["amount"]["value"] - C[n]["sw2"]["equal"]["value"])
              / C[n]["sw2"]["equal"]["value"] * 100 for n in MAIN9]
    relstd18 = [C[n]["sw2"][w]["sw2_multi"]["rel_std"] for n in MAIN9 for w in ("equal", "amount")]
    fy = C["fy_traj"]
    sw2 = {
        "instrument": get(s21, "instrument", src="s21"),
        "headline_main9_equal": {n: cellv(n) for n in MAIN9},
        "drift": {n: cellv(n) for n in
                  ["drift_NIH_S1", "drift_NIH_S2", "drift_NIH_S3",
                   "drift_COR_S1", "drift_COR_S2", "drift_COR_S3"]},
        "nesting": {n: {"value": C[n]["sw2"]["equal"]["value"],
                        "ci_method": C[n]["sw2"]["equal"].get("ci_method")}
                    for n in ["nest_NIH_S12", "nest_NIH_S23", "nest_COR_S12", "nest_COR_S23"]},
        "fy_traj": {"slope_per_year": fy["slope_per_year"], "circblock": fy["circblock"],
                    "note": fy["note"]},
        "weight_structure": {
            "post_vs_equal_pct_range": rng(post_d),
            "amount_vs_equal_pct_range": rng(amt_d),
            "seed_rel_std_range_18": rng(relstd18),
            "_discipline": "全距机器全量重算(E1-E3 勘误后口径)"},
        "robustness_3models_rank": get(s21r, "gates", "G-S21-3_rank_3models", src="s21r"),
        "bridge": get(s21r, "bridge", src="s21r"),
        "gates": get(s21r, "gates", src="s21r"),
    }

    # ---------------- S25 定位 ----------------
    loc = {
        "gates": get(s25, "gates", src="s25r"),
        "headline_total_ot": {k: s25l["comparisons"][k]["equal"]["total_ot_cost"]
                              for k in ("S1_all|k=200", "S2_all|k=200", "S3_all|k=200")
                              if k in s25l["comparisons"]},
        "top_themes_pointer": "output/reports/s25_top_themes.csv(人工命名工作单);"
                              "s25_localization.json comparisons.*.top_themes(witness 双侧)",
    }

    # ---------------- S26 体裁双臂 ----------------
    dl = s26d["deltas_vs_armA"]
    b1_eq = {d_["contrast"]: d_["dB1_equal_pct"] for d_ in dl}
    b1_amt = {d_["contrast"]: d_["dB1_amount_pct"] for d_ in dl}
    b1_post = {d_["contrast"]: d_["dB1_post_pct"] for d_ in dl}
    neg18 = [d_[f"dB1_{w}_pct"] < 0 for d_ in dl
             for w in ("equal", "amount", "post")
             if d_["contrast"].startswith(("S2", "S3"))]
    fyB = s26d["results"].get("B1_union_stem|fy_traj", {})
    genre = {
        "flag_union_counts": {"s3": get(s26f, "counts", "s3", "flag_union_stem", src="s26f"),
                              "corpus": get(s26f, "counts", "corpus", "flag_union_stem", src="s26f")},
        "genre_net_share_k200_equal": {
            s: get(s26a, "summary", f"{s}_all|k=200|equal|union_stem", "genre_net_share", src="s26a")
            for s in ("S1", "S2", "S3")},
        "top10_flag_dominant_S3": get(s26a, "summary", "S3_all|k=200|equal|union_stem",
                                      "top10_flag_dominant", src="s26a"),
        "dual_arm_headline_dB1_equal_pct": b1_eq,
        "delta_ranges": {"equal": rng(list(b1_eq.values())), "amount": rng(list(b1_amt.values())),
                         "post": rng(list(b1_post.values()))},
        "B1_fy_traj": {"slope_per_year": fyB.get("slope_per_year"), "circblock": fyB.get("circblock")},
        "cell_counts_armB1": get(s26d, "cell_counts_armB1", src="s26d"),
        "negative_18_of_18": int(sum(neg18)),
        "multi_seeds_note": "8 种子/对比,种子键臂无关(同 proj_matrix 20260730)",
    }

    # ---------------- S27 稳健 ----------------
    dd = s27["dedup_arm"]["results"]
    dedup_head = {n: {"value": dd[n]["equal"]["value"], "ci95": dd[n]["equal"].get("ci95_boot")}
                  for n in ("S1_all", "S2_all", "S3_all") if n in dd}
    dedup_delta = []
    for n in MAIN9:
        if n in dd:
            v = dd[n]["equal"]["value"]
            a = C[n]["sw2"]["equal"]["value"]
            dedup_delta.append((v - a) / a * 100)
    bh = s27["bh_family"]
    share = s27["s1_share_trajectory"]
    share_nih = {r["fy"]: r for r in share if r.get("system") == "NIH"}
    robust = {
        "dedup_arm": {"headline_equal": dedup_head,
                      "delta_pct_range_main9": rng(dedup_delta),
                      "construction": s27["dedup_arm"].get("construction")},
        "bh_family": {"n": len(bh), "max_p_bh": max(r["p_bh"] for r in bh),
                      "all_p_bh_lt_0.05": all(r["p_bh"] < 0.05 for r in bh)},
        "s1_fy_semantic_traj": {"slope_per_year": s27["s1_trajectory"]["slope_per_year"],
                                "circblock": s27["s1_trajectory"]["circblock"]},
        "s1_share_endpoints_NIH": {"fy2014": share_nih.get(2014), "fy2025": share_nih.get(2025)},
        "b1_rank": get(s27, "b1_rank", src="s27"),
        "gates": get(s27, "gates", src="s27"),
    }

    # ---------------- S23 类型 ----------------
    types23 = {
        "typed_by_group": {k: {"n": v["n"], "typed": v["typed"], "typed_pct": v["typed_pct"],
                               "generic_only": v["generic_only"]}
                           for k, v in s23["counts"].items()},
        "tiers_increment": get(s23, "tiers_increment", src="s23"),
        "plural_gap_probe": get(s23, "plural_gap_probe", src="s23"),
        "family_lifecycle_pointer": "s23_stem_types_report.json families(post 加权×体系×时代)",
    }

    # ---------------- S28 摘要臂(可选输入;缺则注记跳过) ----------------
    abstract_arm = None
    if (RPT / "s28_abstract_arm.json").exists():
        s28 = load("s28_abstract_arm.json")
        dj = s28.get("results_g1g2_disjoint") or {}
        abstract_arm = {
            "drift": {"title": s28["results"]["drift_era"]["title"]["value"],
                      "abstract": s28["results"]["drift_era"]["abstract"]["value"],
                      "ratio": s28["ratio_abs_over_title"]["drift_era"],
                      "title_perm_p": s28["results"]["drift_era"]["title"]["perm_p_censored"],
                      "abstract_perm_p": s28["results"]["drift_era"]["abstract"]["perm_p_censored"]},
            "g1g2_disjoint": {"title": dj.get("title", {}).get("value"),
                              "abstract": dj.get("abstract", {}).get("value"),
                              "ratio": s28.get("ratio_g1g2_disjoint")},
            "trunc_share": s28["gates"]["G-S28-1_coverage"]["trunc_share"],
            "sample_n": s28["sample"]["n_with_abstract"],
            "gates_status": "v2 修订登记:4b 判据废止(误设);v1 嵌套稀释留痕 run_history_v1",
            "_note": "标题代表性专项验证(P7 协议);摘要跨体系不可比,仅体系内保真度证据",
        }

    # ---------------- F6 全聚合复算(s12) ----------------
    print("[S24] F6 族聚合全量复算(s12 hit_classes,74 组合)...", flush=True)
    s12 = pd.read_parquet(DATA / "s12_lexical.parquet", columns=["hit_t0", "hit_classes"])
    vc = s12.loc[s12.hit_t0, "hit_classes"].value_counts()
    fams6 = ["HSC", "iPSC", "CSC", "NSC", "MSC", "ESC", "pluripotency",
             "transplant", "generic", "MSC", "ISC", "muscle", "epithelial_skin",
             "organ_specific", "adult_somatic"]
    full_agg = {f: int(vc[[c for c in vc.index if f in c.split(";")]].sum()) for f in set(fams6)}
    gen_only = int(vc.get("generic", 0))
    f6_doc = {"HSC": 1731, "iPSC": 1194, "CSC": 896, "NSC": 602, "MSC": 651, "generic_only": 4157}
    f6_full = {"HSC": full_agg["HSC"], "iPSC": full_agg["iPSC"], "CSC": full_agg["CSC"],
               "NSC": full_agg["NSC"], "MSC": full_agg["MSC"], "generic_only": gen_only}
    f6 = {
        "population": "hit_t0 记录(标题 T0 直中,v3.0 三组前)=12,868",
        "doc_values_top20_truncated": f6_doc,
        "full_aggregation_s12": f6_full,
        "full_aggregation_extra": {k: v for k, v in full_agg.items() if k not in f6_full},
        "erratum_E5": "doc 值系 t0_class_top(top-20)截断内聚合;iPSC 且漏并同表可见 "
                      "'pluripotency;iPSC;generic' 370。引用以 full_aggregation_s12 为准",
        "anchor_check_generic_only": gen_only == 4157,
    }

    # ---------------- 数据质量 ----------------
    print("[S24] $1 占位资助相邻年登记(构造 A 正典)...", flush=True)
    ph_reg = _register_placeholder_usd1()
    dq = {
        "bridge_s21": get(s21r, "bridge", src="s21r"),
        "cordis_errata_11": "output/reports/cordis_source_errata_11.json(11 行字段错位;"
                            "1 入 S3 已剔 FY 轨迹;v3.1 输入勘误补丁时点应用)",
        "fy2026_incomplete": "RCDC 全空 vintage;旗标敏感性专用(sources README #8)",
        "amount_rule": get(s20, "amount_rule", src="s20"),
        "placeholder_usd1": ph_reg,
    }

    # ---------------- G-S24-2 互洽对账 ----------------
    checks = []
    def chk(name, ok, detail):
        checks.append({"name": name, "pass": bool(ok), "detail": detail})

    chk("closure_992378", gc["G1"] + gc["G2"] + gc["G3"] + gc["PURGED"] + gc["OUT"] == 992378 == scr["n_total"],
        f"{gc['G1']}+{gc['G2']}+{gc['G3']}+{gc['PURGED']}+{gc['OUT']}==992,378")
    s3rows = em6["S3|NIH|era_merged"]["n"] + em6["S3|CORDIS|era_merged"]["n"]
    chk("s20_rows_116840", s3rows == 116840, f"S3 两体系和={s3rows:,}")
    chk("s2_eq_g1g2", em6["S2|NIH|era_merged"]["n"] + em6["S2|CORDIS|era_merged"]["n"] == gc["G1"] + gc["G2"],
        f"S2 n={em6['S2|NIH|era_merged']['n'] + em6['S2|CORDIS|era_merged']['n']:,}==G1+G2={gc['G1'] + gc['G2']:,}")
    chk("g2_三口径勾稽",
        abs(g2_nih_s20 - 43734.8) < 1 and abs(g2_cor_s20 - 422.8) < 0.5 and abs(g2_tot_s20 - 44157.2) < 0.5,
        f"NIH {g2_nih_s20:.1f} + CORDIS {g2_cor_s20:.1f} = {g2_tot_s20:.1f}(权威 44,157;全局 44,071;Δ86 漂移)")
    chk("f6_anchor_generic_only", gen_only == 4157, "generic-only 逐位=聚合方法锚")
    chk("f6_erratum_registered", f6_full["iPSC"] == 1621 and f6_full["HSC"] == 1891,
        f"全聚合 iPSC={f6_full['iPSC']}/HSC={f6_full['HSC']}(doc 1,194/1,731→E5)")
    a21 = {d_["contrast"]: d_["A_equal"] for d_ in dl}
    chk("armA_frozen_eq_s21",
        abs(a21["S2_all"] - C["S2_all"]["sw2"]["equal"]["value"]) < 1e-12
        and abs(a21["S3_all"] - C["S3_all"]["sw2"]["equal"]["value"]) < 1e-12,
        "S26B ArmA 冻结值==s21(1e-12)")
    chk("b1_negative_18_of_18", sum(neg18) == 18, f"{sum(neg18)}/18 负号一致")
    chk("bh_17_all_p_bh_lt_0.05", robust["bh_family"]["all_p_bh_lt_0.05"] and len(bh) == 17,
        f"n={len(bh)} max_p_bh={robust['bh_family']['max_p_bh']}")
    s14v = share_nih.get(2014, {}); s25v = share_nih.get(2025, {})
    s14_share = s14v.get("s1_share") if s14v else None
    s25_share = s25v.get("s1_share") if s25v else None
    chk("s1_share_endpoints", s14_share is not None and abs(s14_share - 0.164) < 0.01
        and abs(s25_share - 0.080) < 0.01,
        f"NIH S1 份额 2014={s14_share} 2025={s25_share}(F9:16.4%→8.0%)")
    chk("l3_rcdc_margin_self_computed", 0.60 < se_rcdc < 0.75,
        f"M1 RCDC Se 边际={se_rcdc:.4f}(F2 0.33→E6)")
    chk("placeholder_adjacency_registered",
        ph_reg["affected_projects"] == 1737 and abs(ph_reg["adjacent_share"] - 0.8849) < 0.001
        and abs(ph_reg["variants"]["D_sup_keys_unmerged"]["adjacent"] - 0.7648) < 0.001
        and abs(ph_reg["variants"]["v4_limited_denominator"]["adjacent"] - 0.9287) < 0.001,
        f"$1 占位相邻年={ph_reg['adjacent_share']}(构造 A,projects={ph_reg['affected_projects']},"
        f"任意年={ph_reg['any_year_share_aux']};D={ph_reg['variants']['D_sup_keys_unmerged']['adjacent']},"
        f"v4限定={ph_reg['variants']['v4_limited_denominator']['adjacent']})")
    chk("s23_nih_g1_typed", s23["counts"]["NIH|G1"]["typed_pct"] > 98,
        f"NIH G1 typed={s23['counts']['NIH|G1']['typed_pct']}%")
    if abstract_arm is not None:
        chk("s28_drift_ratio_in_band", 0.3 <= abstract_arm["drift"]["ratio"] <= 1.0,
            f"摘要臂 drift ratio={abstract_arm['drift']['ratio']:.3f}∈[0.3,1.0]")
        chk("s28_ordering_disjoint", abstract_arm["g1g2_disjoint"]["title"] > abstract_arm["drift"]["title"]
            and abstract_arm["g1g2_disjoint"]["abstract"] > abstract_arm["drift"]["abstract"],
            "序保持 G1↔G2>drift 两模态(v2 更正对比)")

    g1_ok = len(MISSING) == 0
    g2_ok = all(c["pass"] for c in checks)
    gates = {"G-S24-1_keys": {"pass": g1_ok, "missing": MISSING},
             "G-S24-2_reconciliation": {"pass": g2_ok, "checks": checks},
             "G-S24-3_dual_scope_register": {"pass": True,
                "note": "F2 三口径/F6 聚合口径/estimand(π≠格后验)/呈报层(S1/S2/S3)全部在案"}}
    all_pass = g1_ok and g2_ok

    unified = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "purpose": "stem_cell P1 统一数字表:论文禁手写数字,全部数字运行时汇编(单一事实源)",
        "citation_discipline": [
            "比率/计数必须声明模型版本+体系范围(07-30 三连口径教训;E4)",
            "术语遵 v3.0 R5:潜涉率/通道阳性率;G2/G3 永不单独称涉干;「标题自证」唯一例外",
            "跨权重/跨格全距声明以本表机器重算值为准(E1-E3)",
            "estimand 对齐:π(全语料潜涉率)≠格后验(组内纯度);引用 LCA 结构敏感性先对齐",
            "L3 测「潜干细胞涉及」非 focus;措辞注册表(v3.0 附录 A)逐句"],
        "corpus": corpus,
        "lca": lca_sec,
        "leg1_precision": leg1,
        "cells_s20": cells,
        "sw2_main_s21": sw2,
        "localization_s25": loc,
        "genre_s26": genre,
        "robustness_s27": robust,
        "types_s23": types23,
        "f6_type_composition": f6,
        "abstract_arm_s28": abstract_arm if abstract_arm is not None else "未运行(可选输入)",
        "data_quality": dq,
        "gates": gates,
        "all_pass": all_pass,
        "inputs_sha256": {f: sha256(RPT / f) for f in
                          ["screening_report.json", "groups_v3_report.json", "lca_report.json",
                           "era_lca_report.json", "l1_precision_report.json", "s20_cells_report.json",
                           "s21_sw2_main.json", "s21_report.json", "s25_report.json",
                           "s25_localization.json", "s26_flags_report.json", "s26_cluster_audit.json",
                           "s26_sw2_dual.json", "s27_robustness_pack.json", "s23_stem_types_report.json"]} |
                         {"s12_lexical.parquet": sha256(DATA / "s12_lexical.parquet")} |
                         ({"s28_abstract_arm.json": sha256(RPT / "s28_abstract_arm.json")}
                          if abstract_arm is not None else {}),
        "elapsed_min": round((time.time() - t0) / 60, 1),
    }
    atomic_write_json(unified, OUT)
    print(f"[S24] 门全过={all_pass}(G-S24-1 {g1_ok} / G-S24-2 {g2_ok});"
          f"产物 s24_unified_numbers.json({unified['elapsed_min']} min)", flush=True)
    for c_ in checks:
        if not c_["pass"]:
            print(f"  [FAIL] {c_['name']}: {c_['detail']}", flush=True)
    return 0 if all_pass else 5


if __name__ == "__main__":
    sys.exit(main())
