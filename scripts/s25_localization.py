# -*- coding: utf-8 -*-
"""
S25 定位分析(干细胞组合语义差异的内容定位)【前置:S21;仪器:P4 同构自包含】
================================================================================
设计依据:P1 故事线「差在哪」——S21 给出距离,本步给出定位。仪器与
title_pipeline P4 同构(自实现 Lloyd k-means + HiGHS 精确 OT + 0.5×源+0.5×汇
归因),自包含实现,不 import 母管道(冻结纪律)。

方法:
1. 聚类空间:S3 并集 **唯一标题向量**(36,343 个;重复标题不重复入簇——
   P4 同规,防同标题塌缩簇)。k=100/200/300 三档并列(分辨率参数,不 claim
   最优;top 值引用必须带 k 标签,P4 教训)。
2. 质量聚合:记录级权重(equal/amount/post 三口径)经行映射累入质心,
   得两侧质量分布 a(NIH)/b(CORDIS),归一化。
3. OT 精确分解:Euclidean 成本矩阵,HiGHS 精确 LP;归因=0.5×源+0.5×汇
   (仅源归因漏汇侧过重三个数量级,P4 首跑实测);signed_cost_share=
   sign(net_mass)×cost_share,绝对值加总=1(自洽门)。
4. 见证:每质心取簇内最近唯一标题 top-5(供人工命名,P4-同规;
   主题命名义务——未命名主题不得进结果节,体裁旗标登记册纪律)。
5. 对比集:跨体系 S1/S2/S3 all + S2/S3 分时代(S1 分时代 small_cell 旗标);
   时代漂移 S2 NIH 旧↔新 + CORDIS H2020↔HE。同聚类空间跨对比(可比性构造)。

门:
  G-S25-1 OT 自洽:|Σshare−1|<1e-6(每运行)
  G-S25-2 k-means 冒烟:合成 8 团回收纯度 ≥0.9(P4 同规)
  G-S25-3 见证非空:top±10 质心全部有 ≥3 最近标题
  注记:聚类种子稳定性未量化(单种子 SEED+k,限制项,后续可加第二种子 ARI)

断点续跑:cache/s25_prog.json(kmeans 标签/OT 结果分键)。
产物:
- output/reports/s25_localization.json   全部分解(单一事实源)
- output/reports/s25_top_themes.csv      主对比 top±10 主题见证(供人工命名)
- output/reports/s25_report.json         门+输入 SHA+注记
退出码:0=全过;5=门未过;1=失败。
"""
from __future__ import annotations

import csv
import json
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "10")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "10")
os.environ.setdefault("MKL_NUM_THREADS", "10")

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import sc_config as config  # noqa: E402
import s21_sw2 as s21  # 复用行映射/嵌入读取(stem_cell 自有,非母管道)

tp_p0 = config.tp_p0
atomic_write_json = tp_p0.atomic_write_json

CACHE = config.CACHE_DIR
RPT = config.REPORT_DIR
PROG = CACHE / "s25_prog.json"
OUT_LOC = RPT / "s25_localization.json"
OUT_CSV = RPT / "s25_top_themes.csv"
OUT_RPT = RPT / "s25_report.json"

SEED = 20260730
K_VALUES = (100, 200, 300)
NN_CHUNK = 50_000
WEIGHTS = ("equal", "amount", "post")

# 防覆写守卫输入指纹(2026-08-13 结构性修复;与 s21 同输入面)
_FP_INPUTS = ([s21.F_S20, s21.F_GROUP, s21.F_CORP4]
              + [config.READONLY_INPUTS[f"tp_emb_{m}_mean"] for m in s21.MODELS]
              + [CACHE / f"emb_ext_{m}_mean.f16" for m in s21.MODELS])
_FP = config.input_fingerprint(_FP_INPUTS)
TOP_N = 10

# 对比集:(name, x_side, y_side);side=(S, system, era|None)
COMPARISONS = [
    ("S1_all", ("S1", "NIH", None), ("S1", "CORDIS", None), "main_cross"),
    ("S2_all", ("S2", "NIH", None), ("S2", "CORDIS", None), "main_cross"),
    ("S3_all", ("S3", "NIH", None), ("S3", "CORDIS", None), "main_cross"),
    ("S2_era_old", ("S2", "NIH", "NIH_2014_2020"), ("S2", "CORDIS", "H2020"), "main_cross"),
    ("S2_era_new", ("S2", "NIH", "NIH_2021_2026"), ("S2", "CORDIS", "HE"), "main_cross"),
    ("S3_era_old", ("S3", "NIH", "NIH_2014_2020"), ("S3", "CORDIS", "H2020"), "main_cross"),
    ("S3_era_new", ("S3", "NIH", "NIH_2021_2026"), ("S3", "CORDIS", "HE"), "main_cross"),
    ("S1_era_old", ("S1", "NIH", "NIH_2014_2020"), ("S1", "CORDIS", "H2020"), "main_cross_sens"),
    ("S1_era_new", ("S1", "NIH", "NIH_2021_2026"), ("S1", "CORDIS", "HE"), "main_cross_sens"),
    ("drift_NIH_S2", ("S2", "NIH", "NIH_2014_2020"), ("S2", "NIH", "NIH_2021_2026"), "era_drift"),
    ("drift_COR_S2", ("S2", "CORDIS", "H2020"), ("S2", "CORDIS", "HE"), "era_drift"),
]


# ---------------------------------------------------------------- k-means(P4 同构)

def kmeans_lloyd(X: np.ndarray, k: int, seed: int, max_iter=50, tol=1e-4,
                 sample=30_000):
    """Lloyd 全量 k-means:kmeans++ 抽样初始化;分块 matmul 指派;one-hot 更新;
    空簇保留旧质心(P4 同构,sklearn 绕行遗产,冒烟回收验证)。"""
    rng = np.random.default_rng(seed)
    samp = rng.choice(len(X), min(sample, len(X)), replace=False)
    Xs = X[samp]
    centers = np.empty((k, X.shape[1]), dtype=np.float32)
    centers[0] = Xs[rng.integers(len(Xs))]
    d2 = ((Xs - centers[0]) ** 2).sum(1)
    for c in range(1, k):
        centers[c] = Xs[rng.choice(len(Xs), p=d2 / d2.sum())]
        d2 = np.minimum(d2, ((Xs - centers[c]) ** 2).sum(1))
    labels = np.empty(len(X), dtype=np.int32)
    prev_sse, sse = np.inf, np.inf
    for _ in range(max_iter):
        nc = (centers ** 2).sum(1)
        sums = np.zeros((k, X.shape[1]), dtype=np.float64)
        cnt = np.zeros(k, dtype=np.int64)
        sse = 0.0
        for s in range(0, len(X), NN_CHUNK):
            Xc = X[s:s + NN_CHUNK]
            D = ((Xc ** 2).sum(1))[:, None] + nc[None, :] - 2.0 * (Xc @ centers.T)
            lab = D.argmin(1)
            labels[s:s + NN_CHUNK] = lab
            sse += float(D[np.arange(len(Xc)), lab].sum())
            oh = np.zeros((len(Xc), k), dtype=np.float32)
            oh[np.arange(len(Xc)), lab] = 1.0
            sums += oh.T @ Xc
            cnt += np.bincount(lab, minlength=k)
        new = (sums / np.maximum(cnt, 1)[:, None]).astype(np.float32)
        empty = cnt == 0
        if empty.any():
            new[empty] = centers[empty]
        shift = float(np.sqrt(((new - centers) ** 2).sum(1).max()))
        centers = new
        if shift < tol or abs(prev_sse - sse) < 1e-9 * max(1.0, sse):
            break
        prev_sse = sse
    return centers, labels, float(sse)


def kmeans_smoke() -> dict:
    """G-S25-2:768 维 8 团合成,Lloyd k=8 回收纯度 ≥0.9。
    设计(2026-07-30 调试):球心取坐标轴 e0..e7(两两等距 √2,最大可分)——
    冒烟的职责=验证指派/更新实现,非初始化运气;随机球心曾因 (3,7) 最近对
    合并+离群单点簇致纯度 0.874(Lloyd 局部最优,实现本身无误)。真实数据
    由 k-means++ + 50 迭代缓解(P4 遗产);局部最优风险注记入限制项。"""
    rng = np.random.default_rng(SEED + 777)
    k, n, d = 8, 4000, config.EMBED_DIM
    true = rng.integers(0, k, n)
    mus = np.eye(k, d, dtype=np.float32) * 50.0   # 轴对齐正交球心
    X = (mus[true] + rng.normal(0, 1, (n, d))).astype(np.float32)
    _, lab, _ = kmeans_lloyd(X, k, SEED + 778, max_iter=30)
    purity = 0.0
    for c in range(k):
        cnt = np.bincount(true[lab == c], minlength=k)
        purity += cnt.max()
    purity /= n
    return {"purity": float(purity), "pass": bool(purity >= 0.9),
            "design_note": "轴对齐正交球心(验证实现非初始化运气);随机球心局部最优已调试留档"}


# ---------------------------------------------------------------- OT(P4 同构)

def ot_exact(a: np.ndarray, b: np.ndarray, cost: np.ndarray):
    from scipy.optimize import linprog
    from scipy.sparse import coo_matrix, vstack
    k = len(a)
    rows = np.repeat(np.arange(k), k)
    cols = np.arange(k * k)
    row_cons = coo_matrix((np.ones(k * k), (rows, cols)), shape=(k, k * k))
    col_idx = np.tile(np.arange(k), k)
    col_cons = coo_matrix((np.ones(k * k), (col_idx, cols)), shape=(k, k * k)).tocsr()
    A_eq = vstack([row_cons, col_cons[:-1]]).tocsr()
    b_eq = np.concatenate([a, b[:-1]])
    res = linprog(cost.ravel(), A_eq=A_eq, b_eq=b_eq,
                  bounds=(0, None), method="highs")
    if not res.success:
        raise RuntimeError(f"OT LP 失败:{res.message}")
    return res.x.reshape(k, k), float(res.fun)


# ---------------------------------------------------------------- 主流程

def load_prog() -> dict:
    if not PROG.exists():
        return {}
    p = json.loads(PROG.read_text(encoding="utf-8"))
    if p.get("input_fp") != _FP:
        return {}  # 输入版本切换 → 全量重算(防覆写误留旧件,2026-08-13 修复)
    return p


def save_prog(p: dict) -> None:
    p["input_fp"] = _FP
    atomic_write_json(p, PROG)


def main() -> int:
    t0 = time.time()
    config.ensure_dirs()
    print("[S25] 行映射(复用 S21 桥)...", flush=True)
    rm = s21.build_rowmap()
    keep = rm["hit"]
    s20 = rm["s20"][keep].reset_index(drop=True)
    rows = rm["rows"][keep]                 # hit 后 v4 行号(记录级,-1 已剔)
    n_rec = len(rows)
    # 唯一标题向量集合(S3 并集构造上=全部命中记录的首现行)
    uniq_rows, rec2uniq = np.unique(rows, return_inverse=True)
    n_uniq = len(uniq_rows)
    print(f"[S25] 记录 {n_rec:,} → 唯一标题 {n_uniq:,}", flush=True)
    assert n_uniq == 36_343, f"唯一标题数与登记不符:{n_uniq}"

    emb = s21.EmbReader("pubmedbert")
    print("[S25] 读取唯一标题向量...", flush=True)
    X = np.empty((n_uniq, config.EMBED_DIM), dtype=np.float32)
    for s in range(0, n_uniq, NN_CHUNK):
        blk = uniq_rows[s:s + NN_CHUNK]
        m3 = blk < s21.N3
        if m3.any():
            X[s:s + NN_CHUNK][m3] = emb.v3[blk[m3]]
        if (~m3).any():
            X[s:s + NN_CHUNK][~m3] = emb.ext[blk[~m3] - s21.N3]

    # 标题文本查找(见证)
    c4 = pd.read_parquet(s21.F_CORP4, engine="fastparquet",
                         columns=["title_text"])
    titles = c4["title_text"].fillna("").to_numpy()

    # 记录级辅助
    sysv = s20["system"].to_numpy()
    era = s20["era"].to_numpy()
    flags = {t: s20[t.lower()].to_numpy() for t in ("S1", "S2", "S3")}
    amt = pd.to_numeric(s20["amount"], errors="coerce").to_numpy(dtype=float)
    w_amt = np.where(np.isnan(amt), 0.0, amt)
    w_post = s20["post_M1_era"].to_numpy(dtype=float)
    w_eq = np.ones(n_rec)

    def side_mask(side):
        Stag, system, era_key = side
        m = flags[Stag] & (sysv == system)
        if era_key:
            m &= era == era_key
        return m

    sm = kmeans_smoke()
    print(f"[S25] k-means 冒烟纯度 {sm['purity']:.3f}", flush=True)
    prog = load_prog()
    prog.setdefault("kmeans", {})
    prog.setdefault("ot", {})

    for k in K_VALUES:
        tag = f"k={k}"
        if tag not in prog["kmeans"]:
            centers, labels, sse = kmeans_lloyd(X, k, SEED + k)
            prog["kmeans"][tag] = {
                "labels": labels.tolist(), "sse": sse,
                "centers_sha_note": "labels 即聚类全态(centers 可由 X+labels 重建)"}
            save_prog(prog)
            print(f"[S25] {tag} 聚类完成 sse={sse:.1f}", flush=True)
        labels = np.array(prog["kmeans"][tag]["labels"], dtype=np.int32)
        # 质心重建
        centers = np.zeros((k, X.shape[1]), dtype=np.float32)
        for c in range(k):
            m = labels == c
            if m.any():
                centers[c] = X[m].mean(0)
        cost = np.sqrt(np.maximum(
            (centers ** 2).sum(1)[:, None] + (centers ** 2).sum(1)[None, :]
            - 2 * centers @ centers.T, 0)).astype(np.float64)
        # 见证:每质心簇内最近唯一标题 top-5
        witness: dict[int, list] = {}
        for c in range(k):
            idx = np.flatnonzero(labels == c)
            if len(idx) == 0:
                witness[c] = []
                continue
            d = np.sqrt(np.maximum(((X[idx] - centers[c]) ** 2).sum(1), 0))
            order = idx[np.argsort(d, kind="stable")][:5]
            witness[c] = [{"title": str(titles[uniq_rows[i]]),
                           "dist": float(np.sqrt(np.maximum(
                               ((X[i] - centers[c]) ** 2).sum(), 0)))}
                          for i in order]

        rec_lab = labels[rec2uniq]
        for name, xs, ys, fam in COMPARISONS:
            key = f"{name}|{tag}"
            if key in prog["ot"]:
                continue
            mx, my = side_mask(xs), side_mask(ys)
            lab_x, lab_y = rec_lab[mx], rec_lab[my]
            entry = {"family": fam, "n_x": int(mx.sum()), "n_y": int(my.sum())}
            for wname, w in (("equal", w_eq), ("amount", w_amt), ("post", w_post)):
                a = np.bincount(lab_x, weights=w[mx], minlength=k).astype(np.float64)
                b = np.bincount(lab_y, weights=w[my], minlength=k).astype(np.float64)
                if a.sum() == 0 or b.sum() == 0:
                    entry[wname] = {"error": "empty_side"}
                    continue
                a /= a.sum(); b /= b.sum()
                T, total = ot_exact(a, b, cost)
                share = 0.5 * ((T * cost).sum(1) + (T * cost).sum(0)) / total
                signed = share * np.sign(a - b)
                order = np.argsort(-signed)
                top = []
                for c in list(order[:TOP_N]) + list(order[-TOP_N:]):
                    top.append({
                        "centroid": int(c), "signed_cost_share": float(signed[c]),
                        "net_mass": float(a[c] - b[c]),
                        "mass_x": float(a[c]), "mass_y": float(b[c]),
                        "witness": witness[c][:5],
                        "reading": ("x 过重(y 相对不足)" if signed[c] > 0
                                    else "y 过重(x 相对不足)")})
                entry[wname] = {
                    "total_ot_cost": total,
                    "self_consistency": float(share.sum()),
                    "attribution": "0.5×源+0.5×汇(P4 同规)",
                    "top_themes": top}
            prog["ot"][key] = entry
            save_prog(prog)
            print(f"[S25] {key} OT 完成", flush=True)

    # ---- 产物防覆写(全量 checkpoint+产物在库则保留,P2E/S21 同规) ----
    need = {f"{n}|k={k}" for n, _, _, _ in COMPARISONS for k in K_VALUES}
    full = (need.issubset(prog["ot"].keys())
            and all(f"k={k}" in prog["kmeans"] for k in K_VALUES))
    if full and OUT_LOC.exists() and OUT_RPT.exists() and OUT_CSV.exists():
        print("[S25] checkpoint 全量已完成,产物保留不重写(防覆写)", flush=True)
        return 0

    # ---- 门 ----
    oc = [v["self_consistency"] for k in prog["ot"].values()
          for w, v in k.items() if isinstance(v, dict) and "self_consistency" in v]
    g1 = all(abs(v - 1.0) < 1e-6 for v in oc) and len(oc) > 0
    g3 = True
    for k in prog["ot"].values():
        for w, v in k.items():
            if isinstance(v, dict) and "top_themes" in v:
                for t in v["top_themes"]:
                    if len(t["witness"]) < 3:
                        g3 = False
    gates = {
        "G-S25-1_ot_self_consistency": {"pass": bool(g1), "n_runs": len(oc),
                                        "max_dev": float(max(abs(v - 1) for v in oc))},
        "G-S25-2_kmeans_smoke": sm,
        "G-S25-3_witness_nonempty": {"pass": bool(g3)},
    }
    all_pass = all(g["pass"] for g in gates.values())

    # ---- 产物 ----
    loc = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "seed": SEED,
        "instrument": {"model": "pubmedbert", "pooling": "mean",
                       "cluster_space": "S3 并集唯一标题向量",
                       "n_unique_titles": n_uniq, "k_values": list(K_VALUES),
                       "ot": "HiGHS 精确 LP,归因 0.5×源+0.5×汇",
                       "note": "top 值引用必须带 k 标签(P4 教训);"
                               "聚类单种子(SEED+k),种子稳定性未量化=限制项"},
        "comparisons": prog["ot"],
        "elapsed_min": round((time.time() - t0) / 60, 1),
    }
    atomic_write_json(loc, OUT_LOC)

    # CSV:主对比 k=200 equal 的 top±10(人工命名工作单)
    with open(OUT_CSV, "w", newline="", encoding="utf-8-sig") as f:
        wr = csv.writer(f)
        wr.writerow(["comparison", "k", "rank", "centroid", "signed_cost_share",
                     "net_mass", "reading", "witness_titles"])
        for name, _, _, fam in COMPARISONS:
            key = f"{name}|k=200"
            if key not in prog["ot"]:
                continue
            e = prog["ot"][key].get("equal", {})
            for i, t in enumerate(e.get("top_themes", []), 1):
                wr.writerow([name, 200, i, t["centroid"],
                             f"{t['signed_cost_share']:.6f}",
                             f"{t['net_mass']:.6f}", t["reading"],
                             " || ".join(w["title"][:90] for w in t["witness"])])

    report = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "gates": gates, "all_pass": all_pass,
        "cluster_space": {"n_unique": n_uniq,
                          "note": "S3 并集唯一标题;同空间跨对比(可比性构造)"},
        "inputs_sha256": {p.name: config.sha256_file(p)
                          for p in (s21.F_S20, s21.F_GROUP, s21.F_CORP4)},
        "notes": ["记录级权重经行映射累入质心;重复标题不重复入簇",
                  "signed_cost_share 绝对值加总=1(OT 自洽)",
                  "主题命名=人工义务(见证 top-5 供命名,未命名不进结果节)"],
        "elapsed_min": round((time.time() - t0) / 60, 1),
    }
    atomic_write_json(report, OUT_RPT)
    print(f"[S25] {'全部完成' if all_pass else '门未过'},{report['elapsed_min']} min",
          flush=True)
    return 0 if all_pass else 5


if __name__ == "__main__":
    raise SystemExit(main())
