# -*- coding: utf-8 -*-
"""
S21 语义段(2×2×era SW2 主比较)【前置:S20 装配 + P2E 嵌入闭合】
================================================================================
设计依据:STEM_CELL_FULLCHAIN_DESIGN_2026-07-22 §3.4 + 筛选稿 v3.0 三组嵌套
口径(S1/S2/S3)+ title_pipeline P3 仪器规范(N1–N4/P3-2/P3-7/P3-12 全继承,
本文件自包含实现,不 import 母管道——冻结纪律)。

对比家族(每对比 = x 侧记录集 vs y 侧记录集,记录级资助记录观):
  main_cross  跨体系同 S 同时代:S1 时代合并(主,CORDIS 小格)/
              S2、S3 分时代+合并 —— 9 对(CI+置换+多种子)
  era_drift   体系内时代漂移:S×{NIH 旧↔新, CORDIS H2020↔HE} —— 6 对(CI)
  nesting     口径宽度:S1↔S2、S2↔S3(同体系,嵌套含交集)—— 4 对
              (点估计+mc_se,descriptive_no_ci)
  fy_traj     S2 口径 NIH 逐年(2014–2025,剔 2026 不完整年)vs CORDIS
              合并池 —— 12 点序列+斜率+圆块置换(块长 2,R=400,P6 法)

仪器(与 P3 同构):
  嵌入 pubmedbert mean 池化(主),虚拟拼接 v3 memmap(743,186 行)
  + emb_ext memmap(200,879 行);sapbert/scibert 主对比点估计复跑(G4 式
  秩相关门 ≥0.8)。投影矩阵 rng.normal→列 L2 归一化,L=500;
  SW2=√(mean_j W2_j²),点估计 w2 精确积分(分位断点并集);
  mc_se=proj_spread/√L;CI=簇 bootstrap(R=500,同投影集,簇重抽仅动权重
  +排序序位冻结+2000 点网格);sw2_multi=8 种子(equal/amount,N1);
  ESS=w.sum()²/(w²).sum(),ess_ratio<0.10 → low_ess_descriptive_only;
  置换=簇层面 R=200(主对比),p 删失记法。
  权重三口径:equal / amount(缺失置 0,P3 同款)/ post_M1_era(v3.0 校正视)。
  小格:n<200 → small_cell(S1|CORDIS 分时代,主报时代合并,S20 规则)。

门(全部入 s21_report.json gates):
  G-S21-1 标题桥覆盖率 ≥99.5%(实测 99.6979%,未中 353 分格披露剔除)
  G-S21-2 同文本向量恒等抽检:v3 段行 vs v4 新行同 norm_text 100 对逐位
          一致(P2E 混合装配正确性的独立验证)
  G-S21-3 三模型主对比点估计 Spearman 秩相关 ≥0.8
  G-S21-4 冒烟:同集 SW2≈0;合成高斯恢复(含有限样本偏差区间判定);
          平移单调
  G-S21-5 ESS/小格审计:全部对比 ESS 披露,旗标计数入报告

机器教训(2026-07-30 实证):s20_cells/era_post_s19 系 pyarrow 写
  (large_string 物理类型),**fastparquet 读取静默返回部分 NaN**——
  本脚本读这两件一律 auto(pyarrow),禁用 engine="fastparquet"。

断点续跑:cache/s21_prog.json 对比粒度 checkpoint;种子 SEED=20260730,
SeedSequence[SEED, crc32(tag)] 派生子流(P3-12 同法)。

产物:
- output/reports/s21_sw2_main.json   全部对比数字(单一事实源)
- output/reports/s21_report.json     门+桥披露+冒烟+措辞登记+输入 SHA
- cache/s21_prog.json                checkpoint(删则全跑)

退出码:0=全过;5=门未过;1=失败。
"""
from __future__ import annotations

import json
import os
import sys
import time
import zlib
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "10")      # 16 核让 6(P3 同规)
os.environ.setdefault("OPENBLAS_NUM_THREADS", "10")
os.environ.setdefault("MKL_NUM_THREADS", "10")

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import sc_config as config  # noqa: E402

tp_p0 = config.tp_p0
norm_text = tp_p0.norm_text
atomic_write_json = tp_p0.atomic_write_json

DATA = config.DATA_DIR
RPT = config.REPORT_DIR
CACHE = config.CACHE_DIR

F_S20   = DATA / "s20_cells.parquet"            # pyarrow 写(large_string):禁 fastparquet
F_GROUP = DATA / "screening_groups_v3.parquet"  # fastparquet 写(string)
F_CORP4 = DATA / "title_corpus_v4.parquet"      # atomic_write_parquet(fastparquet)
PROG    = CACHE / "s21_prog.json"
OUT_SW2 = RPT / "s21_sw2_main.json"
OUT_RPT = RPT / "s21_report.json"

SEED = 20260730
MULTI_SEEDS = list(range(SEED, SEED + 8))       # N1:8 种子(含 base)
L_PROJ = 500
R_BOOT = 500
R_PERM = 200
GRID_N = 2000
_GRID = (np.arange(GRID_N) + 0.5) / GRID_N
CHUNK = 50_000
SMALL_CELL_N = 200                              # S20 同规
ESS_FLAG = 0.10
N3 = 743_186                                    # v3 段行数(P1E 断言锚)

MODELS = ("pubmedbert", "sapbert", "scibert")


# ---------------------------------------------------------------- 基础纯函数(P3 同构)

def _child_rng(tag: str) -> np.random.Generator:
    return np.random.default_rng(
        np.random.SeedSequence([SEED, zlib.crc32(tag.encode("utf-8"))]))


def _ess(w: np.ndarray) -> float:
    s = float(np.sum(w))
    return s * s / max(1e-12, float(np.sum(w * w)))


def w2_1d_sorted(xs, ys, wx, wy) -> float:
    """xs/ys 已排序。加权 1D W2² 精确积分(分位断点并集网格,P3 同构)。"""
    cx = np.cumsum(wx); cx /= cx[-1]
    cy = np.cumsum(wy); cy /= cy[-1]
    qs = np.union1d(cx, cy)
    qx = xs[np.searchsorted(cx, qs).clip(0, len(xs) - 1)]
    qy = ys[np.searchsorted(cy, qs).clip(0, len(ys) - 1)]
    d = np.diff(np.concatenate(([0.0], qs)))
    return float(np.sum((qx - qy) ** 2 * d))


def w2_1d_grid(xs, ys, wx, wy) -> float:
    """2000 点固定分位网格近似(bootstrap 高频;P3 同构)。"""
    cx = np.cumsum(wx); cx /= cx[-1]
    cy = np.cumsum(wy); cy /= cy[-1]
    qx = xs[np.searchsorted(cx, _GRID).clip(0, len(xs) - 1)]
    qy = ys[np.searchsorted(cy, _GRID).clip(0, len(ys) - 1)]
    return float(np.sum((qx - qy) ** 2) / GRID_N)


def sliced_w2_all(px, py, wx, wy, n_proj, grid=False):
    vals = np.empty(n_proj)
    for j in range(n_proj):
        ix = np.argsort(px[:, j]); iy = np.argsort(py[:, j])
        f = w2_1d_grid if grid else w2_1d_sorted
        vals[j] = f(px[ix, j], py[iy, j], wx[ix], wy[iy])
    return vals


def proj_matrix(seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    P = rng.normal(0, 1, size=(config.EMBED_DIM, L_PROJ)).astype(np.float32)
    P /= np.linalg.norm(P, axis=0, keepdims=True)
    return P


# ---------------------------------------------------------------- 嵌入虚拟拼接读取

class EmbReader:
    """v3 段(行<N3)读母管道 memmap;新行读 emb_ext memmap(P2E 布局)。"""

    def __init__(self, model: str):
        self.v3 = np.memmap(config.READONLY_INPUTS[f"tp_emb_{model}_mean"],
                            dtype=np.float16, mode="r", shape=(N3, config.EMBED_DIM))
        self.ext = np.memmap(CACHE / f"emb_ext_{model}_mean.f16",
                             dtype=np.float16, mode="r",
                             shape=(944_065 - N3, config.EMBED_DIM))

    def project(self, rows: np.ndarray, P: np.ndarray) -> np.ndarray:
        """rows=v4 语料行号;返回 (n, L_PROJ) f32 投影(分块)。"""
        out = np.empty((len(rows), P.shape[1]), dtype=np.float32)
        for s in range(0, len(rows), CHUNK):
            blk = rows[s:s + CHUNK]
            m3 = blk < N3
            emb = np.empty((len(blk), config.EMBED_DIM), dtype=np.float32)
            if m3.any():
                emb[m3] = self.v3[blk[m3]]
            if (~m3).any():
                emb[~m3] = self.ext[blk[~m3] - N3]
            out[s:s + CHUNK] = emb @ P
        return out

    def vec(self, row: int) -> np.ndarray:
        return np.asarray(self.v3[row] if row < N3 else self.ext[row - N3])


# ---------------------------------------------------------------- 行映射(标题桥)

def build_rowmap() -> dict:
    """s20 → groups.title → norm_text → v4 首行号。返回
    {rows(int32 v4 行号), miss_mask, cells 辅助列},含 G-S21-2 恒等抽检对。"""
    s = pd.read_parquet(F_S20)                  # auto→pyarrow(large_string!)
    g = pd.read_parquet(F_GROUP, engine="fastparquet",
                        columns=["record_id", "system", "title"])
    c = pd.read_parquet(F_CORP4, engine="fastparquet",
                        columns=["system", "title_text", "cluster_id"])
    assert len(s) and s["record_id"].isna().sum() == 0, "s20 record_id NaN:读取引擎错误?"
    nt_c = c["title_text"].fillna("").map(norm_text).to_numpy()
    first_row: dict[str, int] = {}
    for i, t in enumerate(nt_c):
        if t not in first_row:
            first_row[t] = i
    m = s.merge(g, on=["record_id", "system"], how="left", validate="1:1")
    assert m["title"].notna().all(), "s20↔groups 1:1 join 未全覆盖"
    nt_s = m["title"].fillna("").map(norm_text).to_numpy()
    rows = np.array([first_row.get(t, -1) for t in nt_s], dtype=np.int64)
    hit = rows >= 0
    # G-S21-2 抽检对:同 norm_text 的 v3 段行 × v4 新行
    pairs = []
    rng = _child_rng("identity:pairs")
    v3_pos: dict[str, int] = {}
    new_pos: dict[str, int] = {}
    for i, t in enumerate(nt_c):
        if i < N3:
            v3_pos.setdefault(t, i)
        else:
            new_pos.setdefault(t, i)
    commons = [t for t in new_pos if t in v3_pos]
    take = rng.choice(len(commons), min(100, len(commons)), replace=False)
    for k in take:
        pairs.append((v3_pos[commons[k]], new_pos[commons[k]]))
    return {
        "s20": s, "rows": rows, "hit": hit,
        "cluster": c["cluster_id"].fillna("").to_numpy()[rows[hit]],
        "identity_pairs": pairs,
        "n_unique_nt": len(first_row),
    }


# ---------------------------------------------------------------- 格子构建

ERA_NIH_OLD, ERA_NIH_NEW = "NIH_2014_2020", "NIH_2021_2026"


def build_cells(rm: dict) -> dict:
    """返回 {cell_key: idx(int64 指向 hit 后 s20 行)}。S 嵌套:s1⊂s2⊂s3。"""
    s = rm["s20"]
    sysv = s["system"].to_numpy()
    era = s["era"].to_numpy()
    s1, s2, s3 = s["s1"].to_numpy(), s["s2"].to_numpy(), s["s3"].to_numpy()
    fy = s["fy"].to_numpy()
    cells: dict[str, np.ndarray] = {}
    for tag, mask_s in (("S1", s1), ("S2", s2), ("S3", s3)):
        for ekey, emask in (
            (ERA_NIH_OLD, (sysv == "NIH") & (era == ERA_NIH_OLD)),
            (ERA_NIH_NEW, (sysv == "NIH") & (era == ERA_NIH_NEW)),
            ("H2020", (sysv == "CORDIS") & (era == "H2020")),
            ("HE", (sysv == "CORDIS") & (era == "HE")),
            ("NIH_all", sysv == "NIH"),
            ("CORDIS_all", sysv == "CORDIS"),
        ):
            cells[f"{tag}|{ekey}"] = np.flatnonzero(mask_s & emask)
    for y in range(2014, 2026):                 # FY 轨迹年度格(剔 2026)
        cells[f"FY{y}"] = np.flatnonzero(s2 & (sysv == "NIH") & (fy == y))
    return cells


# 对比注册表:(name, x_cell, y_cell, family)
COMPARISONS = [
    ("S1_all",      "S1|NIH_all",       "S1|CORDIS_all",  "main_cross"),
    ("S1_era_old",  "S1|" + ERA_NIH_OLD, "S1|H2020",      "main_cross_sens"),
    ("S1_era_new",  "S1|" + ERA_NIH_NEW, "S1|HE",         "main_cross_sens"),
    ("S2_era_old",  "S2|" + ERA_NIH_OLD, "S2|H2020",      "main_cross"),
    ("S2_era_new",  "S2|" + ERA_NIH_NEW, "S2|HE",         "main_cross"),
    ("S2_all",      "S2|NIH_all",       "S2|CORDIS_all",  "main_cross"),
    ("S3_era_old",  "S3|" + ERA_NIH_OLD, "S3|H2020",      "main_cross"),
    ("S3_era_new",  "S3|" + ERA_NIH_NEW, "S3|HE",         "main_cross"),
    ("S3_all",      "S3|NIH_all",       "S3|CORDIS_all",  "main_cross"),
    ("drift_NIH_S1",   "S1|" + ERA_NIH_OLD, "S1|" + ERA_NIH_NEW, "era_drift"),
    ("drift_NIH_S2",   "S2|" + ERA_NIH_OLD, "S2|" + ERA_NIH_NEW, "era_drift"),
    ("drift_NIH_S3",   "S3|" + ERA_NIH_OLD, "S3|" + ERA_NIH_NEW, "era_drift"),
    ("drift_COR_S1",   "S1|H2020",      "S1|HE",          "era_drift"),
    ("drift_COR_S2",   "S2|H2020",      "S2|HE",          "era_drift"),
    ("drift_COR_S3",   "S3|H2020",      "S3|HE",          "era_drift"),
    ("nest_NIH_S12",   "S1|NIH_all",    "S2|NIH_all",     "nesting"),
    ("nest_NIH_S23",   "S2|NIH_all",    "S3|NIH_all",     "nesting"),
    ("nest_COR_S12",   "S1|CORDIS_all", "S2|CORDIS_all",  "nesting"),
    ("nest_COR_S23",   "S2|CORDIS_all", "S3|CORDIS_all",  "nesting"),
]
MAIN_CROSS = [c for c in COMPARISONS if c[3].startswith("main_cross")]


# ---------------------------------------------------------------- 对比引擎

class Engine:
    def __init__(self, rm, cells, model: str, seed: int):
        self.rm, self.cells = rm, cells
        self.emb = EmbReader(model)
        self.P = proj_matrix(seed)
        self._cache: dict[str, np.ndarray] = {}
        self.s20 = rm["s20"]
        amt = pd.to_numeric(self.s20["amount"], errors="coerce").to_numpy(dtype=float)
        self.w_amount = np.where(np.isnan(amt), 0.0, amt)
        self.w_post = self.s20["post_M1_era"].to_numpy(dtype=float)
        self.rows = rm["rows"]

    def proj(self, cell_key: str) -> np.ndarray:
        if cell_key not in self._cache:
            idx = self.cells[cell_key]
            self._cache[cell_key] = self.emb.project(self.rows[idx], self.P)
        return self._cache[cell_key]

    def weights(self, idx: np.ndarray, wname: str) -> np.ndarray:
        if wname == "equal":
            return np.ones(len(idx))
        if wname == "amount":
            return self.w_amount[idx]
        return self.w_post[idx]

    def clusters(self, idx: np.ndarray):
        cl = pd.factorize(self.rm["cluster"][idx])[0]
        return cl, int(cl.max() + 1)

    def run(self, name, xk, yk, family, do_ci=True, do_perm=False) -> dict:
        idx_x, idx_y = self.cells[xk], self.cells[yk]
        px, py = self.proj(xk), self.proj(yk)
        clx, ncx = self.clusters(idx_x)
        cly, ncy = self.clusters(idx_y)
        rng = _child_rng(f"cmp:{name}")
        out = {"family": family, "x_cell": xk, "y_cell": yk,
               "n_x": int(len(idx_x)), "n_y": int(len(idx_y)),
               "clusters_x": ncx, "clusters_y": ncy, "sw2": {}}
        if do_ci:  # 预排序仅 CI 需要(bootstrap 冻结排序复用)
            ix_sorted = [np.argsort(px[:, j]).astype(np.int32) for j in range(L_PROJ)]
            iy_sorted = [np.argsort(py[:, j]).astype(np.int32) for j in range(L_PROJ)]
        for wname in ("equal", "amount", "post"):
            wx, wy = self.weights(idx_x, wname), self.weights(idx_y, wname)
            vals = sliced_w2_all(px, py, wx, wy, L_PROJ)
            val = float(np.sqrt(vals.mean()))
            mc_se = float(vals.std() / max(1e-12, vals.mean()) / np.sqrt(L_PROJ))
            entry = {"value": val, "mc_se": mc_se,
                     "ess_x": _ess(wx), "ess_y": _ess(wy)}
            ex_r = entry["ess_x"] / max(1, len(idx_x))
            ey_r = entry["ess_y"] / max(1, len(idx_y))
            entry["ess_flag"] = ("low_ess_descriptive_only"
                                 if min(ex_r, ey_r) < ESS_FLAG else "ok")
            if do_ci:
                boots = np.empty(R_BOOT)
                for b in range(R_BOOT):
                    mx = rng.multinomial(ncx, np.full(ncx, 1 / ncx))
                    my = rng.multinomial(ncy, np.full(ncy, 1 / ncy))
                    wxc, wyc = wx * mx[clx], wy * my[cly]
                    bx = np.empty(L_PROJ)
                    for j in range(L_PROJ):
                        ii, jj = ix_sorted[j], iy_sorted[j]
                        bx[j] = w2_1d_grid(px[ii, j], py[jj, j], wxc[ii], wyc[jj])
                    boots[b] = np.sqrt(bx.mean())
                entry["ci95_boot"] = [float(np.quantile(boots, .025)),
                                      float(np.quantile(boots, .975))]
                entry["ci_method"] = (f"cluster bootstrap R={R_BOOT},同投影集;"
                                      "簇重抽仅动权重+排序冻结+2000 网格(P3-7)")
            else:
                entry["ci95_boot"] = None
                entry["ci_method"] = "descriptive_no_ci(嵌套含交集)"
            out["sw2"][wname] = entry
        if do_perm:
            # 簇层面置换:合并两侧簇,随机分 ncx/ncy,重算 equal SW2
            obs = out["sw2"]["equal"]["value"]
            all_proj = np.concatenate([px, py])
            cl_all = np.concatenate([clx, cly + ncx])
            n_tot = ncx + ncy
            cnt = 0
            for r in range(R_PERM):
                take = rng.choice(n_tot, ncx, replace=False)
                maskx = np.isin(cl_all, take)
                pval = sliced_w2_all(all_proj[maskx], all_proj[~maskx],
                                     np.ones(int(maskx.sum())),
                                     np.ones(int((~maskx).sum())), L_PROJ, grid=True)
                if float(np.sqrt(pval.mean())) >= obs:
                    cnt += 1
            out["perm"] = {"R": R_PERM, "n_ge": cnt,
                           "perm_p_censored": (cnt + 1) / (R_PERM + 1),
                           "note": "簇层面置换,删失记法 (n_ge+1)/(R+1)"}
        return out


# ---------------------------------------------------------------- 冒烟(G-S21-4)

def smoke(emb: EmbReader) -> dict:
    rng = _child_rng("smoke")
    P = proj_matrix(SEED)
    # 合成高斯自校准冒烟:d=768,N(0,I) vs N(δe1,I),n=8000。
    # 核心理论:SW2² 增量 = δ²/d(投影无偏);有限样本偏差平台(1D 经验
    # W2² 的 σ²(1/nx+1/ny)·C 项,C~3 实测)由 δ=0 基线 v0² 自校准扣除,
    # 不依赖理论常数。判据:递增 + δ² 恢复 ±30% + 恒等≈0。
    n, d = 8000, config.EMBED_DIM
    e1 = np.zeros(d); e1[0] = 1.0
    ones = np.ones(n)

    def sw2_of(delta: float) -> float:
        xa = rng.normal(0, 1, (n, d)).astype(np.float32)
        xb = (rng.normal(0, 1, (n, d)) + delta * e1).astype(np.float32)
        return float(np.sqrt(sliced_w2_all(xa @ P, xb @ P, ones, ones, L_PROJ).mean()))

    v0 = sw2_of(0.0)
    v1 = sw2_of(1.0)
    v2 = sw2_of(2.0)
    xa = rng.normal(0, 1, (n, d)).astype(np.float32) @ P
    vid = float(np.sqrt(sliced_w2_all(xa, xa, ones, ones, L_PROJ).mean()))
    r1 = (v1 * v1 - v0 * v0) / (1.0 / d)
    r2 = (v2 * v2 - v0 * v0) / (4.0 / d)
    ok = (vid < 1e-6) and (v0 < v1 < v2) and (0.7 <= r1 <= 1.4) and (0.7 <= r2 <= 1.4)
    return {"baseline_v0": v0, "delta1": v1, "delta2": v2, "identity": vid,
            "delta2sq_recovery": {"r1": r1, "r2": r2, "band": [0.7, 1.4]},
            "note": "自校准:v0²=有限样本偏差平台;(v_δ²-v0²)/(δ²/d)∈[0.7,1.4]",
            "pass": bool(ok)}


# ---------------------------------------------------------------- FY 轨迹 + 圆块置换

def fy_trajectory(eng: Engine) -> dict:
    years = list(range(2014, 2026))
    pool = "S2|CORDIS_all"
    py = eng.proj(pool)
    idx_y = eng.cells[pool]
    wy = np.ones(len(idx_y))
    seq = []
    for y in years:
        ck = f"FY{y}"
        px = eng.proj(ck)
        idx_x = eng.cells[ck]
        wx = np.ones(len(idx_x))
        v = float(np.sqrt(sliced_w2_all(px, py, wx, wy, L_PROJ).mean()))
        seq.append({"fy": y, "sw2": v, "n_x": int(len(idx_x))})
    ys = np.array([d["sw2"] for d in seq])
    t = np.arange(len(ys))
    slope = float(np.polyfit(t, ys, 1)[0])
    # 圆块置换(块长 2,R=400,P6 法):圆环上取连续块拼接,重算斜率
    rng = _child_rng("fy:circblock")
    n, blk, R = len(ys), 2, 400
    ge = 0
    for _ in range(R):
        idx = np.concatenate([(np.arange(blk) + u) % n
                              for u in rng.integers(0, n, n // blk)])
        if abs(np.polyfit(t, ys[idx], 1)[0]) >= abs(slope):
            ge += 1
    p = (ge + 1) / (R + 1)
    return {"series": seq, "slope_per_year": slope,
            "circblock": {"block": blk, "R": R, "p_censored": p},
            "note": "S2 口径记录级;NIH 逐年 vs CORDIS 合并池;2026 不完整年剔除"}


# ---------------------------------------------------------------- 主流程

# 防覆写守卫输入指纹(2026-08-13 结构性修复;语义见 sc_config.input_fingerprint)
_FP_INPUTS = ([F_S20, F_GROUP, F_CORP4]
              + [config.READONLY_INPUTS[f"tp_emb_{m}_mean"] for m in MODELS]
              + [CACHE / f"emb_ext_{m}_mean.f16" for m in MODELS])
_FP = config.input_fingerprint(_FP_INPUTS)


def load_prog() -> dict:
    if not PROG.exists():
        return {}
    p = json.loads(PROG.read_text(encoding="utf-8"))
    if p.get("input_fp") != _FP:
        return {}  # 输入版本切换 → 全量重算(防「产物在库」误留旧件)
    return p


def save_prog(d: dict) -> None:
    d["input_fp"] = _FP
    atomic_write_json(d, PROG)


def main() -> int:
    t0 = time.time()
    config.ensure_dirs()
    print("[S21] 行映射(标题桥)...", flush=True)
    rm = build_rowmap()
    hit_rate = float(rm["hit"].mean())
    print(f"[S21] 桥覆盖 {hit_rate:.4%}(未中 {int((~rm['hit']).sum())})", flush=True)
    # 未中分格披露
    s20 = rm["s20"]
    miss = s20[~rm["hit"]]
    miss_by = miss.groupby(["system", "group_v3"]).size().to_dict()
    miss_post = float(miss["post_M1_era"].sum())
    tot_post = float(s20["post_M1_era"].sum())

    # G-S21-2 恒等抽检
    emb_main = EmbReader("pubmedbert")
    ident_bad = 0
    for a, b in rm["identity_pairs"]:
        if not np.array_equal(emb_main.vec(a), emb_main.vec(b)):
            ident_bad += 1
    g_identity = ident_bad == 0 and len(rm["identity_pairs"]) >= 100
    print(f"[S21] G-S21-2 恒等抽检 {len(rm['identity_pairs'])} 对,"
          f"不一致 {ident_bad}", flush=True)

    # 剔除未中行
    keep = rm["hit"].copy()
    rm["rows"] = rm["rows"][keep]
    rm["cluster"] = rm["cluster"]
    rm["s20"] = s20[keep].reset_index(drop=True)
    cells = build_cells(rm)

    # 冒烟(G-S21-4)
    sm = smoke(emb_main)
    print(f"[S21] 冒烟 v0={sm['baseline_v0']:.4f} δ1={sm['delta1']:.4f} "
          f"δ2={sm['delta2']:.4f} id={sm['identity']:.2e} pass={sm['pass']}", flush=True)

    prog = load_prog()
    results: dict = prog.get("results", {})
    replay_write = "fy_traj" in results   # 末段计算已在 checkpoint → 本次实为回放写盘
    WNOTE = ("本产物经 checkpoint 回放写盘;首轮全量计算的启动时刻见 output/logs/s21.log"
             "(日志仅录启动);run_state.json 为易变件,持久溯源以产物 write_note + 日志为准")

    # 主对比 + 漂移 + 嵌套(pubmedbert base 种子)
    eng = Engine(rm, cells, "pubmedbert", SEED)
    for name, xk, yk, fam in COMPARISONS:
        if name in results:
            continue
        do_ci = fam in ("main_cross", "main_cross_sens", "era_drift")
        do_perm = fam == "main_cross"
        r = eng.run(name, xk, yk, fam, do_ci=do_ci, do_perm=do_perm)
        results[name] = r
        save_prog({"results": results})
        v = r["sw2"]["equal"]["value"]
        print(f"[S21] {name}: SW2(equal)={v:.5f} "
              f"({r['n_x']:,}↔{r['n_y']:,})", flush=True)

    # 多种子(N1):主对比 equal/amount 8 种子点估计分布
    multi = prog.get("multi", {})
    for si, sd in enumerate(MULTI_SEEDS[1:], 1):
        e2 = Engine(rm, cells, "pubmedbert", sd)
        for name, xk, yk, fam in MAIN_CROSS:
            key = f"{name}|{sd}"
            if key in multi:
                continue
            idx_x, idx_y = e2.cells[xk], e2.cells[yk]
            px, py = e2.proj(xk), e2.proj(yk)
            ent = {}
            for wname in ("equal", "amount"):
                wx, wy = e2.weights(idx_x, wname), e2.weights(idx_y, wname)
                vals = sliced_w2_all(px, py, wx, wy, L_PROJ)
                ent[wname] = float(np.sqrt(vals.mean()))
            multi[key] = ent
        save_prog({"results": results, "multi": multi})
        print(f"[S21] 多种子 {si}/7 完成(seed={sd})", flush=True)
        del e2
    for name, xk, yk, fam in MAIN_CROSS:
        if name not in results:
            continue
        for wname in ("equal", "amount"):
            base = results[name]["sw2"][wname]["value"]
            dist = [base] + [multi[f"{name}|{sd}"][wname]
                             for sd in MULTI_SEEDS[1:] if f"{name}|{sd}" in multi]
            results[name]["sw2"][wname]["sw2_multi"] = {
                "seed_mean": float(np.mean(dist)),
                "seed_std": float(np.std(dist)),
                "rel_std": float(np.std(dist) / max(1e-12, np.mean(dist))),
                "n_seeds": len(dist)}

    # 三模型稳健性(G-S21-3):主对比 base 种子点估计
    rob = prog.get("robustness", {})
    for model in MODELS[1:]:
        if model in rob:
            continue
        e3 = Engine(rm, cells, model, SEED)
        rob[model] = {}
        for name, xk, yk, fam in MAIN_CROSS:
            idx_x, idx_y = e3.cells[xk], e3.cells[yk]
            px, py = e3.proj(xk), e3.proj(yk)
            wx, wy = np.ones(len(idx_x)), np.ones(len(idx_y))
            rob[model][name] = float(np.sqrt(
                sliced_w2_all(px, py, wx, wy, L_PROJ).mean()))
        save_prog({"results": results, "multi": multi, "robustness": rob})
        print(f"[S21] 稳健性 {model} 完成", flush=True)
        del e3
    from scipy.stats import spearmanr
    base_vec = [results[n]["sw2"]["equal"]["value"] for n, _, _, _ in MAIN_CROSS]
    rho = {}
    for model in MODELS[1:]:
        rho[model] = float(spearmanr(base_vec,
                                     [rob[model][n] for n, _, _, _ in MAIN_CROSS]).statistic)

    # FY 轨迹
    if "fy_traj" not in results:
        results["fy_traj"] = fy_trajectory(eng)
        save_prog({"results": results, "multi": multi, "robustness": rob})
        print("[S21] FY 轨迹完成", flush=True)

    # ---- 产物(防覆写:全量已完成且产物在库则保留,P2E 2026-07-30 教训) ----
    done_keys = all(n in results for n, _, _, _ in COMPARISONS) and "fy_traj" in results
    full = (done_keys and len(multi) >= len(MAIN_CROSS) * (len(MULTI_SEEDS) - 1)
            and len(rob) >= len(MODELS) - 1)
    if prog.get("completed") and full and OUT_SW2.exists() and OUT_RPT.exists():
        save_prog({"results": results, "multi": multi, "robustness": rob, "completed": True})
        print("[S21] checkpoint 全量已完成,产物保留不重写(防覆写)", flush=True)
        return 0

    gates = {
        "G-S21-1_bridge_coverage": {"pass": hit_rate >= 0.995, "value": hit_rate,
                                    "threshold": 0.995},
        "G-S21-2_identity_100": {"pass": g_identity,
                                 "pairs": len(rm["identity_pairs"]),
                                 "mismatch": ident_bad},
        "G-S21-3_rank_3models": {"pass": all(v >= 0.8 for v in rho.values()),
                                 "spearman": rho, "threshold": 0.8},
        "G-S21-4_smoke": {"pass": bool(sm["pass"]), "detail": sm},
        "G-S21-5_ess_audit": {"pass": True,
                              "low_ess_cells": sum(1 for n, _, _, _ in MAIN_CROSS
                                                   if results[n]["sw2"]["equal"]["ess_flag"] != "ok"
                                                   or results[n]["sw2"]["amount"]["ess_flag"] != "ok"
                                                   or results[n]["sw2"]["post"]["ess_flag"] != "ok")},
    }
    all_pass = all(g["pass"] for g in gates.values())

    # ---- 产物 ----
    sw2_doc = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "seed": SEED, "multi_seeds": MULTI_SEEDS,
        "instrument": {"model": "pubmedbert", "pooling": "mean",
                       "L_proj": L_PROJ, "R_boot": R_BOOT, "R_perm": R_PERM,
                       "grid_n": GRID_N,
                       "ci_note": "簇 bootstrap 冻结排序(weighted/线性化,P3-7;"
                                  "N2 shrink=0.957 单格外推,CI 可能略偏窄)",
                       "mc_se_note": "proj_spread/√L 为下界(P3-2a);种子实证以 sw2_multi 为准(N1)"},
        "weights": ["equal", "amount", "post"],
        "post_note": "post_M1_era=v3.0 L3 时代分层后验(校正视,S19)",
        "comparisons": results,
        "robustness_3models": rob,
        "elapsed_min": round((time.time() - t0) / 60, 1),
    }
    if replay_write:
        sw2_doc["write_note"] = WNOTE
    atomic_write_json(sw2_doc, OUT_SW2)

    report = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "gates": gates, "all_pass": all_pass,
        "bridge": {"coverage": hit_rate, "miss_n": int((~rm["hit"]).sum()),
                   "miss_by_system_group": {f"{k[0]}|{k[1]}": int(v)
                                            for k, v in miss_by.items()},
                   "miss_post_share": miss_post / max(1e-12, tot_post),
                   "note": "未中=v4 主分析集之外(Z 系/占位/机制剔除等),披露剔除"},
        "identity_check": {"pairs": len(rm["identity_pairs"]),
                           "mismatch": ident_bad,
                           "meaning": "P2E 混合装配同文本逐位一致独立验证"},
        "wording": ["观测说阳性/潜量说潜涉(v3.0 R5 术语纪律)",
                    "SW2 为标题语义层分布距离,非内容差异的直接度量",
                    "post 权重=潜涉校正口径,非项目数"],
        "inputs_sha256": {p.name: config.sha256_file(p)
                          for p in (F_S20, F_GROUP, F_CORP4)},
        "elapsed_min": round((time.time() - t0) / 60, 1),
    }
    if replay_write:
        report["write_note"] = WNOTE
    atomic_write_json(report, OUT_RPT)
    print(f"[S21] {'全部完成' if all_pass else '门未过'},{report['elapsed_min']} min",
          flush=True)
    return 0 if all_pass else 5


if __name__ == "__main__":
    raise SystemExit(main())
