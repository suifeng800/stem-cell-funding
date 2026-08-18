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
import os
import shutil
import sys
import time
from pathlib import Path

# ---------------------------------------------------------------- 根

WORKSPACE = Path(__file__).resolve().parent          # 工作区根(仓库克隆目录)
FUND_ROOT = WORKSPACE.parent                          # 母目录(姐妹布局:数据输入按此派生)
# v2 自含输入面(2026-08-13 裁定):默认读姐妹目录 stem_cell_v2_inputs(溯源册见
# PROVENANCE.md);可用环境变量 STEM_CELL_INPUTS 覆盖(如 DOI-2 解包目录)。
INPUTS_ROOT = Path(os.environ.get("STEM_CELL_INPUTS",
                                  str(FUND_ROOT / "stem_cell_v2_inputs")))
TP        = INPUTS_ROOT / "title_pipeline"            # 母管道冻结产物(溯源见 PROVENANCE.md)
FORMAL    = INPUTS_ROOT / "formal"
SEEDS     = INPUTS_ROOT / "cache_seeds"               # 冻结种子中间件(emb_ext/s4 缓存等)
GATE_SEEDS = INPUTS_ROOT / "gate_samples_seeds"       # 人工标注冻结件(腿1 证据链)
SOURCES_ROOT = Path(os.environ.get("STEM_CELL_SOURCES", r"D:\education\sources"))
CORDIS_DATA = SOURCES_ROOT / "cordis"                 # 直取 sources(08-13 纪律;随 STEM_CELL_SOURCES 联动)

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
    "tp_title_corpus_v4":      TP_DATA / "title_corpus_v4.parquet",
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
    # cordis topics 直取 sources(两 topics.csv 与 cordis_data 字节级一致已验证;
    # 2026-08-13 用户裁定:F: 原件均有小错误隔离禁用,唯一数据源=D:/education/sources)
    "cordis_topics_h2020":     CORDIS_DATA / "h2020_extracted"  / "topics.csv",
    "cordis_topics_horizon":   CORDIS_DATA / "horizon_extracted" / "topics.csv",
    # formal_combined_clean 出册(08-13):原件系隔离件(内容错误),本链零脚本消费,
    # 待从 sources 重建后回归登记;verify_inputs 不再核此键。
    # ---- S26 门基线(08-14 验收整改:入预检面;s26_genre_flags 经 config.FORMAL 消费) ----
    "formal_nih_v2":                FORMAL / "data" / "nih_all_2017-2026_v2.csv",
    # CORDIS 字段左移勘误登记件(筛选稿 v3.0 §9 第5条a,R6;rescreen 分支独有,master 不加):
    # s0 勘误补丁输入,文件随 sources/DOI-2,不动输入包;SHA 与 DOI-2 PROVENANCE 交叉一致。
    "cordis_field_shift_errata":    SOURCES_ROOT / "cordis" / "annotations" / "field_shift_errata_11.json",
    # ---- 冻结种子中间件(stem_cell 自有;07-30 GPU 期算自 sources 文本,溯源见 PROVENANCE.md) ----
    "seed_emb_ext_pubmedbert_mean": SEEDS / "emb_ext_pubmedbert_mean.f16",
    "seed_emb_ext_pubmedbert_cls":  SEEDS / "emb_ext_pubmedbert_cls.f16",
    "seed_emb_ext_pubmedbert_meta": SEEDS / "emb_ext_pubmedbert.meta.json",
    "seed_emb_ext_sapbert_mean":    SEEDS / "emb_ext_sapbert_mean.f16",
    "seed_emb_ext_sapbert_cls":     SEEDS / "emb_ext_sapbert_cls.f16",
    "seed_emb_ext_sapbert_meta":    SEEDS / "emb_ext_sapbert.meta.json",
    "seed_emb_ext_scibert_mean":    SEEDS / "emb_ext_scibert_mean.f16",
    "seed_emb_ext_scibert_cls":     SEEDS / "emb_ext_scibert_cls.f16",
    "seed_emb_ext_scibert_meta":    SEEDS / "emb_ext_scibert.meta.json",
    "seed_emb_abs_s28_pubmedbert_mean": SEEDS / "emb_abs_s28_pubmedbert_mean.f16",
    "seed_emb_abs_s28_pubmedbert_meta": SEEDS / "emb_abs_s28_pubmedbert_mean.meta.json",
    "seed_emb_abs_s28_detrunc_mean":    SEEDS / "emb_abs_s28_detrunc_mean.f16",
    "seed_lca_abs_hits":            SEEDS / "lca_abs_hits.json",
    "seed_reporter_universe_2014_2016": SEEDS / "reporter_universe_2014_2016.parquet",
    "seed_s4b_umls_dict":           SEEDS / "s4b_umls_dict.json",
    "seed_s4_cui_cache":            SEEDS / "s4_cui_cache.jsonl",
    "seed_s4_entities":             SEEDS / "s4_entities.jsonl",
    "seed_s4_search_cache":         SEEDS / "s4_search_cache.jsonl",
    # ---- 人工标注冻结件(腿1 精度证据链;人判产物不可机器重导,随包发行;
    # 播种至 output/gate_samples/ 供 S18B/S18C 评分) ----
    "human_l1_annotation_r1":       GATE_SEEDS / "precision_400_annotation_export.csv",
    "human_l1_annotation_retest":   GATE_SEEDS / "precision_400_annotation_export_retest.csv",
}

# ---------------------------------------------------------------- 本工作区产物

DATA_DIR       = WORKSPACE / "data"
CACHE_DIR      = WORKSPACE / "cache"
OUTPUT_DIR     = WORKSPACE / "output"
LOG_DIR        = OUTPUT_DIR / "logs"
REPORT_DIR     = OUTPUT_DIR / "reports"
CHECKPOINT_DIR = OUTPUT_DIR / "checkpoints"
MANIFEST_PATH  = OUTPUT_DIR / "input_manifest.json"
# 仓内随版发行的冻结报告件(S26 适用性核查等):运行时仅补缺播种至 output/reports/
FROZEN_REPORT_SEEDS = WORKSPACE / "qc" / "frozen_reports"

ALL_DIRS = (DATA_DIR, CACHE_DIR, OUTPUT_DIR, LOG_DIR, REPORT_DIR, CHECKPOINT_DIR,
            OUTPUT_DIR / "gate_samples")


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


def input_fingerprint(paths) -> str:
    """防覆写守卫的输入指纹(2026-08-13 结构性修复)。
    判定依据 = 文件名 + size + 头尾各 64KB 内容哈希的合成;耐 mtime 变化(解包/拷贝
    不改判),大文件采样哈希故快。用法:checkpoint/产物写入 input_fp,加载时比对,
    不符则视为无 checkpoint 全量重算——杜绝「产物在库+checkpoint 完成」在输入版本
    切换后误留旧件(S27′ 短路假象、Phase C S21 回放两役实证)。"""
    h = hashlib.sha256()
    for p in paths:
        p = Path(p)
        h.update(p.name.encode("utf-8"))
        if not p.exists():
            h.update(b"MISSING")
            continue
        sz = p.stat().st_size
        h.update(str(sz).encode())
        with open(p, "rb") as f:
            h.update(f.read(65536))
            if sz > 65536:
                f.seek(max(0, sz - 65536))
                h.update(f.read())
    return h.hexdigest()[:16]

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
            "workspace": "stem_cell_v2",            "inputs": entries}


def seed_cache() -> int:
    """冻结种子播种:cache_seeds/→cache/、gate_samples_seeds/→output/gate_samples/、
    qc/frozen_reports/→output/reports/
    (仅补缺,不覆盖;run_all 启动时调用)。无 GPU 环境下这些 sources 派生/人工
    冻结件是链跑通的前提(P2E/S4/S28 回放校验、S18B/S18C 评分输入)。"""
    ensure_dirs()
    n = 0
    for src_dir, dst_dir in ((SEEDS, CACHE_DIR),
                             (GATE_SEEDS, OUTPUT_DIR / "gate_samples"),
                             (FROZEN_REPORT_SEEDS, REPORT_DIR)):
        if not src_dir.exists():
            continue
        for f in sorted(src_dir.iterdir()):
            dst = dst_dir / f.name
            if not dst.exists():
                shutil.copy2(f, dst)
                n += 1
    if n:
        print(f"[sc_config] 冻结种子播种 {n} 件(cache/gate_samples/reports)")
    return n


def verify_inputs(strict: bool = True) -> bool:
    """校验只读输入:无基线则生成基线;有基线则逐文件比对。
    快路径:size 与 mtime 均未变则信任基线 SHA(防意外覆盖,其必改 mtime)。
    """
    ensure_dirs()
    if not MANIFEST_PATH.exists():
        template = WORKSPACE / "input_manifest_baseline.json"
        if template.exists():
            shutil.copy2(template, MANIFEST_PATH)
            print("[sc_config] 采用随仓基线 input_manifest_baseline.json(首跑即真校验)")
        else:
            manifest = build_manifest()
            MANIFEST_PATH.write_text(json.dumps(manifest, ensure_ascii=False, indent=2),
                                     encoding="utf-8")
            print(f"[sc_config] 无基线,已生成输入清单基线 → {MANIFEST_PATH}")
        return True

    repo_baseline = {}
    repo_tpl = WORKSPACE / "input_manifest_baseline.json"
    if repo_tpl.exists():
        repo_baseline = json.loads(repo_tpl.read_text(encoding="utf-8")).get("inputs", {})
    baseline = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))["inputs"]
    problems, rehashed = [], 0
    for key, path in READONLY_INPUTS.items():
        base = baseline.get(key, {})
        if not base.get("sha256") and key in repo_baseline:
            base = repo_baseline[key]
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
