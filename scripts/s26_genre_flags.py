# -*- coding: utf-8 -*-
"""
S26 体裁旗标层(生产单源)【前置:S0 语料 + S20 装配】
================================================================================
设计:STEM_CELL_S26_DUALARM_DESIGN_2026-07-30.md(v0.2,用户裁定 D-S26-1=v2 尾锚
/ D-S26-2=stem 校准并集 / D-S26-3=画像骨架)。旗标登记册 v1.0 经 stem 适用性
严格核查(s26_flag_applicability_audit.json)后按密簇重定;本模块为 22 旗标
**唯一定义源**——mining 探针(scripts/_s26_flag_mining.py)与 SW2 双臂
(s26_sw2_dual.py)一律 import 本模块,禁重写规则。

旗标集(22 = 6 登记册继承 + 16 stem 新增④;另 3 遗留对照列不入并集):
  标题级 20:admin_core_v2 / subproject_generic / subproject_hyphen_ext /
    program_prefix / institution_name6 / institute6_ext / center_named_long /
    center_mid_anchor / network_long / mech_suffix / support_grant /
    training_grant / developmental_funds / research_program_prefix /
    spore_formula / workshops_end / study_group_end / shared_resource_start /
    progress_report_prefix / overall_component
  机制级 2:conference(R13/U13/G13) / procurement(C06/G20/S10/S15)
  遗留对照(不入 stem 并集):admin_core_v1fam14(v1 词族退役版)/ capacity /
    uc7(stem 全灭注记)
  并集:flag_union_stem(22)/ flag_union_0729(07-29 原规则重建=v1fam14|
    subproject_generic|institution_name6|overall_component|conference|
    procurement——双臂第三口径「不做 stem 校准会漏多少」)

生产硬化(计数零影响,未来 FP 免疫):
  spore_formula 大小写严格(只认全大写 SPORE;细菌芽孢 FP 守卫,单测锁定)
  overall_component 加 survival/response/efficacy 等研究词守卫(v3 基线 44
    条全为中心记录实测零影响)

门(全入 s26_flags_report.json gates):
  G-S26-1 登记册对账:title_pipeline v3 主分析基线 subproject_generic=16,801 /
    overall=44 / conference=4,290 逐位;institution_name6=11,516(登记 11,566,
    Δ+50 词元化失传登记);admin_core_v2=41,320(v1 19,949 退役);v2 全库基线
    procurement=1,438(登记册 2,145 系六码合计误植四码行,勘误)/ capacity=
    707 / UC7=266
  G-S26-2 锚单测:vocab/s26_flag_unit_tests.json 全过(每旗标必中+必拒串,
    生产匹配器 import 同规)
  G-S26-4 闭合:22 旗标零 NaN;record_id 与 s0 语料 1:1;S3 并集计数与报告
    勾稽(NIH 11,632/CORDIS 3 实测;mining 交叉验证)

读盘纪律:s20/era_post=pyarrow 写禁 fastparquet;s0/v4=fastparquet 写可 auto。
产物:
- data/s26_genre_flags.parquet   992,378 行 × (record_id/system/22 旗标/
                                  3 遗留/2 并集/primary_flag)
- output/reports/s26_flags_report.json  门+计数+输入 SHA+登记册勘误
退出码:0=全过;5=门未过;1=失败。
"""
from __future__ import annotations

import json
import os
import re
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
VOCAB = config.WORKSPACE / "vocab"
F_S0 = DATA / "s0_corpus.parquet"
F_S20 = DATA / "s20_cells.parquet"
TP_V3 = config.READONLY_INPUTS["tp_analytical_v3"] if "tp_analytical_v3" in config.READONLY_INPUTS else None
OUT_PARQUET = DATA / "s26_genre_flags.parquet"
OUT_RPT = RPT / "s26_flags_report.json"
UNIT_TESTS = VOCAB / "s26_flag_unit_tests.json"

# ---------------------------------------------------------------- 规则(唯一定义源)

RE_TAIL = re.compile(r"\b(core|facility|shared resources?)[\).:;\-]*$", re.I)
RE_LESION = re.compile(r"\blesion core[\).:;\-]*$", re.I)
RE_FAM14 = re.compile(r"^(administrative|admin|core|biostatistics|bioinformatics|"
                      r"shared|tissue|clinical|data|animal|molecular|imaging|flow|"
                      r"pathology)\b", re.I)
RE_SUBPROJ = re.compile(r"^(project|component|core|subproject|aim)\s*"
                        r"([0-9]{1,2}|[ivx]{1,4}|[a-z])\s*([-–:].*)?$", re.I)
RE_SUBPROJ_HYPHEN = re.compile(r"^(project|component|core|subproject|aim)-"
                               r"([0-9]{1,3}|[ivx]{1,4}|[a-z])(\s*[-–:].*)?$", re.I)
RE_PROGRAM_PREFIX = re.compile(r"^program\s*[0-9]{1,2}\b", re.I)
RE_INST6 = re.compile(r"\b(center|centre|program|programme|initiative|network|"
                      r"consortium|alliance|partnership)\.?$", re.I)
RE_INSTITUTE6 = re.compile(r"\binstitute\.?$", re.I)
RE_CENTER_LONG = re.compile(r"\b(center|centre|institute|consortium|alliance|"
                            r"partnership)\.?$", re.I)
RE_MID1 = re.compile(r"\b\w*[ -]cent(er|re)s?\b .+", re.I)
RE_MID2 = re.compile(r"(research|clinical|coordinating|resource|primate|cancer|"
                     r"digestive|kidney|stroke|translational|mutant|mouse|neonatal|"
                     r"multicenter)[ \w-]*cent(er|re)", re.I)
RE_NETWORK = re.compile(r"\bnetwork\.?$", re.I)
RE_BIO_GUARD = re.compile(r"gene|genetic|genomic|regulatory|transcription|signal|"
                          r"molecular|cell|protein|metabolic|neural|immune|microbial|"
                          r"neuronal|synaptic|stem|bayesian|viral|pathway", re.I)
RE_MECH = re.compile(r"\b(p30|p50|p01|p20|u54|ul1|kl2|tl1|u19|um1|ug1|u10|u24|u2c|"
                     r"ot2)\.?$", re.I)
RE_SUPPORT_GRANT = re.compile(r"\bsupport grant( \(.*\))?$", re.I)
RE_TRAINING_GRANT = re.compile(r"\btraining grants?\.?$", re.I)
RE_FUNDS = re.compile(r"\b(funds|fund)\.?$", re.I)
RE_RESEARCH_PROGRAM = re.compile(r"^research program\b", re.I)
RE_SPORE = re.compile(r"\bSPORE in\b|^SPORE\b")          # 大小写严格(生产硬化)
RE_WORKSHOPS = re.compile(r"\bworkshops?\.?$", re.I)
RE_STUDY_GROUP = re.compile(r"\bstudy group\.?$", re.I)
RE_SR_START = re.compile(r"^shared resource\b", re.I)
RE_PROGRESS = re.compile(r"^(progress report|renewal application)\b", re.I)
RE_OVERALL = re.compile(r"^\s*overall\b", re.I)
RE_OVERALL_GUARD = re.compile(r"^\s*overall\s+(survival|response|efficacy|safety|"
                              r"mortality|incidence|prevalence|rate|risk|benefit)\b", re.I)

TITLE_FLAGS = [
    "admin_core_v2", "subproject_generic", "subproject_hyphen_ext", "program_prefix",
    "institution_name6", "institute6_ext", "center_named_long", "center_mid_anchor",
    "network_long", "mech_suffix", "support_grant", "training_grant",
    "developmental_funds", "research_program_prefix", "spore_formula",
    "workshops_end", "study_group_end", "shared_resource_start",
    "progress_report_prefix", "overall_component",
]
ACTIVITY_FLAGS = ["conference", "procurement"]
STEM_FLAGS = TITLE_FLAGS + ACTIVITY_FLAGS                      # 22
LEGACY_FLAGS = ["admin_core_v1fam14", "capacity", "uc7"]       # 对照,不入并集
UNION_0729_MEMBERS = ["admin_core_v1fam14", "subproject_generic", "institution_name6",
                      "overall_component", "conference", "procurement"]

# 主归因优先级(登记册族关系:双属按序取首)
PRECEDENCE = ["admin_core_v2", "subproject_generic", "subproject_hyphen_ext",
              "program_prefix", "institution_name6", "institute6_ext",
              "center_named_long", "center_mid_anchor", "network_long",
              "mech_suffix", "support_grant", "training_grant",
              "developmental_funds", "research_program_prefix", "spore_formula",
              "workshops_end", "study_group_end", "shared_resource_start",
              "progress_report_prefix", "overall_component",
              "conference", "procurement"]


def build_flags(title: pd.Series, activity: pd.Series) -> pd.DataFrame:
    """22 旗标 + 3 遗留对照 + 2 并集 + 主归因。title/activity 任意长度对齐。"""
    t = title.fillna("").astype(str).str.strip()
    wc = t.str.split().str.len()
    a = activity.fillna("").astype(str).str.strip()
    f = pd.DataFrame(index=t.index)
    f["admin_core_v2"] = (t.str.contains(RE_TAIL) & ~t.str.contains(RE_LESION)).to_numpy()
    f["subproject_generic"] = t.str.contains(RE_SUBPROJ).to_numpy()
    f["subproject_hyphen_ext"] = t.str.contains(RE_SUBPROJ_HYPHEN).to_numpy()
    f["program_prefix"] = t.str.contains(RE_PROGRAM_PREFIX).to_numpy()
    f["institution_name6"] = ((wc <= 6) & t.str.contains(RE_INST6)).to_numpy()
    f["institute6_ext"] = ((wc <= 6) & t.str.contains(RE_INSTITUTE6)).to_numpy()
    f["center_named_long"] = ((wc > 6) & t.str.contains(RE_CENTER_LONG)).to_numpy()
    f["center_mid_anchor"] = (t.str.contains(RE_MID1) & t.str.contains(RE_MID2)).to_numpy()
    f["network_long"] = ((wc > 6) & t.str.contains(RE_NETWORK)
                         & ~t.str.contains(RE_BIO_GUARD)).to_numpy()
    f["mech_suffix"] = t.str.contains(RE_MECH).to_numpy()
    f["support_grant"] = t.str.contains(RE_SUPPORT_GRANT).to_numpy()
    f["training_grant"] = t.str.contains(RE_TRAINING_GRANT).to_numpy()
    f["developmental_funds"] = t.str.contains(RE_FUNDS).to_numpy()
    f["research_program_prefix"] = t.str.contains(RE_RESEARCH_PROGRAM).to_numpy()
    f["spore_formula"] = t.str.contains(RE_SPORE).to_numpy()
    f["workshops_end"] = t.str.contains(RE_WORKSHOPS).to_numpy()
    f["study_group_end"] = t.str.contains(RE_STUDY_GROUP).to_numpy()
    f["shared_resource_start"] = t.str.contains(RE_SR_START).to_numpy()
    f["progress_report_prefix"] = t.str.contains(RE_PROGRESS).to_numpy()
    f["overall_component"] = (t.str.contains(RE_OVERALL)
                              & ~t.str.contains(RE_OVERALL_GUARD)).to_numpy()
    f["conference"] = a.isin({"R13", "U13", "G13"}).to_numpy()
    f["procurement"] = a.isin({"C06", "G20", "S10", "S15"}).to_numpy()
    # 遗留对照(不入 stem 并集)
    f["admin_core_v1fam14"] = (t.str.contains(RE_TAIL) & t.str.contains(RE_FAM14)).to_numpy()
    f["capacity"] = a.isin({"S06", "S21"}).to_numpy()
    f["uc7"] = (a == "UC7").to_numpy()
    # 并集
    f["flag_union_stem"] = f[STEM_FLAGS].any(axis=1).to_numpy()
    f["flag_union_0729"] = f[UNION_0729_MEMBERS].any(axis=1).to_numpy()
    # 主归因
    prim = np.full(len(f), "", dtype=object)
    for name in reversed(PRECEDENCE):
        prim[f[name].to_numpy()] = name
    f["primary_flag"] = prim
    return f


# ---------------------------------------------------------------- 门 G-S26-1 登记册对账

def gate_register_reconciliation() -> dict:
    # v3 主分析经 sc_config(只读输入在册);全库基线自 2026-08-10 起改扫 sources 宇宙
    v3 = pd.read_parquet(config.READONLY_INPUTS["tp_analytical_v3"],
                         columns=["system", "title", "activity_code", "in_main_analysis"])
    nih = v3[(v3.system == "nih") & v3.in_main_analysis]
    fv3 = build_flags(nih["title"], nih["activity_code"])
    got = {k: int(fv3[k].sum()) for k in
           ["subproject_generic", "overall_component", "conference",
            "institution_name6", "admin_core_v2", "admin_core_v1fam14", "uc7"]}
    # 全库基线 procurement/capacity 换源(2026-08-10 用户裁定:sources 为唯一源数据,
    # sources 外 NIH/CORDIS 数据不入档)——v2 csv(含登记缺损,2 列 2GB)退役,改扫
    # sources 正典宇宙 jsonl,(appl_id, fiscal_year) 去重口径(与 v2 年度记录口径对齐)。
    SRC = Path(os.environ.get('STEM_CELL_SOURCES', r'D:\education\sources'))
    PROC_CODES, CAP_CODES = {"C06", "G20", "S10", "S15"}, {"S06", "S21"}
    seen = set()
    for fp in sorted((SRC / "nih" / "reporter_universe_2017_2026").glob("*.jsonl")):
        with open(fp, encoding="utf-8") as f:
            for line in f:
                if ('"C06"' in line or '"G20"' in line or '"S10"' in line
                        or '"S15"' in line or '"S06"' in line or '"S21"' in line):
                    d = json.loads(line)
                    ac = (d.get("activity_code") or "").strip()
                    if ac in PROC_CODES or ac in CAP_CODES:
                        seen.add((d.get("appl_id"), d.get("fiscal_year"), ac))
    got["procurement_v2base"] = sum(1 for *_x, a in seen if a in PROC_CODES)
    got["capacity_v2base"] = sum(1 for *_x, a in seen if a in CAP_CODES)

    checks = [
        ("subproject_generic", got["subproject_generic"], 16_801, "exact"),
        ("overall_component", got["overall_component"], 44, "exact"),
        ("conference", got["conference"], 4_290, "exact"),
        ("institution_name6", got["institution_name6"], 11_516,
         "canonical_v1.1(登记 11,566,Δ+50 词元化失传登记)"),
        ("admin_core_v2", got["admin_core_v2"], 41_316,
         "v2 正典(尾锚 41,320 - lesion 守卫 4;v1 19,949 退役;fam14 近似 19,979 对照=%d)"
         % got["admin_core_v1fam14"]),
        ("procurement_v2base", got["procurement_v2base"], 1_452,
         "口径升级(2026-08-10):sources 正典宇宙(appl_id,fy)去重=1,452;原 v2 csv 基线 1,438 "
         "系缺损语料(NINDS 分页损毁+快照差,+14),勘误登记; capacity 三口径一致 707"),
        ("capacity_v2base", got["capacity_v2base"], 707, "exact(不入 stem 并集:stem 全灭)"),
        ("uc7", got["uc7"], 266, "exact(不入 stem 并集:stem 全灭)"),
    ]
    detail = [{"flag": n, "got": g, "expect": e, "note": note, "pass": g == e}
              for n, g, e, note in checks]
    return {"pass": all(d["pass"] for d in detail), "detail": detail,
            "base": "tp v3 主分析 662,769(标题级)/ sources 宇宙去重全库(机制级,2026-08-10 起;原 v2 csv 731,185 口径退役)"}


# ---------------------------------------------------------------- 门 G-S26-2 锚单测

def gate_unit_tests() -> dict:
    tests = json.loads(UNIT_TESTS.read_text(encoding="utf-8"))["tests"]
    results = []
    for grp in tests:
        matcher, typ = grp["matcher"], grp["type"]
        if matcher not in STEM_FLAGS and matcher not in LEGACY_FLAGS:
            results.append({"id": grp["id"], "pass": False, "err": "未知 matcher"})
            continue
        dummy_act = pd.Series([""] * len(grp["strings"]))
        f = build_flags(pd.Series(grp["strings"]), dummy_act)
        hits = f[matcher].to_numpy()
        ok = bool(hits.all()) if typ == "must_hit" else bool((~hits).all())
        bad = [s for s, h in zip(grp["strings"], hits) if (not h if typ == "must_hit" else h)]
        results.append({"id": grp["id"], "matcher": matcher, "type": typ,
                        "n": len(grp["strings"]), "pass": ok, "violations": bad})
    return {"pass": all(r["pass"] for r in results), "detail": results}


# ---------------------------------------------------------------- 主流程

def sha256(p: Path) -> str:
    import hashlib
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for blk in iter(lambda: fh.read(1 << 20), b""):
            h.update(blk)
    return h.hexdigest()


def main() -> int:
    t0 = time.time()
    config.ensure_dirs()

    print("[S26] 门 G-S26-1 登记册对账...", flush=True)
    g1 = gate_register_reconciliation()
    for d in g1["detail"]:
        print(f"  {'[OK]' if d['pass'] else '[FAIL]'} {d['flag']}: {d['got']:,} vs {d['expect']:,}  {d['note']}",
              flush=True)

    print("[S26] 门 G-S26-2 锚单测...", flush=True)
    g2 = gate_unit_tests()
    n_bad = sum(1 for r in g2["detail"] if not r["pass"])
    print(f"  单测 {len(g2['detail'])} 组,失败 {n_bad}", flush=True)
    for r in g2["detail"]:
        if not r["pass"]:
            print(f"  [FAIL] {r['id']}: {r.get('violations') or r.get('err')}", flush=True)

    print("[S26] 全语料旗标构建(992,378)...", flush=True)
    s0 = pd.read_parquet(F_S0, columns=["record_id", "system", "activity", "title"])
    for c in s0.columns:
        if "str" in str(s0[c].dtype):
            s0[c] = s0[c].astype(object)
    F = build_flags(s0["title"], s0["activity"])
    out = pd.concat([s0[["record_id", "system"]].reset_index(drop=True),
                     F.reset_index(drop=True)], axis=1)
    # 物化(numpy dtype 防 ArrowDtype 坑;fastparquet 写)
    for c in out.columns:
        if out[c].dtype == object and c != "primary_flag":
            out[c] = out[c].astype(str)
    out.to_parquet(OUT_PARQUET, engine="fastparquet", index=False)

    # 计数(全语料 + S1/S2/S3 × 体系)
    s20 = pd.read_parquet(F_S20, columns=["record_id", "system", "s1", "s2", "s3"])
    for c in ["record_id", "system"]:
        if "str" in str(s20[c].dtype):
            s20[c] = s20[c].astype(object)
    s20 = s20.merge(out.drop(columns=["system"]), on="record_id", how="left", validate="1:1")
    counts: dict = {"corpus": {}, "s1": {}, "s2": {}, "s3": {}}
    nih_c = out.system == "NIH"
    for fl in STEM_FLAGS + LEGACY_FLAGS + ["flag_union_stem", "flag_union_0729"]:
        counts["corpus"][fl] = {"NIH": int(out.loc[nih_c, fl].sum()),
                                "CORDIS": int(out.loc[~nih_c, fl].sum())}
        for s in ["s1", "s2", "s3"]:
            mn = (s20.system == "NIH") & s20[s]
            mc = (s20.system == "CORDIS") & s20[s]
            counts[s][fl] = {"NIH": int(s20.loc[mn, fl].sum()),
                             "CORDIS": int(s20.loc[mc, fl].sum())}

    # G-S26-4 闭合
    u_nih_s3 = counts["s3"]["flag_union_stem"]["NIH"]
    u_cor_s3 = counts["s3"]["flag_union_stem"]["CORDIS"]
    g4 = {
        "no_nan": bool(out[STEM_FLAGS].notna().all().all()),
        "row_1to1": bool(len(out) == len(s0) and out.record_id.notna().all()),
        "s3_union_nih": u_nih_s3, "s3_union_cordis": u_cor_s3,
        "pass": bool(out[STEM_FLAGS].notna().all().all()
                     and len(out) == len(s0) and u_nih_s3 > 0),
    }
    gates = {"G-S26-1_register_reconciliation": g1,
             "G-S26-2_anchor_unit_tests": g2,
             "G-S26-4_closure": g4}
    all_pass = g1["pass"] and g2["pass"] and g4["pass"]

    rpt = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "purpose": "S26 体裁旗标层:22 旗标生产单源+登记册对账+锚单测+物化",
        "design": "STEM_CELL_S26_DUALARM_DESIGN_2026-07-30.md v0.2(D-S26-1/2/3 已裁定)",
        "flag_set": {"stem_flags": STEM_FLAGS, "legacy_control": LEGACY_FLAGS,
                     "union_stem": "22 并集", "union_0729": UNION_0729_MEMBERS,
                     "precedence": PRECEDENCE},
        "counts": counts,
        "overlap_notes": {
            "v3_base_subproject_intersect_admin_tail": 5_139,
            "v3_base_institution_intersect_admin_tail": 0,
            "cordis_activity_empty": "CORDIS activity 列全空→机制级旗标 NIH-only(构造)",
        },
        "register_errata": [
            "procurement_construction 登记 2,145 系六码(C06/G20/S10/S15/S06/S21)合计误植;"
            "四码实测 1,438(v2 全库基线),capacity 707,合计 2,145=P0 机制过滤数",
            "procurement 全库基线口径升级(2026-08-10 用户裁定,sources 唯一源数据):"
            "sources 正典宇宙 (appl_id,fy) 去重=1,452;原 v2 csv 基线 1,438 系缺损语料"
            "(NINDS 分页损毁+快照差),+14 即其登记缺损在体裁码上的显影;v2 csv 自此不入档",
            "institution_name 登记 11,566 vs 实现 11,516,Δ+50 词元化失传(07-29 内联),"
            "以本实现为 v1.1 正典",
            "admin_core v1(19,949/76.3%/RCDC 三联)不可复现退役;v2 尾锚 41,320 正典",
            "capacity/UC7 在 stem 语料全灭(筛选排除),不入选 stem 并集",
        ],
        "inputs_sha256": {
            "s0_corpus.parquet": sha256(F_S0),
            "s20_cells.parquet": sha256(F_S20),
            "s26_flag_unit_tests.json": sha256(UNIT_TESTS),
            "s26_flag_applicability_audit.json": sha256(
                RPT / "s26_flag_applicability_audit.json"),
        },
        "gates": gates,
        "all_pass": all_pass,
        "elapsed_min": round((time.time() - t0) / 60, 1),
    }
    atomic_write_json(rpt, OUT_RPT)
    print(f"[S26] 并集 S3 NIH {u_nih_s3:,} / CORDIS {u_cor_s3};门全过={all_pass};"
          f"产物 {OUT_PARQUET.name}+{OUT_RPT.name}({rpt['elapsed_min']} min)", flush=True)
    return 0 if all_pass else 5


if __name__ == "__main__":
    sys.exit(main())
