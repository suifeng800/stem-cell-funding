# -*- coding: utf-8 -*-
"""
stem_cell 主编排器(阶段 0:P0-E → P1-E → P2-E)
==================================================

与 title_pipeline run_all 同构:断点续跑、实时日志、pid+30s 心跳、
产物前向声明核验(质量门 2.0)、运行前只读输入 SHA 校验。

退出码约定(步骤脚本):
    0 = 成功;3 = 未实现(桩);4 = 外部资源失败(可续跑);5 = 质量门未过(停);其他 = 失败。

用法:
    python run_all.py --list
    python run_all.py
    python run_all.py --steps P0E,P1E
    python run_all.py --from P1E
    python run_all.py --force P2E
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import sc_config as config

EXIT_NOT_IMPLEMENTED = 3


@dataclass(frozen=True)
class Step:
    key: str
    title: str
    script: str
    outputs: tuple[str, ...]
    gate: str = ""


STEPS: list[Step] = [
    Step("P0E", "NIH 2014–2016 回补(RePORTER 全宇宙→v4 数据集)",
         "p0e_nih_backfill.py",
         ("data/nih_2014_2016_records.parquet", "data/analytical_dataset_v4.parquet",
          "data/appl_id_backfill_v4.parquet", "data/cordis_project_years_v4.parquet",
          "output/reports/p0e_report.json"),
         gate="G1 重验:2014–2016 逐年对账 ±200;appl_id 结构完备; "
              "tier 规则 v3 复现率 ≥0.999;无未解拉取截断"),
    Step("P1E", "语料扩展(NIH 2014–2016 并入;风格特征增量)",
         "p1e_corpus_extend.py",
         ("data/title_corpus_v4.parquet", "data/style_features_v4.parquet",
          "output/reports/p1e_report.json")),
    Step("P2E", "嵌入增量(新唯一文本三模型 mean+CLS,同 commit 校验)",
         "p2e_embed_extend.py",
         ("cache/emb_ext_pubmedbert.meta.json", "cache/emb_ext_sapbert.meta.json",
          "cache/emb_ext_scibert.meta.json", "output/reports/p2e_report.json")),
]

STATE_PATH = config.CHECKPOINT_DIR / "run_state.json"


# ---------------------------------------------------------------- 状态存取(原子写)


def load_state() -> dict:
    if STATE_PATH.exists():
        return json.loads(STATE_PATH.read_text(encoding="utf-8"))
    return {"steps": {}}


def save_state(state: dict) -> None:
    tmp = STATE_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, STATE_PATH)


def step_status(state: dict, key: str) -> str:
    return state["steps"].get(key, {}).get("status", "pending")


# ---------------------------------------------------------------- 单步执行


def run_step(step: Step, state: dict) -> str:
    log_path = config.LOG_DIR / f"{step.key.lower()}.log"
    script_path = config.WORKSPACE / "scripts" / step.script
    started = time.strftime("%Y-%m-%d %H:%M:%S")
    print(f"\n===== {step.key} {step.title} =====")
    print(f"      日志 → {log_path}")

    rec = state["steps"][step.key] = {"status": "running", "started": started,
                                      "log": str(log_path)}
    save_state(state)

    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    t0 = time.time()
    with open(log_path, "ab") as logf:
        logf.write(f"\n===== {step.key} started {started} =====\n".encode("utf-8"))
        logf.flush()
        proc = subprocess.Popen(
            [sys.executable, str(script_path)],
            cwd=str(config.WORKSPACE),
            env=env,
            stdout=logf,
            stderr=subprocess.STDOUT,
        )
        rec.update(pid=proc.pid, heartbeat=started)
        save_state(state)
        while True:
            rc = proc.poll()
            if rc is not None:
                break
            time.sleep(30)
            rec["heartbeat"] = time.strftime("%Y-%m-%d %H:%M:%S")
            save_state(state)
    elapsed = time.time() - t0
    rec.pop("pid", None)
    rec.pop("heartbeat", None)

    if rc == EXIT_NOT_IMPLEMENTED:
        rec.update(status="not_implemented", exit_code=rc, elapsed_s=round(elapsed, 1))
        print(f"      [未实现] 桩模块,规格见 scripts/{step.script} docstring")
    elif rc != 0:
        rec.update(status="failed", exit_code=rc, elapsed_s=round(elapsed, 1))
        print(f"      [失败] exit={rc},见日志")
    else:
        missing = [o for o in step.outputs if not (config.WORKSPACE / o).exists()]
        if missing:
            rec.update(status="failed", exit_code=rc, missing_outputs=missing,
                       elapsed_s=round(elapsed, 1))
            print(f"      [失败] 退出码 0 但产物缺失:{missing}(质量门 2.0:不放行)")
        else:
            rec.update(status="ok", exit_code=0, elapsed_s=round(elapsed, 1),
                       finished=time.strftime("%Y-%m-%d %H:%M:%S"))
            print(f"      [完成] {elapsed/60:.1f} min")
    save_state(state)
    return rec["status"]


# ---------------------------------------------------------------- 主流程


def main() -> int:
    ap = argparse.ArgumentParser(description="stem_cell 主编排器")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--steps", type=str, default="")
    ap.add_argument("--from", dest="from_step", type=str, default="")
    ap.add_argument("--force", type=str, default="")
    ap.add_argument("--skip-verify", action="store_true")
    args = ap.parse_args()

    config.ensure_dirs()
    state = load_state()

    if args.list:
        print(f"{'步骤':<5} {'状态':<16} {'标题'}")
        for s in STEPS:
            print(f"{s.key:<5} {step_status(state, s.key):<16} {s.title}")
            if s.gate:
                print(f"      {'':16} 门:{s.gate}")
        return 0

    if not args.skip_verify and not config.verify_inputs(strict=True):
        print("[run_all] 输入校验失败,终止。", file=sys.stderr)
        return 2

    keys = [s.key for s in STEPS]
    if args.steps:
        wanted = [k.strip().upper() for k in args.steps.split(",") if k.strip()]
        unknown = set(wanted) - set(keys)
        if unknown:
            print(f"[run_all] 未知步骤:{unknown}", file=sys.stderr)
            return 2
        todo = [s for s in STEPS if s.key in wanted]
    elif args.from_step:
        start = args.from_step.upper()
        if start not in keys:
            print(f"[run_all] 未知步骤:{start}", file=sys.stderr)
            return 2
        todo = [s for s in STEPS[keys.index(start):]]
    else:
        todo = list(STEPS)

    force = {k.strip().upper() for k in args.force.split(",") if k.strip()}
    failed, skipped_done, not_impl = [], [], []
    for step in todo:
        st = step_status(state, step.key)
        if st == "ok" and step.key not in force:
            print(f"[跳过] {step.key} 已完成(--force {step.key} 可重跑)")
            skipped_done.append(step.key)
            continue
        st = run_step(step, state)
        if st == "failed":
            failed.append(step.key)
            print(f"[run_all] {step.key} 失败,停止后续步骤(先修复再 --from {step.key} 续跑)。")
            break
        if st == "not_implemented":
            not_impl.append(step.key)
            continue

    print("\n===== 运行小结 =====")
    print(f"  完成(此前):{len(skipped_done)}  未实现(桩):{len(not_impl)}  失败:{len(failed)}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
