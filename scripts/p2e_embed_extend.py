# -*- coding: utf-8 -*-
"""
P2-E 嵌入增量(NIH 2014–2016 新唯一文本)【难度:低-中 | 外部依赖:E6 模型权重】
================================================================================

设计依据:STEM_CELL_FULLCHAIN_DESIGN_2026-07-22 §3.4 第 2 条——
「新增唯一标题(估 ~60–80K)三模型嵌入增量(pubmedbert/sapbert/scibert,
mean+[CLS] 双池化,**同权重 SHA**);CPU 实测吞吐下 ~2–3 h」。

内容
----
1. 差集计算:新行(语料 v4 行 [n3, N))的归一化唯一文本,减去 v3 已嵌
   唯一文本空间(母管道 P2 判键 = norm_text,**无体系前缀**——跨体系
   同文本只嵌一次,与母管道完全同构),得 delta(预期 60–80K)。
2. 三模型增量嵌入:与母管道 P2 同仪器同参数(BATCH=128, MAX_LEN=64,
   动态 padding,长度排序组批,mean+CLS 同前向,L2 归一化,float16);
   **commit 锁定为母管道 emb meta 登记值**——在线可达时校验 model_info
   .sha 一致(不一致即失败,不静默换权重);离线路径用本地快照固定
   revision,校验模式入 meta。
3. **行级混合装配**:emb_ext_{model}_{mean|cls}.f16 形状 (n_new, 768),
   行 i ↔ 语料 v4 行 n3+i——新行文本若 ∈ v3 唯一文本空间,向量直接取
   自母管道 memmap 首现行(同文本向量逐位一致,跨新旧行同一性保全);
   否则取本步 delta 嵌入。每行来源计数入 meta。
4. 断点续跑:partial memmap + progress json(母管道 P2 同法)。

产物
----
- cache/emb_ext_{model}_{mean|cls}.f16   (n_new × 768,float16 memmap)
- cache/emb_ext_{model}.meta.json        (commit/父 meta SHA/布局/行来源)
- output/reports/p2e_report.json

退出码:0=成功;4=外部资源(HF)失败(可续跑);1=其他失败;6=commit 不一致(停)。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

# huggingface.co 本机不可达(母管道 2026-07-20 实测);huggingface_hub 1.x
# 端点在包导入时按 HF_ENDPOINT 固化——必须在任何 HF 库导入之前设置
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import sc_config as config  # noqa: E402

tp_p0 = config.tp_p0
norm_text = tp_p0.norm_text
atomic_write_json = tp_p0.atomic_write_json

CORPUS_V4 = config.DATA_DIR / "title_corpus_v4.parquet"
EMB_DIR   = config.CACHE_DIR
REPORT_PATH = config.REPORT_DIR / "p2e_report.json"

V3_CORPUS = config.READONLY_INPUTS["tp_title_corpus"]

BATCH   = 128
MAX_LEN = 64


def _l2norm(x: np.ndarray) -> np.ndarray:
    n = np.linalg.norm(x, axis=1, keepdims=True)
    return x / np.maximum(n, 1e-12)


def load_parent_meta(model_key: str) -> dict:
    p = config.READONLY_INPUTS[f"tp_emb_meta_{model_key}"]
    return json.loads(p.read_text(encoding="utf-8"))


def resolve_model(repo: str, pinned_commit: str) -> tuple[str, str]:
    """返回 (local_dir, verification_mode)。在线校验 commit 一致;
    不一致→退出码 6(不静默换权重);离线→本地快照固定 revision。"""
    from huggingface_hub import HfApi, snapshot_download
    ep = os.environ.get("HF_ENDPOINT", "https://huggingface.co")
    try:
        sha = HfApi(endpoint=ep).model_info(repo).sha
        if sha != pinned_commit:
            raise RuntimeError(
                f"commit 不一致:在线 {sha} vs 母管道登记 {pinned_commit}——"
                "权重已更新,禁止静默换版(退出码 6;须 P8 修订登记后重基线)")
        mode = "online_sha_match"
    except RuntimeError:
        raise
    except Exception as e:  # 网络不可达:离线路径
        print(f"[P2-E] 在线校验不可用({type(e).__name__}),转离线固定 revision", flush=True)
        mode = f"offline_pinned_revision({type(e).__name__})"
    local_dir = snapshot_download(repo, revision=pinned_commit)
    return str(local_dir), mode


def embed_delta(model_key: str, delta_texts: np.ndarray,
                new_tkeys: np.ndarray, v3_first_row: dict,
                v3_mm: dict, n_new: int) -> dict:
    """单模型全流程:delta 嵌入(断点)→ 行级混合装配 emb_ext。"""
    import torch
    from transformers import AutoModel, AutoTokenizer

    parent = load_parent_meta(model_key)
    repo, commit = parent["repo"], parent["commit"]
    meta_path = EMB_DIR / f"emb_ext_{model_key}.meta.json"
    prog_path = EMB_DIR / f"emb_ext_{model_key}.progress.json"
    part_mean = EMB_DIR / f"emb_ext_{model_key}_mean.partial.f16"
    part_cls  = EMB_DIR / f"emb_ext_{model_key}_cls.partial.f16"
    if meta_path.exists():
        print(f"[{model_key}] meta 已存在,跳过(删除可重跑)", flush=True)
        m = json.loads(meta_path.read_text(encoding="utf-8"))
        m["_skipped_noop"] = True  # 内存标记(不入盘):main 据此识别 no-op 重跑
        return m

    local_dir, vmode = resolve_model(repo, commit)
    tok = AutoTokenizer.from_pretrained(local_dir)
    model = AutoModel.from_pretrained(local_dir)
    model.eval()
    torch.set_num_threads(os.cpu_count() or 8)

    n_delta, dim = len(delta_texts), config.EMBED_DIM
    order = np.argsort(np.char.str_len(delta_texts.astype(str)), kind="stable")
    resuming = prog_path.exists() and part_mean.exists() and part_cls.exists()
    mode = "r+" if resuming else "w+"
    mm_mean = np.memmap(part_mean, dtype=np.float16, mode=mode, shape=(n_delta, dim))
    mm_cls  = np.memmap(part_cls,  dtype=np.float16, mode=mode, shape=(n_delta, dim))
    done = 0
    if resuming:
        done = json.loads(prog_path.read_text())["done"]
        print(f"[{model_key}] 续跑:从 {done:,}/{n_delta:,}", flush=True)

    t0 = time.time()
    trunc = 0
    with torch.no_grad():
        for s in range(done, n_delta, BATCH):
            chunk_idx = order[s:s + BATCH]
            texts = [str(t) for t in delta_texts[chunk_idx]]
            enc = tok(texts, padding=True, truncation=True, max_length=MAX_LEN,
                      return_tensors="pt")
            trunc += int((enc["attention_mask"].sum(1) == MAX_LEN).sum())
            out = model(**enc).last_hidden_state
            mask = enc["attention_mask"].unsqueeze(-1).float()
            mean = (out * mask).sum(1) / mask.sum(1).clamp(min=1e-9)
            cls = out[:, 0]
            mm_mean[chunk_idx] = _l2norm(mean.numpy()).astype(np.float16)
            mm_cls[chunk_idx]  = _l2norm(cls.numpy()).astype(np.float16)
            done = s + len(chunk_idx)
            if done % (BATCH * 50) < BATCH:
                mm_mean.flush(); mm_cls.flush()
                prog_path.write_text(json.dumps({"done": int(done)}))
                rate = done / max(1e-9, time.time() - t0)
                print(f"[{model_key}] {done:,}/{n_delta:,} ({rate:.0f}/s)", flush=True)
    mm_mean.flush(); mm_cls.flush()
    elapsed = time.time() - t0

    # ---- 行级混合装配:∈ v3 → 母管道 memmap 首现行;否则 delta 嵌入
    delta_idx = {t: i for i, t in enumerate(delta_texts)}
    src_v3_row = np.full(n_new, -1, dtype=np.int64)
    src_delta_row = np.full(n_new, -1, dtype=np.int64)
    for i, tk in enumerate(new_tkeys):
        j = v3_first_row.get(tk, -1)
        if j >= 0:
            src_v3_row[i] = j
        else:
            src_delta_row[i] = delta_idx[tk]
    n_inherit = int((src_v3_row >= 0).sum())
    n_fresh = int((src_delta_row >= 0).sum())
    assert n_inherit + n_fresh == n_new

    files = {}
    for tag, part_mm, v3 in (("mean", mm_mean, v3_mm["mean"]),
                             ("cls", mm_cls, v3_mm["cls"])):
        final = EMB_DIR / f"emb_ext_{model_key}_{tag}.f16"
        fm = np.memmap(final, dtype=np.float16, mode="w+", shape=(n_new, dim))
        inh = src_v3_row >= 0
        if inh.any():
            # 按 v3 行号排序分块读,防随机访问抖动
            order_inh = np.argsort(src_v3_row[inh], kind="stable")
            rows_inh = np.flatnonzero(inh)[order_inh]
            for s in range(0, len(rows_inh), 100_000):
                blk = rows_inh[s:s + 100_000]
                fm[blk] = v3[src_v3_row[blk]]
        fresh = src_delta_row >= 0
        if fresh.any():
            rows_fresh = np.flatnonzero(fresh)
            for s in range(0, len(rows_fresh), 100_000):
                blk = rows_fresh[s:s + 100_000]
                fm[blk] = part_mm[src_delta_row[blk]]
        fm.flush()
        sha = config.sha256_file(final)
        files[tag] = {"path": final.name, "sha256": sha,
                      "bytes": final.stat().st_size}
        del fm
    # Windows:全部映射句柄释放后才能删 partial(母管道实测教训)
    del mm_mean, mm_cls, part_mm
    for p in (part_mean, part_cls, prog_path):
        if p.exists():
            p.unlink()

    meta = {
        "model_key": model_key, "repo": repo, "commit": commit,
        "commit_verification": vmode,
        "parent_meta": {"path": str(config.READONLY_INPUTS[f"tp_emb_meta_{model_key}"]),
                        "sha256": config.sha256_file(
                            config.READONLY_INPUTS[f"tp_emb_meta_{model_key}"])},
        "hf_endpoint": os.environ.get("HF_ENDPOINT"),
        "pooling": ["mean", "cls"], "l2_normalized": True,
        "dim": dim, "dtype": "float16", "max_len": MAX_LEN,
        "n_new_docs": int(n_new),
        "n_delta_texts": int(n_delta),
        "rows_inherited_from_v3": n_inherit,
        "rows_embedded_fresh": n_fresh,
        "truncated_texts": int(trunc),
        "elapsed_min": round(elapsed / 60, 1),
        "texts_per_s": round(n_delta / max(1e-9, elapsed), 1),
        "layout": ("虚拟拼接:语料 v4 行 [0, n3) 用母管道 emb_{model}_{tag}.f16,"
                   "行 [n3, n3+n_new) 用本文件;n3 见 p2e_report.json。"
                   "行级来源:文本 ∈ v3 唯一文本空间者向量取母管道首现行"
                   "(同文本逐位一致),否则本步 delta 嵌入"),
        "files": files,
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    atomic_write_json(meta, meta_path)
    print(f"[{model_key}] 完成 {elapsed/60:.1f} min"
          f"(继承 {n_inherit:,} / 新嵌 {n_fresh:,})", flush=True)
    return meta


def _merge_old_models(report_path, metas: dict) -> dict:
    """--only 部分重跑保护:既有报告中的旧模型 meta 并入(不覆盖新值),
    防单模型报告覆盖三模型完整版。纯函数,可独立单测。"""
    report_path = Path(report_path)
    if not report_path.exists():
        return metas
    try:
        old = json.loads(report_path.read_text(encoding="utf-8"))
    except Exception as e:
        print(f"[P2-E][warn] 既有报告不可解析,整体重写:{e}", flush=True)
        return metas
    for k, m in old.get("models", {}).items():
        metas.setdefault(k, m)
    return metas


def main() -> int:
    ap = argparse.ArgumentParser(description="P2-E 嵌入增量")
    ap.add_argument("--only", type=str, default="",
                    help="只跑指定模型,逗号分隔(pubmedbert,sapbert,scibert)")
    args = ap.parse_args()
    config.ensure_dirs()
    if not CORPUS_V4.exists():
        print("[P2-E][FATAL] 缺 P1-E 产物 title_corpus_v4.parquet", file=sys.stderr)
        return 1
    try:
        import torch  # noqa: F401
        import transformers  # noqa: F401
    except ImportError as e:
        print(f"[P2-E][FATAL] 依赖缺失:{e}", file=sys.stderr)
        return 4

    t0 = time.time()
    corpus = pd.read_parquet(CORPUS_V4, engine="fastparquet")
    c3 = pd.read_parquet(V3_CORPUS, engine="fastparquet")
    n3, n_total = len(c3), len(corpus)
    n_new = n_total - n3
    print(f"[P2-E] 语料 v4 {n_total:,} 行(v3 {n3:,} + 新 {n_new:,})", flush=True)

    # 判键与母管道 P2 同构:norm_text,无体系前缀
    tkey_v3 = c3["title_text"].fillna("").map(norm_text).to_numpy()
    v3_first_row: dict[str, int] = {}
    for i, tk in enumerate(tkey_v3):
        if tk not in v3_first_row:
            v3_first_row[tk] = i
    new_tkeys = corpus["title_text"].fillna("").map(norm_text).to_numpy()[n3:]
    delta_texts = np.array(sorted(set(new_tkeys) - set(v3_first_row)))
    print(f"[P2-E] 新唯一文本 {len(set(new_tkeys)):,},"
          f"其中 v3 未见(delta){len(delta_texts):,}", flush=True)

    wanted = [k for k in config.EMBEDDING_MODELS
              if not args.only or k in args.only.split(",")]
    metas = {}
    try:
        for k in wanted:
            v3_mm = {tag: np.memmap(config.READONLY_INPUTS[f"tp_emb_{k}_{tag}"],
                                    dtype=np.float16, mode="r",
                                    shape=(n3, config.EMBED_DIM))
                     for tag in ("mean", "cls")}
            metas[k] = embed_delta(k, delta_texts, new_tkeys, v3_first_row,
                                   v3_mm, n_new)
            del v3_mm
    except RuntimeError as e:
        if "commit 不一致" in str(e):
            print(f"[P2-E][FATAL] {e}", file=sys.stderr)
            return 6
        print(f"[P2-E][FATAL] {e}(已嵌部分可续跑)", file=sys.stderr)
        return 4
    except Exception as e:
        print(f"[P2-E][FATAL] {type(e).__name__}: {e}(已嵌部分可续跑)",
              file=sys.stderr)
        return 4

    # 2026-07-30 修复(审计自查披露):no-op 重跑曾把真实运行报告(16.7 min)
    # 覆写为 0.3 min——skip 标记在此剥离;全部 skip 时保留既有报告不重写;
    # --only 部分重跑时与既有报告 models 合并。
    skipped = {k: bool(m.pop("_skipped_noop", False)) for k, m in metas.items()}
    if metas and all(skipped.values()) and REPORT_PATH.exists():
        print(f"[P2-E] 所求模型 meta 均在库(no-op 重跑),"
              f"保留既有报告不重写:{REPORT_PATH}", flush=True)
        return 0
    metas = _merge_old_models(REPORT_PATH, metas)

    report = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "elapsed_min": round((time.time() - t0) / 60, 1),
        "design_ref": "STEM_CELL_FULLCHAIN_DESIGN_2026-07-22 §3.4 (P2-E)",
        "corpus_v4_sha256": config.sha256_file(CORPUS_V4),
        "n3_v3_rows": n3, "n_new_docs": n_new,
        "new_unique_texts": int(len(set(new_tkeys))),
        "delta_texts": int(len(delta_texts)),
        "models": metas,
        "notes": [
            "判键 norm_text 无体系前缀,与母管道 P2 完全同构",
            "commit 锁定母管道 emb meta 登记值;在线校验不一致即退出码 6(不静默换权重)",
            "行级来源:文本 ∈ v3 者向量取母管道首现行(逐位一致),否则 delta 嵌入",
            "no-op 重跑(全部模型 meta 在库)不重写本报告(2026-07-30 修复,防覆写信息丢失)",
        ],
    }
    atomic_write_json(report, REPORT_PATH)
    print(f"[P2-E] 全部完成,{report['elapsed_min']} min", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
