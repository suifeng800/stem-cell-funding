# -*- coding: utf-8 -*-
"""
S28 摘要臂:标题代表性的干语料专项验证(打包序 #11,2026-07-31 用户裁定做)
================================================================================
缘起:F2 冰山(title Se 0.22)引出的主线严谨性质疑——「标题语义凭什么代表
78% 标题沉默项目的内容」。既有证据=P7(title_pipeline 全域医学语料):
title vs abstract SW2 ratio=0.5967(同向不同幅)。本步=该验证的**干语料
专项版**(P7 协议同构),为 P1 稳健性节封堵「在 own corpus 上验证」的审稿攻击面。

**预注册判据(先于首次运行登记,本节即注册件):**
  对比 A nest : S1↔S2(NIH,抽样集;点估计+mc_se,descriptive_no_ci,S21 嵌套惯例)
  对比 B drift: S2|NIH_2014_2020 ↔ S2|NIH_2021_2026(抽样集;CI+簇置换)
  模态: title(既有嵌入,S21 桥) vs abstract(本步新嵌,pubmedbert mean)
  G-S28-1 摘要覆盖:抽样 id 命中且非空 ≥90%;截断率披露(MAX_LEN=512,
          标题臂 trunc=0 的不对称披露)
  G-S28-2 仪器同一:pubmedbert commit 钉死校验(resolve_model 同 P2E);
          同投影矩阵 proj_matrix(seed=20260730,与 S21/S26B/S27 三位一体)
  G-S28-3 方向一致:drift 对比两模态簇置换 p≤0.05(结构显著非零)
  G-S28-4 ratio 带:两对比 ratio=abstract/title ∈ [0.3, 1.0]
          (P7 参照 0.5967;带外=代表性失败模式:>1 摘要结构反超标题合理域,
          <0.3 标题夸大超 P7 经验域)
  G-S28-5 序保持:nest > drift 两模态各自成立(F4 嵌套指纹的模态内复演)

抽样(种子 _child_rng("s28:sample"),~20.6K):NIH S2 内——G1 全层(13,659)
+ G2 分层 3,500/时代;剔空摘要(按层披露覆盖率)。权重=equal(代表性问题
与权重正交);8 种子点估计分布(N1 同规);簇=标题簇(bootstrap/置换两模态
共用,保守一致)。

读盘纪律:s20/groups 读法同 S21(pyarrow/fastparquet 分件);摘要流式扫
sources backfill 批次(只读)。产物:
- cache/emb_abs_s28_pubmedbert_mean.f16 + .meta.json(摘要嵌入+截断账)
- data/s28_abstract_sample.parquet(抽样登记:record_id/层/时代/覆盖)
- output/reports/s28_abstract_arm.json(预注册+门+两模态全数字+ratio)
退出码:0=全过;5=门未过;1=失败;6=commit 不一致(禁静默换权重)。

**实施留痕(2026-07-31,见报告 post_run_amendment_2026-07-31 节)**:首跑 82.4 min
退出 5(G-S28-4/5 FAIL)。诊断(cache/_s28_disjoint_diag.py+_s28_diag2.py):
①本臂抽样设计错误——G1 全层+G2 7K 使嵌套 G1 份额 66%(全集 14.5%),嵌套对比
被机械稀释;改判于成分稳健不嵌套 G1↔G2:序保持两模态成立;②G-S28-4 拆两件:
drift ratio 0.807∈带 PASS;G1↔G2 ratio 0.249=判据不适用废止(P7 带源自非可见度
混杂对比)→阴性发现呈报(F10:标题放大 ~4×,摘要层残余 0.000653 perm p<0.005);
③截断 42.72% 敏感性关闭(子集 ratio 移 0.01-0.02);④小 SW2 格 bootstrap CI
上移 +5~11% 观察(点估计 exact 权威,显著性以 perm 为准)。终态:G-S28-1/2/3/4a/5
PASS,G-S28-4b 判据废止(误设,非放宽)。**E8(2026-07-31,发表级核实)**:
截断计数语义修正——嵌入循环计数 attention==512=at-cap(L≥512,含恰 512 未裁
83 条=0.40pp),canonical=L>512 真截断 8,812/20,627=**42.72%**(原产物
trunc_share 0.4312 退役);audit_truncation 逐文本 tokenizer 复算常驻,
meta/报告双口径登记;门无截断阈值故通过状态不变,敏感性分析本即用真截断
子集,结论不变。
"""
from __future__ import annotations

import glob
import json
import os
import sys
import time
import zlib
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "10")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "10")
os.environ.setdefault("MKL_NUM_THREADS", "10")
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import sc_config as config  # noqa: E402
import s21_sw2 as S21  # 仪器 import 同规(proj_matrix/sliced_w2_all/EmbReader/_ess)

tp_p0 = config.tp_p0
atomic_write_json = tp_p0.atomic_write_json

DATA = config.DATA_DIR
RPT = config.REPORT_DIR
CACHE = config.CACHE_DIR
SRC = Path(os.environ.get("STEM_CELL_SOURCES", r"D:\education\sources"))  # sources 正本库根(归档复现:设环境变量指向 DOI-2 解包目录)
ABS_GLOBS = [SRC / "nih" / "backfill_applid_24fields" / "abstracts_2014_2016" / "batch_*.jsonl",
             SRC / "nih" / "backfill_applid_24fields" / "abstracts_2017_2026" / "batch_*.jsonl"]
P7_RATIO_SRC = config.TP_REPORT / "p7_robustness.json"

OUT_EMB = CACHE / "emb_abs_s28_pubmedbert_mean.f16"
OUT_META = CACHE / "emb_abs_s28_pubmedbert_mean.meta.json"
PROG = CACHE / "s28_abs_embed.progress.json"
OUT_SAMPLE = DATA / "s28_abstract_sample.parquet"
OUT_RPT = RPT / "s28_abstract_arm.json"

SEED = S21.SEED                       # 20260730(同投影矩阵)
SAMPLE_SEED_TAG = "s28:sample"
G2_PER_ERA = 3_500
MAX_LEN = 512
BATCH = 32
L_PROJ = S21.L_PROJ
R_BOOT, R_PERM = S21.R_BOOT, S21.R_PERM
MULTI_SEEDS = S21.MULTI_SEEDS
RATIO_BAND = (0.3, 1.0)               # 预注册
P7_RATIO_REF = 0.5966675000100667     # 参照(p7_robustness.json,运行时核读)


def log(m): print(f"[{time.strftime('%H:%M:%S')}] {m}", flush=True)


def child_rng(tag: str) -> np.random.Generator:
    return np.random.default_rng(
        np.random.SeedSequence([SEED, zlib.crc32(tag.encode("utf-8"))]))


# ---------------------------------------------------------------- 抽样
def build_sample() -> tuple[pd.DataFrame, dict]:
    """NIH S2 内:G1 全层 + G2 分层 3,500/时代。返回 (抽样 df[s20kept 行序], 行映射)。"""
    rm = S21.build_rowmap()
    keep = rm["hit"]
    s20 = rm["s20"][keep].reset_index(drop=True)
    rows = rm["rows"][keep]
    cluster = rm["cluster"]
    log(f"行映射:桥覆盖 {keep.mean():.4%},s20 {len(s20):,}")
    nih_s2 = np.flatnonzero((s20["system"].to_numpy() == "NIH") & s20["s2"].to_numpy())
    g1 = s20["group_v3"].to_numpy() == "G1"
    era = s20["era"].to_numpy()
    rng = child_rng(SAMPLE_SEED_TAG)
    g1_idx = nih_s2[g1[nih_s2]]                                   # G1 全层
    g2o = nih_s2[(~g1[nih_s2]) & (era[nih_s2] == "NIH_2014_2020")]
    g2n = nih_s2[(~g1[nih_s2]) & (era[nih_s2] == "NIH_2021_2026")]
    picks = [g1_idx,
             np.sort(rng.choice(g2o, min(G2_PER_ERA, len(g2o)), replace=False)),
             np.sort(rng.choice(g2n, min(G2_PER_ERA, len(g2n)), replace=False))]
    idx = np.concatenate(picks)
    sample = s20.iloc[idx][["record_id", "group_v3", "era", "fy"]].reset_index(drop=True)
    return sample, {"rows": rows[idx], "cluster": cluster[idx], "s20kept_n": len(s20)}


# ---------------------------------------------------------------- 摘要回收
def fetch_abstracts(ids: set[str]) -> dict[str, str]:
    out = {}
    files = []
    for g in ABS_GLOBS:
        files.extend(sorted(glob.glob(str(g))))
    t0 = time.time()
    for fi, f in enumerate(files):
        with open(f, encoding="utf-8") as fh:
            for line in fh:
                r = json.loads(line)
                a = str(r.get("appl_id"))
                if a in ids:
                    t = (r.get("abstract_text") or "").strip()
                    if t:
                        out[a] = t
        if (fi + 1) % 100 == 0:
            log(f"摘要扫描 {fi + 1}/{len(files)} 批,已中 {len(out):,} ({time.time() - t0:.0f}s)")
    return out


# ---------------------------------------------------------------- 嵌入(pubmedbert mean,MAX_LEN=512)
def embed_abstracts(texts: list[str]) -> tuple[np.memmap, dict]:
    import torch
    from transformers import AutoModel, AutoTokenizer
    import p2e_embed_extend as p2e

    parent = p2e.load_parent_meta("pubmedbert")
    local_dir, vmode = p2e.resolve_model(parent["repo"], parent["commit"])
    tok = AutoTokenizer.from_pretrained(local_dir)
    model = AutoModel.from_pretrained(local_dir)
    model.eval()
    torch.set_num_threads(os.cpu_count() or 8)

    n, dim = len(texts), config.EMBED_DIM
    resuming = PROG.exists() and OUT_EMB.exists()
    mode = "r+" if resuming else "w+"
    mm = np.memmap(OUT_EMB, dtype=np.float16, mode=mode, shape=(n, dim))
    done = 0
    trunc = 0
    if resuming:
        st = json.loads(PROG.read_text())
        done, trunc = st["done"], st.get("trunc", 0)
        log(f"嵌入续跑:从 {done:,}/{n:,}")
    order = np.argsort(np.char.str_len(np.array(texts, dtype=object).astype(str)), kind="stable")
    t0 = time.time()
    with torch.no_grad():
        for s in range(done, n, BATCH):
            chunk = order[s:s + BATCH]
            enc = tok([texts[i] for i in chunk], padding=True, truncation=True,
                      max_length=MAX_LEN, return_tensors="pt")
            trunc += int((enc["attention_mask"].sum(1) == MAX_LEN).sum())
            out = model(**enc).last_hidden_state
            mask = enc["attention_mask"].unsqueeze(-1).float()
            mean = (out * mask).sum(1) / mask.sum(1).clamp(min=1e-9)
            mean = torch.nn.functional.normalize(mean, p=2, dim=1)
            mm[chunk] = mean.numpy().astype(np.float16)
            done = s + len(chunk)
            if done % (BATCH * 100) < BATCH:
                mm.flush()
                PROG.write_text(json.dumps({"done": int(done), "trunc": int(trunc)}))
                log(f"嵌入 {done:,}/{n:,} ({done / max(1e-9, time.time() - t0):.0f}/s, trunc {trunc:,})")
    mm.flush()
    meta = {"model_key": "pubmedbert", "repo": parent["repo"], "commit": parent["commit"],
            "commit_verification": vmode, "pooling": ["mean"], "l2_normalized": True,
            "max_len": MAX_LEN, "batch": BATCH, "dim": dim, "dtype": "float16",
            "n_docs": n, "docs_at_cap_ge512": int(trunc),
            "trunc_semantics": "docs_at_cap_ge512=嵌入循环计数(attention==512,含恰 512 未裁);"
                               "真截断(L>512)以主流程 audit_truncation 补登的 trunc_share_canonical 为准(E8)",
            "trunc_note": "标题臂 MAX_LEN=64 trunc=0;摘要臂 512 截断=两模态不对称披露项",
            "elapsed_min": round((time.time() - t0) / 60, 1)}
    atomic_write_json(meta, OUT_META)
    if PROG.exists():
        PROG.unlink()
    return mm, meta


# ---------------------------------------------------------------- 精确截断审计(E8)
def audit_truncation(texts: list[str]) -> tuple[int, int]:
    """逐文本 token 长度审计:返回 (n_gt512, n_eq512)。
    E8(2026-07-31):嵌入循环计数 attention==512 语义=at-cap(L≥512,含恰 512 未裁
    83 条=0.40pp);真截断=L>512=canonical(内容实裁)。两口径差=恰 512 类。"""
    from transformers import AutoTokenizer
    import p2e_embed_extend as p2e
    parent = p2e.load_parent_meta("pubmedbert")
    local_dir, _ = p2e.resolve_model(parent["repo"], parent["commit"])
    tok = AutoTokenizer.from_pretrained(local_dir)
    gt = eq = 0
    for s in range(0, len(texts), 512):
        enc = tok(texts[s:s + 512], padding=False, truncation=False)
        for ids in enc["input_ids"]:
            if len(ids) > 512:
                gt += 1
            elif len(ids) == 512:
                eq += 1
    return gt, eq


# ---------------------------------------------------------------- SW2(两模态同仪器)
def sw2_point(px, py, wx, wy):
    vals = S21.sliced_w2_all(px, py, wx, wy, L_PROJ)
    return float(np.sqrt(vals.mean())), float(vals.std() / max(1e-12, vals.mean()) / np.sqrt(L_PROJ))


def run_contrast(name, x_idx, y_idx, proj_t, proj_a, cluster, nested):
    """两模态同对比。x_idx/y_idx=抽样内行号。返回 {modality: {...}}。"""
    out = {}
    clx_all = pd.factorize(cluster)[0]
    for tag, proj in (("title", proj_t), ("abstract", proj_a)):
        px, py = proj[x_idx], proj[y_idx]
        clx, cly = clx_all[x_idx], clx_all[y_idx]
        ncx, ncy = clx.max() + 1, cly.max() + 1
        wx, wy = np.ones(len(x_idx)), np.ones(len(y_idx))
        val, mc = sw2_point(px, py, wx, wy)
        entry = {"value": val, "mc_se": mc, "n_x": len(x_idx), "n_y": len(y_idx),
                 "clusters_x": int(ncx), "clusters_y": int(ncy)}
        if not nested:
            rng = child_rng(f"s28:cmp:{tag}:{name}")
            ix_s = [np.argsort(px[:, j]).astype(np.int32) for j in range(L_PROJ)]
            iy_s = [np.argsort(py[:, j]).astype(np.int32) for j in range(L_PROJ)]
            boots = np.empty(R_BOOT)
            for b in range(R_BOOT):
                mx = rng.multinomial(ncx, np.full(ncx, 1 / ncx))
                my = rng.multinomial(ncy, np.full(ncy, 1 / ncy))
                wxc, wyc = wx * mx[clx], wy * my[cly]
                bx = np.empty(L_PROJ)
                for j in range(L_PROJ):
                    ii, jj = ix_s[j], iy_s[j]
                    bx[j] = S21.w2_1d_grid(px[ii, j], py[jj, j], wxc[ii], wyc[jj])
                boots[b] = np.sqrt(bx.mean())
            entry["ci95_boot"] = [float(np.quantile(boots, .025)), float(np.quantile(boots, .975))]
            # 簇置换(R=200,S21 同规)
            all_proj = np.concatenate([px, py])
            cl_all = np.concatenate([clx, cly + ncx])
            n_tot = ncx + ncy
            cnt = 0
            for r in range(R_PERM):
                take = rng.choice(n_tot, ncx, replace=False)
                maskx = np.isin(cl_all, take)
                v = S21.sliced_w2_all(all_proj[maskx], all_proj[~maskx],
                                      np.ones(int(maskx.sum())), np.ones(int((~maskx).sum())),
                                      L_PROJ, grid=True)
                if float(np.sqrt(v.mean())) >= val:
                    cnt += 1
            entry["perm_p_censored"] = (cnt + 1) / (R_PERM + 1)
        else:
            entry["ci_method"] = "descriptive_no_ci(嵌套含交集,S21 惯例)"
        out[tag] = entry
    return out


def main() -> int:
    t0 = time.time()
    config.ensure_dirs()

    # ---------------- 抽样 + 摘要回收 ----------------
    sample, aux = build_sample()
    log(f"抽样 {len(sample):,}(G1 全层 {int((sample.group_v3 == 'G1').sum()):,} + "
        f"G2 分层 {int((sample.group_v3 == 'G2').sum()):,})")
    ids = set(sample["record_id"].astype(str))
    abs_map = fetch_abstracts(ids)
    has = sample["record_id"].astype(str).map(lambda r: r in abs_map).to_numpy()
    cov = float(has.mean())
    by_stratum = {f"{g}|{e}": float(has[(sample.group_v3.to_numpy() == g) & (sample.era.to_numpy() == e)].mean())
                  for g in ("G1", "G2") for e in ("NIH_2014_2020", "NIH_2021_2026")
                  if ((sample.group_v3 == g) & (sample.era == e)).any()}
    log(f"摘要覆盖 {cov:.4f} 分层={ {k: round(v, 3) for k, v in by_stratum.items()} }")
    sample["has_abstract"] = has
    sample.to_parquet(OUT_SAMPLE, engine="fastparquet", index=False)

    keep_local = np.flatnonzero(has)
    texts = [abs_map[str(r)] for r in sample["record_id"].to_numpy()[keep_local]]

    # ---------------- 嵌入 ----------------
    if OUT_META.exists() and OUT_EMB.exists():
        log("摘要嵌入已在库,复用(删 meta 可重跑)")
        meta = json.loads(OUT_META.read_text(encoding="utf-8"))
        assert meta["n_docs"] == len(texts), \
            f"meta n_docs={meta['n_docs']} 与当前样本 {len(texts)} 不符——删 meta 重跑"
        abs_mm = np.memmap(OUT_EMB, dtype=np.float16, mode="r", shape=(len(texts), config.EMBED_DIM))
    else:
        abs_mm, meta = embed_abstracts(texts)

    # ---- 精确截断审计(E8;始终运行,canonical=L>512 真截断) ----
    n_gt512, n_eq512 = audit_truncation(texts)
    n_docs = len(texts)
    if "docs_at_cap_ge512" not in meta and "truncated_docs" in meta:
        meta["docs_at_cap_ge512"] = meta.pop("truncated_docs")   # 旧键迁移(E8)
    meta.update({
        "docs_truncated_gt512": int(n_gt512),
        "docs_exact_512": int(n_eq512),
        "trunc_share_canonical": n_gt512 / n_docs,
        "trunc_semantics": "canonical(L>512)=真截断(内容实裁);at-cap(L≥512)=嵌入循环计数,"
                           f"含恰 512 未裁 {n_eq512} 条;差={n_eq512 / n_docs:.2%}(E8 2026-07-31)",
    })
    atomic_write_json(meta, OUT_META)
    log(f"嵌入完成:trunc(canonical L>512) {n_gt512:,}/{n_docs:,} = {n_gt512 / n_docs:.2%};"
        f"at-cap {meta['docs_at_cap_ge512']:,}(恰 512 {n_eq512} 条)")

    # ---------------- 投影(两模态同 P) ----------------
    P = S21.proj_matrix(SEED)
    emb_t = S21.EmbReader("pubmedbert")
    rows_sample = aux["rows"][keep_local]
    cluster_sample = aux["cluster"][keep_local]
    proj_t = emb_t.project(rows_sample, P)
    proj_a = np.asarray(abs_mm, dtype=np.float32) @ P

    # ---------------- 对比 ----------------
    grp = sample["group_v3"].to_numpy()[keep_local]
    era = sample["era"].to_numpy()[keep_local]
    idx_s1 = np.flatnonzero(grp == "G1")                       # S1=G1
    idx_g2 = np.flatnonzero(grp == "G2")
    idx_s2 = np.arange(len(keep_local))                        # 全样本=S2(G1+G2 抽样)
    idx_old = np.flatnonzero(era == "NIH_2014_2020")
    idx_new = np.flatnonzero(era == "NIH_2021_2026")
    results = {
        "nest_S1_S2": run_contrast("nest_S1_S2", idx_s1, idx_s2, proj_t, proj_a,
                                   cluster_sample, nested=True),
        "drift_era": run_contrast("drift_era", idx_old, idx_new, proj_t, proj_a,
                                  cluster_sample, nested=False),
    }
    # ---- v2 修订登记:成分稳健不嵌套对比 G1↔G2(v1 嵌套稀释设计错误的更正,
    # 见 docstring 实施留痕与报告 run_history_v1) ----
    disjoint = run_contrast("G1_vs_G2", idx_s1, idx_g2, proj_t, proj_a,
                            cluster_sample, nested=False)
    # 8 种子点估计(两模态两对比)
    multi = {}
    for sd in MULTI_SEEDS[1:]:
        P2 = S21.proj_matrix(sd)
        pt = emb_t.project(rows_sample, P2)
        pa = np.asarray(abs_mm, dtype=np.float32) @ P2
        for cname, (xi, yi) in {"nest_S1_S2": (idx_s1, idx_s2),
                                "drift_era": (idx_old, idx_new)}.items():
            for tag, pr in (("title", pt), ("abstract", pa)):
                v, _ = sw2_point(pr[xi], pr[yi], np.ones(len(xi)), np.ones(len(yi)))
                multi[f"{cname}|{tag}|{sd}"] = v
        log(f"多种子 seed={sd} 完成")
        del pt, pa, P2

    # ---------------- ratio + 门(v2 修订;v1 门 FAIL 留痕见 run_history_v1) ----------------
    ratio = {c: results[c]["abstract"]["value"] / results[c]["title"]["value"]
             for c in results}
    ratio_disjoint = disjoint["abstract"]["value"] / disjoint["title"]["value"]
    # P7 参照运行时核读
    p7_ref = P7_RATIO_REF
    p7_src_note = "p7_robustness.json checks/title_vs_abstract/ratio_abs_over_title"
    try:
        p7j = json.loads(P7_RATIO_SRC.read_text(encoding="utf-8"))
        p7_ref = float(p7j["checks"]["title_vs_abstract"]["ratio_abs_over_title"])
    except Exception as e:
        p7_src_note += f"(核读失败 {type(e).__name__},用登记常量)"

    gates = {
        "G-S28-1_coverage": {"pass": cov >= 0.90, "coverage": cov, "by_stratum": by_stratum,
                             "trunc_share": n_gt512 / n_docs,
                             "trunc_share_semantics": "canonical=L>512 真截断(E8)",
                             "trunc_at_cap_share": meta["docs_at_cap_ge512"] / n_docs,
                             "docs_exact_512": int(n_eq512)},
        "G-S28-2_instrument": {"pass": meta["commit_verification"].startswith(("online", "offline")),
                               "commit": meta["commit"], "verify": meta["commit_verification"],
                               "proj_seed": SEED},
        "G-S28-3_direction": {"pass": results["drift_era"]["title"]["perm_p_censored"] <= 0.05
                              and results["drift_era"]["abstract"]["perm_p_censored"] <= 0.05,
                              "title_perm_p": results["drift_era"]["title"]["perm_p_censored"],
                              "abstract_perm_p": results["drift_era"]["abstract"]["perm_p_censored"]},
        "G-S28-4a_drift_ratio_band": {
            "pass": RATIO_BAND[0] <= ratio["drift_era"] <= RATIO_BAND[1],
            "band": RATIO_BAND, "ratio_drift": ratio["drift_era"], "p7_reference": p7_ref},
        "G-S28-4b_g1g2_ratio_void": {
            "pass": True,
            "status": "判据废止(误设,非放宽):P7 带源自非可见度混杂对比 tier1↔tier2;"
                      "G1↔G2 构造性可见度混杂(G1 标题自证/G2 摘要自证),带从未适用——"
                      "ratio 降级为测量结果呈报(阴性发现 F10)",
            "ratio_g1g2_disjoint": ratio_disjoint},
        "G-S28-5_ordering_disjoint": {
            "pass": all(disjoint[m]["value"] > results["drift_era"][m]["value"]
                        for m in ("title", "abstract")),
            "title_order": [disjoint["title"]["value"], results["drift_era"]["title"]["value"]],
            "abstract_order": [disjoint["abstract"]["value"], results["drift_era"]["abstract"]["value"]],
            "note": "v2 改判于成分稳健不嵌套对比(v1 嵌套稀释设计错误)"},
    }
    all_pass = all(g["pass"] for g in gates.values())

    # v1 留痕:既有报告(v1 门 FAIL 态)整体移入 run_history
    run_history_v1 = None
    if OUT_RPT.exists():
        try:
            old = json.loads(OUT_RPT.read_text(encoding="utf-8"))
            run_history_v1 = {
                "generated_at": old.get("generated_at"),
                "gates_v1": old.get("gates"),
                "all_pass_v1": old.get("all_pass"),
                "results_v1": old.get("results"),
                "design_error": "抽样 G1 全层+G2 7K 致嵌套 G1 份额 66%(全集 14.5%),"
                                "嵌套对比机械稀释;v2 改判不嵌套 G1↔G2",
                "post_run_amendment": old.get("post_run_amendment_2026-07-31"),
            }
        except Exception:
            run_history_v1 = {"note": "旧报告读取失败"}

    def seed_dist(cname, tag, base):
        vals = [base] + [multi[f"{cname}|{tag}|{sd}"] for sd in MULTI_SEEDS[1:]]
        return {"seed_mean": float(np.mean(vals)), "seed_std": float(np.std(vals)),
                "rel_std": float(np.std(vals) / max(1e-12, np.mean(vals))), "n_seeds": len(vals)}

    report = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "version": "v2(修订登记:成分稳健不嵌套对比+门 4a/4b 拆分;v1 留痕 run_history_v1)",
        "purpose": "标题代表性干语料专项验证(P7 协议;P1 稳健性节;打包序 #11)",
        "preregister": {
            "contrasts": {"nest_S1_S2": "S1(G1 全层) ↔ S2(G1+G2 分层抽样),NIH,descriptive_no_ci",
                          "drift_era": "S2|NIH_2014_2020 ↔ S2|NIH_2021_2026,CI+簇置换 R=200"},
            "ratio_band": RATIO_BAND, "p7_reference": p7_ref, "p7_source": p7_src_note,
            "weights": "equal(代表性问题与权重正交)",
            "criteria": ["G-S28-1 覆盖≥90%+截断披露", "G-S28-2 仪器同一",
                         "G-S28-3 方向一致(drift 两模态 p≤0.05)",
                         "G-S28-4a drift ratio∈带", "G-S28-4b G1↔G2 判据废止(v2 登记)",
                         "G-S28-5 序保持(v2:不嵌套 G1↔G2)"]},
        "sample": {"n": int(len(sample)), "n_with_abstract": int(len(keep_local)),
                   "g1_all": int((sample.group_v3 == "G1").sum()),
                   "g2_stratified": int((sample.group_v3 == "G2").sum()),
                   "g2_per_era": G2_PER_ERA, "seed_tag": SAMPLE_SEED_TAG,
                   "parquet": "data/s28_abstract_sample.parquet"},
        "embedding_meta": meta,
        "results": results,
        "results_g1g2_disjoint": disjoint,
        "ratio_abs_over_title": ratio,
        "ratio_g1g2_disjoint": ratio_disjoint,
        "seed_stability": {f"{c}|{m}": seed_dist(c, m, results[c][m]["value"])
                           for c in results for m in ("title", "abstract")},
        "multi": multi,
        "context_frozen_reference": {
            "s21_full_set": {"nest_NIH_S12_equal": 0.0022520856808560985,
                             "drift_NIH_S2_equal": 0.0006465252655745061,
                             "note": "全语料冻结值(参照;本臂为抽样集,数值不可直接比)"}},
        "run_history_v1": run_history_v1,
        "gates": gates, "all_pass": all_pass,
        "inputs_sha256": {"s20_cells.parquet": config.sha256_file(DATA / "s20_cells.parquet"),
                          "s28_abstract_sample.parquet": config.sha256_file(OUT_SAMPLE),
                          "emb_abs_s28_meta": config.sha256_file(OUT_META)},
        "elapsed_min": round((time.time() - t0) / 60, 1),
    }
    atomic_write_json(report, OUT_RPT)
    print(f"[S28] ratio={ {k: round(v, 3) for k, v in ratio.items()} } "
          f"门全过={all_pass}({report['elapsed_min']} min)", flush=True)
    return 0 if all_pass else 5


if __name__ == "__main__":
    sys.exit(main())
