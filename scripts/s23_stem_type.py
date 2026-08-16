# -*- coding: utf-8 -*-
"""
S23 stem_type 机械类型抽取器(v3.0 §9 前向登记,L_A 类型生命周期前置)
================================================================================
登记原文(筛选稿 v3.0 §9-1):「标题沉默记录的 stem_type 从 terms/title 词形机械
抽取(HSC/MSC/iPSC/…),取代原裁定路径」。本脚本实现:对 S3 宇宙(s20_cells,
116,840 行)双通道(title + anchor_text=NIH terms/CORDIS keywords)词形抽取
干类型,多标签,族聚合口径同 FINDINGS_L0 F6。

分类法 = 冻结词表 T0 24 类(pluripotency/ESC/iPSC/adult_somatic/MSC/HSC/NSC/
CSC/ADSC/epithelial_skin/ISC/muscle/organ_specific/germ/endothelial/
neural_crest/dental_sub/extended_pluri/olfactory/inner_ear/rare/animal_model/
transplant/generic)。**T1(yamanaka/surface/functional/progenitor/重编程/
added_v3.1)与 T2(organoid/细胞治疗等)非类型词,结构性不入分类法**——
腿1 FALSE 归因的 TIC/重编程两陷阱由此机械免疫(SCAP→dental_sub 残留为
v3.1 治理项,报告计量登记)。

四证据层(精度分层,消费方可选):
  fw   = T0 全词组(ci 词界;与 s0 生产 import 同规,S0.T0_GROUPS 直接用)
  acro = 前缀缩写(大小写敏感;S0.T0_ACRO)→ 族映射(dental→dental_sub 等)
  ml   = 多语干词(S0.T0_ML,子串)→ generic 族
  bare = 裸缩写 MSC/HSC/NSC/ESC/CSC/EPC + 守卫 + 同字段干语境(STEM_CTX);
         EPC→endothelial。守卫=s0 四守卫 + s13 ACRO_FALSE 五模式 import 同规
  **分歧登记**:s0 的 MSC_GUARD 为 re.I 实现,\\bMSc\\b 反匹配触发裸 MSC 自身
  →生产 bare-MSC 分支死代码(保守方向,甄选成员资格零回溯影响);本脚本按
  意图实现=混合大小写 \\bMSc\\b(无 re.I)+ master of science,单测锁定。

plus 臂(词形扩展,L_A 仪器层双臂,默认不入 fams):
  冻结 T0 token 级词尾 \\b 使复数/词形变化漏配(2026-07-31 实证:iPSCs 全语料
  258 例中 231 标题沉默,其中 228 落 G2——这些记录标题明示 iPSC 而 fw 不捕)。
  plus = 机械派生复数变体(term+s / 辅音+y→ies;已被词表覆盖者跳过),逐类
  逐变体全量入报告;**非甄选变更**,组籍不动,v3.1 治理另行裁定。

门(全入报告 gates):
  G-S23-1 词表一致:重筛模式(2026-08-11)=登记差分门——v3.3 冻结词表与 v3.2
    的类型相关键(T0/T0_acro/T0_ml)差异必须恰等于 R7 登记三项(SCAP 出
    dental_sub/HCT 入 transplant/TIC 入大小写轨),不多不少;
  G-S23-2 单测:vocab/s23_type_unit_tests.json must_* 全过(candidate_* 登记非门);
  G-S23-3 生产复现:title 通道 fw/acro/ml 在 s12 全部 hit 记录上逐记录集合
    复现 hit_classes(独立重实现 vs 生产类标签,期望 0 不符);
  G-S23-4 闭合:结构门=产物行数==s20_cells 且 record_id 1:1 且 fams 无 NaN;
    v3.0 硬编码行数(116,840)退役为 baseline 信息块(s13 同规先例)。

读盘纪律:s20=pyarrow 写,**禁 fastparquet 读**(2026-07-30 静默 NaN 教训);
s0/s12=fastparquet 自写,默认引擎可读。写:numpy dtype 转换后 fastparquet。
产物:
- data/s23_stem_types.parquet  116,840 行 × (record_id/双通道细类/fams/
  fams_plus/generic_only/n_families/typed/证据层旗标/24 族 bool)
- output/reports/s23_stem_types_report.json  门+计数+族×体系×时代(post 加权)
  +plus 变体清单+复数缺口探针+SCAP 计量+v3.1 交叉引用
退出码:0=全过;5=门未过;1=失败。
"""
from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import sc_config as config  # noqa: E402
import s0_screening as S0   # 生产匹配器 import 同规(fw/acro/ml/bare/STEM_CTX/守卫)
import s13_groups_v3 as S13  # acro 误中守卫五模式 import 同规(pilot 实证)

tp_p0 = config.tp_p0
atomic_write_json = tp_p0.atomic_write_json

DATA = config.DATA_DIR
RPT = config.REPORT_DIR
VOCAB_D = config.WORKSPACE / "vocab"
F_S0 = DATA / "s0_corpus.parquet"
F_S12 = DATA / "s12_lexical.parquet"
F_S20 = DATA / "s20_cells.parquet"
F_GRP = DATA / "screening_groups_v3.parquet"
F_V31 = VOCAB_D / "vocab_v3.1_2026-07-23.json"
F_V32 = VOCAB_D / "vocab_v3.2_2026-07-24.json"
F_V33 = VOCAB_D / "vocab_v3.3_2026-08-10.json"   # 重筛现行冻结词表
F_TESTS = VOCAB_D / "s23_type_unit_tests.json"
OUT_PARQUET = DATA / "s23_stem_types.parquet"
OUT_RPT = RPT / "s23_stem_types_report.json"

T0_CLASSES = list(S0.VOCAB["T0"].keys())          # 24 类(词表顺序=规范顺序)
FAMILY_ORDER = T0_CLASSES[:]                       # 族序=类序
ACRO2FAM = {"iPSC": "iPSC", "ESC": "ESC", "MSC": "MSC", "NSC": "NSC",
            "dental": "dental_sub", "HSC": "HSC",
            "TIC": "CSC"}   # v3.3:TIC 入大小写敏感轨(R7);tumor-initiating 归 CSC 族
BARE2FAM = {"MSC": "MSC", "HSC": "HSC", "NSC": "NSC", "ESC": "ESC",
            "CSC": "CSC", "EPC": "endothelial",
            # v3.3 轨2 单源新增(R7):SCAP 出 T0.dental_sub 入轨2,族仍归 dental_sub;
            # HCT/BMT 为移植程序类,归 transplant 族
            "SCAP": "dental_sub", "HCT": "transplant", "BMT": "transplant"}

# ---------------------------------------------------------------- 守卫(bare 层)
# s0 四守卫 import + s13 ACRO_FALSE 五模式 import;MSC 学位守卫按意图重写(见模块 docstring)
GUARD_MSC_DEGREE_CS = re.compile(r"\bMSc\b")                      # 仅混合大小写(无 re.I)
GUARD_MSC_DEGREE_CI = re.compile(r"master of science", re.I)
GUARD_NSC_COMPOUND = re.compile(r"\bNSC[-\s#]*[\dX]")             # S13 同规(连字符变体并入)
GUARD_ESC_METHODS = re.compile(r"epidemiological and statistical methods core", re.I)
GUARD_CSC_CALC = re.compile(r"cancer survival calculator", re.I)
GUARD_EPC_CARE = re.compile(r"enhanced patient care", re.I)
GUARD_HSC_STELLATE = re.compile(r"hepatic stellate", re.I)

BARE_GUARDS = {
    "MSC": [GUARD_MSC_DEGREE_CS, GUARD_MSC_DEGREE_CI],
    "ESC": [S0.ESC_GUARD, GUARD_ESC_METHODS],
    "NSC": [S0.EXCL_NSCLC, GUARD_NSC_COMPOUND],
    "CSC": [S0.CSC_GUARD, GUARD_CSC_CALC],
    "HSC": [GUARD_HSC_STELLATE, S13.HSC_LIVER],
    "EPC": [GUARD_EPC_CARE, S13.EPC_BUILD],
    # v3.3 轨2 新增(R7):SCAP 守 SREBP 蛋白撞名(v3.0 腿1 FP 已录模式);
    # HCT/BMT 无附加守卫——本层 STEM_CTX 共现要求已拦已知假模式
    "SCAP": [re.compile(r"\bSREBP\b", re.I)],
    "HCT": [], "BMT": [],
}

# ---------------------------------------------------------------- plus 臂派生


def union_re(terms, ci=True):
    """与 s0 同构(词界 \\b…\\b,长度降序交替)。"""
    pats = sorted({t for t in terms}, key=len, reverse=True)
    body = "|".join(re.escape(t) for t in pats)
    return re.compile(rf"\b(?:{body})\b", re.I if ci else 0)


def build_plus() -> tuple[dict, dict]:
    """机械复数扩展:对每 T0 类的每个词,派生复数变体;已被类内模式覆盖者跳过。
    返回 ({class: pattern}, {class: [新增变体]})——新增清单全量入报告。"""
    pats, additions = {}, {}
    for cls, terms in S0.VOCAB["T0"].items():
        cands = []
        for t in terms:
            t = t.strip()
            if not t or not t[-1].isalnum() or t.lower().endswith("s"):
                continue
            if len(t) > 1 and t[-1] == "y" and t[-2].lower() not in "aeiou":
                c = t[:-1] + "ies"
            else:
                c = t + "s"
            if S0.T0_GROUPS[cls].search(c):      # 类内已覆盖(如 ES cells 已列)
                continue
            cands.append(c)
        if cands:
            pats[cls] = union_re(cands)
            additions[cls] = sorted(cands)
    return pats, additions


PLUS_PAT, PLUS_ADDED = build_plus()

# ---------------------------------------------------------------- 抽取核


def extract_field(texts: pd.Series) -> dict[str, pd.Series]:
    """单字段四证据层抽取。返回 bool Series 字典:
    fw:<cls>(24) / acro:<grp>(6) / ml:<lang> / bare:<KEY>(6,守卫+语境后) /
    plus:<cls>。texts 需已 fillna('')。"""
    out = {}
    t = texts
    for cls in T0_CLASSES:
        out[f"fw:{cls}"] = t.str.contains(S0.T0_GROUPS[cls], regex=True)
    for grp, pat in S0.T0_ACRO.items():
        out[f"acro:{grp}"] = t.str.contains(pat, regex=True)
    for lang, pat in S0.T0_ML.items():
        out[f"ml:{lang}"] = t.str.contains(pat, regex=True)
    ctx = t.str.contains(S0.STEM_CTX, regex=True)
    for key, pat in S0.BARE_ACRO.items():
        hit = t.str.contains(pat, regex=True) & ctx
        sup = np.zeros(len(t), bool)
        for g in BARE_GUARDS[key]:
            sup |= t.str.contains(g, regex=True).to_numpy()
        out[f"bare:{key}"] = hit & ~sup
    for cls, pat in PLUS_PAT.items():
        out[f"plus:{cls}"] = t.str.contains(pat, regex=True) & ~out[f"fw:{cls}"].to_numpy()
    return out


# 细类规范顺序:fw 词表序 → acro_ → ml_ → bare_;plus 独立
ORDERED = ([(f"fw:{c}", c, c) for c in T0_CLASSES]
           + [(f"acro:{g}", f"acro_{g}", ACRO2FAM[g]) for g in S0.T0_ACRO]
           + [(f"ml:{l}", f"ml_{l}", "generic") for l in S0.T0_ML]
           + [(f"bare:{k}", f"bare_{k}", BARE2FAM[k]) for k in S0.BARE_ACRO])
PLUS_ORDERED = [(f"plus:{c}", f"plus_{c}", c) for c in PLUS_PAT]


def build_label_strings(L: dict[str, pd.Series], cols, n: int) -> list:
    """列向量化细类串:命中处按规范序追加标签。"""
    labs = [""] * n
    for key, lab, _fam in cols:
        for i in np.flatnonzero(L[key].to_numpy()):
            labs[i] = lab if not labs[i] else labs[i] + ";" + lab
    return labs


def build_family_sets(Lt: dict, La: dict, cols, n: int) -> list[set]:
    """双通道族集合(任一通道命中即入族)。"""
    famsets = [set() for _ in range(n)]
    for key, _lab, fam in cols:
        m = Lt[key].to_numpy() | La[key].to_numpy()
        for i in np.flatnonzero(m):
            famsets[i].add(fam)
    return famsets


def tier_any(Lt: dict, La: dict, prefix: str, n: int) -> np.ndarray:
    m = np.zeros(n, bool)
    for k in Lt:
        if k.startswith(prefix):
            m |= Lt[k].to_numpy() | La[k].to_numpy()
    return m


def extract_one(text: str) -> dict[str, set]:
    """单测/调试用:单字符串走生产 extract_field 同路径。"""
    layers = extract_field(pd.Series([text], dtype=object))
    return {
        "fw": {c for c in T0_CLASSES if layers[f"fw:{c}"].iloc[0]},
        "acro": {g for g in S0.T0_ACRO if layers[f"acro:{g}"].iloc[0]},
        "ml": {l for l in S0.T0_ML if layers[f"ml:{l}"].iloc[0]},
        "bare": {k for k in S0.BARE_ACRO if layers[f"bare:{k}"].iloc[0]},
        "plus": {c for c in PLUS_PAT if layers[f"plus:{c}"].iloc[0]},
    }


# ---------------------------------------------------------------- 门 G-S23-1 词表一致
def gate_vocab_consistency() -> dict:
    # 重筛模式(2026-08-11):零漂移门(v3.1↔v3.2)退役为登记差分门——现行冻结
    # 词表 v3.3 与 v3.2 的类型相关键差异必须恰等于 R7 登记的三项修订,不多不少。
    a = json.loads(F_V32.read_text(encoding="utf-8"))
    b = json.loads(F_V33.read_text(encoding="utf-8"))
    expected = {("T0", "dental_sub"): {"add": set(), "del": {"SCAP"}},
                ("T0", "transplant"): {"add": {"hematopoietic cell transplant",
                                               "hematopoietic cell transplantation"},
                                       "del": set()},
                ("T0_acro_case_sensitive", "TIC"): {"add": {"TIC", "TICs"},
                                                    "del": set()}}
    keys = ["T0", "T0_acro_case_sensitive", "T0_multilingual"]
    diff = {}
    for k in keys:
        ka, kb = a.get(k, {}), b.get(k, {})
        for g in sorted(set(ka) | set(kb)):
            ga, gb = set(ka.get(g, [])), set(kb.get(g, []))
            if ga != gb:
                diff[(k, g)] = {"add": gb - ga, "del": ga - gb}
    return {"pass": bool(diff == expected), "mode": "registered_delta(v3.2→v3.3,R7)",
            "expected": {f"{k}|{g}": {"add": sorted(v["add"]), "del": sorted(v["del"])}
                         for (k, g), v in expected.items()},
            "actual": {f"{k}|{g}": {"add": sorted(v["add"]), "del": sorted(v["del"])}
                       for (k, g), v in diff.items()},
            "note": "差异恰=R7 登记三项(SCAP 出 dental_sub/HCT 入 transplant/TIC 入大小写轨)方过"}


# ---------------------------------------------------------------- 门 G-S23-2 单测
def gate_unit_tests() -> dict:
    tests = json.loads(F_TESTS.read_text(encoding="utf-8"))["tests"]
    results = []
    for grp in tests:
        matcher, typ = grp["matcher"], grp["type"]
        outcomes, bad = [], []
        unknown = False
        for s in grp["strings"]:
            r = extract_one(s)
            if matcher == "any":
                hit = bool(r["fw"] | r["acro"] | r["ml"] | r["bare"] | r["plus"])
            elif matcher.startswith("fw:"):
                hit = matcher[3:] in r["fw"]
            elif matcher.startswith("acro:"):
                hit = matcher[5:] in r["acro"]
            elif matcher.startswith("bare:"):
                hit = matcher[5:] in r["bare"]
            elif matcher.startswith("plus:"):
                hit = matcher[5:] in r["plus"]
            else:
                results.append({"id": grp["id"], "pass": False, "gated": True,
                                "err": "未知 matcher"})
                unknown = True
                break
            want = typ in ("must_hit", "candidate_hit")
            outcomes.append(hit == want)
            if hit != want:
                bad.append(s)
        if unknown:
            continue
        gated = typ.startswith("must_")
        entry = {"id": grp["id"], "matcher": matcher, "type": typ,
                 "n": len(grp["strings"]), "gated": gated, "violations": bad}
        if gated:
            entry["pass"] = all(outcomes)
        else:
            # candidate_* 登记非门:current_fires=当前是否命中(候选串逐条)
            entry["pass"] = None
            entry["current_fires"] = [
                (not o) if typ == "candidate_reject" else o for o in outcomes]
        results.append(entry)
    gated_results = [r for r in results if r.get("gated")]
    return {"pass": bool(all(r["pass"] for r in gated_results)),
            "n_gated": len(gated_results), "detail": results}


# ---------------------------------------------------------------- 门 G-S23-3 生产复现
def gate_reproduction() -> dict:
    s12 = pd.read_parquet(F_S12, columns=["record_id", "title", "hit_t0",
                                          "hit_acro1", "hit_ml", "hit_classes"])
    for c in ("title", "hit_classes", "record_id"):
        if "str" in str(s12[c].dtype):
            s12[c] = s12[c].astype(object)
    sub = s12[s12.hit_t0 | s12.hit_acro1 | s12.hit_ml].reset_index(drop=True)
    tt = sub["title"].fillna("").map(lambda x: " ".join(str(x).split()))
    layers = extract_field(tt)
    n = len(sub)
    mine_sets = [set() for _ in range(n)]
    for key, lab, _fam in ORDERED:
        if key.startswith("bare:"):
            continue                      # 生产分支不记录 bare(T0 命中即 continue)
        for i in np.flatnonzero(layers[key].to_numpy()):
            mine_sets[i].add(lab)
    n_bad, examples = 0, []
    prod_classes = sub["hit_classes"].fillna("").to_numpy()
    rids = sub["record_id"].to_numpy()
    for i in range(n):
        prod = set(prod_classes[i].split(";")) if prod_classes[i] else set()
        if mine_sets[i] != prod:
            n_bad += 1
            if len(examples) < 5:
                examples.append({"record_id": str(rids[i]),
                                 "mine": sorted(mine_sets[i]), "prod": sorted(prod)})
    return {"pass": n_bad == 0, "n_records": int(n), "n_mismatch": n_bad,
            "examples": examples,
            "note": "title 通道 fw/acro/ml 逐记录集合复现 s12 hit_classes(生产)"}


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

    print("[S23] 门 G-S23-1 词表一致...", flush=True)
    g1 = gate_vocab_consistency()
    print(f"  {'[OK]' if g1['pass'] else '[FAIL]'} mode={g1['mode']} "
          f"actual={g1['actual']}", flush=True)

    print("[S23] 门 G-S23-2 单测...", flush=True)
    g2 = gate_unit_tests()
    n_bad = sum(1 for r in g2["detail"] if r.get("gated") and not r["pass"])
    print(f"  单测门控 {g2['n_gated']} 组,失败 {n_bad}", flush=True)
    for r in g2["detail"]:
        if r.get("gated") and not r["pass"]:
            print(f"  [FAIL] {r['id']}: {r.get('violations') or r.get('err')}", flush=True)
        elif not r.get("gated"):
            print(f"  [candidate] {r['id']}: current_fires={r['current_fires']}"
                  f"(登记非门)", flush=True)

    print("[S23] 门 G-S23-3 生产复现(s12 hit 记录)...", flush=True)
    g3 = gate_reproduction()
    print(f"  {'[OK]' if g3['pass'] else '[FAIL]'} 复现 {g3['n_records']:,} 记录,"
          f"不符 {g3['n_mismatch']}", flush=True)

    if not (g1["pass"] and g2["pass"] and g3["pass"]):
        print("[S23] 前置门未过,不写产物(退出 5)", flush=True)
        rpt = {"generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
               "gates": {"G-S23-1_vocab": g1, "G-S23-2_unit": g2, "G-S23-3_repro": g3},
               "all_pass": False}
        atomic_write_json(rpt, OUT_RPT)
        return 5

    # ---------------- 主抽取(S3 宇宙) ----------------
    print("[S23] S3 宇宙装配(s20 pyarrow 读 + s0 文本)...", flush=True)
    s20 = pd.read_parquet(F_S20, engine="pyarrow",
                          columns=["record_id", "system", "fy", "era", "tier",
                                   "group_v3", "post_M1_era"])
    for c in ("record_id", "system", "era", "tier", "group_v3"):
        s20[c] = s20[c].astype(object)
    s0 = pd.read_parquet(F_S0, columns=["record_id", "title", "anchor_text"])
    for c in ("title", "anchor_text"):
        if "str" in str(s0[c].dtype):
            s0[c] = s0[c].astype(object)
    df = s20.merge(s0, on="record_id", how="left", validate="1:1")
    n = len(df)
    title = df["title"].fillna("").map(lambda x: " ".join(str(x).split()))
    terms = df["anchor_text"].fillna("").astype(str)

    print(f"[S23] 双通道抽取({n:,} 行 x2 字段)...", flush=True)
    L_t = extract_field(title)
    L_a = extract_field(terms)

    print("[S23] 细类/族装配(列向量化)...", flush=True)
    type_title = build_label_strings(L_t, ORDERED, n)
    type_terms = build_label_strings(L_a, ORDERED, n)
    plus_title = build_label_strings(L_t, PLUS_ORDERED, n)
    plus_terms = build_label_strings(L_a, PLUS_ORDERED, n)
    famsets = build_family_sets(L_t, L_a, ORDERED, n)
    plus_famsets = build_family_sets(L_t, L_a, PLUS_ORDERED, n)
    famsets_plus = [a | b for a, b in zip(famsets, plus_famsets)]

    fams_l = [";".join(f for f in FAMILY_ORDER if f in s) for s in famsets]
    famsp_l = [";".join(f for f in FAMILY_ORDER if f in s) for s in famsets_plus]
    typed = np.array([bool(s) for s in famsets])
    n_families = np.array([len(s) for s in famsets], dtype=np.int64)
    generic_only = np.array([s == {"generic"} for s in famsets])
    fam_bool = {f: np.array([f in s for s in famsets]) for f in FAMILY_ORDER}

    ev_fw = tier_any(L_t, L_a, "fw:", n)
    ev_acro = tier_any(L_t, L_a, "acro:", n)
    ev_ml = tier_any(L_t, L_a, "ml:", n)
    ev_bare = tier_any(L_t, L_a, "bare:", n)
    plus_any = np.array([bool(s) for s in plus_famsets])
    nonbare_any = ev_fw | ev_acro | ev_ml
    via_bare_only = typed & ~nonbare_any
    via_plus_only = ~typed & plus_any

    # SCAP 唯源 dental_sub(v3.1 治理计量)
    scap_re = re.compile(r"\bSCAP\b", re.I)
    other_dental = re.compile(r"SHED|dental follicle stem", re.I)
    d_fw = L_t["fw:dental_sub"].to_numpy() | L_a["fw:dental_sub"].to_numpy()
    scap_any = (title.str.contains(scap_re) | terms.str.contains(scap_re)).to_numpy()
    other_any = (title.str.contains(other_dental) | terms.str.contains(other_dental)).to_numpy()
    acro_d = L_t["acro:dental"].to_numpy() | L_a["acro:dental"].to_numpy()
    scap_only = d_fw & scap_any & ~other_any & ~acro_d

    out = pd.DataFrame({"record_id": df["record_id"], "system": df["system"],
                        "type_title": type_title, "type_terms": type_terms,
                        "type_title_plus": plus_title, "type_terms_plus": plus_terms,
                        "fams": fams_l, "fams_plus": famsp_l,
                        "generic_only": generic_only,
                        "n_families": n_families,
                        "typed": typed,
                        "ev_fw": ev_fw, "ev_acro": ev_acro, "ev_ml": ev_ml,
                        "ev_bare": ev_bare,
                        "via_bare_only": via_bare_only, "via_plus_only": via_plus_only,
                        "scap_only_dental": scap_only})
    for f in FAMILY_ORDER:
        out[f"fam_{f}"] = fam_bool[f]
    for c in out.columns:
        if out[c].dtype == object:
            out[c] = out[c].astype(str)
    out.to_parquet(OUT_PARQUET, engine="fastparquet", index=False)
    print(f"[S23] 物化 {OUT_PARQUET.name} {len(out):,} 行", flush=True)

    # ---------------- G-S23-4 闭合 ----------------
    g4 = {"rows": int(len(out)),
          "rows_eq_s20": bool(len(out) == len(s20)),
          "rid_1to1": bool(out["record_id"].tolist() == s20["record_id"].tolist()),
          "no_nan_fams": bool(out["fams"].notna().all())}
    # 重筛模式(2026-08-11):v3.0 硬编码行数(116,840)退役为 baseline 信息块,
    # 断言只保留结构性门(与 s13 同规,4e6768b 先例);v3.3 预期 116,896。
    g4["baseline_v30_rows"] = 116_840
    g4["delta_vs_v30"] = g4["rows"] - 116_840
    g4["pass"] = bool(g4["rows_eq_s20"] and g4["rid_1to1"] and g4["no_nan_fams"])
    print(f"  {'[OK]' if g4['pass'] else '[FAIL]'} 闭合 rows={g4['rows']:,}", flush=True)

    # ---------------- 计数 ----------------
    print("[S23] 计数与族分布...", flush=True)
    work = df[["record_id", "system", "era", "group_v3", "post_M1_era"]].copy()
    work["typed"] = typed
    work["generic_only"] = generic_only
    work["t_typed"] = np.array([bool(x) for x in type_title])
    work["a_typed"] = np.array([bool(x) for x in type_terms])
    counts = {}
    for (sysn, grp), sub in work.groupby(["system", "group_v3"]):
        counts[f"{sysn}|{grp}"] = {
            "n": int(len(sub)),
            "typed": int(sub.typed.sum()),
            "typed_pct": round(float(sub.typed.mean()) * 100, 2),
            "generic_only": int(sub.generic_only.sum()),
            "ch_title_only": int((sub.t_typed & ~sub.a_typed).sum()),
            "ch_terms_only": int((~sub.t_typed & sub.a_typed).sum()),
            "ch_both": int((sub.t_typed & sub.a_typed).sum()),
            "ch_none": int((~sub.t_typed & ~sub.a_typed).sum()),
        }
    # 族 x 体系 x 时代(raw + post 加权;族聚合口径=F6 同规:记录含族即计)
    sys_arr = work.system.to_numpy()
    era_arr = work.era.to_numpy()
    post_arr = work.post_M1_era.to_numpy()
    fams_rep = {}
    for f in FAMILY_ORDER:
        col = fam_bool[f]
        entry = {}
        for sysn in ("NIH", "CORDIS"):
            for era in ("NIH_2014_2020", "NIH_2021_2026", "H2020", "HE"):
                m = col & (sys_arr == sysn) & (era_arr == era)
                if m.any():
                    entry[f"{sysn}|{era}"] = {"n": int(m.sum()),
                                              "post_sum": round(float(post_arr[m].sum()), 1)}
        fams_rep[f] = entry
    tiers = {"via_bare_only": int(via_bare_only.sum()),
             "via_plus_only": int(via_plus_only.sum()),
             "scap_only_dental": int(scap_only.sum())}
    combo = pd.Series([";".join(sorted(set((t + ";" + a).strip(";").split(";")) - {""}))
                       for t, a in zip(type_title, type_terms)])
    top_combo = combo[combo != ""].value_counts().head(20).to_dict()

    # ---------------- 复数缺口探针(全语料,运行时计算) ----------------
    print("[S23] 复数缺口探针(全语料)...", flush=True)
    s12t = pd.read_parquet(F_S12, columns=["record_id", "title", "hit_t0", "hit_acro1",
                                           "hit_ml", "hit_t1", "hit_t2", "hit_bare_acro"])
    grp = pd.read_parquet(F_GRP, columns=["record_id", "group_v3"])
    s12t = s12t.merge(grp, on="record_id", validate="1:1")
    tt_all = s12t["title"].fillna("").astype(str)
    anyhit = s12t[["hit_t0", "hit_acro1", "hit_ml", "hit_t1", "hit_t2",
                   "hit_bare_acro"]].any(axis=1).to_numpy()
    probe = {}
    for tok in [r"\biPSCs\b", r"\bneurospheres\b", r"\bgastruloids\b",
                r"\bblastoids\b", r"\bMuse cells\b", r"\bneoblasts\b"]:
        m = tt_all.str.contains(tok, regex=True).to_numpy()
        sil = m & ~anyhit
        probe[tok] = {"total": int(m.sum()), "title_silent": int(sil.sum()),
                      "silent_by_group": {str(k): int(v) for k, v in
                                          pd.Series(s12t.group_v3.to_numpy()[sil]).value_counts().items()}}

    gates = {"G-S23-1_vocab_consistency": g1, "G-S23-2_unit_tests": g2,
             "G-S23-3_production_reproduction": g3, "G-S23-4_closure": g4}
    all_pass = g1["pass"] and g2["pass"] and g3["pass"] and g4["pass"]

    rpt = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "purpose": "S23 stem_type 机械类型抽取器(v3.0 §9 前向登记;L_A 前置)",
        "taxonomy": {"classes": T0_CLASSES,
                     "note": "T0 24 类;T1/T2 非类型结构性排除=TIC/重编程陷阱免疫"},
        "evidence_tiers": {
            "fw": "T0 全词组(s0 import 同规)", "acro": "前缀缩写大小写敏感",
            "ml": "多语干词→generic", "bare": "裸缩写+守卫+同字段干语境(EPC→endothelial)",
            "plus": "机械复数扩展臂(L_A 双臂;默认不入 fams,增量计量)"},
        "divergence_register": [
            "bare MSC 学位守卫按意图实现(混合大小写 \\bMSc\\b 无 re.I + master of science);"
            "s0 生产 MSC_GUARD re.I 自匹配致 bare-MSC 分支死代码(保守方向,成员资格零回溯影响;v3.1 交叉引用)",
            "plus 臂=L_A 仪器层扩展,非甄选变更;组籍不动;变体清单见 plus_arm.additions",
            "SCAP→dental_sub 机械命中(v3.1 治理项,腿1 L1-0374);scap_only_dental 列计量",
            "'hematopoietic cell transplant' 变体漏网=S22 探针2 已登记项,本仪器 fw 同盲(词表同源);v3.1 裁定",
        ],
        "plus_arm": {"additions": PLUS_ADDED,
                     "default": "fams 不含 plus;fams_plus 为并集"},
        "counts": counts,
        "families": fams_rep,
        "family_aggregation_note": "族聚合=F6 同规:记录含族即计(多标签);generic_only=仅 generic",
        "tiers_increment": tiers,
        "top_combinations_s3": {str(k): int(v) for k, v in top_combo.items()},
        "plural_gap_probe": probe,
        "gates": gates,
        "all_pass": all_pass,
        "inputs_sha256": {
            "s0_corpus.parquet": sha256(F_S0),
            "s12_lexical.parquet": sha256(F_S12),
            "s20_cells.parquet": sha256(F_S20),
            "screening_groups_v3.parquet": sha256(F_GRP),
            "vocab_v3.1": sha256(F_V31), "vocab_v3.2": sha256(F_V32),
            "s23_type_unit_tests.json": sha256(F_TESTS),
        },
        "elapsed_min": round((time.time() - t0) / 60, 1),
    }
    atomic_write_json(rpt, OUT_RPT)
    print(f"[S23] 门全过={all_pass};产物 s23_stem_types.parquet + "
          f"s23_stem_types_report.json({rpt['elapsed_min']} min)", flush=True)
    return 0 if all_pass else 5


if __name__ == "__main__":
    sys.exit(main())
