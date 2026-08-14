# -*- coding: utf-8 -*-
"""
S27 P1 稳健性打包【前置:S21 + S26 全链】
================================================================================
打包序第一批尾账(用户裁定 2026-07-30 执行):
  #5 文本唯一化 SW2 臂:NIH 文本重复 69% vs CORDIS 0.4% 的审稿防线——
    唯一标题等权 SW2(9 主对比 × equal/amount_sum/post_sum;equal CI+8 种子)。
    权重三口径均为质量保守聚合:equal=1/唯一文本;amount_sum/post_sum=同题求和。
  #6 多重比较:SW2 置换与轨迹斜率家族 BH(S21 7p+FY、B1 7p+FY、S1 轨迹 p=17 检)。
  #7 S1 轨迹:S1(标题自证,无 L3 校正)FY 语义轨迹+圆块置换=「趋同非校正
    伪影」的独立检验;S1 份额轨迹(计数口径)。
  附:B1 多模型秩相关(sapbert/scibert vs pubmedbert,G4 同规 ≥0.8)。

门(入 s27_robustness_pack.json gates):
  G-S27-1 去重机构造门:唯一文本×count 权重 SW2 须与记录级 equal 逐位一致
          (|Δ|<1e-9;同点同权数学恒等——去重机制正确性的强证明)
  G-S27-2 S1 轨迹格量披露:逐年 n 全报(小格注记)
  G-S27-3 BH 家族完备:17 检全在案
  G-S27-4 B1 秩相关 ≥0.8

仪器:全 import s21_sw2(冻结纪律);proj_matrix(seed=20260730) 与 S21/S26B 同。
产物:output/reports/s27_robustness_pack.json(单一事实源+门+BH 表+措辞)
退出码:0=全过;5=门未过;1=失败。
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import sc_config as config  # noqa: E402
import s21_sw2 as s21  # noqa: E402

WS = Path(__file__).resolve().parent.parent
RPT = WS / "output" / "reports"
OUT = RPT / "s27_robustness_pack.json"
SEED = 20260730
L_PROJ = s21.L_PROJ
MAIN_CROSS = s21.MAIN_CROSS
atomic_write_json = config.tp_p0.atomic_write_json

# 防覆写守卫输入指纹(2026-08-13 结构性修复;s27′ 短路假象教训)
_FP_INPUTS = ([RPT / "s21_sw2_main.json", RPT / "s26_sw2_dual.json",
               s21.F_S20, s21.F_GROUP, s21.F_CORP4,
               WS / "data" / "s26_genre_flags.parquet"]
              + [config.READONLY_INPUTS[f"tp_emb_{m}_mean"] for m in s21.MODELS]
              + [WS / "cache" / f"emb_ext_{m}_mean.f16" for m in s21.MODELS])
_FP = config.input_fingerprint(_FP_INPUTS)


def bh_adjust(pvals: list[float]) -> list[float]:
    """标准 Benjamini-Hochberg q 值(m6a 同规)。"""
    p = np.asarray(pvals, dtype=float)
    n = len(p)
    order = np.argsort(p)
    q = np.empty(n)
    cum = 1.0
    for rank in range(n, 0, -1):
        i = order[rank - 1]
        cum = min(cum, p[i] * n / rank)
        q[i] = cum
    return q.tolist()


def main() -> int:
    t0 = time.time()
    config.ensure_dirs()
    # 防覆写短路(P2E/S21/S26B 同规):产物在库且门全过→保留重写
    if OUT.exists():
        old = json.loads(OUT.read_text(encoding="utf-8"))
        if old.get("all_pass") and old.get("gates") and old.get("input_fp") == _FP:
            print("[S27] 产物在库且门全过且输入指纹一致,保留重写(防覆写短路)", flush=True)
            return 0
    print("[S27] 桥...", flush=True)
    rm = s21.build_rowmap()
    keep = rm["hit"]
    s20 = rm["s20"][keep].reset_index(drop=True)
    rm["rows"] = rm["rows"][keep]
    rm["s20"] = s20
    cells = s21.build_cells(rm)
    emb = s21.EmbReader("pubmedbert")
    P = s21.proj_matrix(SEED)
    amt = pd.to_numeric(s20["amount"], errors="coerce").to_numpy(dtype=float)
    amt0 = np.where(np.isnan(amt), 0.0, amt)
    post = s20["post_M1_era"].to_numpy(dtype=float)
    cl_rec = rm["cluster"]

    # ---------------------------------------------------------------- #5 去重臂
    print("[S27] #5 文本唯一化臂(9 主对比)...", flush=True)
    def dedup_sw2(xk, yk, seed_P, weights_kind, do_ci=False):
        out = {}
        sides = {}
        for side, ck in (("x", xk), ("y", yk)):
            idx = cells[ck]
            rows = rm["rows"][idx]
            u_rows, first, inv, cnt = np.unique(
                rows, return_index=True, return_inverse=True, return_counts=True)
            if weights_kind == "equal":
                w = np.ones(len(u_rows))
            elif weights_kind == "count":          # 构造门用:记录质量复原
                w = cnt.astype(float)
            elif weights_kind == "amount_sum":
                w = np.bincount(inv, weights=amt0[idx]).astype(float)
            else:                                   # post_sum
                w = np.bincount(inv, weights=post[idx]).astype(float)
            sides[side] = (u_rows, w, first)
        (ux, wx, fx), (uy, wy, fy) = sides["x"], sides["y"]
        px = emb.project(ux, seed_P)
        py = emb.project(uy, seed_P)
        vals = s21.sliced_w2_all(px, py, wx, wy, L_PROJ)
        v = float(np.sqrt(vals.mean()))
        out = {"value": v, "mc_se": float(vals.std() / max(1e-12, vals.mean())
                                          / np.sqrt(L_PROJ)),
               "n_x": int(len(ux)), "n_y": int(len(uy)),
               "ess_x": float(wx.sum() ** 2 / max(1e-12, (wx ** 2).sum())),
               "ess_y": float(wy.sum() ** 2 / max(1e-12, (wy ** 2).sum()))}
        if do_ci:
            clx = pd.factorize(cl_rec[cells[xk]][fx])[0]
            cly = pd.factorize(cl_rec[cells[yk]][fy])[0]
            ncx, ncy = int(clx.max() + 1), int(cly.max() + 1)
            rng = s21._child_rng(f"s27:dedup:{xk}:{yk}")
            ixs = [np.argsort(px[:, j]).astype(np.int32) for j in range(L_PROJ)]
            iys = [np.argsort(py[:, j]).astype(np.int32) for j in range(L_PROJ)]
            boots = np.empty(s21.R_BOOT)
            for b in range(s21.R_BOOT):
                mx = rng.multinomial(ncx, np.full(ncx, 1 / ncx))
                my = rng.multinomial(ncy, np.full(ncy, 1 / ncy))
                wxc, wyc = wx * mx[clx], wy * my[cly]
                bx = np.empty(L_PROJ)
                for j in range(L_PROJ):
                    ii, jj = ixs[j], iys[j]
                    bx[j] = s21.w2_1d_grid(px[ii, j], py[jj, j], wxc[ii], wyc[jj])
                boots[b] = np.sqrt(bx.mean())
            out["ci95_boot"] = [float(np.quantile(boots, .025)),
                                float(np.quantile(boots, .975))]
        return out

    dedup: dict = {}
    # G-S27-1 构造门先行:S2_all count 权重须 == 记录级冻结值
    fz = json.loads((RPT / "s21_sw2_main.json").read_text(encoding="utf-8"))
    fz_cmp = fz["comparisons"]
    gate1_probe = dedup_sw2("S2|NIH_all", "S2|CORDIS_all", P, "count")
    frozen_s2 = fz_cmp["S2_all"]["sw2"]["equal"]["value"]
    g1 = {"pass": abs(gate1_probe["value"] - frozen_s2) < 1e-9,
          "dedup_count_weight": gate1_probe["value"],
          "record_level_frozen": frozen_s2,
          "abs_diff": abs(gate1_probe["value"] - frozen_s2),
          "note": "唯一文本×count 权重=记录级数学恒等;去重机制正确性强证明"}
    print(f"  G-S27-1: count 权重 {gate1_probe['value']:.10f} vs 记录级 "
          f"{frozen_s2:.10f} |Δ|={g1['abs_diff']:.2e}", flush=True)

    for name, xk, yk, fam in MAIN_CROSS:
        ent = {"family": fam}
        for wk in ("equal", "amount_sum", "post_sum"):
            ent[wk] = dedup_sw2(xk, yk, P, wk, do_ci=(wk == "equal"))
        dedup[name] = ent
        print(f"  dedup {name}: equal={ent['equal']['value']:.5f} "
              f"(n {ent['equal']['n_x']:,}<->{ent['equal']['n_y']:,})", flush=True)
    # 多种子(equal)
    for si, sd in enumerate(s21.MULTI_SEEDS[1:], 1):
        Pd = s21.proj_matrix(sd)
        for name, xk, yk, fam in MAIN_CROSS:
            r = dedup_sw2(xk, yk, Pd, "equal")
            dedup[name].setdefault("multi", {})[str(sd)] = r["value"]
        print(f"  dedup 多种子 {si}/7", flush=True)
    for name, xk, yk, fam in MAIN_CROSS:
        dist = [dedup[name]["equal"]["value"]] + list(dedup[name]["multi"].values())
        dedup[name]["equal"]["sw2_multi"] = {
            "seed_mean": float(np.mean(dist)), "seed_std": float(np.std(dist)),
            "rel_std": float(np.std(dist) / max(1e-12, np.mean(dist))),
            "n_seeds": len(dist)}

    # ---------------------------------------------------------------- #7 S1 轨迹
    print("[S27] #7 S1 轨迹...", flush=True)
    sysv = s20["system"].to_numpy()
    fy = s20["fy"].to_numpy()
    s1f = s20["s1"].to_numpy()
    s3f = s20["s3"].to_numpy()
    # 语义轨迹:S1 NIH 逐年 vs S1 CORDIS 合并池
    pool_idx = np.flatnonzero(s1f & (sysv == "CORDIS"))
    p_pool = emb.project(rm["rows"][pool_idx], P)
    w_pool = np.ones(len(pool_idx))
    rng = s21._child_rng("s27:fy:circblock")
    series = []
    for y in range(2014, 2026):
        iy = np.flatnonzero(s1f & (sysv == "NIH") & (fy == y))
        py = emb.project(rm["rows"][iy], P)
        v = float(np.sqrt(s21.sliced_w2_all(py, p_pool, np.ones(len(iy)),
                                            w_pool, L_PROJ).mean()))
        series.append({"fy": y, "sw2": v, "n_x": int(len(iy))})
    ys_arr = np.array([d["sw2"] for d in series])
    t_arr = np.arange(len(ys_arr))
    slope = float(np.polyfit(t_arr, ys_arr, 1)[0])
    n_y, blk, R = len(ys_arr), 2, 400
    ge = 0
    for _ in range(R):
        idx = np.concatenate([(np.arange(blk) + u) % n_y
                              for u in rng.integers(0, n_y, n_y // blk)])
        if abs(np.polyfit(t_arr, ys_arr[idx], 1)[0]) >= abs(slope):
            ge += 1
    s1_traj = {"series": series, "slope_per_year": slope,
               "circblock": {"block": blk, "R": R, "p_censored": (ge + 1) / (R + 1)},
               "pool": "S1 CORDIS 合并池 n=%d(小格注记)" % len(pool_idx),
               "note": "S1=标题自证无 L3 校正;校正无关的趋同独立检验"}
    print(f"  S1 语义轨迹斜率 {slope:.3e}/年 p={s1_traj['circblock']['p_censored']:.4f}",
          flush=True)
    # 份额轨迹(计数口径;2026-07-30 审计注:genre/subproject 份额入产物,
    # 防内联探针未落盘同类缺口——S1 份额减半的记账归因须产物级可核)
    _fl = pd.read_parquet(WS / "data" / "s26_genre_flags.parquet",
                          columns=["record_id", "flag_union_stem", "subproject_generic"])
    _flm = s20[["record_id"]].merge(_fl, on="record_id", how="left", validate="1:1")
    genre = _flm["flag_union_stem"].astype(bool).to_numpy()
    subpj = _flm["subproject_generic"].astype(bool).to_numpy()
    share = []
    for y in range(2014, 2027):
        for sysname in ("NIH", "CORDIS"):
            m_s3 = (sysv == sysname) & (fy == y) & s3f
            m_s1 = (sysv == sysname) & (fy == y) & s1f
            if m_s3.sum():
                share.append({"fy": y, "system": sysname,
                              "s1_n": int(m_s1.sum()), "s3_n": int(m_s3.sum()),
                              "s1_share": float(m_s1.sum() / m_s3.sum()),
                              "genre_n": int((genre & m_s3).sum()),
                              "genre_share": float((genre & m_s3).sum() / m_s3.sum()),
                              "subproject_n": int((subpj & m_s3).sum()),
                              "subproject_share": float((subpj & m_s3).sum() / m_s3.sum())})
    g2 = {"pass": all(d["n_x"] > 0 for d in series),
          "min_year_n": min(d["n_x"] for d in series),
          "note": "S1 语义轨迹逐年 n 全披露(见 series);2026 剔(不完整年)"}

    # ---------------------------------------------------------------- #6 BH 族
    print("[S27] #6 BH 家族...", flush=True)
    dual = json.loads((RPT / "s26_sw2_dual.json").read_text(encoding="utf-8"))
    b1 = dual["results"]["B1_union_stem"]
    fam_rows = []
    for tag, src, perm_key, slope_key in (
            ("S21", fz_cmp, "perm", None), ("B1", b1, "perm", None)):
        for name, xk, yk, fm in MAIN_CROSS:
            e = src.get(name, {})
            if perm_key in e:
                fam_rows.append({"family": tag, "item": name, "kind": "perm",
                                 "p_raw": e[perm_key]["perm_p_censored"]})
        fykey = "fy_traj" if tag == "S21" else f"{tag}_union_stem|fy_traj"
        fyobj = src.get(fykey) or dual["results"].get(fykey)
        if fyobj:
            fam_rows.append({"family": tag, "item": "fy_traj_slope", "kind": "slope",
                             "p_raw": fyobj["circblock"]["p_censored"]})
    fam_rows.append({"family": "S27", "item": "S1_fy_slope", "kind": "slope",
                     "p_raw": s1_traj["circblock"]["p_censored"]})
    q = bh_adjust([r["p_raw"] for r in fam_rows])
    for r, qq in zip(fam_rows, q):
        r["p_bh"] = qq
    g3 = {"pass": len(fam_rows) == 17, "n_tests": len(fam_rows),
          "note": "SW2 置换与轨迹斜率家族(S21 7+1/B1 7+1/S27 1);"
                  "主对比置换=删失记法 p,BH 对其为有效上界"}

    # ---------------------------------------------------------------- B1 秩相关
    from scipy.stats import spearmanr
    rob = dual["robustness"]
    base_vec = [b1[n]["sw2"]["equal"]["value"] for n, _, _, _ in MAIN_CROSS]
    rho = {}
    for model in ("sapbert", "scibert"):
        rho[model] = float(spearmanr(
            base_vec, [rob[f"B1_union_stem|{model}"][n]
                       for n, _, _, _ in MAIN_CROSS]).statistic)
    g4 = {"pass": all(v >= 0.8 for v in rho.values()), "spearman": rho,
          "note": "B1 主对比 equal 点估计三模型秩相关(G4 同规)"}
    print(f"  B1 秩相关: sapbert {rho['sapbert']:.3f} scibert {rho['scibert']:.3f}",
          flush=True)

    gates = {"G-S27-1_dedup_identity": g1, "G-S27-2_s1_traj_cells": g2,
             "G-S27-3_bh_complete": g3, "G-S27-4_b1_rank": g4}
    all_pass = all(g["pass"] for g in gates.values())

    out = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "purpose": "P1 稳健性打包:#5 去重臂/#6 BH 族/#7 S1 轨迹/B1 秩相关",
        "instrument": "s21_sw2 import;proj_matrix(20260730) 与 S21/S26B 同集",
        "dedup_arm": {
            "construction": "唯一标题等权(equal)为主;amount_sum/post_sum=同题求和"
                            "(质量保守);CI=簇 bootstrap R=500 同 S21 法;8 种子 equal",
            "critique_answered": "NIH 文本重复 69% vs CORDIS 0.4% 的记录级口径稳健性",
            "results": dedup},
        "s1_trajectory": s1_traj,
        "s1_share_trajectory": share,
        "bh_family": fam_rows,
        "b1_rank": rho,
        "gates": gates, "all_pass": all_pass,
        "wording_registry": [
            "去重臂与记录级臂并陈:记录级=资助记录观(主),去重=唯一文本观(稳健);"
            "两观 delta 报数值不判优劣;",
            "S1 轨迹=校正无关检验;与 S2 口径 FY 结论并读时声明口径差(S1 无 G2 校正质量);",
            "BH 家族边界=SW2 置换与轨迹斜率 17 检;LCA/簇审计不涉 p 不入族",
        ],
        "elapsed_min": round((time.time() - t0) / 60, 1),
    }
    out["input_fp"] = _FP
    atomic_write_json(out, OUT)
    print(f"[S27] 完成:门全过={all_pass};产物 {OUT.name}({out['elapsed_min']} min)",
          flush=True)
    return 0 if all_pass else 5


if __name__ == "__main__":
    sys.exit(main())
