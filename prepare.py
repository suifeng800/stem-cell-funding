# -*- coding: utf-8 -*-
"""
prepare.py — 审稿人一次性准备(两步复现的第 1 步)
================================================================
用途:
  1. 检查 Python 版本(要求 3.12);
  2. 安装依赖(requirements.txt + spaCy BC5CDR 模型,已满足则跳过);
  3. 定位冻结输入包(stem_cell_v2_inputs)与原始数据源(sources):
     优先读环境变量 STEM_CELL_INPUTS / STEM_CELL_SOURCES,否则找仓同级目录
     `../stem_cell_v2_inputs` 与 `../sources`;
  4. 把定位结果写入仓内 `repro.env.json`(gitignore,不污染仓库),
     run_all 启动时自动读取;
  5. 校验冻结输入 SHA(与随仓基线 input_manifest_baseline.json 比对)。

用法:
  python prepare.py              # 完整准备
  python prepare.py --skip-deps  # 依赖已装好,只做路径定位与校验

准备完成后执行第 2 步:
  python run_all.py --fresh      # 清空可再生产物 → 播种 → 全链复跑
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent
ENV_FILE = REPO / "repro.env.json"


def check_python() -> None:
    major, minor = sys.version_info[:2]
    print(f"[prepare] Python {sys.version.split()[0]}")
    if (major, minor) != (3, 12):
        print("[prepare][警告] 依赖按 Python 3.12 钉版;当前版本不同,"
              "运行可能失败。建议使用 Python 3.12。", file=sys.stderr)


def install_deps() -> bool:
    req = REPO / "requirements.txt"
    print("[prepare] 安装依赖(requirements.txt)...")
    try:
        subprocess.run([sys.executable, "-m", "pip", "install", "-r", str(req)],
                       check=True)
    except subprocess.CalledProcessError as e:
        print(f"[prepare][失败] pip 安装退出码 {e.returncode};"
              "可手动安装后重跑 `python prepare.py --skip-deps`。", file=sys.stderr)
        return False
    try:
        import spacy
        if not spacy.util.is_package("en_ner_bc5cdr_md"):
            print("[prepare] 下载 spaCy 模型 en_ner_bc5cdr_md ...")
            subprocess.run([sys.executable, "-m", "spacy", "download",
                            "en_ner_bc5cdr_md"], check=True)
    except subprocess.CalledProcessError as e:
        print(f"[prepare][失败] spaCy 模型下载退出码 {e.returncode}。", file=sys.stderr)
        return False
    except ImportError:
        print("[prepare][失败] spaCy 未安装(requirements 安装异常)。", file=sys.stderr)
        return False
    return True


def resolve_inputs() -> Path | None:
    env = os.environ.get("STEM_CELL_INPUTS")
    cands = [Path(env)] if env else []
    cands.append(REPO.parent / "stem_cell_v2_inputs")
    try:
        import sc_config
        cands.append(sc_config.INPUTS_ROOT)
    except Exception:
        pass
    for cand in cands:
        if (cand / "INPUTS_MANIFEST.json").exists() or \
                (cand / "title_pipeline" / "data" / "title_corpus.parquet").exists():
            return cand
    return None


def resolve_sources() -> Path | None:
    env = os.environ.get("STEM_CELL_SOURCES")
    cands = [Path(env)] if env else []
    cands.append(REPO.parent / "sources")
    try:
        import sc_config
        cands.append(sc_config.SOURCES_ROOT)
    except Exception:
        pass
    for cand in cands:
        if (cand / "nih" / "reporter_universe_2017_2026").is_dir() and \
                (cand / "cordis" / "h2020_extracted" / "project.csv").exists():
            return cand
    return None


def main() -> int:
    ap = argparse.ArgumentParser(description="stem_cell 一次性准备(第 1 步)")
    ap.add_argument("--skip-deps", action="store_true", help="跳过依赖安装")
    args = ap.parse_args()

    check_python()
    if not args.skip_deps and not install_deps():
        return 1

    inputs = resolve_inputs()
    sources = resolve_sources()
    problems = []
    if inputs is None:
        problems.append("未找到冻结输入包 stem_cell_v2_inputs:设置环境变量 "
                        "STEM_CELL_INPUTS,或将其解包到本仓同级目录")
    if sources is None:
        problems.append("未找到原始数据源 sources:设置环境变量 "
                        "STEM_CELL_SOURCES,或将其解包到本仓同级目录")
    if problems:
        for p in problems:
            print(f"[prepare][失败] {p}", file=sys.stderr)
        return 2

    os.environ["STEM_CELL_INPUTS"] = str(inputs)
    os.environ["STEM_CELL_SOURCES"] = str(sources)

    ENV_FILE.write_text(json.dumps({
        "inputs": str(inputs),
        "sources": str(sources),
        "prepared_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "python": sys.version.split()[0],
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[prepare] 路径配置已写入 {ENV_FILE.name}")
    print(f"[prepare]   STEM_CELL_INPUTS  = {inputs}")
    print(f"[prepare]   STEM_CELL_SOURCES = {sources}")

    # 输入 SHA 校验(随仓基线;失败会给出明确原因)
    import sc_config as config
    ok = config.verify_inputs(strict=True)
    if not ok:
        print("[prepare][失败] 输入清单 SHA 校验未通过,请核对下载完整性。",
              file=sys.stderr)
        return 3
    print("[prepare] 输入清单 SHA 校验通过")
    print("\n[prepare] 准备完成。第 2 步:python run_all.py --fresh")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
