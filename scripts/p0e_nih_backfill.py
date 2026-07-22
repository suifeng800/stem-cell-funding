# -*- coding: utf-8 -*-
"""
P0-E NIH 2014–2016 回补(阶段 0 先行阻断项)【难度:中 | 外部依赖:E2 RePORTER API】
==================================================================================

设计依据:STEM_CELL_FULLCHAIN_DESIGN_2026-07-22 §3.3(P0-E)/§3.4(语料嵌入增量)。
时间窗扩展:母管道 v3 = NIH 2017–2026 + CORDIS 2014–2027;本计划主口径
2014–2025 完整年(D4),NIH 侧缺 2014–2016——**本步将其补齐并产出 v4**。

内容
----
1. RePORTER API v2 全宇宙拉取 FY2014–2016 × 25 IC(≈75 单元,预计
   ~210–225K 记录):复用母管道 P0 设施与参数(财年×IC 分页,超 9K 按
   活动代码首字母组拆;本步新增**二级细分**——首字母组仍超限时按完整
   活动代码逐码拆,杜绝 10K 墙截断);断点续跑(.done)、限速、指数退避。
2. 新记录处理(与 P0 同构):测量式去重(同 appl_id=真重复剔除;同键
   不同 appl_id=合法多记录保留计数)、机制过滤、$1 占位剔除、Z 系院内
   旗标(in_main=False 保留)、tier(formal TIER1_CODES 规则,经 G1c
   在 v3 上复现校验后施用)、Tier2 子类、簇 id、金额(财年拨款=年化)。
3. v4 装配:v3 全量行原样冻结继承 + 新 NIH 行追加(row_id 自
   v3 nih 最大值续编);CORDIS 行 in_main_analysis 依 2014–2025 窗口
   **重旗标**(v3 为 2017–2025 口径——v3 文件不动,v4 是新文件);
   cordis_project_years 按 [2014,2026] 重新展开(母管道版 clip 于 2017)。

出口门 G1 重验(设计 §3.3,阻断)
-------------------------------
- G1a:2014–2016 逐年 |API 父单元计数和 − 去重后拉取行数| ≤ ±200(沿用 P0 标准);
- G1b:新记录 appl_id 非空率 = 100%(API 原生,结构性校验);
- G1c:tier 规则在 v3 NIH(2017–2026)上的复现率 ≥ 0.999(规则可信任后才
  施用于新记录——「测量而非假设」纪律的延伸);
- G1d:零未解拉取截断(无任何 kept<total 的 10K 墙残留单元)。

金额交叉核验说明:2017–2026 的「本地 v2 CSV vs API」一致率 0.999834 由
v3 报告继承;2014–2016 无对应本地文件,独立批量源 ExPORTER
(exporter.nih.gov)2026-07-22 实测 DNS 不可达(探针入报告)——新记录金额
以 API 为唯一来源,逐年汇总统计入报告备查,降级如实声明。

产物
----
- cache/reporter_universe_2014_2016/*.jsonl(.done)   拉取缓存(断点续跑)
- data/nih_2014_2016_records.parquet                 新记录(处理后,同 v3 模式)
- data/analytical_dataset_v4.parquet                 v3 + 新行(2014–2026 全窗)
- data/appl_id_backfill_v4.parquet                   v3 回补表 + 新行(native_api)
- data/cordis_project_years_v4.parquet               CORDIS 项目×年(2014–2026)
- output/reports/p0e_report.json                     全部计数/对账/门判定

用法:
    python scripts/p0e_nih_backfill.py                # 全流程(拉取可断点续跑)
    python scripts/p0e_nih_backfill.py --pull-only    # 只拉 RePORTER 宇宙
    python scripts/p0e_nih_backfill.py --skip-pull    # 用已拉缓存做后续
    python scripts/p0e_nih_backfill.py --pull-only --only-cells FIC:2014,NCI:2014
退出码:0=成功(G1 过);2=用法错误;4=外部资源失败(可续跑);5=G1 未过(停)。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import sc_config as config  # noqa: E402

tp_p0 = config.tp_p0
norm_text = tp_p0.norm_text
core_project_num = tp_p0.core_project_num
activity_from_project_num = tp_p0.activity_from_project_num
atomic_write_parquet = tp_p0.atomic_write_parquet
atomic_write_json = tp_p0.atomic_write_json
ACTIVITY_CATALOG = tp_p0.ACTIVITY_CATALOG

# ---------------------------------------------------------------- 路径

UNIVERSE_DIR     = config.CACHE_DIR / "reporter_universe_2014_2016"
UNIVERSE_PARQUET = config.CACHE_DIR / "reporter_universe_2014_2016.parquet"
NEW_RECORDS      = config.DATA_DIR / "nih_2014_2016_records.parquet"
DATASET_V4       = config.DATA_DIR / "analytical_dataset_v4.parquet"
BACKFILL_V4      = config.DATA_DIR / "appl_id_backfill_v4.parquet"
PY_V4            = config.DATA_DIR / "cordis_project_years_v4.parquet"
REPORT_PATH      = config.REPORT_DIR / "p0e_report.json"
PULL_SUMMARY     = config.REPORT_DIR / "p0e_pull_summary.json"

V3_DATASET  = config.READONLY_INPUTS["tp_analytical_v3"]
V3_BACKFILL = config.READONLY_INPUTS["tp_appl_id_backfill"]
V3_DURATIONS = config.READONLY_INPUTS["tp_cordis_durations"]
V3_PY       = config.READONLY_INPUTS["tp_cordis_project_years"]
V3_P0_REPORT = config.READONLY_INPUTS["tp_p0_report"]

# ---------------------------------------------------------------- A. 拉取(断点续跑;二级细分)

_session: requests.Session | None = None


def api_query(payload: dict) -> dict:
    global _session
    if _session is None:
        _session = requests.Session()
    last_err = None
    for attempt in range(config.REPORTER_MAX_RETRY):
        time.sleep(config.REPORTER_REQ_INTERVAL)
        try:
            r = _session.post(config.REPORTER_API, json=payload, timeout=60)
            if r.status_code == 200:
                return r.json()
            last_err = f"HTTP {r.status_code}: {r.text[:200]}"
        except requests.RequestException as e:
            last_err = f"{type(e).__name__}: {e}"
        wait = 2 ** attempt * 2
        print(f"[pull] 重试 {attempt + 1}/{config.REPORTER_MAX_RETRY}"
              f"({last_err}),{wait}s 后重试", flush=True)
        time.sleep(wait)
    raise RuntimeError(f"RePORTER 查询重试耗尽:{last_err}")


def cell_query(fy: int, ic: str, activity_codes: list[str] | None,
               limit: int, offset: int) -> dict:
    criteria: dict = {"fiscal_years": [fy], "agencies": [ic]}
    if activity_codes:
        criteria["activity_codes"] = activity_codes
    return api_query({"criteria": criteria,
                      "include_fields": config.REPORTER_INCLUDE_FIELDS,
                      "limit": limit, "offset": offset})


def pull_cell(fy: int, ic: str, activity_codes: list[str] | None,
              tag: str, known_total: int | None = None) -> dict:
    """拉一个单元(可断点;.done 存在即跳过)。"""
    done = UNIVERSE_DIR / f"{tag}.done"
    jl = UNIVERSE_DIR / f"{tag}.jsonl"
    if done.exists():
        return json.loads(done.read_text(encoding="utf-8"))
    total = known_total
    if total is None:
        total = int(cell_query(fy, ic, activity_codes, 1, 0)["meta"]["total"])
    with open(jl, "w", encoding="utf-8") as f:
        offset = 0
        while offset < total and offset < 10_000:
            page = cell_query(fy, ic, activity_codes, config.REPORTER_PAGE_SIZE, offset)
            rows = page.get("results", [])
            if not rows:
                break
            for rec in rows:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            offset += len(rows)
    kept = sum(1 for _ in open(jl, encoding="utf-8"))
    meta = {"tag": tag, "fy": fy, "ic": ic,
            "activity_codes": activity_codes or [], "total": total, "kept": kept}
    done.write_text(json.dumps(meta), encoding="utf-8")
    return meta


def pull_cell_split(fy: int, ic: str, parent_total: int,
                    anomalies: list, split_cells: list) -> tuple[int, int]:
    """父单元超限:一级=活动代码首字母组;组仍超限→二级=完整活动代码逐码
    (母管道 P0 仅一级,2014–2016 老财年分布更集中,二级兜底杜绝 10K 墙)。
    返回 (Σ子单元total, Σkept)。"""
    sum_total = sum_kept = 0
    level2 = []
    for letter, codes in ACTIVITY_CATALOG.items():
        sub_total = int(cell_query(fy, ic, codes, 1, 0)["meta"]["total"])
        if sub_total <= config.REPORTER_CELL_SPLIT_AT:
            meta = pull_cell(fy, ic, codes, f"{fy}_{ic}_L{letter}", known_total=sub_total)
            sum_total += meta["total"]; sum_kept += meta["kept"]
            if meta["kept"] < meta["total"]:
                anomalies.append({"cell": f"{fy}_{ic}_L{letter}",
                                  "total": meta["total"], "kept": meta["kept"],
                                  "action": "截断:首字母组超 10K 墙(G1d 未解)"})
        else:
            # 二级细分:逐完整活动代码
            for code in codes:
                meta = pull_cell(fy, ic, [code], f"{fy}_{ic}_L{letter}_{code}")
                sum_total += meta["total"]; sum_kept += meta["kept"]
                if meta["kept"] < meta["total"]:
                    anomalies.append({"cell": f"{fy}_{ic}_L{letter}_{code}",
                                      "total": meta["total"], "kept": meta["kept"],
                                      "action": "截断:单活动代码超 10K 墙(G1d 未解)"})
            level2.append({"letter": letter, "sub_total": sub_total})
    split_cells.append({"cell": f"{fy}_{ic}", "parent_total": parent_total,
                        "split_sum": sum_total, "level2_letters": level2})
    if sum_total != parent_total:
        # 词表外活动代码差额(母管道 N9 先例):合并父单元前 10K 页兜底,
        # 残差记 anomaly;appl_id 去重在下游统一执行
        anomalies.append({"cell": f"{fy}_{ic}", "parent_total": parent_total,
                          "split_sum": sum_total,
                          "action": "词表外代码差额:合并父单元前10K页兜底"})
        meta = pull_cell(fy, ic, None, f"{fy}_{ic}", known_total=parent_total)
        sum_kept += meta["kept"]
    return sum_total, sum_kept


def pull_universe(only_cells: set[str] | None = None, max_cells: int = 0) -> dict:
    UNIVERSE_DIR.mkdir(parents=True, exist_ok=True)
    anomalies, cells_done, split_cells = [], 0, []
    sum_total = sum_kept = 0
    parent_totals: dict[str, int] = {}
    for fy in config.BACKFILL_YEARS:
        for ic in config.NIH_ICS:
            if only_cells and f"{ic}:{fy}" not in only_cells:
                continue
            if max_cells and cells_done >= max_cells:
                summary = {"cells_done": cells_done, "note": "max_cells 截断(调试)"}
                atomic_write_json(summary, PULL_SUMMARY)
                return summary
            parent_total = int(cell_query(fy, ic, None, 1, 0)["meta"]["total"])
            parent_totals[f"{fy}_{ic}"] = parent_total
            if parent_total <= config.REPORTER_CELL_SPLIT_AT:
                meta = pull_cell(fy, ic, None, f"{fy}_{ic}", known_total=parent_total)
                sum_total += meta["total"]; sum_kept += meta["kept"]
                if meta["kept"] < meta["total"]:
                    anomalies.append({"cell": f"{fy}_{ic}",
                                      "total": meta["total"], "kept": meta["kept"],
                                      "action": "截断:单单元超 10K 墙(G1d 未解)"})
            else:
                st, sk = pull_cell_split(fy, ic, parent_total, anomalies, split_cells)
                sum_total += st; sum_kept += sk
            cells_done += 1
            if cells_done % 10 == 0:
                print(f"[pull] {cells_done} 单元完成,累计 {sum_kept:,} 条", flush=True)
    summary = {"cells_done": cells_done, "sum_total": sum_total,
               "sum_kept": sum_kept, "split_cells": split_cells,
               "parent_totals": parent_totals,
               "anomalies": anomalies,
               "sum_kept_semantics": ("原始拉取计数,含拆分单元间重叠与父单元前10K页"
                                      "兜底的重叠;唯一记录数以下游 appl_id 去重后为准"
                                      "(母管道 N7 口径)"),
               "finished_at": time.strftime("%Y-%m-%d %H:%M:%S")}
    atomic_write_json(summary, PULL_SUMMARY)
    print(f"[pull] 完成:{cells_done} 单元,{sum_kept:,}/{sum_total:,} 条", flush=True)
    return summary


# ---------------------------------------------------------------- B. 全宇宙表 → 新记录


def build_universe_table() -> pd.DataFrame:
    """jsonl → 窄表(terms/pref_terms 长文本不进表,母管道 ArrowMemoryError 教训;
    jsonl 缓存保留全字段,后续检索锚/P5 可按 appl_id 取)。"""
    files = sorted(UNIVERSE_DIR.glob("*.jsonl"))
    if not files:
        raise RuntimeError(f"无拉取缓存:{UNIVERSE_DIR}(先运行不带 --skip-pull 的全流程)")
    frames = []
    for jl in files:
        rows = []
        with open(jl, encoding="utf-8") as f:
            for line in f:
                r = json.loads(line)
                rows.append({
                    "appl_id": r.get("appl_id"),
                    "project_num": r.get("project_num") or "",
                    "fy": r.get("fiscal_year"),
                    "title": r.get("project_title") or "",
                    "org": (r.get("organization") or {}).get("org_name", ""),
                    "activity_code": r.get("activity_code") or "",
                    "award_amount": r.get("award_amount"),
                    "ic": ((r.get("agency_ic_admin") or {}).get("abbreviation") or ""),
                })
        frames.append(pd.DataFrame(rows))
    df = pd.concat(frames, ignore_index=True)
    before = len(df)
    df = df.drop_duplicates(subset=["appl_id"]).reset_index(drop=True)
    print(f"[universe] {before:,} 行 → 去 appl_id 重复后 {len(df):,} 行", flush=True)
    atomic_write_parquet(df, UNIVERSE_PARQUET)
    return df


def process_new_records(uni: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """API 原生记录 → 与 v3 NIH 同模式的处理后行(P0 process_nih 同构,
    差异:数据即全宇宙,无本地 CSV join——appl_id 结构性完备)。"""
    df = uni.copy()
    df["nt"] = df["title"].map(norm_text)
    df["no"] = df["org"].map(lambda s: norm_text(s, upper=True))
    df["core_num"] = df["project_num"].map(
        lambda p: core_project_num(p) if isinstance(p, str) else None)
    fp_hash = [hashlib.sha1(f"{t}|{o}".encode()).hexdigest()[:16]
               for t, o in zip(df["nt"], df["no"])]
    df["cluster_id"] = ["PN|" + c if isinstance(c, str) and c else "FP|" + h
                        for c, h in zip(df["core_num"], fp_hash)]

    code = df["activity_code"].fillna("").str.strip()
    mech_excl = code.isin(config.MECHANISM_EXCLUDE_CODES)
    placeholder = df["award_amount"] == config.NIH_PLACEHOLDER_AMOUNT
    amount_na = df["award_amount"].isna()
    intramural = code.str.startswith(config.INTRAMURAL_CODE_PREFIX)
    zia = code == "ZIA"

    # 测量式去重:appl_id 全有 → 同 appl_id=真重复(已在 build_universe_table
    # 剔除,此处计数复核);同键不同 appl_id=合法多记录,保留单列
    key = df["nt"] + "|" + df["no"] + "|" + df["fy"].astype(str)
    dup_appl = df["appl_id"].duplicated()
    legit_multi = int(key.duplicated(keep=False).sum())
    is_dup = dup_appl  # 防御性:理论上全 False

    tier = code.map(config.classify_nih_tier)
    sub = pd.Series("sr_other", index=df.index, dtype=object)
    sub[code.str.startswith(("U", "P"))] = "up_cooperative"
    sub[code.str.startswith(("K", "F", "T"))] = "kft_training"
    sub[tier == "tier1"] = "research_project"
    sub[intramural] = "intramural"

    drop = mech_excl | placeholder | amount_na | is_dup
    kept = df[~drop].reset_index(drop=True)
    kept_code = kept["activity_code"].fillna("").str.strip()
    kept_intra = kept_code.str.startswith(config.INTRAMURAL_CODE_PREFIX)
    kept_tier = kept_code.map(config.classify_nih_tier)
    kept_sub = sub[~drop.to_numpy()].reset_index(drop=True)

    out = pd.DataFrame({
        "system": "nih",
        "row_id": -1,   # 占位,装配时续编
        "year": kept["fy"].astype("Int64"),
        "title": kept["title"], "acronym": "", "org": kept["org"],
        "ic": kept["ic"], "activity_code": kept_code, "funding_scheme": "",
        "tier": kept_tier, "subclass": kept_sub,
        "appl_id": kept["appl_id"].astype("Int64"),
        "project_num": kept["project_num"],
        "cluster_id": kept["cluster_id"],
        "amount_raw": kept["award_amount"].astype(float),
        "amount_annual": kept["award_amount"].astype(float),
        "amount_source": "reporter_api_fy_award",
        "currency": "USD",
        "is_intramural": kept_intra.to_numpy(),
        "is_zia": (kept_code == "ZIA").to_numpy(),
        "is_incomplete_year": False,
        "in_main_analysis": (~kept_intra).to_numpy(),   # 2014–2016 全在主窗口
    })
    stats = {
        "rows_pulled_unique_applid": int(len(df)),
        "appl_id_nonnull_rate": float(df["appl_id"].notna().mean()),
        "dup_applid_residual": int(dup_appl.sum()),
        "legit_multi_records_kept": legit_multi,
        "mechanism_excluded": int(mech_excl.sum()),
        "placeholder_amount_dropped": int(placeholder.sum()),
        "amount_na_dropped": int(amount_na.sum()),
        "intramural_rows": int(intramural.sum()),
        "of_which_zia": int(zia.sum()),
        "rows_kept": int(len(out)),
        "rows_by_fy": {int(k): int(v) for k, v in out.groupby("year").size().items()},
        "amount_by_fy_usd": {int(k): float(v) for k, v
                             in out.groupby("year")["amount_raw"].sum().items()},
        "tier_counts_in_main": out[out["in_main_analysis"]]["tier"]
            .value_counts().to_dict(),
        "subclass_counts_in_main": out[out["in_main_analysis"]]["subclass"]
            .value_counts().to_dict(),
    }
    return out, stats


# ---------------------------------------------------------------- C. G1 各分量


def gate_g1a_reconcile(uni: pd.DataFrame, pull: dict) -> dict:
    """逐年 |API 父单元计数和 − 去重后拉取行数| ≤ ±200(P0 沿用标准)。"""
    parent = pull.get("parent_totals", {})
    by_fy_api: dict[int, int] = {}
    for tag, total in parent.items():
        fy = int(tag.split("_")[0])
        by_fy_api[fy] = by_fy_api.get(fy, 0) + int(total)
    by_fy_pulled = uni.groupby("fy").size().to_dict()
    rows = {}
    ok_all = True
    for fy in config.BACKFILL_YEARS:
        api_n = by_fy_api.get(fy, 0)
        got_n = int(by_fy_pulled.get(fy, 0))
        diff = api_n - got_n
        ok = abs(diff) <= config.G1_FY_RECONCILE_TOL
        ok_all &= ok
        rows[str(fy)] = {"api_parent_total": api_n, "pulled_unique": got_n,
                         "diff": int(diff), "within_tol": bool(ok)}
    return {"tolerance": config.G1_FY_RECONCILE_TOL, "by_fy": rows, "pass": bool(ok_all)}


def gate_g1c_tier_reproduction(v3: pd.DataFrame) -> dict:
    """tier 规则在 v3 NIH 上的复现率(规则可信任后才施用于新记录)。"""
    nih = v3[v3["system"] == "nih"]
    repro = nih["activity_code"].map(config.classify_nih_tier)
    match = (repro.to_numpy() == nih["tier"].to_numpy())
    by_fy = (pd.Series(match).groupby(nih["year"].to_numpy()).mean())
    rate = float(match.mean())
    return {"threshold": config.G1_TIER_REPRODUCTION,
            "reproduction_rate": rate,
            "by_fy": {int(k): float(v) for k, v in by_fy.items()},
            "mismatches": int((~match).sum()),
            "pass": rate >= config.G1_TIER_REPRODUCTION}


def gate_g1d_truncations(pull: dict) -> dict:
    """零未解 10K 墙截断(kept<total 的单元全部经二级细分消解或兜底登记)。"""
    unresolved = [a for a in pull.get("anomalies", [])
                  if "G1d 未解" in a.get("action", "")]
    return {"unresolved": unresolved, "pass": len(unresolved) == 0,
            "note": "词表外代码差额的父单元兜底为母管道 N9 先例,登记不阻断"}


# ---------------------------------------------------------------- D. v4 装配


def assemble_v4(new_nih: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame,
                                                pd.DataFrame, dict]:
    v3 = pd.read_parquet(V3_DATASET, engine="fastparquet")
    v3_nih_max = int(v3.loc[v3["system"] == "nih", "row_id"].max())
    new_nih = new_nih.copy()
    new_nih["row_id"] = range(v3_nih_max + 1, v3_nih_max + 1 + len(new_nih))

    # CORDIS in_main 重旗标:2017–2025(v3)→ 2014–2025(v4 口径;v3 文件不动)
    v4 = v3.copy()
    cm = v4["system"] == "cordis"
    old_main = int(v4.loc[cm, "in_main_analysis"].sum())
    new_flag = (v4.loc[cm, "year"].between(config.YEAR_MIN, config.YEAR_MAX_MAIN)
                .fillna(False).astype(bool))
    v4.loc[cm, "in_main_analysis"] = new_flag.to_numpy()
    cordis_reflag = {"v3_in_main": old_main,
                     "v4_in_main": int(new_flag.sum()),
                     "added_2014_2016_starts": int(new_flag.sum() - old_main)}

    v4 = pd.concat([v4, new_nih[v3.columns]], ignore_index=True)

    # backfill_v4 = v3 回补表 + 新行(native_api)
    bf3 = pd.read_parquet(V3_BACKFILL, engine="fastparquet")
    bf_new = pd.DataFrame({
        "row_id": new_nih["row_id"].to_numpy(),
        "fy": new_nih["year"].astype("Int64").to_numpy(),
        "ic": new_nih["ic"].to_numpy(),
        "appl_id": new_nih["appl_id"].to_numpy(),
        "project_num": new_nih["project_num"].to_numpy(),
        "core_num": new_nih["project_num"].map(
            lambda p: core_project_num(p) if isinstance(p, str) else None).to_numpy(),
        "cluster_id": new_nih["cluster_id"].to_numpy(),
        "join_confidence": "native_api",
        "n_candidates": 1,
    })
    bf4 = pd.concat([bf3, bf_new], ignore_index=True)

    # cordis_project_years v4:[2014,2026] 展开(母管道版 clip 于 2017)
    cordis = v4[v4["system"] == "cordis"].reset_index(drop=True)
    dur = pd.read_parquet(V3_DURATIONS, engine="fastparquet")
    cm2 = cordis.copy()
    cm2["projectID"] = pd.to_numeric(cm2["project_num"], errors="coerce").astype("Int64")
    cm2 = cm2.merge(dur[["projectID", "start", "end"]], on="projectID",
                    how="left", validate="1:1")
    start, end = cm2["start"], cm2["end"]
    valid = start.notna() & end.notna()
    sy = start.dt.year.clip(lower=config.YEAR_MIN)
    ey = end.dt.year.clip(upper=config.INCOMPLETE_YEAR)
    m = valid & (ey >= sy) & (ey >= config.YEAR_MIN) & \
        (start.dt.year <= config.INCOMPLETE_YEAR)
    if m.any():
        cnt = (ey[m] - sy[m] + 1).astype(int)
        rep = np.repeat(np.flatnonzero(m.to_numpy()), cnt.to_numpy())
        yrs = np.concatenate([np.arange(s_, e_ + 1)
                              for s_, e_ in zip(sy[m].tolist(), ey[m].tolist())])
        py = pd.DataFrame({"projectID": cm2["projectID"].to_numpy()[rep],
                           "year": yrs.astype("int32"),
                           "amount_annual": cm2["amount_annual"].to_numpy()[rep]})
    else:
        py = pd.DataFrame({"projectID": pd.Series(dtype="Int64"),
                           "year": pd.Series(dtype=int),
                           "amount_annual": pd.Series(dtype=float)})
    py3 = pd.read_parquet(V3_PY, engine="fastparquet")
    stats = {
        "v3_rows": int(len(v3)), "new_nih_rows": int(len(new_nih)),
        "v4_rows": int(len(v4)),
        "cordis_reflag": cordis_reflag,
        "in_main_by_system": {k: int(v) for k, v in
                              v4.groupby("system")["in_main_analysis"].sum().items()},
        "backfill_v4_rows": int(len(bf4)),
        "project_years_v4": {"rows": int(len(py)),
                             "projects": int(py["projectID"].nunique()),
                             "year_min": int(py["year"].min()) if len(py) else None,
                             "year_max": int(py["year"].max()) if len(py) else None,
                             "v3_rows_for_compare": int(len(py3))},
        "row_id_continuity": {"v3_nih_max": v3_nih_max,
                              "new_nih_min": int(new_nih["row_id"].min()),
                              "new_nih_max": int(new_nih["row_id"].max())},
    }
    return v4, bf4, py, stats


# ---------------------------------------------------------------- E. 主流程


def main() -> int:
    ap = argparse.ArgumentParser(description="P0-E NIH 2014–2016 回补")
    ap.add_argument("--pull-only", action="store_true")
    ap.add_argument("--skip-pull", action="store_true")
    ap.add_argument("--only-cells", type=str, default="")
    ap.add_argument("--max-cells", type=int, default=0)
    args = ap.parse_args()
    config.ensure_dirs()

    only = {s.strip() for s in args.only_cells.split(",") if s.strip()} or None
    if only and not args.pull_only:
        print("[P0-E] --only-cells 仅用于拉取调试,须与 --pull-only 同用", file=sys.stderr)
        return 2

    t0 = time.time()
    if not args.skip_pull:
        try:
            pull_universe(only_cells=only, max_cells=args.max_cells)
        except RuntimeError as e:
            print(f"[P0-E][FATAL] {e}(已拉部分有断点,重跑可续)", file=sys.stderr)
            return 4
    if args.pull_only:
        return 0

    if args.skip_pull and UNIVERSE_PARQUET.exists():
        uni = pd.read_parquet(UNIVERSE_PARQUET, engine="fastparquet")
    else:
        uni = build_universe_table()

    new_nih, new_stats = process_new_records(uni)
    v3 = pd.read_parquet(V3_DATASET, engine="fastparquet")
    pull = json.loads(PULL_SUMMARY.read_text(encoding="utf-8")) \
        if PULL_SUMMARY.exists() else {"anomalies": [], "parent_totals": {}}

    # ---- G1 四门
    g1a = gate_g1a_reconcile(uni, pull)
    g1b = {"threshold": 1.0, "rate": new_stats["appl_id_nonnull_rate"],
           "pass": new_stats["appl_id_nonnull_rate"] == 1.0}
    g1c = gate_g1c_tier_reproduction(v3)
    g1d = gate_g1d_truncations(pull)
    gate_pass = all(g["pass"] for g in (g1a, g1b, g1c, g1d))

    v4, bf4, py, asm_stats = assemble_v4(new_nih)

    atomic_write_parquet(new_nih, NEW_RECORDS)
    atomic_write_parquet(v4, DATASET_V4)
    atomic_write_parquet(bf4, BACKFILL_V4)
    atomic_write_parquet(py, PY_V4)

    inputs_sha = {}
    if config.MANIFEST_PATH.exists():
        man = json.loads(config.MANIFEST_PATH.read_text(encoding="utf-8"))["inputs"]
        inputs_sha = {k: v.get("sha256") for k, v in man.items()}

    v3_p0 = json.loads(V3_P0_REPORT.read_text(encoding="utf-8"))
    report = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "elapsed_min": round((time.time() - t0) / 60, 1),
        "design_ref": "STEM_CELL_FULLCHAIN_DESIGN_2026-07-22 §3.3 (P0-E)",
        "inputs_sha256": inputs_sha,
        "pull": pull,
        "new_records": new_stats,
        "assemble": asm_stats,
        "gate_G1": {
            "G1a_fy_reconcile": g1a,
            "G1b_applid_structural": g1b,
            "G1c_tier_reproduction": g1c,
            "G1d_no_unresolved_truncation": g1d,
            "pass": gate_pass,
            "inherited_v3": {
                "coverage_2017_2026": v3_p0["gate_G1"]["coverage"],
                "amount_crosscheck_agree_rate":
                    v3_p0["nih"]["amount_crosscheck"]["agree_rate"],
                "note": "2017–2026 段的 join 覆盖率与金额交叉核验由 v3 报告继承"},
        },
        "amount_crosscheck_2014_2016": {
            "status": "degraded_no_independent_local_source",
            "exporter_probe": {"host": "exporter.nih.gov", "at": "2026-07-22",
                               "result": "DNS 不可达(getaddrinfo 11001),"
                                         "RePORTER_PRJ_C_FY2014–2016.zip 无法获取"},
            "note": "新记录金额以 RePORTER API 为唯一来源;逐年汇总统计见 "
                    "new_records.amount_by_fy_usd 备查。2017–2026 段的 "
                    "0.999834 一致率先例仅适用于有本地 CSV 的年份。",
        },
        "notes": [
            "v3 文件未动(冻结留作 2017–2025 口径复现);v4 为新文件",
            "CORDIS in_main 依 2014–2025 窗口重旗标(v4 内),见 assemble.cordis_reflag",
            "cordis_project_years_v4 按 [2014,2026] 展开;母管道版 clip 于 2017,不适用于本计划窗口",
            "新记录 join_confidence=native_api(API 原生 appl_id,无 join 不确定性)",
        ],
    }
    atomic_write_json(report, REPORT_PATH)
    print(f"[P0-E] G1 {'通过' if gate_pass else '未过,停'}:"
          f" G1a={g1a['pass']} G1b={g1b['pass']} G1c={g1c['pass']} G1d={g1d['pass']}"
          f" | 新记录 {new_stats['rows_kept']:,} 行 | v4 {asm_stats['v4_rows']:,} 行",
          flush=True)
    return 0 if gate_pass else 5


if __name__ == "__main__":
    raise SystemExit(main())
