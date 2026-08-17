# -*- coding: utf-8 -*-
"""rescreen_clean.py — rescreen 敏感性臂的可再生产物清理(2026-08-17)

只清 v3.3 干链(S0/S5/S13/S17/S19/S20/S21/S23/S30/S18D/S31B)的可再生产物 +
run_state/checkpoints/logs。**保留**:P0E–P2E 产物(本臂复用不重跑)、inherited
v3.0 冻结报告(S22/S24–S29 等)、gate_samples 播种件、冻结输入与 .git。
与 master 线的 `run_all.py --fresh` 不同:--fresh 会连 P0E–P2E 与 inherited
报告一并清掉且无种子回填,故 rescreen 线用本脚本。--dry 只列出不删除。
"""
import argparse
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent

PRODUCTS = [
    "data/s0_corpus.parquet",
    "data/s12_lexical.parquet",
    "data/screening_set.parquet",
    "data/screening_groups_v3.parquet",
    "data/era_post_s19.parquet",
    "data/s20_cells.parquet",
    "data/s23_stem_types.parquet",
    "output/reports/screening_report.json",
    "output/reports/s5_gates_prep.json",
    "output/reports/groups_v3_report.json",
    "output/reports/purge_registry_v3.json",
    "output/reports/lca_report.json",
    "output/reports/era_lca_report.json",
    "output/reports/s20_cells_report.json",
    "output/reports/s21_sw2_main.json",
    "output/reports/s21_report.json",
    "output/reports/s23_stem_types_report.json",
    "output/reports/rescreen_delta_v30_to_v33.json",
    "output/reports/l1_precision_report_v33.json",
    "output/reports/s31b_reproduction_report.json",
    "output/gate_samples/purge_registry_v3.csv",
    "cache/s21_prog.json",
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry", action="store_true", help="只列出不删除")
    args = ap.parse_args()
    to_del = [BASE / p for p in PRODUCTS if (BASE / p).exists()]
    cp = BASE / "output" / "checkpoints"
    done = sorted(cp.glob("*.done")) if cp.exists() else []
    rs = cp / "run_state.json"
    logs_dir = BASE / "output" / "logs"
    logs = sorted(logs_dir.glob("*.log")) if logs_dir.exists() else []
    n = len(to_del) + len(done) + (1 if rs.exists() else 0) + len(logs)
    for p in to_del + done + logs:
        print(f"[del] {p.relative_to(BASE)}")
    if rs.exists():
        print(f"[del] {rs.relative_to(BASE)}")
    print(f"[rescreen_clean] 将删除 {n} 件(仅 rescreen 干链可再生产物;"
          f"保留 P0E–P2E 与 inherited v3.0 冻结报告)")
    if args.dry:
        print("[dry] 未删除")
        return 0
    for p in to_del:
        p.unlink(missing_ok=True)
    for p in done:
        p.unlink(missing_ok=True)
    if rs.exists():
        rs.unlink()
    for p in logs:
        p.unlink(missing_ok=True)
    print("[rescreen_clean] 完成")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
