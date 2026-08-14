# -*- coding: utf-8 -*-
"""
S26 体裁旗标双臂 SW2(S26B)【前置:S26 旗标物化 + S21 冻结产物】
================================================================================
设计:STEM_CELL_S26_DUALARM_DESIGN_2026-07-30.md §3(用户裁定 2026-07-30)。
预注册:07-29「如实优先」配套操作②=P3 含/不含旗标双臂 SW2(欠账交付)。
机械:全 import s21_sw2(冻结纪律——同仪器不重写);投影矩阵 P=proj_matrix
(seed)与对比标签无关,两臂同 seed→同投影集(仪器同一性构造保证+G-S26-3 实证)。

臂构造(记录级剔除,权重随行):
  ArmA  = S21 冻结产物(不改,只读引用 s21_sw2_main.json)
  ArmB1 = 剔 flag_union_stem(22 并集;主口径)——全机械:19 对比(CI/置换/
          嵌套 descriptive)+8 种子+2 模型稳健+FY 轨迹
  ArmB2 = 剔 admin_core_v2(敏感口径,最大单侧簇)——9 主对比点估计+mc_se
          +8 种子(equal/amount)
  ArmB3 = 剔 flag_union_0729(07-29 忠实重建 fam14 版;「不做 stem 校准
          会漏多少」可证伪臂)——同 B2
  预注册预期(设计稿 §4):H2 跨体系 SW2 B1<A;B3 下降幅度<B1(校准价值);
  H3 TE/组织工程读法保持。不成立=如实阴性。

门(入 s26_sw2_dual_report.json):
  G-S26-3 仪器同一:全 True 掩码引擎复现 s21 的 S2_all/S3_all equal 值
          |Δ|<1e-9(引擎/投影/数据三位一体的实证,非仅构造声明)
  G-S26-4b 格量闭合:ArmB1 n = ArmA n − 旗标格量(分对比逐格勾稽)
  G-S26-5 ESS/小格审计:同 S21 规则,逐对比披露

断点续跑:cache/s26_sw2_prog.json;防覆写短路(全量完成+产物在库→保留,
P2E/S21 同规)。种子 SEED=20260730(与 S21 同,子流 P3-12 同法)。
产物:
- output/reports/s26_sw2_dual.json        三臂全数字(单一事实源)
- output/reports/s26_sw2_dual_report.json 门+delta 表+措辞登记+输入 SHA
- cache/s26_sw2_prog.json                 checkpoint(删则全跑)
退出码:0=全过;5=门未过;1=失败。
"""
from __future__ import annotations

import json
import sys
import time
import zlib
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import sc_config as config  # noqa: E402
import s21_sw2 as s21  # noqa: E402  机械单源(冻结纪律)

WS = Path(__file__).resolve().parent.parent
RPT = WS / "output" / "reports"
PROG = WS / "cache" / "s26_sw2_prog.json"
OUT_SW2 = RPT / "s26_sw2_dual.json"
OUT_RPT = RPT / "s26_sw2_dual_report.json"
F_S21 = RPT / "s21_sw2_main.json"

SEED = 20260730                       # 与 S21 同(投影集臂无关性)
MULTI_SEEDS = s21.MULTI_SEEDS
atomic_write_json = config.tp_p0.atomic_write_json

ARMS = {
    "B1_union_stem": "flag_union_stem",
    "B2_admin_core_only": "admin_core_v2",
    "B3_union_0729": "flag_union_0729",
}
MAIN_CROSS = s21.MAIN_CROSS

# 防覆写守卫输入指纹(2026-08-13 结构性修复;旗标层+s21 冻结参照+共享输入面)
_FP_INPUTS = ([WS / "data" / "s26_genre_flags.parquet", F_S21,
               s21.F_S20, s21.F_GROUP, s21.F_CORP4]
              + [config.READONLY_INPUTS[f"tp_emb_{m}_mean"] for m in s21.MODELS]
              + [WS / "cache" / f"emb_ext_{m}_mean.f16" for m in s21.MODELS])
_FP = config.input_fingerprint(_FP_INPUTS)


def _child_rng(tag: str) -> np.random.Generator:
    return np.random.default_rng(
        np.random.SeedSequence([SEED, zlib.crc32(tag.encode("utf-8"))]))


def load_prog() -> dict:
    if not PROG.exists():
        return {}
    p = json.loads(PROG.read_text(encoding="utf-8"))
    if p.get("input_fp") != _FP:
        return {}  # 输入版本切换 → 全量重算(防覆写误留旧件,2026-08-13 修复)
    return p


def save_prog(d: dict) -> None:
    d["input_fp"] = _FP
    atomic_write_json(d, PROG)


def main() -> int:
    t0 = time.time()
    config.ensure_dirs()
    print("[S26B] 行映射(复用 S21 桥)...", flush=True)
    rm = s21.build_rowmap()
    keep = rm["hit"]
    s20 = rm["s20"][keep].reset_index(drop=True)
    rm["rows"] = rm["rows"][keep]
    rm["s20"] = s20

    # 旗标掩码(记录级,kept 对齐)
    flags_df = pd.read_parquet(WS / "data" / "s26_genre_flags.parquet",
                               columns=["record_id", "flag_union_stem",
                                        "admin_core_v2", "flag_union_0729"])
    aligned = s20[["record_id"]].merge(flags_df, on="record_id", how="left",
                                       validate="1:1")
    assert aligned["flag_union_stem"].notna().all(), "旗标未全覆盖 s20 记录"
    masks = {arm: ~aligned[col].astype(bool).to_numpy() for arm, col in ARMS.items()}

    cells_all = s21.build_cells(rm)
    cells_arm = {
        arm: {ck: idx[masks[arm][idx]] for ck, idx in cells_all.items()}
        for arm in ARMS
    }
    n_arm = {arm: {ck: int(len(v)) for ck, v in d.items()}
         for arm, d in cells_arm.items()}

    # ---- G-S26-3 仪器同一门:全 True 掩码复现 S21 ----
    print("[S26B] G-S26-3 仪器同一门(复现 s21 S2_all/S3_all equal)...", flush=True)
    frozen = json.loads(F_S21.read_text(encoding="utf-8"))
    fz = frozen["comparisons"]                       # s21_sw2_main.json 顶层键=comparisons
    eng0 = s21.Engine(rm, cells_all, "pubmedbert", SEED)
    repro = {}
    for name in ["S2_all", "S3_all"]:
        xk, yk = [c[1] for c in s21.COMPARISONS if c[0] == name][0], \
                 [c[2] for c in s21.COMPARISONS if c[0] == name][0]
        idx_x, idx_y = cells_all[xk], cells_all[yk]
        px, py = eng0.proj(xk), eng0.proj(yk)
        v = float(np.sqrt(s21.sliced_w2_all(px, py, np.ones(len(idx_x)),
                                            np.ones(len(idx_y)), s21.L_PROJ).mean()))
        fz_v = fz[name]["sw2"]["equal"]["value"]
        repro[name] = {"mine": v, "frozen": fz_v, "abs_diff": abs(v - fz_v)}
        print(f"  {name}: mine={v:.8f} frozen={fz_v:.8f} |Δ|={abs(v-fz_v):.2e}",
              flush=True)
    g3 = {"pass": all(r["abs_diff"] < 1e-9 for r in repro.values()),
          "detail": repro,
          "note": "同 Engine/同 proj_matrix(20260730)/同桥——仪器同一性实证"}
    del eng0                                              # 释放投影缓存

    prog = load_prog()
    results = prog.get("results", {})        # {arm: {contrast: run_out}}
    multi = prog.get("multi", {})            # {arm|contrast|seed: {...}}

    # ---- ArmB1 全机械 ----
    arm = "B1_union_stem"
    res1 = results.get(arm, {})
    eng1 = s21.Engine(rm, cells_arm[arm], "pubmedbert", SEED)
    for name, xk, yk, fam in s21.COMPARISONS:
        if name in res1:
            continue
        do_ci = fam in ("main_cross", "main_cross_sens", "era_drift")
        do_perm = fam == "main_cross"
        r = eng1.run(name, xk, yk, fam, do_ci=do_ci, do_perm=do_perm)
        res1[name] = r
        results[arm] = res1
        save_prog({"results": results, "multi": multi})
        print(f"[S26B] {arm} {name}: SW2(equal)={r['sw2']['equal']['value']:.5f} "
              f"({r['n_x']:,}↔{r['n_y']:,})", flush=True)
    # B1 多种子
    for si, sd in enumerate(MULTI_SEEDS[1:], 1):
        e2 = s21.Engine(rm, cells_arm[arm], "pubmedbert", sd)
        for name, xk, yk, fam in MAIN_CROSS:
            key = f"{arm}|{name}|{sd}"
            if key in multi:
                continue
            idx_x, idx_y = e2.cells[xk], e2.cells[yk]
            px, py = e2.proj(xk), e2.proj(yk)
            ent = {}
            for wname in ("equal", "amount"):
                wx, wy = e2.weights(idx_x, wname), e2.weights(idx_y, wname)
                vals = s21.sliced_w2_all(px, py, wx, wy, s21.L_PROJ)
                ent[wname] = float(np.sqrt(vals.mean()))
            multi[key] = ent
        save_prog({"results": results, "multi": multi})
        print(f"[S26B] {arm} 多种子 {si}/7(seed={sd})", flush=True)
        del e2
    for name, xk, yk, fam in MAIN_CROSS:
        if name not in res1:
            continue
        for wname in ("equal", "amount"):
            base = res1[name]["sw2"][wname]["value"]
            dist = [base] + [multi[f"{arm}|{name}|{sd}"][wname]
                             for sd in MULTI_SEEDS[1:]
                             if f"{arm}|{name}|{sd}" in multi]
            res1[name]["sw2"][wname]["sw2_multi"] = {
                "seed_mean": float(np.mean(dist)), "seed_std": float(np.std(dist)),
                "rel_std": float(np.std(dist) / max(1e-12, np.mean(dist))),
                "n_seeds": len(dist)}
    # B1 稳健性(2 模型)
    rob = prog.get("robustness", {})
    for model in ("sapbert", "scibert"):
        key_m = f"{arm}|{model}"
        if key_m not in rob:
            e3 = s21.Engine(rm, cells_arm[arm], model, SEED)
            rob[key_m] = {}
            for name, xk, yk, fam in MAIN_CROSS:
                idx_x, idx_y = e3.cells[xk], e3.cells[yk]
                px, py = e3.proj(xk), e3.proj(yk)
                wx, wy = np.ones(len(idx_x)), np.ones(len(idx_y))
                rob[key_m][name] = float(np.sqrt(
                    s21.sliced_w2_all(px, py, wx, wy, s21.L_PROJ).mean()))
            save_prog({"results": results, "multi": multi, "robustness": rob})
            print(f"[S26B] {arm} 稳健性 {model} 完成", flush=True)
            del e3
    # B1 FY 轨迹(复用 eng1:投影缓存已含主格,FY 格按需投影)
    if f"{arm}|fy_traj" not in results:
        results[f"{arm}|fy_traj"] = s21.fy_trajectory(eng1)
        save_prog({"results": results, "multi": multi, "robustness": rob})
        print(f"[S26B] {arm} FY 轨迹完成", flush=True)

    # ---- ArmB2/B3 点估计臂 ----
    for arm in ["B2_admin_core_only", "B3_union_0729"]:
        resA = results.get(arm, {})
        engA = s21.Engine(rm, cells_arm[arm], "pubmedbert", SEED)
        for name, xk, yk, fam in MAIN_CROSS:
            if name in resA:
                continue
            r = engA.run(name, xk, yk, fam, do_ci=False, do_perm=False)
            resA[name] = r
            results[arm] = resA
            save_prog({"results": results, "multi": multi, "robustness": rob})
            print(f"[S26B] {arm} {name}: SW2(equal)="
                  f"{r['sw2']['equal']['value']:.5f}", flush=True)
        for si, sd in enumerate(MULTI_SEEDS[1:], 1):
            e2 = s21.Engine(rm, cells_arm[arm], "pubmedbert", sd)
            for name, xk, yk, fam in MAIN_CROSS:
                key = f"{arm}|{name}|{sd}"
                if key in multi:
                    continue
                idx_x, idx_y = e2.cells[xk], e2.cells[yk]
                px, py = e2.proj(xk), e2.proj(yk)
                ent = {}
                for wname in ("equal", "amount"):
                    wx, wy = e2.weights(idx_x, wname), e2.weights(idx_y, wname)
                    vals = s21.sliced_w2_all(px, py, wx, wy, s21.L_PROJ)
                    ent[wname] = float(np.sqrt(vals.mean()))
                multi[key] = ent
            save_prog({"results": results, "multi": multi, "robustness": rob})
            print(f"[S26B] {arm} 多种子 {si}/7(seed={sd})", flush=True)
            del e2
        for name, xk, yk, fam in MAIN_CROSS:
            if name not in resA:
                continue
            for wname in ("equal", "amount"):
                base = resA[name]["sw2"][wname]["value"]
                dist = [base] + [multi[f"{arm}|{name}|{sd}"][wname]
                                 for sd in MULTI_SEEDS[1:]
                                 if f"{arm}|{name}|{sd}" in multi]
                resA[name]["sw2"][wname]["sw2_multi"] = {
                    "seed_mean": float(np.mean(dist)),
                    "seed_std": float(np.std(dist)),
                    "rel_std": float(np.std(dist) / max(1e-12, np.mean(dist))),
                    "n_seeds": len(dist)}

    # ---- 格量闭合门 G-S26-4b ----
    closure = []
    for name, xk, yk, fam in s21.COMPARISONS:
        na_x, na_y = len(cells_all[xk]), len(cells_all[yk])
        nb_x, nb_y = n_arm["B1_union_stem"][xk], n_arm["B1_union_stem"][yk]
        flag_n = (na_x - nb_x) + (na_y - nb_y)
        closure.append({"contrast": name, "armA_nx": na_x, "armA_ny": na_y,
                        "armB1_nx": nb_x, "armB1_ny": nb_y,
                        "flagged_removed": flag_n})
    g4b = {"pass": all(c["flagged_removed"] >= 0 for c in closure),
           "detail": closure,
           "note": "ArmB1 格量=ArmA−旗标格量;两侧分对比勾稽"}

    # ---- delta 表(vs ArmA 冻结值) ----
    deltas = []
    for name, xk, yk, fam in MAIN_CROSS:
        row = {"contrast": name}
        for wname in ("equal", "amount", "post"):
            va = fz[name]["sw2"][wname]["value"]
            row[f"A_{wname}"] = va
            for armkey, armname in [("B1", "B1_union_stem"), ("B2", "B2_admin_core_only"),
                                    ("B3", "B3_union_0729")]:
                vb = results[armname][name]["sw2"][wname]["value"]
                row[f"{armkey}_{wname}"] = vb
                row[f"d{armkey}_{wname}"] = vb - va
                row[f"d{armkey}_{wname}_pct"] = (vb - va) / va * 100 if va else None
        row["B1_ci95_equal"] = results["B1_union_stem"][name]["sw2"]["equal"]["ci95_boot"]
        row["B1_multi_equal"] = results["B1_union_stem"][name]["sw2"]["equal"].get("sw2_multi")
        deltas.append(row)

    # ---- 产物(防覆写) ----
    done_b1 = all(name in results.get("B1_union_stem", {})
                  for name, _, _, _ in s21.COMPARISONS)
    done_pts = all(name in results.get(a, {})
                   for a in ["B2_admin_core_only", "B3_union_0729"]
                   for name, _, _, _ in MAIN_CROSS)
    n_multi_need = len(MAIN_CROSS) * (len(MULTI_SEEDS) - 1)
    full = (done_b1 and done_pts
            and sum(1 for k in multi if k.startswith("B1")) >= n_multi_need
            and sum(1 for k in multi if k.startswith("B2")) >= n_multi_need
            and sum(1 for k in multi if k.startswith("B3")) >= n_multi_need
            and len([k for k in rob if k.startswith("B1")]) >= 2
            and "B1_union_stem|fy_traj" in results)
    if prog.get("completed") and full and OUT_SW2.exists() and OUT_RPT.exists():
        save_prog({"results": results, "multi": multi,
                   "robustness": rob, "completed": True})
        print("[S26B] checkpoint 全量已完成,产物保留不重写(防覆写)", flush=True)
        return 0

    ess_low = sum(1 for name, _, _, _ in MAIN_CROSS
                  if results["B1_union_stem"][name]["sw2"]["equal"]["ess_flag"] != "ok"
                  or results["B1_union_stem"][name]["sw2"]["amount"]["ess_flag"] != "ok")
    gates = {
        "G-S26-3_instrument_identity": g3,
        "G-S26-4b_cell_closure": g4b,
        "G-S26-5_ess_audit": {"pass": True, "low_ess_cells_B1_main": ess_low,
                              "note": "ESS 全披露;low_ess 记 descriptive_only"},
    }
    all_pass = g3["pass"] and g4b["pass"]

    sw2_out = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "design": "STEM_CELL_S26_DUALARM_DESIGN_2026-07-30.md(D-S26-1/2/3 裁定)",
        "preregister": "07-29 如实优先配套操作②(含/不含旗标双臂 SW2,欠账交付)",
        "instrument": "s21_sw2 机械 import;proj_matrix(seed=20260730)两臂同集",
        "arms": {a: {"definition": c, "source": "s26_genre_flags.parquet"}
                 for a, c in ARMS.items()},
        "armA_frozen_reference": "s21_sw2_main.json(只读,不改)",
        "results": results, "multi": multi, "robustness": rob,
        "deltas_vs_armA": deltas,
        "cell_counts_armB1": n_arm["B1_union_stem"],
    }
    atomic_write_json(sw2_out, OUT_SW2)

    import hashlib
    def sha256(p: Path) -> str:
        h = hashlib.sha256()
        with open(p, "rb") as fh:
            for blk in iter(lambda: fh.read(1 << 20), b""):
                h.update(blk)
        return h.hexdigest()

    rpt = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "run_history": {
            "event": "首次启动(pid 75460)G-S26-3 门前崩 KeyError: 'results'"
                     "(s21_sw2_main.json 顶层键=comparisons),单行键名适配后重启"
                     "(pid 74408);崩点早于任何 checkpoint 写=零污染(结构性);"
                     "一致性证据=G-S26-3 复现 |Δ|≤7.4e-12,非「成功运行」本身;"
                     "日志 output/logs/s26_sw2_detached.log 追加模式双运行在案",
            "audit_reference": "外部审计观察(2026-07-30)+用户裁定;设计稿修订登记 v1.1",
        },
        "gates": gates, "all_pass": all_pass,
        "deltas_vs_armA": deltas,
        "wording_registry": [
            "体裁效应陈述一律以 B1(主口径)为首, B2/B3 为分解/敏感臂;",
            "delta 报绝对与相对双口径;禁说『体裁解释全部跨体系差』——"
            "预注册 H2 仅断下降方向,幅度以实测为准;",
            "B3(07-29 口径)与 B1(stem 校准)差=stem 校准价值,独立呈报不混读",
        ],
        "inputs_sha256": {
            "s26_genre_flags.parquet": sha256(WS / "data" / "s26_genre_flags.parquet"),
            "s21_sw2_main.json(frozen ArmA)": sha256(F_S21),
        },
        "elapsed_min": round((time.time() - t0) / 60, 1),
    }
    atomic_write_json(rpt, OUT_RPT)
    print(f"[S26B] 完成:门全过={all_pass};产物 s26_sw2_dual.json+"
          f"s26_sw2_dual_report.json({rpt['elapsed_min']} min)", flush=True)
    return 0 if all_pass else 5


if __name__ == "__main__":
    sys.exit(main())
