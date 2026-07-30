# -*- coding: utf-8 -*-
"""
S26 簇归因审计 + 旗标画像骨架(S26A)【前置:S26 旗标物化 + S25 定位】
================================================================================
设计:STEM_CELL_S26_DUALARM_DESIGN_2026-07-30.md §3(簇不动审计)+ §6 D-S26-3
(画像骨架=规模/金额/RCDC,terms/摘要骨架留 P1 成稿期)。

审计构造(与 S25 同,冻结簇):
  每对比×k×权重:a(c)=x 侧簇质量(归一),b(c)=y 侧;a_f/b_f=同分母下**旗标
  记录承载质量**(记录级精确,非比例近似);net(c)=a−b,flag_net(c)=a_f−b_f。
  signed_cost_share 读 S25 冻结产物(不重算 OT);top±10 排名沿用冻结值。
  指标:M1 genre_net_share=Σ|flag_net|/Σ|net|;M2 top±10 中旗标≥50% 簇数;
  三口径:union_stem(主)/union_0729(忠实重建)/admin_core_v2(敏感)。

门:
  G-A1 net_mass 对 S25 冻结值独立复现(max|Δ|<1e-9)
  G-A2 质量闭合:a_f≤a 分量成立;Σa_f=旗标质量份额勾稽

产物:
- output/reports/s26_cluster_audit.csv   top±10 簇逐行(对比×k×权重×簇)
- output/reports/s26_cluster_audit.json 汇总+门+旗标画像骨架(规模/金额/RCDC)
退出码:0=全过;5=门未过;1=失败。
"""
from __future__ import annotations

import json
import sys
import time
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import sc_config as config  # noqa: E402
import s21_sw2 as s21  # noqa: E402
import s25_localization as s25  # noqa: E402

WS = Path(__file__).resolve().parent.parent
RPT = WS / "output" / "reports"
OUT_CSV = RPT / "s26_cluster_audit.csv"
OUT_JSON = RPT / "s26_cluster_audit.json"

FLAG_GROUPS = {
    "admin_core": ["admin_core_v2"],
    "subproject_family": ["subproject_generic", "subproject_hyphen_ext", "program_prefix"],
    "center_named_family": ["institution_name6", "institute6_ext", "center_named_long",
                            "center_mid_anchor", "network_long", "mech_suffix"],
    "boilerplate_family": ["support_grant", "training_grant", "developmental_funds",
                           "research_program_prefix", "spore_formula", "workshops_end",
                           "study_group_end", "shared_resource_start",
                           "progress_report_prefix", "overall_component"],
    "conference": ["conference"],
    "procurement": ["procurement"],
}


def main() -> int:
    t0 = time.time()
    config.ensure_dirs()
    print("[S26A] 桥+旗标载入...", flush=True)
    rm = s21.build_rowmap()
    keep = rm["hit"]
    s20 = rm["s20"][keep].reset_index(drop=True)
    rows = rm["rows"][keep]
    uniq_rows, rec2uniq = np.unique(rows, return_inverse=True)
    assert len(uniq_rows) == 36_343

    flags_df = pd.read_parquet(WS / "data" / "s26_genre_flags.parquet")
    fmap = flags_df.set_index("record_id")
    aligned = s20[["record_id"]].join(fmap, on="record_id")
    assert aligned["flag_union_stem"].notna().all()
    u_stem = aligned["flag_union_stem"].astype(bool).to_numpy()
    u_0729 = aligned["flag_union_0729"].astype(bool).to_numpy()
    u_admin = aligned["admin_core_v2"].astype(bool).to_numpy()
    g_masks = {g: aligned[cols].any(axis=1).astype(bool).to_numpy()
               for g, cols in FLAG_GROUPS.items()}

    prog = json.loads((WS / "cache" / "s25_prog.json").read_text(encoding="utf-8"))
    frozen = json.loads((RPT / "s25_localization.json").read_text(encoding="utf-8"))
    fz_cmp = frozen["comparisons"]

    sysv = s20["system"].to_numpy()
    era = s20["era"].to_numpy()
    sflags = {t: s20[t.lower()].to_numpy() for t in ("S1", "S2", "S3")}
    amt = pd.to_numeric(s20["amount"], errors="coerce").to_numpy(dtype=float)
    w_map = {"equal": np.ones(len(s20)),
             "amount": np.where(np.isnan(amt), 0.0, amt),
             "post": s20["post_M1_era"].to_numpy(dtype=float)}

    def side_mask(side):
        Stag, system, era_key = side
        mk = sflags[Stag] & (sysv == system)
        if era_key:
            mk &= era == era_key
        return mk

    rows_out, summary = [], {}
    max_net_diff = 0.0
    closure_ok = True
    for name, xs, ys, fam in s25.COMPARISONS:
        mx, my = side_mask(xs), side_mask(ys)
        for k in s25.K_VALUES:
            labels = np.array(prog["kmeans"][f"k={k}"]["labels"], dtype=np.int32)
            rec_lab = labels[rec2uniq]
            lab_x, lab_y = rec_lab[mx], rec_lab[my]
            fz_entry = fz_cmp[f"{name}|k={k}"]
            for wname, w in w_map.items():
                wx, wy = w[mx], w[my]
                a = np.bincount(lab_x, weights=wx, minlength=k).astype(np.float64)
                b = np.bincount(lab_y, weights=wy, minlength=k).astype(np.float64)
                a /= a.sum(); b /= b.sum()
                fz_top = fz_entry[wname]["top_themes"]
                fz_net = {t["centroid"]: t["net_mass"] for t in fz_top}
                for c, nval in fz_net.items():
                    max_net_diff = max(max_net_diff, abs((a[c] - b[c]) - nval))
                fx = {g: np.bincount(lab_x, weights=wx * gm[mx], minlength=k)
                      for g, gm in g_masks.items()}
                fy = {g: np.bincount(lab_y, weights=wy * gm[my], minlength=k)
                      for g, gm in g_masks.items()}
                tot_x = float(np.bincount(lab_x, weights=wx, minlength=k).sum())
                tot_y = float(np.bincount(lab_y, weights=wy, minlength=k).sum())
                for t in fz_top:
                    c = t["centroid"]
                    denom_x, denom_y = a[c], b[c]
                    row = {"comparison": name, "k": k, "weight": wname,
                           "centroid": c,
                           "signed_cost_share": t["signed_cost_share"],
                           "net_mass": t["net_mass"],
                           "reading": t["reading"]}
                    for uname, um in [("union_stem", u_stem), ("union_0729", u_0729),
                                      ("admin_core_v2", u_admin)]:
                        afx = float(np.bincount(lab_x, weights=wx * um[mx],
                                                minlength=k)[c]) / tot_x if tot_x else 0.0
                        afy = float(np.bincount(lab_y, weights=wy * um[my],
                                                minlength=k)[c]) / tot_y if tot_y else 0.0
                        closure_ok &= afx <= a[c] + 1e-9 and afy <= b[c] + 1e-9
                        row[f"{uname}_share_x"] = afx / a[c] if a[c] > 0 else None
                        row[f"{uname}_share_y"] = afy / b[c] if b[c] > 0 else None
                        row[f"{uname}_net_contrib"] = afx - afy
                    for g in g_masks:
                        row[f"g_{g}_share_x"] = (float(fx[g][c]) / tot_x / a[c]
                                                 if a[c] > 0 and tot_x else None)
                    rows_out.append(row)
                # 汇总指标(全簇,非仅 top)
                for uname, um in [("union_stem", u_stem), ("union_0729", u_0729),
                                  ("admin_core_v2", u_admin)]:
                    afx_all = np.bincount(lab_x, weights=wx * um[mx], minlength=k) / tot_x
                    afy_all = np.bincount(lab_y, weights=wy * um[my], minlength=k) / tot_y
                    fn = afx_all - afy_all
                    nn = a - b
                    key = f"{name}|k={k}|{wname}|{uname}"
                    summary[key] = {
                        "genre_net_share": float(np.abs(fn).sum()
                                                 / max(1e-12, np.abs(nn).sum())),
                        "sum_flag_net": float(fn.sum()),
                        "top10_flag_dominant": int(sum(
                            1 for t in fz_top
                            if a[t["centroid"]] > 0 and
                            (float(np.bincount(lab_x, weights=wx * um[mx],
                                               minlength=k)[t["centroid"]]) / tot_x)
                            / a[t["centroid"]] >= 0.5)),
                        "n_top": len(fz_top)}

    df = pd.DataFrame(rows_out)
    df.to_csv(OUT_CSV, index=False, encoding="utf-8-sig")

    print("[S26A] 旗标画像骨架(规模/金额/RCDC)...", flush=True)
    s0 = pd.read_parquet(WS / "data" / "s0_corpus.parquet",
                         columns=["record_id", "rcdc"])
    for c in s0.columns:
        if "str" in str(s0[c].dtype):
            s0[c] = s0[c].astype(object)
    rcdc_map = dict(zip(s0.record_id, s0.rcdc))
    rid = s20["record_id"].to_numpy()
    profiles = {}
    import s26_genre_flags as gf  # noqa: E402
    for fl in gf.STEM_FLAGS:
        fm = aligned[fl].astype(bool).to_numpy()
        n = int(fm.sum())
        if n == 0:
            profiles[fl] = {"rows": 0}
            continue
        am = amt[fm]
        cnt = Counter()
        for r in rid[fm]:
            raw = rcdc_map.get(r) or ""
            for ccat in raw.split("; "):
                if ccat.strip():
                    cnt[ccat.strip()] += 1
        profiles[fl] = {
            "rows": n,
            "amount_sum": float(np.nansum(am)),
            "amount_median": float(np.nanmedian(am)) if np.isfinite(am).any() else None,
            "amount_na": int((~np.isfinite(am)).sum()),
            "rcdc_top5": cnt.most_common(5),
        }

    g_a1 = {"pass": max_net_diff < 1e-9, "max_abs_diff": max_net_diff,
            "note": "net_mass 对 S25 冻结值独立复现"}
    g_a2 = {"pass": bool(closure_ok), "note": "a_f≤a 分量闭合"}
    gates = {"G-A1_net_reproduction": g_a1, "G-A2_mass_closure": g_a2}
    all_pass = g_a1["pass"] and g_a2["pass"]

    out = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "purpose": "S26 簇归因审计(簇不动)+旗标画像骨架",
        "construction": "a_f/b_f=同分母旗标承载质量(记录级精确);scs/net 读 S25 冻结值",
        "metrics": {"M1": "genre_net_share=Σ|flag_net|/Σ|net|",
                    "M2": "top±10 中 x 侧旗标占比≥50% 簇数"},
        "summary": summary,
        "flag_profiles": profiles,
        "gates": gates, "all_pass": all_pass,
        "inputs_sha256_note": "s26_flags_report.json 已含 s0/s20/单测 SHA;"
                              "本步输入=s26_genre_flags.parquet+s25_prog+s25_localization",
        "elapsed_min": round((time.time() - t0) / 60, 1),
    }
    (OUT_JSON).write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[S26A] 门 G-A1 max|Δnet|={max_net_diff:.2e} G-A2={closure_ok};"
          f"产物 {OUT_CSV.name}+{OUT_JSON.name}({out['elapsed_min']} min)", flush=True)
    # 关键汇总打印(k=200 equal 主口径)
    for name in ["S1_all", "S2_all", "S3_all"]:
        key = f"{name}|k=200|equal|union_stem"
        s = summary[key]
        print(f"  {key}: genre_net_share={s['genre_net_share']:.3f} "
              f"top10 旗标主导={s['top10_flag_dominant']}/{s['n_top']}", flush=True)
    return 0 if all_pass else 5


if __name__ == "__main__":
    sys.exit(main())
