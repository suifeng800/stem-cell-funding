# -*- coding: utf-8 -*-
"""
P0 数据层正本清源【难度:中 | 外部依赖:E2 RePORTER API】
=========================================================

目标:在进入任何文本分析之前,把统计单位、去重、金额、可比性四类
数据层问题一次性解决(改进方案 §四 P0;评审 §四 C 类正面处理项)。

内容
----
1. appl_id / project_num 回补(E2,已核实可行):
   RePORTER API v2(免费、无认证),按财年分页全量拉取
   (config.REPORTER_API,PAGE_SIZE=500),以「标题+机构+财年」为 join 键
   回补到 NIH 731K 记录;限速与指数退避重试;回补过程断点续跑。
2. 项目级去重:同 project_num 核心号族合并识别(评审 C7:47,809 条
   同(标题,机构,财年)重复);生成簇 id,供 P3 项目级 cluster bootstrap。
3. ZIA 院内研究(23,039 条):从主分析剔除,附录单独描述
   (CORDIS 无院内对应物,评审 C8)。
4. 金额修复落地:NIH $1 占位(1,719 条)剔除;CORDIS 改用
   ecMaxContribution 并按工期年化(totalCost=0 占 22%,评审 C9);
   机制过滤(已修)复核确认。
5. Tier2 子机制重分类(评审 §四.1.2):
   NIH 侧拆 K/F/T 培训、U/P 合作、S/R 其他;CORDIS 侧拆 MSCA、SME、其他;
   跨体系可比子类仅「人才培养」(K/F/T ↔ MSCA),其余明示无对应物。
6. 2026 不完整年标记(config.INCOMPLETE_YEAR;主分析剔除,仅进敏感性)。

产出
----
- data/appl_id_backfill.parquet      (回补映射表 + join 置信度)
- data/analytical_dataset_v3.parquet (去重 + 簇 id + 年化金额 + 子类标签 + 年份标记)
- data/cordis_project_years.parquet  (CORDIS 项目×年展开,P6 时序层用,审查 B3)
- output/reports/p0_report.json      (全部处置的计数与覆盖率,运行时计算,禁硬编码)

出口门 G1(阻断):appl_id 回补覆盖率 ≥ config.APPLID_COVERAGE_GATE(0.95);
去重/金额/ZIA/Tier2 处置计数全部入报告。

纪律:绝不回写 formal/data 只读输入;新产物一律写本工作区 data/。

实现注记(2026-07-20)
--------------------
- RePORTER API offset 硬上限 10,000(实测 offset=10500 返回空)。财年×IC
  单元超 config.REPORTER_CELL_SPLIT_AT 时按活动代码首字母组拆分,
  子单元计数之和与父单元对账;对不上则合并父单元前 10K 页兜底,
  残差记入报告 cell_split_anomalies——不完整是可检测的,不静默。
- 去重是「测量」而非「假设」:同 appl_id 重复 = 真重复,剔除;
  同(标题,机构,财年)键但 appl_id 不同 = 主研+补充资助等合法多记录,
  保留并在报告单列(评审 C7 的 47,809 因此首次被分解为真假重复)。
- 院内研究:Z 系活动代码全部为院内项目(ZIA 23,039 + 其他 Z 3,446),
  一律 in_main=False;ZIA 单列计数以对齐评审口径。
- CORDIS 工期:主源 = 本地原始转储 project.csv(cordis_data,与 combined_clean
  同批下载同 vintage;覆盖 16,846/16,846=100% 实测);EURIO KG 仅交叉核对
  (endDate 差异中位数与 >30 天计数入报告;旧在线地址已 404,本地转储
  即当日该文件。审查补记:初版误以 formal/data 残镜为全部,经用户质询
  发现 cordis_data 完整正本后改正)。
- 金额权重:NIH=财年拨款(USD),CORDIS=ecMaxContribution/工期(EUR);
  体系内归一化,跨体系加权分布比较无需汇率(改进方案 §六.11 口径)。

用法:
    python scripts/p0_data_foundation.py                # 全流程(拉取可断点续跑)
    python scripts/p0_data_foundation.py --pull-only    # 只拉 RePORTER 全宇宙
    python scripts/p0_data_foundation.py --skip-pull    # 用已拉缓存做后续(开发)
    python scripts/p0_data_foundation.py --pull-only --only-cells FIC:2024
退出码:0=成功(G1 过);2=用法错误;4=外部资源失败(可续跑);5=G1 未过(停)。
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import sys
import time
import unicodedata
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import config  # noqa: E402

# ---------------------------------------------------------------- 路径

UNIVERSE_DIR     = config.CACHE_DIR / "reporter_universe"
UNIVERSE_PARQUET = config.CACHE_DIR / "reporter_universe.parquet"
KG_DIR           = config.CACHE_DIR / "cordis_kg"
KG_ZIP           = KG_DIR / "cordis-projectNamedGraph-jsonld.zip"
DURATIONS_PARQUET = config.CACHE_DIR / "cordis_durations_v2.parquet"
DURATIONS_PROV    = config.CACHE_DIR / "cordis_durations_v2.prov.json"
BACKFILL_PARQUET = config.DATA_DIR / "appl_id_backfill.parquet"
DATASET_PARQUET  = config.DATA_DIR / "analytical_dataset_v3.parquet"
PY_PARQUET       = config.DATA_DIR / "cordis_project_years.parquet"
REPORT_PATH      = config.REPORT_DIR / "p0_report.json"
PULL_SUMMARY     = config.REPORT_DIR / "p0_pull_summary.json"

NIH_COLS = {"title": "项目名称", "code": "项目类型", "tier_cn": "层级",
            "fy": "财年", "org": "机构", "amount": "金额(美元)", "ic": "IC"}
TIER_CN_MAP = {"基础研究": "tier1", "战略性资助": "tier2"}

# 活动代码目录(拆分超上限单元用;NIH 活动代码是封闭行政词表。
# 完整性由「子单元计数和 == 父单元计数」对账保证,缺失可检测并兜底)
ACTIVITY_CATALOG = {
    "R": ["R01", "R03", "R13", "R15", "R18", "R21", "R24", "R25", "R33", "R34",
          "R35", "R36", "R37", "R41", "R42", "R43", "R44", "R50", "R55", "R56",
          "R61", "R00", "RL1", "RL2", "RL5", "RL9", "RM1", "RC1", "RC2", "RC3",
          "RC4", "RF1", "R38", "R90", "R28", "R30", "R09", "R16"],
    "P": ["P01", "P20", "P2C", "P30", "P40", "P41", "P42", "P50", "P51", "P60",
          "PL1", "PM1", "PN1", "P61"],
    "U": ["U01", "U10", "U13", "U18", "U19", "U24", "U2C", "U41", "U42", "U44",
          "U45", "U54", "U56", "UG1", "UG3", "UH2", "UH3", "UL1", "UM1", "UM2",
          "UC1", "UC2", "UC4", "UC7", "UF1", "U2R", "U34", "U48", "U59", "U90",
          "UG4", "UH4", "UE5", "UT2"],
    "K": ["K01", "K02", "K05", "K06", "K07", "K08", "K12", "K18", "K21", "K22",
          "K23", "K24", "K25", "K26", "K30", "K38", "K43", "K76", "K99", "KD1",
          "KL1", "KL2", "KM1", "K00"],
    "F": ["F05", "F30", "F31", "F32", "F33", "F37", "F38", "F99", "FI2"],
    "T": ["T02", "T03", "T06", "T14", "T15", "T22", "T31", "T32", "T34", "T35",
          "T37", "T42", "T43", "T44", "T45", "T90", "TL1", "TL4", "TR2"],
    "S": ["S06", "S07", "S10", "S11", "S15", "S21", "S22",
          "SC1", "SC2", "SC3", "SB1"],
    "C": ["C06", "C08"],
    "G": ["G07", "G08", "G11", "G12", "G13", "G20"],
    "D": ["D30", "D43", "D71", "DA1", "DA2", "DA3", "DP1", "DP2", "DP3", "DP4",
          "DP5", "DP7", "DT5"],
    "N": ["N01", "N02", "N43", "N44", "NO1"],
    "Y": ["Y01", "Y02", "Y11"],
    "O": ["OT2", "OT3", "OD"],
    "Z": ["ZIA", "ZIB", "ZIC", "ZID", "ZIE", "ZIF", "ZIG", "ZIH", "ZII", "ZIJ",
          "ZIK"],
}
# 2026-07-21 补词表:K00/R16/SC1/SC2/SC3/SB1/UG4/UH4/UE5/UT2(核查 N9:
# 拆分单元 split_sum<parent_total 差额的实测来源,全宇宙 4,509 条;
# 原漏网记录由父单元前 10K 页兜底捕获,数据完整性不受影响)

# ---------------------------------------------------------------- 工具


ORG_ABBREV = {"UNIV": "UNIVERSITY", "INST": "INSTITUTE", "COLL": "COLLEGE",
              "HOSP": "HOSPITAL", "CTR": "CENTER", "RES": "RESEARCH",
              "NATL": "NATIONAL", "MED": "MEDICAL", "SCI": "SCIENCES",
              "TECH": "TECHNOLOGY", "DEPT": "DEPARTMENT", "ST": "SAINT",
              "MT": "MOUNT", "FT": "FORT", "SCH": "SCHOOL", "MEM": "MEMORIAL",
              "SYST": "SYSTEM", "ASSOC": "ASSOCIATES", "ASSN": "ASSOCIATION",
              "ADMIN": "ADMINISTRATION", "GEN": "GENERAL", "AFF": "AFFAIRS"}


def norm_text(s: str, upper: bool = False) -> str:
    """join 键归一化:NFKD 去口音 → 小写(或大写)→ 非字母数字压成单空格。
    upper=True(机构名)时再做常见缩写展开(UNIV→UNIVERSITY 等)。"""
    if not isinstance(s, str):
        return ""
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = s.upper() if upper else s.lower()
    s = re.sub(r"[^A-Z0-9]+" if upper else r"[^a-z0-9]+", " ", s).strip()
    if upper:
        s = " ".join(ORG_ABBREV.get(t, t) for t in s.split())
    return s


def core_project_num(pn: str) -> str | None:
    """5R01CA275118-04 / 3U01CA275118-04S1 → R01CA275118 / U01CA275118(核心号族)。"""
    if not isinstance(pn, str):
        return None
    m = re.match(r"^\d*([A-Z0-9]{3}[A-Z]{2}\d{6})", pn.strip())
    return m.group(1) if m else None


def activity_from_project_num(pn: str) -> str | None:
    if not isinstance(pn, str):
        return None
    m = re.match(r"^\d*([A-Z0-9]{3})", pn.strip())
    return m.group(1) if m else None


def org_score(a: str, b: str) -> tuple[float, bool]:
    """机构名模糊分:Jaccard≥0.8 或 包含度(交/小集)≥0.9 判可匹配;
    返回 (排序分, 是否可匹配)。同源于 RePORTER 的机构名差异多为
    缩写/后缀抖动,包含度捕捉「尾词缺失」类差异,Jaccard 捕捉字符级近似。"""
    ta, tb = set(a.split()), set(b.split())
    if not ta or not tb:
        return 0.0, False
    inter = len(ta & tb)
    ok = inter / len(ta | tb) >= 0.8 or inter / min(len(ta), len(tb)) >= 0.9
    return inter / min(len(ta), len(tb)) + inter / len(ta | tb), ok


def atomic_write_parquet(df: pd.DataFrame, path: Path) -> None:
    # pandas 3.0 的 ArrowDtype(bool/int/float/string)fastparquet 不识,
    # 统一转 numpy 等价 dtype(2026-07-20 P1 bool[pyarrow] 写入失败实测)
    df = df.copy()
    for c in df.columns:
        if isinstance(df[c].dtype, pd.ArrowDtype):
            df[c] = df[c].astype(df[c].dtype.numpy_dtype)
    tmp = path.with_suffix(".tmp")
    df.to_parquet(tmp, engine="fastparquet", index=False)
    os.replace(tmp, path)


def atomic_write_json(obj: dict, path: Path) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


# ---------------------------------------------------------------- A. RePORTER 全量拉取(断点续跑)

_session: requests.Session | None = None


def api_query(payload: dict) -> dict:
    """带限速 + 指数退避的 POST;重试耗尽抛 RuntimeError(调用方转退出码 4)。"""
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
    """拉一个单元(可断点;.done 存在即跳过)。返回 {tag,total,kept,...}。"""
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


def pull_universe(only_cells: set[str] | None = None, max_cells: int = 0) -> dict:
    """FY×IC 全单元拉取;超上限单元按活动代码首字母组拆分并对账。"""
    UNIVERSE_DIR.mkdir(parents=True, exist_ok=True)
    anomalies, cells_done, split_cells = [], 0, []
    sum_total = sum_kept = 0
    years = list(range(config.YEAR_MIN, config.INCOMPLETE_YEAR + 1))
    for fy in years:
        for ic in config.NIH_ICS:
            if only_cells and f"{ic}:{fy}" not in only_cells:
                continue
            if max_cells and cells_done >= max_cells:
                summary = {"cells_done": cells_done, "anomalies": anomalies,
                           "note": "max_cells 截断(调试)"}
                atomic_write_json(summary, PULL_SUMMARY)
                return summary
            tag = f"{fy}_{ic}"
            parent_total = int(cell_query(fy, ic, None, 1, 0)["meta"]["total"])
            if parent_total <= config.REPORTER_CELL_SPLIT_AT:
                meta = pull_cell(fy, ic, None, tag, known_total=parent_total)
                sum_total += meta["total"]; sum_kept += meta["kept"]
            else:
                sub_sum = 0
                for letter, codes in ACTIVITY_CATALOG.items():
                    sub = pull_cell(fy, ic, codes, f"{tag}_L{letter}")
                    sub_sum += sub["total"]
                    sum_total += sub["total"]; sum_kept += sub["kept"]
                    if sub["kept"] < sub["total"]:
                        anomalies.append({"cell": f"{tag}_L{letter}",
                                          "total": sub["total"], "kept": sub["kept"],
                                          "action": "截断:首字母组仍超 10K 墙,需再细分(审查 B2)"})
                split_cells.append({"cell": tag, "parent_total": parent_total,
                                    "split_sum": sub_sum})
                if sub_sum != parent_total:
                    anomalies.append({"cell": tag, "parent_total": parent_total,
                                      "split_sum": sub_sum,
                                      "action": "合并父单元前10K页兜底"})
                    meta = pull_cell(fy, ic, None, tag, known_total=parent_total)
                    sum_kept += meta["kept"]
            cells_done += 1
            if cells_done % 10 == 0:
                print(f"[pull] {cells_done} 单元完成,累计 {sum_kept:,} 条", flush=True)
    summary = {"cells_done": cells_done, "sum_total": sum_total,
               "sum_kept": sum_kept, "split_cells": split_cells,
               "anomalies": anomalies,
               "sum_kept_semantics": ("原始拉取计数,含拆分单元子请求与父单元前10K页"
                                      "兜底的重叠(核查 N7:故可大于 sum_total);唯一记录"
                                      "数以下游 appl_id 去重后为准,见报告 backfill 节"),
               "finished_at": time.strftime("%Y-%m-%d %H:%M:%S")}
    atomic_write_json(summary, PULL_SUMMARY)
    print(f"[pull] 完成:{cells_done} 单元,{sum_kept:,}/{sum_total:,} 条", flush=True)
    return summary


# ---------------------------------------------------------------- B. 全宇宙表


def build_universe_table() -> pd.DataFrame:
    """jsonl → 全宇宙 join 窄表。
    内存纪律:terms/pref_terms/spending_categories_desc(P5 的 NIH 侧官方标注)
    不进本表——849K × ~2KB 长文本是 OOM 根源(2026-07-20 ArrowMemoryError
    实测);P5 实施时直接从 jsonl 缓存按 appl_id 取,或另建窄表。"""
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


# ---------------------------------------------------------------- C. CORDIS 工期
#
# 主源:本地原始转储 project.csv(cordis_data,与 combined_clean 同批下载、
# 同 vintage;2026-07-20 实测覆盖 16,846/16,846 = 100%)。
# EURIO KG(新 extraction,含修订日期)降级为**交叉核对**:endDate 差异
# 中位数与 >30 天计数入报告。旧在线地址 cordis-h2020projects.csv 已 404,
# 本地转储即当日该文件。


def ensure_kg_zip() -> None:
    if KG_ZIP.exists() and KG_ZIP.stat().st_size > 1_000_000:
        return
    KG_DIR.mkdir(parents=True, exist_ok=True)
    print(f"[cordis] 下载 EURIO 项目图 → {KG_ZIP}", flush=True)
    with requests.get(config.CORDIS_KG_URL, stream=True, timeout=180) as r:
        r.raise_for_status()
        tmp = KG_ZIP.with_suffix(".part")
        with open(tmp, "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
        os.replace(tmp, KG_ZIP)


def kg_version_from_zip() -> str:
    with zipfile.ZipFile(KG_ZIP) as z:
        return z.infolist()[0].filename.split("/")[0]


def _kg_durations() -> pd.DataFrame:
    """EURIO KG 流式扫 Project.jsonld(交叉核对用):identifier/startDate/endDate。"""
    ensure_kg_zip()
    z = zipfile.ZipFile(KG_ZIP)
    name = [i.filename for i in z.infolist() if i.filename.endswith("Project.jsonld")][0]
    ent_re = re.compile(r'^  "(http://data\.europa\.eu/s66/resource/[^"]+)" : \{$')
    pred_re = re.compile(r'"http://data\.europa\.eu/s66#(identifier|startDate|endDate)"')
    val_re = re.compile(r'"value"\s*:\s*"([^"]*)"')
    recs, cur, pending = [], None, None

    def flush():
        if cur and cur.get("identifier"):
            recs.append(cur)

    with z.open(name) as raw:
        text = io.TextIOWrapper(raw, encoding="utf-8", errors="replace")
        for line in text:
            m = ent_re.match(line)
            if m:
                flush()
                iri = m.group(1)
                cur = {"identifier": None, "startDate": None, "endDate": None} \
                    if "/resource/projects/" in iri else None
                pending = None
                continue
            if cur is None:
                continue
            pm = pred_re.search(line)
            if pm:
                pending = pm.group(1)
                continue
            if pending:
                vm = val_re.search(line)
                if vm:
                    cur[pending] = vm.group(1)
                    pending = None
        flush()
    df = pd.DataFrame(recs)
    df["projectID"] = pd.to_numeric(df["identifier"], errors="coerce").astype("Int64")
    df = df.dropna(subset=["projectID"]).drop_duplicates("projectID")
    df["start_kg"] = pd.to_datetime(df["startDate"], errors="coerce")
    df["end_kg"] = pd.to_datetime(df["endDate"], errors="coerce")
    return df[["projectID", "start_kg", "end_kg"]]


def _load_local_projects() -> pd.DataFrame:
    parts = []
    for p in (config.CORDIS_PROJECTS_H2020, config.CORDIS_PROJECTS_HORIZON):
        parts.append(pd.read_csv(p, sep=";", encoding="utf-8-sig",
                                 usecols=["id", "startDate", "endDate"],
                                 low_memory=False))
    src = pd.concat(parts, ignore_index=True).drop_duplicates("id")
    src = src.rename(columns={"id": "projectID"})
    src["projectID"] = pd.to_numeric(src["projectID"], errors="coerce").astype("Int64")
    src["start"] = pd.to_datetime(src["startDate"], errors="coerce")
    src["end"] = pd.to_datetime(src["endDate"], errors="coerce")
    src["duration_years"] = (src["end"] - src["start"]).dt.days / 365.25
    return (src[["projectID", "start", "end", "duration_years"]]
            .dropna(subset=["projectID"]).drop_duplicates("projectID")
            .reset_index(drop=True))


def build_durations() -> tuple[pd.DataFrame, dict]:
    """工期表 + 溯源信息(主源 SHA、KG 交叉核对)。"""
    if DURATIONS_PARQUET.exists() and DURATIONS_PROV.exists():
        return (pd.read_parquet(DURATIONS_PARQUET, engine="fastparquet"),
                json.loads(DURATIONS_PROV.read_text(encoding="utf-8")))
    local = _load_local_projects()
    prov = {
        "primary_source": [str(config.CORDIS_PROJECTS_H2020),
                           str(config.CORDIS_PROJECTS_HORIZON)],
        "primary_sha256": [config.sha256_file(config.CORDIS_PROJECTS_H2020),
                           config.sha256_file(config.CORDIS_PROJECTS_HORIZON)],
        "rows": int(len(local)),
        "start_end_both_present": int((local["start"].notna()
                                       & local["end"].notna()).sum()),
    }
    kg = _kg_durations()
    m = local.merge(kg, on="projectID", how="inner")
    both = m["start_kg"].notna() & m["end_kg"].notna()
    dd = (m.loc[both, "end"] - m.loc[both, "end_kg"]).dt.days.abs()
    prov["kg_crosscheck"] = {
        "kg_url": config.CORDIS_KG_URL,
        "kg_version": kg_version_from_zip(),
        "kg_zip_sha256": config.sha256_file(KG_ZIP),
        "both_present": int(both.sum()),
        "end_diff_median_days": float(dd.median()) if both.any() else None,
        "end_diff_gt30d": int((dd > 30).sum()),
        "note": "KG 为更新 extraction,差异>30 天多为修订/延期,仅作对照不覆盖主源",
    }
    atomic_write_parquet(local, DURATIONS_PARQUET)
    atomic_write_json(prov, DURATIONS_PROV)
    print(f"[cordis] 工期表 {len(local):,} 行(本地原始转储;"
          f"KG 交叉核对 both={int(both.sum()):,}, >30d={int((dd > 30).sum())})",
          flush=True)
    return local, prov


# ---------------------------------------------------------------- D. NIH 处理


def join_backfill(nih: pd.DataFrame, uni: pd.DataFrame) -> pd.DataFrame:
    """(归一化标题, 归一化机构, 财年) 主键 join;失配回退 (标题,财年)+机构
    token-Jaccard≥0.8;多候选用活动代码→金额消歧。"""
    idx: dict[tuple, list[int]] = {}
    idx_tf: dict[tuple, list[int]] = {}
    for i, k in enumerate(zip(uni["nt"], uni["no"], uni["fy"])):
        idx.setdefault(k, []).append(i)
    for i, k in enumerate(zip(uni["nt"], uni["fy"])):
        idx_tf.setdefault(k, []).append(i)

    conf, pick, ncand = [], [], []
    counts = {"unique_exact": 0, "unique_disambiguated": 0, "fuzzy_org": 0,
              "ambiguous": 0, "none": 0}
    for row in nih[["nt", "no", "fy", "code", "amount"]].itertuples(index=False):
        cands = idx.get((row.nt, row.no, row.fy), [])
        if len(cands) == 1:
            conf.append("unique_exact"); pick.append(cands[0]); ncand.append(1)
            counts["unique_exact"] += 1
            continue
        if len(cands) > 1:
            m = [i for i in cands if uni.at[i, "act_from_pn"] == row.code]
            if len(m) != 1:
                m = [i for i in cands if uni.at[i, "award_amount"] == row.amount]
            if len(m) == 1:
                conf.append("unique_disambiguated"); pick.append(m[0])
                ncand.append(len(cands)); counts["unique_disambiguated"] += 1
            else:
                conf.append("ambiguous"); pick.append(-1)
                ncand.append(len(cands)); counts["ambiguous"] += 1
            continue
        cands2 = idx_tf.get((row.nt, row.fy), [])
        scored = []
        for i in cands2:
            s, ok = org_score(row.no, uni.at[i, "no"])
            if ok:
                scored.append((s, i))
        scored.sort(reverse=True)
        if len(scored) == 1 or (len(scored) > 1 and scored[0][0] > scored[1][0]):
            conf.append("fuzzy_org"); pick.append(scored[0][1]); ncand.append(len(cands2))
            counts["fuzzy_org"] += 1
        else:
            conf.append("none"); pick.append(-1); ncand.append(0)
            counts["none"] += 1
    print(f"[join] {counts}", flush=True)
    return pd.DataFrame({"join_confidence": conf, "uni_idx": pick,
                         "n_candidates": ncand})


def process_nih(uni: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    nih = pd.read_csv(config.NIH_CSV, usecols=list(NIH_COLS.values()),
                      encoding="utf-8-sig", low_memory=False)
    nih.columns = list(NIH_COLS.keys())
    nih["amount"] = pd.to_numeric(nih["amount"], errors="coerce")
    nih.insert(0, "row_id", range(len(nih)))
    nih["nt"] = nih["title"].map(norm_text)
    nih["no"] = nih["org"].map(lambda s: norm_text(s, upper=True))
    uni = uni.copy()
    uni["nt"] = uni["title"].map(norm_text)
    uni["no"] = uni["org"].map(lambda s: norm_text(s, upper=True))
    uni["act_from_pn"] = uni["project_num"].map(activity_from_project_num)

    jb = join_backfill(nih, uni)
    matched_arr = jb["uni_idx"].to_numpy() >= 0
    safe_idx = jb["uni_idx"].clip(lower=0).to_numpy()
    col_appl = uni.columns.get_loc("appl_id")
    col_pn = uni.columns.get_loc("project_num")
    col_amt = uni.columns.get_loc("award_amount")
    appl_l, pnum_l, aamt_l = [], [], []
    for i, m in zip(safe_idx, matched_arr):
        if m:
            appl_l.append(uni.iat[i, col_appl])
            pnum_l.append(uni.iat[i, col_pn])
            aamt_l.append(uni.iat[i, col_amt])
        else:
            appl_l.append(None); pnum_l.append(None); aamt_l.append(np.nan)
    jb["appl_id"] = pd.array(appl_l, dtype="Int64")
    jb["project_num"] = pd.array(pnum_l, dtype="object")
    # 金额交叉核验(血缘实证项:本地金额 vs API award_amount,2026-07-20 质询)
    amt_api = np.array(aamt_l, dtype=float)
    amt_local = nih["amount"].to_numpy(dtype=float)
    both_amt = ~np.isnan(amt_local) & ~np.isnan(amt_api)
    amt_differ = both_amt & (amt_local != amt_api)
    jb["core_num"] = jb["project_num"].map(
        lambda p: core_project_num(p) if isinstance(p, str) else None)
    jb.insert(0, "row_id", nih["row_id"].to_numpy())
    jb["fy"] = nih["fy"].to_numpy()
    jb["ic"] = nih["ic"].to_numpy()

    fp_hash = [hashlib.sha1(f"{t}|{o}".encode()).hexdigest()[:16]
               for t, o in zip(nih["nt"], nih["no"])]
    jb["cluster_id"] = ["PN|" + c if isinstance(c, str) and c else "FP|" + h
                        for c, h in zip(jb["core_num"], fp_hash)]

    # ---- 处置标记(全部运行时计数)
    code = nih["code"].fillna("").str.strip()
    mech_excl = code.isin(config.MECHANISM_EXCLUDE_CODES)
    placeholder = nih["amount"] == config.NIH_PLACEHOLDER_AMOUNT
    amount_na = nih["amount"].isna()
    intramural = code.str.startswith(config.INTRAMURAL_CODE_PREFIX)
    zia = code == "ZIA"

    # 测量式去重:有 appl_id → 同 appl_id 为真重复;无 appl_id → 同键为重复。
    # 同键不同 appl_id(主研+补充资助等合法多记录)保留,单列计数。
    key = (nih["nt"] + "|" + nih["no"] + "|" + nih["fy"].astype(str))
    naive_dup = int(key.duplicated().sum())  # 评审 C7 口径(仅作对照报告)
    seen_appl, seen_key, dup_flags = set(), set(), []
    for a, k in zip(jb["appl_id"], key):
        if pd.notna(a):
            d = a in seen_appl
            if not d:
                seen_appl.add(a); seen_key.add(k)
        else:
            d = k in seen_key
            if not d:
                seen_key.add(k)
        dup_flags.append(d)
    is_dup = pd.Series(dup_flags, index=nih.index)
    kept_key, kept_appl = key[~is_dup], jb["appl_id"][~is_dup]
    legit_multi = int(kept_key.duplicated(keep=False).sum())

    tier = nih["tier_cn"].map(TIER_CN_MAP)
    fy = nih["fy"]
    in_window = fy.between(config.YEAR_MIN, config.YEAR_MAX_MAIN).fillna(False)

    sub = pd.Series("sr_other", index=nih.index, dtype=object)
    sub[code.str.startswith(("U", "P"))] = "up_cooperative"
    sub[code.str.startswith(("K", "F", "T"))] = "kft_training"
    sub[tier == "tier1"] = "research_project"
    sub[intramural] = "intramural"

    drop = mech_excl | placeholder | amount_na | is_dup
    n = len(nih)
    nih_out = pd.DataFrame({
        "system": "nih", "row_id": nih["row_id"], "year": fy.astype("Int64"),
        "title": nih["title"], "acronym": "", "org": nih["org"],
        "ic": nih["ic"], "activity_code": code, "funding_scheme": "",
        "tier": tier, "subclass": sub,
        "appl_id": jb["appl_id"], "project_num": jb["project_num"],
        "cluster_id": jb["cluster_id"],
        "amount_raw": nih["amount"], "amount_annual": nih["amount"],
        "amount_source": "nih_csv_fy_award",
        "currency": "USD",
        "is_intramural": intramural.to_numpy(), "is_zia": zia.to_numpy(),
        "is_incomplete_year": (fy == config.INCOMPLETE_YEAR).to_numpy(),
        "in_main_analysis": ((~drop) & (~intramural) & in_window).to_numpy(),
    })
    nih_out = nih_out[~drop.to_numpy()].reset_index(drop=True)

    matched_by_fy = pd.Series(matched_arr).groupby(fy.to_numpy()).mean()
    stats = {
        "rows_raw": n,
        "mechanism_excluded": int(mech_excl.sum()),
        "placeholder_amount_dropped": int(placeholder.sum()),
        "amount_na_dropped": int(amount_na.sum()),
        "dup_naive_key_rule_reviewC7": naive_dup,
        "dup_rows_dropped": int(is_dup.sum()),
        "dup_rows_dropped_with_applid": int((is_dup & jb["appl_id"].notna()).sum()),
        "legit_multi_records_kept": legit_multi,
        "intramural_rows": int(intramural.sum()),
        "of_which_zia": int(zia.sum()),
        "rows_after_dedup": int(len(nih_out)),
        "amount_crosscheck": {
            "matched_rows": int(matched_arr.sum()),
            "both_present": int(both_amt.sum()),
            "differ": int(amt_differ.sum()),
            "agree_rate": float(1 - amt_differ[both_amt].mean()) if both_amt.any() else None,
        },
        "backfill": {
            **{k: int((jb["join_confidence"] == kk).sum())
               for k, kk in [("unique_exact", "unique_exact"),
                             ("unique_disambiguated", "unique_disambiguated"),
                             ("fuzzy_org", "fuzzy_org"),
                             ("ambiguous", "ambiguous"), ("none", "none")]},
            "coverage": float(matched_arr.mean()),
            "coverage_non_intramural": float(matched_arr[~intramural.to_numpy()].mean()),
            "coverage_by_fy": {int(k): float(v) for k, v in matched_by_fy.items()},
        },
        "tier_counts_in_main": nih_out[nih_out["in_main_analysis"]]["tier"]
            .value_counts().to_dict(),
        "subclass_counts_in_main": nih_out[nih_out["in_main_analysis"]]["subclass"]
            .value_counts().to_dict(),
    }
    return nih_out, jb, stats


# ---------------------------------------------------------------- E. CORDIS 处理


def derive_cordis_tier(scheme: str) -> str:
    """与 formal preprocess._derive_cordis_tier 完全同构(POC→tier2;
    RIA 需词边界;ERC→tier1)。"""
    if not isinstance(scheme, str) or not scheme:
        return "tier2"
    su = scheme.upper()
    if "POC" in su:
        return "tier2"
    for pattern in config.CORDIS_TIER1_PATTERNS:
        if pattern.upper() in su:
            if pattern.upper() == "RIA" and "IA" in su:
                if re.search(r"\bRIA\b", su):
                    return "tier1"
                continue
            return "tier1"
    return "tier2"


ORG_SUMS_PARQUET = config.CACHE_DIR / "cordis_org_ec_sums.parquet"


def cordis_org_sums() -> pd.DataFrame:
    """机构级 ecContribution 按 projectID 求和——回收 combined_clean 中
    缺失的 ecMaxContribution(与项目级值并列时仅作交叉核对,不覆盖)。"""
    if ORG_SUMS_PARQUET.exists():
        return pd.read_parquet(ORG_SUMS_PARQUET, engine="fastparquet")
    parts = []
    for path in (config.CORDIS_ORGS_H2020, config.CORDIS_ORGS_HORIZON):
        o = pd.read_csv(path, sep=";", quotechar='"', encoding="utf-8-sig",
                        usecols=["projectID", "ecContribution"], low_memory=False)
        parts.append(o)
    o = pd.concat(parts, ignore_index=True)
    o["ecContribution"] = pd.to_numeric(o["ecContribution"], errors="coerce")
    o["projectID"] = pd.to_numeric(o["projectID"], errors="coerce").astype("Int64")
    sums = (o.dropna(subset=["projectID"])
              .groupby("projectID")["ecContribution"]
              .agg(org_ec_sum="sum", org_n="size")
              .reset_index())
    atomic_write_parquet(sums, ORG_SUMS_PARQUET)
    print(f"[cordis] 机构求和表 {len(sums):,} 项目", flush=True)
    return sums


def process_cordis(durations: pd.DataFrame) -> tuple[pd.DataFrame, dict, pd.DataFrame]:
    c = pd.read_csv(config.CORDIS_CSV, encoding="utf-8-sig", low_memory=False)
    c = c.drop_duplicates(subset=["projectID"]).reset_index(drop=True)
    for col in ("ecMaxContribution", "totalCost"):
        c[col] = pd.to_numeric(c[col], errors="coerce")
    c = c.merge(durations[["projectID", "start", "end", "duration_years"]],
                on="projectID", how="left", validate="1:1")
    sums = cordis_org_sums()
    c = c.merge(sums, on="projectID", how="left", validate="1:1")

    # 金额来源优先级:项目 CSV 的 ecMaxContribution → 机构级求和回收 → 缺失
    both = c["ecMaxContribution"].notna() & c["org_ec_sum"].notna()
    rel_diff = ((c.loc[both, "org_ec_sum"] - c.loc[both, "ecMaxContribution"]).abs()
                / c.loc[both, "ecMaxContribution"].clip(lower=1))
    amount_ec = c["ecMaxContribution"].fillna(c["org_ec_sum"])
    amount_source = pd.Series("missing", index=c.index, dtype=object)
    amount_source[c["org_ec_sum"].notna()] = "org_sum_recovered"
    amount_source[c["ecMaxContribution"].notna()] = "project_csv"

    start = c["start"].fillna(pd.to_datetime(c["startDate"], errors="coerce"))
    year = start.dt.year
    dur = c["duration_years"]
    annual = amount_ec / dur.where(dur > 0)
    tier = c["fundingScheme"].map(derive_cordis_tier)

    scheme_u = c["fundingScheme"].fillna("").str.upper()
    sub = pd.Series("other", index=c.index, dtype=object)
    sub[scheme_u.str.startswith("SME")] = "sme"
    sub[scheme_u.str.contains("MSCA")] = "msca"
    sub[tier == "tier1"] = "research_project"
    in_window = year.between(config.YEAR_MIN, config.YEAR_MAX_MAIN).fillna(False)
    n = len(c)

    out = pd.DataFrame({
        "system": "cordis", "row_id": range(n), "year": year.astype("Int64"),
        "title": c["title"], "acronym": c["acronym"].fillna(""),
        "org": "", "ic": "",
        "activity_code": "", "funding_scheme": c["fundingScheme"],
        "tier": tier, "subclass": sub,
        "appl_id": pd.array([None] * n, dtype="Int64"),
        "project_num": c["projectID"].astype(str),
        "cluster_id": "CORDIS|" + c["projectID"].astype(str),
        "amount_raw": amount_ec, "amount_annual": annual,
        "amount_source": amount_source,
        "currency": "EUR",
        "is_intramural": False, "is_zia": False,
        "is_incomplete_year": (year == config.INCOMPLETE_YEAR).fillna(False).astype(bool).to_numpy(),
        "in_main_analysis": in_window.astype(bool).to_numpy(),
    })

    # 项目×年展开(审查 B3:主数据集 CORDIS 按 start 年单点归因,NIH 按财年
    # 逐年记录——时序层(P6)两侧观测口径不对称;展开后两体系同为
    # 「年度资助质量」观测。等权摊分:每年 = 年化额,不建模年内分布)
    valid = start.notna() & c["end"].notna()
    sy = start.dt.year.clip(lower=config.YEAR_MIN)
    ey = c["end"].dt.year.clip(upper=config.INCOMPLETE_YEAR)
    m = valid & (ey >= sy) & (ey >= config.YEAR_MIN) & \
        (start.dt.year <= config.INCOMPLETE_YEAR)
    if m.any():
        cnt = (ey[m] - sy[m] + 1).astype(int)
        rep = np.repeat(np.flatnonzero(m.to_numpy()), cnt.to_numpy())
        yrs = np.concatenate([np.arange(s_, e_ + 1)
                              for s_, e_ in zip(sy[m].tolist(), ey[m].tolist())])
        py = pd.DataFrame({"projectID": c["projectID"].to_numpy()[rep],
                           "year": yrs.astype("int32"),
                           "amount_annual": annual.to_numpy()[rep]})
    else:
        py = pd.DataFrame({"projectID": pd.Series(dtype="Int64"),
                           "year": pd.Series(dtype=int),
                           "amount_annual": pd.Series(dtype=float)})
    stats = {
        "rows_raw": n,
        "duration_matched": int(dur.notna().sum()),
        "duration_missing": int(dur.isna().sum()),
        "annual_amount_missing": int(annual.isna().sum()),
        "totalCost_eq0": int((c["totalCost"] == 0).sum()),
        "ecMaxContribution_eq0": int((c["ecMaxContribution"] == 0).sum()),
        "ecMaxContribution_na": int(c["ecMaxContribution"].isna().sum()),
        "amount_source_counts": amount_source.value_counts().to_dict(),
        "org_sum_crosscheck": {
            "both_present": int(both.sum()),
            "rel_diff_gt_1pct": int((rel_diff > 0.01).sum()),
            "rel_diff_median": float(rel_diff.median()) if both.any() else None,
        },
        "rows_in_window": int(in_window.sum()),
        "duration_years_quantiles": {q: float(dur.quantile(float(q)))
                                     for q in ("0.05", "0.5", "0.95")},
        "project_year_rows": int(len(py)),
        "project_year_projects": int(py["projectID"].nunique()),
        "tier_counts_in_main": out[out["in_main_analysis"]]["tier"]
            .value_counts().to_dict(),
        "subclass_counts_in_main": out[out["in_main_analysis"]]["subclass"]
            .value_counts().to_dict(),
    }
    return out, stats, py


# ---------------------------------------------------------------- F. 主流程


def main() -> int:
    ap = argparse.ArgumentParser(description="P0 数据层正本清源")
    ap.add_argument("--pull-only", action="store_true")
    ap.add_argument("--skip-pull", action="store_true")
    ap.add_argument("--only-cells", type=str, default="")
    ap.add_argument("--max-cells", type=int, default=0)
    args = ap.parse_args()
    config.ensure_dirs()

    only = {s.strip() for s in args.only_cells.split(",") if s.strip()} or None
    if only and not args.pull_only:
        print("[P0] --only-cells 仅用于拉取调试,须与 --pull-only 同用", file=sys.stderr)
        return 2

    t0 = time.time()
    if not args.skip_pull:
        try:
            pull_universe(only_cells=only, max_cells=args.max_cells)
        except RuntimeError as e:
            print(f"[P0][FATAL] {e}(已拉部分有断点,重跑可续)", file=sys.stderr)
            return 4
    if args.pull_only:
        return 0

    if args.skip_pull and UNIVERSE_PARQUET.exists():
        uni = pd.read_parquet(UNIVERSE_PARQUET, engine="fastparquet")
    else:
        uni = build_universe_table()
    durations, dur_prov = build_durations()

    nih_out, jb, nih_stats = process_nih(uni)
    cordis_out, cordis_stats, py = process_cordis(durations)

    atomic_write_parquet(jb[["row_id", "fy", "ic", "appl_id", "project_num",
                             "core_num", "cluster_id", "join_confidence",
                             "n_candidates"]], BACKFILL_PARQUET)
    dataset = pd.concat([nih_out, cordis_out], ignore_index=True)
    atomic_write_parquet(dataset, DATASET_PARQUET)
    atomic_write_parquet(py, PY_PARQUET)

    # 全宇宙 vs 本地逐年对照(审查 B4:单元静默丢失在此无处遁形)
    uni_fy = uni.groupby("fy").size()
    local_fy = jb.groupby("fy").size()
    uni_vs_local = {str(int(y)): {"universe": int(uni_fy.get(y, 0)),
                                  "local": int(local_fy.get(y, 0))}
                    for y in sorted(set(uni_fy.index) | set(local_fy.index))}
    inputs_sha = {}
    if config.MANIFEST_PATH.exists():
        man = json.loads(config.MANIFEST_PATH.read_text(encoding="utf-8"))["inputs"]
        inputs_sha = {k: v.get("sha256") for k, v in man.items()}

    coverage = nih_stats["backfill"]["coverage"]
    gate_pass = coverage >= config.APPLID_COVERAGE_GATE
    report = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "elapsed_min": round((time.time() - t0) / 60, 1),
        "inputs_sha256": inputs_sha,
        "cordis_durations": dur_prov,
        "universe_vs_local_by_fy": uni_vs_local,
        "nih": nih_stats,
        "cordis": cordis_stats,
        "dataset_rows": int(len(dataset)),
        "in_main_rows": int(dataset["in_main_analysis"].sum()),
        "gate_G1": {"coverage": coverage,
                    "threshold": config.APPLID_COVERAGE_GATE,
                    "pass": gate_pass},
        "notes": [
            "权重=体系内年化金额;跨体系加权比较在体系内归一化,无需汇率",
            "legit_multi_records_kept:同键不同 appl_id(主研+补充资助等),保留;"
            "文本层是重复文本,P1 语料构建须就此决策并记录(审查 B8)",
            "CORDIS 时序:主数据集按 start 年归因;时序分析(P6)用 "
            "data/cordis_project_years.parquet 项目×年展开(等权摊分,审查 B3)",
            "NaN 权重(CORDIS duration_missing 行)在加权分析中剔除并计数(P3/P4 责任)",
            "CORDIS 工期:本地原始 project.csv 主源(100% 覆盖实测);EURIO KG "
            "交叉核对见 cordis_durations.kg_crosscheck(审查补记 2026-07-20)",
        ],
    }
    if PULL_SUMMARY.exists():
        report["pull"] = json.loads(PULL_SUMMARY.read_text(encoding="utf-8"))
    atomic_write_json(report, REPORT_PATH)
    print(f"[P0] 覆盖率 {coverage:.4f}(门 {config.APPLID_COVERAGE_GATE})→ "
          f"{'G1 通过' if gate_pass else 'G1 未过,停'}", flush=True)
    return 0 if gate_pass else 5


if __name__ == "__main__":
    raise SystemExit(main())
