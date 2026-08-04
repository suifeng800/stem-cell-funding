# -*- coding: utf-8 -*-
"""
title_pipeline — 单一配置源
=============================

治理文档(先读):
- ``fund/formal/REVIEW_REPORT_2026-07-19.md``        —— 评审报告(定「破」)
- ``fund/formal/INTEGRATED_IMPROVEMENT_PLAN_2026-07-19.md`` —— 整合改进方案(定「立」)

操作纪律(改进方案 §二#19/#20、§四 P0):
1. 原始数据**只读共享**:以下 READONLY_INPUTS 用绝对路径指向 fund/formal,
   任何步骤不得对其写入;改动一个字节即破坏旧仪器的 SHA 校验与本管道的基线。
2. 本文件是唯一配置:脚本不得局部重定义路径、年份窗口、模型名等常量
   (评审 §四.24「配置漂移」教训)。
3. 启动时校验输入清单:首次运行生成 SHA256 基线,此后逐文件比对;
   不一致说明旧仪器输入被改动,拒绝继续(``--rebaseline`` 可有意重建基线)。
"""
from __future__ import annotations

import hashlib
import json
import sys
import time
from pathlib import Path

# ---------------------------------------------------------------- 根

WORKSPACE = Path(__file__).resolve().parent          # D:\education\fund\title_pipeline
FUND_ROOT = WORKSPACE.parent                          # D:\education\fund
FORMAL    = FUND_ROOT / "formal"                      # 旧仪器(冻结,只读引用)

# ---------------------------------------------------------------- 只读输入(formal 侧)

NIH_CSV              = FORMAL / "data"   / "nih_all_2017-2026_v2.csv"
CORDIS_CSV           = FORMAL / "data"   / "combined_clean.csv"
PREPROCESSED_PKL     = FORMAL / "output" / "preprocessed.pkl"       # P7-2 标题vs全文对照、体系内子分析
PREPROCESSED_NO_EU   = FORMAL / "output" / "preprocessed_no_eu.pkl"
CORDIS_DATA          = FUND_ROOT / "cordis_data"                    # CORDIS 血缘正本(官方转储+过滤管道)
CORDIS_ORGS_H2020    = CORDIS_DATA / "h2020_extracted"  / "organization.csv"   # P0: ecMaxContribution 缺失回收(机构级求和;formal/data 镜像字节级一致)
CORDIS_ORGS_HORIZON  = CORDIS_DATA / "horizon_extracted" / "organization.csv"
CORDIS_PROJECTS_H2020   = CORDIS_DATA / "h2020_extracted"  / "project.csv"     # P0: 工期主源(与 combined_clean 同批转储同 vintage)
CORDIS_PROJECTS_HORIZON = CORDIS_DATA / "horizon_extracted" / "project.csv"

READONLY_INPUTS: dict[str, Path] = {
    "nih_csv":                NIH_CSV,
    "cordis_csv":             CORDIS_CSV,
    "preprocessed_pkl":       PREPROCESSED_PKL,
    "preprocessed_no_eu":     PREPROCESSED_NO_EU,
    "cordis_orgs_h2020":      CORDIS_ORGS_H2020,
    "cordis_orgs_horizon":    CORDIS_ORGS_HORIZON,
    "cordis_projects_h2020":  CORDIS_PROJECTS_H2020,
    "cordis_projects_horizon": CORDIS_PROJECTS_HORIZON,
}

# ---------------------------------------------------------------- 本工作区产物

DATA_DIR       = WORKSPACE / "data"        # 新产物:appl_id 回补表、分析数据集 v3、风格特征
CACHE_DIR      = WORKSPACE / "cache"       # 嵌入 memmap 等大可再生产物
OUTPUT_DIR     = WORKSPACE / "output"
LOG_DIR        = OUTPUT_DIR / "logs"
REPORT_DIR     = OUTPUT_DIR / "reports"
CHECKPOINT_DIR = OUTPUT_DIR / "checkpoints"
MANIFEST_PATH  = OUTPUT_DIR / "input_manifest.json"

ALL_DIRS = (DATA_DIR, CACHE_DIR, OUTPUT_DIR, LOG_DIR, REPORT_DIR, CHECKPOINT_DIR)


def ensure_dirs() -> None:
    for d in ALL_DIRS:
        d.mkdir(parents=True, exist_ok=True)


# ---------------------------------------------------------------- 分析参数(单一来源)

YEAR_MIN        = 2017
YEAR_MAX_MAIN   = 2025     # 主分析窗口终点;2026 为不完整年(评审 §四.1.4)
INCOMPLETE_YEAR = 2026     # 仅进「含 2026」敏感性,主分析剔除

# 嵌入模型(固定版本,P2 实现时登记权重 SHA;三模型内建冗余,稳健性 P7-1)
EMBEDDING_MODELS = {
    "pubmedbert": "microsoft/BiomedNLP-PubMedBERT-base-uncased-abstract-fulltext",  # 主模型
    "sapbert":    "cambridgeltl/SapBERT-from-PubMedBERT-fulltext",                  # 复跑 + 实体归一化
    "scibert":    "allenai/scibert_scivocab_uncased",                               # 复跑
}
EMBED_DIM   = 768
EMBED_DTYPE = "float16"     # 745K × 768 × 2B ≈ 1.1GB / 模型

K_CENTROIDS = (100, 200, 300)   # 微主题分辨率三档并列(改进方案 §二#8:分辨率参数,不 claim 最优)

SLICED_W_PROJECTIONS = 500      # 切片 Wasserstein 随机投影数(≥500)

REPORTER_API      = "https://api.reporter.nih.gov/v2/projects/search"
REPORTER_PAGE_SIZE = 500        # API 单页上限
APPLID_COVERAGE_GATE = 0.95     # 质量门 G1:appl_id 回补覆盖率下限

# ---------------------------------------------------------------- P0 常量(单一来源)

# 与 formal rebuild 一致的 25 IC(全量拉取按 财年×IC 切单元)
NIH_ICS = ["FIC", "NCATS", "NCCIH", "NCI", "NEI", "NHGRI", "NHLBI", "NIA",
           "NIAAA", "NIAID", "NIAMS", "NIBIB", "NICHD", "NIDA", "NIDCD",
           "NIDCR", "NIDDK", "NIEHS", "NIGMS", "NIMH", "NIMHD", "NINDS",
           "NINR", "NLM", "OD"]

# E2 一次获取:去重键(appl_id/project_num)+ NIH 侧官方标注(pref_terms/terms/RCDC,P5 用)
REPORTER_INCLUDE_FIELDS = ["ApplId", "ProjectNum", "FiscalYear", "ProjectTitle",
                           "Organization", "ActivityCode", "AwardAmount",
                           "AgencyIcAdmin", "PrefTerms", "Terms", "SpendingCategoriesDesc"]
REPORTER_CELL_SPLIT_AT = 9000   # API offset 硬上限 10,000(实测 2026-07-20),留安全边距
REPORTER_REQ_INTERVAL  = 0.35   # 秒/请求,礼貌限速
REPORTER_MAX_RETRY     = 6

# 机制过滤(formal filter/nih_mechanism_filter.py 同源;建筑/设备/捐赠,非研究机制)
MECHANISM_EXCLUDE_CODES = {"C06", "G20", "S10", "S15", "S06", "S21"}

NIH_PLACEHOLDER_AMOUNT = 1      # $1 占位剔除(评审数据层项)
INTRAMURAL_CODE_PREFIX = "Z"    # Z 系全部为院内活动代码;ZIA(23,039)单列以对齐评审计数

# CORDIS tier 推导:与 formal config/preprocess 同源(POC → Tier2;RIA 需词边界)
CORDIS_TIER1_PATTERNS = ["RIA", "ERC"]

# CORDIS 工期来源(金额年化的分母):EURIO 知识图谱项目命名图(EU 开放数据门户
# 登记的官方开放数据;旧 cordis-h2020projects.csv 已于 2026 年下线,实测 404)
CORDIS_KG_URL = "https://cordis.europa.eu/data/cordis-projectNamedGraph-jsonld.zip"

# 外部依赖登记(改进方案 §五):UMLS/WHO ICD-11 许可与密钥不进本文件,
# 经环境变量读取,缺失时对应步骤应明确报错而非静默降级。
#   UMLS_API_KEY      —— E1(免费 UTS 申请)
#   ICD11_CLIENT_ID / ICD11_CLIENT_SECRET —— E5(WHO 免费注册,E1 的回退路径)


def get_secret(name: str) -> str:
    """读取外部依赖密钥:环境变量优先,Windows 用户注册表(HKCU\\Environment)
    回退——后者使「用户级持久变量设好后未重启的会话」也能读到(2026-07-21 E1 实测)。
    缺失返回空串,由调用方明确报错。"""
    import os
    v = os.environ.get(name, "").strip()
    if v:
        return v
    if sys.platform == "win32":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
                v = winreg.QueryValueEx(k, name)[0].strip()
        except (FileNotFoundError, OSError):
            v = ""
    return v

# ---------------------------------------------------------------- 输入清单(SHA256 基线)


def sha256_file(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for blk in iter(lambda: f.read(chunk), b""):
            h.update(blk)
    return h.hexdigest()


def _stat_key(path: Path) -> tuple[int, int]:
    st = path.stat()
    return st.st_size, st.st_mtime_ns


def build_manifest() -> dict:
    """对全部只读输入记录 (size, mtime, sha256),返回清单 dict。"""
    entries = {}
    for key, path in READONLY_INPUTS.items():
        if not path.exists():
            entries[key] = {"path": str(path), "exists": False}
            continue
        size, mtime = _stat_key(path)
        entries[key] = {
            "path": str(path), "exists": True,
            "size": size, "mtime_ns": mtime,
            "sha256": sha256_file(path),
        }
    return {"generated_at": time.strftime("%Y-%m-%d %H:%M:%S"), "inputs": entries}


def verify_inputs(strict: bool = True) -> bool:
    """校验只读输入:无基线则生成基线;有基线则逐文件比对。

    快路径:size 与 mtime 均未变则信任基线 SHA(防的是 setup_data.py
    式意外覆盖,其必改 mtime);size/mtime 变了才重算 SHA 确认。
    strict=True 时任一不一致即返回 False(调用方应拒绝继续)。
    """
    ensure_dirs()
    if not MANIFEST_PATH.exists():
        manifest = build_manifest()
        MANIFEST_PATH.write_text(json.dumps(manifest, ensure_ascii=False, indent=2),
                                 encoding="utf-8")
        print(f"[config] 无基线,已生成输入清单基线 → {MANIFEST_PATH}")
        return True

    baseline = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))["inputs"]
    problems, rehashed = [], 0
    for key, path in READONLY_INPUTS.items():
        base = baseline.get(key, {})
        if not path.exists():
            problems.append(f"{key}: 文件缺失 ({path})")
            continue
        size, mtime = _stat_key(path)
        if base.get("size") == size and base.get("mtime_ns") == mtime and base.get("sha256"):
            continue  # 快路径:元数据未变,信任基线
        rehashed += 1
        if sha256_file(path) != base.get("sha256"):
            problems.append(f"{key}: SHA256 与基线不一致 —— 只读输入被改动!")
    if problems:
        for p in problems:
            print(f"[config][FATAL] {p}", file=sys.stderr)
        print("[config][FATAL] 若确认为有意变更,用 `python config.py --rebaseline` 重建基线。",
              file=sys.stderr)
        return not strict
    note = f"(其中 {rehashed} 个文件元数据变化,已重算 SHA 确认未变)" if rehashed else "(快路径)"
    print(f"[config] 输入清单校验通过 {note}")
    return True


if __name__ == "__main__":
    ensure_dirs()
    if "--rebaseline" in sys.argv:
        m = build_manifest()
        MANIFEST_PATH.write_text(json.dumps(m, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[config] 基线已重建 → {MANIFEST_PATH}")
        for k, v in m["inputs"].items():
            print(f"  {k:22s} {'OK ' if v['exists'] else 'MISSING':8s} {v.get('size', 0):>14,} B  {v['path']}")
    else:
        ok = verify_inputs(strict=True)
        sys.exit(0 if ok else 1)
