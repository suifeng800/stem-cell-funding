# -*- coding: utf-8 -*-
"""
stem_cell — 单一配置源(干细胞全链条工作区)
==================================================

治理文档(先读):
- ``fund/title_pipeline/STEM_CELL_FULLCHAIN_DESIGN_2026-07-22.md``  —— 设计 v2.6(§14 全部闭合,阶段 0 启动令 2026-07-22 下达)
- ``fund/title_pipeline/config.py``                                —— 母管道配置(常量单一来源,本文件只读引用)

操作纪律(设计 §3.3/§11):
1. 原始数据与母管道产物**只读共享**:READONLY_INPUTS 以绝对路径指向
   title_pipeline 产物与 cordis_data 正本;任何步骤不得对其写入,
   新产物一律写本工作区(data/cache/output)。
2. 本文件是唯一配置:脚本不得局部重定义路径、年份窗口、模型名等常量。
3. 启动时校验输入清单:首次运行生成 SHA256 基线,此后逐文件比对;
   ``--rebaseline`` 仅在输入清单**新增条目**时执行并登记理由(P8 纪律)。
4. 模块命名注记:本工作区配置模块名为 ``sc_config``(非 ``config``)——
   母管道 p0/p1 模块内部 ``import config`` 须解析到 title_pipeline 自身,
   同名模块会造成 sys.modules 冲突(2026-07-22 工作区设计)。
"""
from __future__ import annotations

import hashlib
import json
import sys
import time
from pathlib import Path

# ---------------------------------------------------------------- 根

WORKSPACE = Path(__file__).resolve().parent          # 工作区根(仓库克隆目录)
FUND_ROOT = WORKSPACE.parent                          # 母目录(姐妹布局:数据输入按此派生)
TP        = FUND_ROOT / "title_pipeline"              # 母管道数据产物(冻结,只读引用;DOI-2 姐妹目录)
FORMAL    = FUND_ROOT / "formal"
CORDIS_DATA = FUND_ROOT / "cordis_data"

# 母管道模块:vendored 字节级拷贝(仓内 external/title_pipeline/,见 PROVENANCE.md)
# 以显式文件位置加载为独立模块名(tp_config/tp_p0),不依赖 sys.path 顺序——
# 防 site-packages 同名包遮蔽;p0 模块内部 ``import config`` 由其自身
# sys.path.insert 解析到同布局的 vendored config.py(此时 sys.modules 无
# 'config' 占位,安全)。
import importlib.util as _ilu


def _load_tp_module(name: str, path: Path):
    spec = _ilu.spec_from_file_location(name, path)
    mod = _ilu.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


_TP_VENDOR = WORKSPACE / "external" / "title_pipeline"
tp_config = _load_tp_module("tp_config", _TP_VENDOR / "config.py")                    # 母管道配置(vendored)
tp_p0 = _load_tp_module("tp_p0", _TP_VENDOR / "scripts" / "p0_data_foundation.py")    # 母管道 P0 纯函数/常量(vendored)

# ---------------------------------------------------------------- 只读输入

TP_DATA   = TP / "data"
TP_CACHE  = TP / "cache"
TP_REPORT = TP / "output" / "reports"

READONLY_INPUTS: dict[str, Path] = {
    # 母管道数据产物(阶段 0 的直接输入)
    "tp_analytical_v3":        TP_DATA / "analytical_dataset_v3.parquet",
    "tp_title_corpus":         TP_DATA / "title_corpus.parquet",
    "tp_style_features":       TP_DATA / "style_features.parquet",
    "tp_appl_id_backfill":     TP_DATA / "appl_id_backfill.parquet",
    "tp_cordis_project_years": TP_DATA / "cordis_project_years.parquet",
    "tp_p5_entities":          TP_DATA / "p5_entities.jsonl",
    # 母管道缓存产物(工期表 / 嵌入体与登记)
    "tp_cordis_durations":     TP_CACHE / "cordis_durations_v2.parquet",
    "tp_emb_meta_pubmedbert":  TP_CACHE / "emb_pubmedbert.meta.json",
    "tp_emb_meta_sapbert":     TP_CACHE / "emb_sapbert.meta.json",
    "tp_emb_meta_scibert":     TP_CACHE / "emb_scibert.meta.json",
    "tp_emb_pubmedbert_mean":  TP_CACHE / "emb_pubmedbert_mean.f16",
    "tp_emb_pubmedbert_cls":   TP_CACHE / "emb_pubmedbert_cls.f16",
    "tp_emb_sapbert_mean":     TP_CACHE / "emb_sapbert_mean.f16",
    "tp_emb_sapbert_cls":      TP_CACHE / "emb_sapbert_cls.f16",
    "tp_emb_scibert_mean":     TP_CACHE / "emb_scibert_mean.f16",
    "tp_emb_scibert_cls":      TP_CACHE / "emb_scibert_cls.f16",
    # 母管道报告(溯源:commit/口径/G1 实测)
    "tp_p0_report":            TP_REPORT / "p0_report.json",
    "tp_p1_style":             TP_REPORT / "p1_style_asymmetry.json",
    "tp_p2_report":            TP_REPORT / "p2_report.json",
    # cordis_data 正本(A3 需求侧;D5 框架归属以 combined_clean.source 为准)
    "cordis_topics_h2020":     CORDIS_DATA / "h2020_extracted"  / "topics.csv",
    "cordis_topics_horizon":   CORDIS_DATA / "horizon_extracted" / "topics.csv",
    "formal_combined_clean":   FORMAL / "data" / "combined_clean.csv",
}

# ---------------------------------------------------------------- 本工作区产物

DATA_DIR       = WORKSPACE / "data"
CACHE_DIR      = WORKSPACE / "cache"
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

# 时间窗(设计 §3.1,C1/D4):名义窗口 2014-01-01 – 2026-06-30
YEAR_MIN        = 2014
YEAR_MAX_MAIN   = 2025     # 主分析口径完整年终点
INCOMPLETE_YEAR = 2026     # 不完整年旗标:计数列入,率/份额/趋势剔除

# P0-E 回补范围(设计 §3.3):FY2014–2016 × 25 IC ≈ 75 单元
BACKFILL_YEARS  = (2014, 2015, 2016)

# NIH tier 词表(溯源:formal 重建管道 fund/scripts/download_all_nih.py
# TIER1_CODES,该词表即 v2 CSV「层级」列的生成规则——本工作区经
# 「v3 上复现率 ≥0.999」实测校验后才用于 2014–2016 新记录,见 p0e G1c)
NIH_TIER1_CODES = {
    "R01", "R21", "R03", "R15", "R56",           # 标准研究者发起
    "P01",                                        # 项目群(研究者发起中心级)
    "DP1", "DP2", "DP3", "DP4", "DP5",            # NIH 主任高风险/创新
    "R00", "R37", "R35",                          # 职业过渡/MERIT/MIRA
    "R61", "R33",                                 # phased innovation
}


def classify_nih_tier(activity_code: str) -> str:
    """formal classify_tier 同构:活动代码 ∈ TIER1_CODES → tier1,否则 tier2。"""
    code = (activity_code or "").strip().upper()
    return "tier1" if code in NIH_TIER1_CODES else "tier2"


# G1 门(设计 §3.3 重验标准;沿用母管道 P0 先例)
G1_APPLID_COVERAGE   = tp_config.APPLID_COVERAGE_GATE   # 0.95
G1_FY_RECONCILE_TOL  = 200      # 逐年对账容差(沿用 P0 ±200 标准)
G1_TIER_REPRODUCTION = 0.999    # tier 规则在 v3 NIH 上的复现率下限

# 嵌入(与母管道 P2 完全同仪器;commit 以母管道 meta 登记为准,P2-E 校验)
EMBEDDING_MODELS = tp_config.EMBEDDING_MODELS
EMBED_DIM        = tp_config.EMBED_DIM
EMBED_DTYPE      = tp_config.EMBED_DTYPE

# RePORTER 拉取参数(沿用母管道实测值)
REPORTER_API        = tp_config.REPORTER_API
REPORTER_PAGE_SIZE  = tp_config.REPORTER_PAGE_SIZE
REPORTER_CELL_SPLIT_AT = tp_config.REPORTER_CELL_SPLIT_AT
REPORTER_REQ_INTERVAL  = tp_config.REPORTER_REQ_INTERVAL
REPORTER_MAX_RETRY     = tp_config.REPORTER_MAX_RETRY
REPORTER_INCLUDE_FIELDS = tp_config.REPORTER_INCLUDE_FIELDS
NIH_ICS             = tp_config.NIH_ICS
MECHANISM_EXCLUDE_CODES = tp_config.MECHANISM_EXCLUDE_CODES
NIH_PLACEHOLDER_AMOUNT  = tp_config.NIH_PLACEHOLDER_AMOUNT
INTRAMURAL_CODE_PREFIX  = tp_config.INTRAMURAL_CODE_PREFIX

get_secret   = tp_config.get_secret
sha256_file  = tp_config.sha256_file

# ---------------------------------------------------------------- 输入清单(SHA256 基线)


def _stat_key(path: Path) -> tuple[int, int]:
    st = path.stat()
    return st.st_size, st.st_mtime_ns


def build_manifest() -> dict:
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
    return {"generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "workspace": "stem_cell",
            "inputs": entries}


def verify_inputs(strict: bool = True) -> bool:
    """校验只读输入:无基线则生成基线;有基线则逐文件比对。
    快路径:size 与 mtime 均未变则信任基线 SHA(防意外覆盖,其必改 mtime)。
    """
    ensure_dirs()
    if not MANIFEST_PATH.exists():
        manifest = build_manifest()
        MANIFEST_PATH.write_text(json.dumps(manifest, ensure_ascii=False, indent=2),
                                 encoding="utf-8")
        print(f"[sc_config] 无基线,已生成输入清单基线 → {MANIFEST_PATH}")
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
            continue
        rehashed += 1
        if sha256_file(path) != base.get("sha256"):
            problems.append(f"{key}: SHA256 与基线不一致 —— 只读输入被改动!")
    if problems:
        for p in problems:
            print(f"[sc_config][FATAL] {p}", file=sys.stderr)
        print("[sc_config][FATAL] 若确认为有意变更(输入清单新增),用 "
              "`python sc_config.py --rebaseline <理由>` 重建基线并登记(P8 纪律)。",
              file=sys.stderr)
        return not strict
    note = f"(其中 {rehashed} 个文件元数据变化,已重算 SHA 确认未变)" if rehashed else "(快路径)"
    print(f"[sc_config] 输入清单校验通过 {note}")
    return True


if __name__ == "__main__":
    ensure_dirs()
    if "--rebaseline" in sys.argv:
        reason = " ".join(a for a in sys.argv[1:] if a != "--rebaseline") or "(未填理由)"
        m = build_manifest()
        m["rebaseline_reason"] = reason
        m["rebaseline_log"] = []
        if MANIFEST_PATH.exists():
            old = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
            m["rebaseline_log"] = old.get("rebaseline_log", []) + [
                {"at": m["generated_at"], "reason": reason,
                 "prev_generated_at": old.get("generated_at")}]
        MANIFEST_PATH.write_text(json.dumps(m, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[sc_config] 基线已重建(理由:{reason})→ {MANIFEST_PATH}")
        for k, v in m["inputs"].items():
            print(f"  {k:24s} {'OK ' if v['exists'] else 'MISSING':8s} "
                  f"{v.get('size', 0):>14,} B  {v['path']}")
    else:
        ok = verify_inputs(strict=True)
        sys.exit(0 if ok else 1)
