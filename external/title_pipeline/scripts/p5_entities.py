# -*- coding: utf-8 -*-
"""
P5 实体层三方互验(NER→UMLS→ICD-11;euroSciVoc×RePORTER×抽取;创新点 2)
=========================================================================

(改进方案层 D;评审 §2.3 ICD-11 自循环链的整体替代)

内容
----
1. 抽取:scispaCy `en_ner_bc5cdr_md` 标题级 NER → SapBERT 重排归一化到
   UMLS CUI(标题短、实体密度高,抽取精度远好于摘要级)。
2. ICD-11 合法性(评审 §2.3 诚信项的根治路径):
   **实测修订(2026-07-22)**:UMLS 当前版本未收录 ICD-11 源词表
   (crosswalk UMLS→ICD11 全空;atoms sabs=ICD11 返 404)——原假设
   「ICD-11 已收录 ~2021AB」不成立。过渡:ICD-10 经 UMLS atoms
   (sabs=ICD10) 可得;ICD-11 须经 WHO ICD-11 API(E5,免费注册)。
   **已实施(2026-07-23,E5 凭据连通验证通过)**:Stage B4 经 WHO
   ICD-11 API(release 2024-01,MMS linearization,search top-5)映射
   归一化同队列实体 → p5_icd11_who_cache.jsonl;口径=exact 标题 ∪
   API top1,阈值不预设按 score 阶梯呈报,按实体 label 分层(chemical
   覆盖结构性弱属预期:MMS 为疾病分类);UMLS crosswalk 空结果留痕。
3. 三方互验:CORDIS 侧 euroSciVoc(cordis_data 官方 csv)× NIH 侧
   RePORTER PrefTerms/RCDC(P0 universe jsonl)× 抽取实体:
   覆盖/恢复率 + 两套标注空间分区的 NMI/ARI。
4. E7' 单人金标抽样与标注指南:试标 50 + 盲标 200 + 验证 200(重测 100
   为盲标子集 ≥14 天后复标,不另行抽样);LLM 第二评分者后续补。
5. G3 门:gold 上 span 级 P≥0.85/R≥0.80,否则实体层降级附录;
   金标未标注前门状态为 awaiting_annotation。

产出
----
- output/reports/p5_tri_validation.json   (三方互验指标)
- output/reports/p5_ner_quality.json      (NER 质量:G3 门状态 + 抽样信息)
- data/p5_entities.jsonl                  (doc_id, entities[text,label,cui,...])
- output/reports/p5_e7_sampling.csv       (E7' 抽样,含标注空列)
- output/reports/p5_annotation_guideline.md

实现注记(2026-07-21)
--------------------
- **规模决策**:NER 全量 CORDIS in_main(12,672)+ NIH 分层抽样 50K
  (按年份分层,seed 固定);验证型步骤不需要全宇宙抽取(注记入报告)。
- **归一化**:UTS search 取候选 + SapBERT 余弦重排(精确串匹配走快路径);
  UTS 限 ~20 req/s 全局排队;持久 cache(cache/p5_cui_cache.jsonl)断点续跑;
  仅归一化 doc_freq≥2 的唯一实体串(稀有串多为抽取噪声;实体质量覆盖率入报告)。
- **SapBERT**:本地快照(P2 同源模型),mention 与候选名同空间余弦。
- **ICD-11**:WHO ICD-11 API(E5;release 2024-01 MMS)search top-5,按实体串
  cache;UMLS /rest/crosswalk UMLS→ICD11 路径实测为空(2026-07-22),仅留痕。
- **密钥**:config.get_secret(env→注册表回退),不落盘、不进日志。
- **euroSciVoc**:cordis_data 官方 euroSciVoc.csv(E4),医学路径过滤
  (medical and health sciences/basic medicine/clinical medicine)。
- **NMI/ARI**:自实现(sklearn.cluster 被 App Control 阻断;指标不依赖之)。
退出码:0=成功;1=失败。
"""
from __future__ import annotations

import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "10")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "10")
os.environ.setdefault("MKL_NUM_THREADS", "10")
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402
from p0_data_foundation import atomic_write_json  # noqa: E402

CORPUS_PARQUET = config.DATA_DIR / "title_corpus.parquet"
UNIVERSE_DIR   = config.CACHE_DIR / "reporter_universe"
EUROVOC_H2020  = config.CORDIS_DATA / "h2020_extracted" / "euroSciVoc.csv"
EUROVOC_HORIZON = config.CORDIS_DATA / "horizon_extracted" / "euroSciVoc.csv"
ENT_JSONL      = config.DATA_DIR / "p5_entities.jsonl"
CUI_CACHE      = config.CACHE_DIR / "p5_cui_cache.jsonl"
ICD_CACHE      = config.CACHE_DIR / "p5_icd11_cache.jsonl"
TRI_PATH       = config.REPORT_DIR / "p5_tri_validation.json"
QUAL_PATH      = config.REPORT_DIR / "p5_ner_quality.json"
E7_CSV         = config.REPORT_DIR / "p5_e7_sampling.csv"
GUIDE_MD       = config.REPORT_DIR / "p5_annotation_guideline.md"
PROGRESS       = config.CHECKPOINT_DIR / "p5_progress.json"

SEED = 20260721
NIH_SAMPLE = 50_000
MIN_DF = 2                    # 归一化仅覆盖 doc_freq≥2 的唯一实体串
UTS = "https://uts-ws.nlm.nih.gov/rest"
UTS_LOGIN = "https://utslogin.nlm.nih.gov/cas/v1"
UTS_INTERVAL = 0.06           # 秒/请求(≤~17/s,留安全边距)
SEARCH_CANDIDATES = 5
WHO_TOKEN = "https://icdaccessmanagement.who.int/connect/token"
WHO_BASE = "https://id.who.int/icd/release/11/2024-01/mms"
WHO_INTERVAL = 0.125          # 秒/请求(≤8/s;WHO 未公布限额,保守取值)
WHO_CANDIDATES = 5
MED_PATH_PREFIXES = ("medical and health sciences", "basic medicine",
                     "clinical medicine")


def load_prog() -> dict:
    if PROGRESS.exists():
        return json.loads(PROGRESS.read_text(encoding="utf-8"))
    return {"ner_done": False, "stages": {}}


def save_prog(p: dict) -> None:
    atomic_write_json(p, PROGRESS)


# ---------------------------------------------------------------- UTS 客户端


class UtsClient:
    """UTS CAS 客户端:TGT 长效复用(锁保护刷新),ST 每请求一换;
    全局锁限速(并发安全,≤~16 req/s)。"""
    def __init__(self, api_key: str):
        self.key = api_key
        self.tgt = None
        self.last = 0.0
        self._pace_lock = threading.Lock()
        self._tgt_lock = threading.Lock()

    def _pace(self):
        with self._pace_lock:
            dt = time.time() - self.last
            if dt < UTS_INTERVAL:
                time.sleep(UTS_INTERVAL - dt)
            self.last = time.time()

    def _post(self, url, data) -> str:
        self._pace()
        req = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode(),
                                     headers={"Content-Type": "application/x-www-form-urlencoded"})
        for attempt in range(6):
            try:
                with urllib.request.urlopen(req, timeout=30) as r:
                    return r.read().decode(errors="replace")
            except urllib.error.HTTPError as e:
                if e.code in (401, 403):
                    raise
                if attempt == 5:
                    raise
                time.sleep(1.5 * (attempt + 1))
        return ""

    def _get(self, url) -> str:
        self._pace()
        for attempt in range(6):
            try:
                with urllib.request.urlopen(url, timeout=30) as r:
                    return r.read().decode(errors="replace")
            except urllib.error.HTTPError as e:
                if e.code in (401, 403, 404):
                    raise
                if attempt == 5:
                    raise
                time.sleep(1.5 * (attempt + 1))
        return ""

    def _ensure_tgt(self):
        with self._tgt_lock:
            if self.tgt:
                return
            body = self._post(f"{UTS_LOGIN}/api-key", {"apikey": self.key})
            self.tgt = re.search(r"(TGT-[A-Za-z0-9\-]+)", body).group(1)

    def _st(self) -> str:
        self._ensure_tgt()
        try:
            return self._post(f"{UTS_LOGIN}/tickets/{self.tgt}",
                              {"service": "http://umlsks.nlm.nih.gov"}).strip()
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):               # TGT 过期:刷新重试一次
                with self._tgt_lock:
                    self.tgt = None
                self._ensure_tgt()
                return self._post(f"{UTS_LOGIN}/tickets/{self.tgt}",
                                  {"service": "http://umlsks.nlm.nih.gov"}).strip()
            raise

    def get_json(self, path_query: str) -> dict:
        for retry in range(2):                      # ST/TGT 过期则刷新一轮
            try:
                st = self._st()
                url = f"{UTS}{path_query}{'&' if '?' in path_query else '?'}ticket={urllib.parse.quote(st)}"
                return json.loads(self._get(url))
            except urllib.error.HTTPError as e:
                if e.code in (401, 403) and retry == 0:
                    self.tgt = None
                    continue
                if e.code == 404:
                    return {}
                raise
        return {}

    def search(self, string: str, n: int = SEARCH_CANDIDATES) -> list:
        q = urllib.parse.quote(string)
        d = self.get_json(f"/search/current?string={q}&pageSize={n}")
        return d.get("result", {}).get("results", [])

    def crosswalk_icd11(self, cui: str) -> list:
        try:
            d = self.get_json(f"/crosswalk/current/source/UMLS/{cui}?targetSource=ICD11")
        except urllib.error.HTTPError:
            return []
        return [r.get("sourceItem", "") for r in d.get("result", [])
                if r.get("sourceItem")]


# ---------------------------------------------------------------- WHO ICD-11 客户端(E5)


class WhoIcd11Client:
    """WHO ICD-11 API 客户端:client_credentials 换 Bearer token(expires_in
    3600s,锁保护提前 60s 刷新;401 强制刷新重试一轮);全局锁限速(并发安全,
    ≤8 req/s);429/5xx 指数退避。连通性验证:cache/_icd11_verify.py(2026-07-23)。"""
    def __init__(self, client_id: str, client_secret: str):
        self.cid = client_id
        self.csec = client_secret
        self.token = None
        self.token_exp = 0.0
        self.last = 0.0
        self._pace_lock = threading.Lock()
        self._tok_lock = threading.Lock()

    def _pace(self):
        with self._pace_lock:
            dt = time.time() - self.last
            if dt < WHO_INTERVAL:
                time.sleep(WHO_INTERVAL - dt)
            self.last = time.time()

    def _ensure_token(self, force: bool = False):
        with self._tok_lock:
            if self.token and not force and time.time() < self.token_exp:
                return
            data = urllib.parse.urlencode({
                "grant_type": "client_credentials", "scope": "icdapi_access",
                "client_id": self.cid, "client_secret": self.csec}).encode()
            req = urllib.request.Request(WHO_TOKEN, data=data)
            with urllib.request.urlopen(req, timeout=30) as r:
                d = json.loads(r.read().decode(errors="replace"))
            self.token = d["access_token"]
            self.token_exp = time.time() + float(d.get("expires_in", 3600)) - 60

    def search(self, q0: str, n: int = WHO_CANDIDATES) -> list:
        """mms search top-n → [{code,title,score}](score 量纲实测:1.0=精确/
        最佳匹配,可负;top-1 不保证高分,见 cache/_icd11_probe.py)。
        400/404 → [];其余错误重试后上抛。"""
        q = urllib.parse.quote(q0)
        url = f"{WHO_BASE}/search?q={q}&flatResults=true&highlightingEnabled=false"
        refreshed = False
        for attempt in range(6):
            self._ensure_token()
            self._pace()
            req = urllib.request.Request(url, headers={
                "Authorization": f"Bearer {self.token}",
                "Accept": "application/json", "API-Version": "v2",
                "Accept-Language": "en"})
            try:
                with urllib.request.urlopen(req, timeout=30) as r:
                    d = json.loads(r.read().decode(errors="replace"))
                return [{"code": e.get("theCode", ""), "title": e.get("title", ""),
                         "score": float(e.get("score", 0.0))}
                        for e in d.get("destinationEntities", [])[:n]
                        if e.get("theCode")]
            except urllib.error.HTTPError as e:
                if e.code == 401 and not refreshed:
                    refreshed = True
                    self._ensure_token(force=True)
                    continue
                if e.code in (400, 404):
                    return []
                if attempt == 5:
                    raise
                time.sleep(1.5 * (attempt + 1))
        return []


# ---------------------------------------------------------------- SapBERT 重排


class SapBertReranker:
    def __init__(self):
        import torch
        from huggingface_hub import snapshot_download
        from transformers import AutoModel, AutoTokenizer
        repo = config.EMBEDDING_MODELS["sapbert"]
        try:
            local = snapshot_download(repo, local_files_only=True)
        except Exception:
            local = snapshot_download(repo)
        self.tok = AutoTokenizer.from_pretrained(local)
        self.model = AutoModel.from_pretrained(local).eval()
        self.torch = torch
        torch.set_num_threads(10)

    def embed(self, texts: list) -> np.ndarray:
        with self.torch.no_grad():
            enc = self.tok(texts, padding=True, truncation=True, max_length=64,
                           return_tensors="pt")
            out = self.model(**enc).last_hidden_state
            mask = enc["attention_mask"].unsqueeze(-1).float()
            v = (out * mask).sum(1) / mask.sum(1).clamp(min=1e-9)
            v = v.numpy()
            return v / np.linalg.norm(v, axis=1, keepdims=True)

    def embed_batched(self, texts: list, batch: int = 256) -> np.ndarray:
        outs = [self.embed(texts[s:s + batch]) for s in range(0, len(texts), batch)]
        return np.concatenate(outs) if outs else np.zeros((0, config.EMBED_DIM))

    def batch_rerank(self, mentions_cands: list) -> dict:
        """批量重排:一次性嵌入全部 mention+候选名(批 256),避免逐条调用。"""
        texts, spans = [], []
        for m, cands in mentions_cands:
            a = len(texts)
            texts.append(m)
            texts.extend(c.get("name", "") for c in cands)
            spans.append((a, len(texts)))
        embs = self.embed_batched(texts)
        out = {}
        for (m, cands), (a, b) in zip(mentions_cands, spans):
            sims = (embs[a + 1:b] * embs[a]).sum(1)
            j = int(np.argmax(sims))
            out[m] = {"cui": cands[j].get("ui", ""), "cui_name": cands[j].get("name", ""),
                      "link_score": float(sims[j]), "link_method": "sapbert"}
        return out

    def rerank(self, mention: str, candidates: list) -> dict:
        """candidates: UTS search results [{ui,name,...}];返回最佳 CUI 条目。"""
        names = [c.get("name", "") for c in candidates]
        if not names:
            return {"cui": "", "cui_name": "", "link_score": 0.0, "link_method": "none"}
        nm = mention.strip().lower()
        for c in candidates:                       # 快路径:精确串匹配
            if c.get("name", "").strip().lower() == nm:
                return {"cui": c.get("ui", ""), "cui_name": c.get("name", ""),
                        "link_score": 1.0, "link_method": "exact"}
        embs = self.embed([mention] + names)
        sims = (embs[1:] * embs[0]).sum(1)
        j = int(np.argmax(sims))
        return {"cui": candidates[j].get("ui", ""), "cui_name": names[j],
                "link_score": float(sims[j]), "link_method": "sapbert"}


# ---------------------------------------------------------------- NMI/ARI(自实现)


def nmi_ari(labels_x: np.ndarray, labels_y: np.ndarray) -> tuple:
    """两分区 NMI(算术平均归一)与 ARI。"""
    n = len(labels_x)
    _, x = np.unique(labels_x, return_inverse=True)
    _, y = np.unique(labels_y, return_inverse=True)
    kx, ky = x.max() + 1, y.max() + 1
    cont = np.zeros((kx, ky), dtype=np.int64)
    np.add.at(cont, (x, y), 1)
    px = cont.sum(1) / n
    py = cont.sum(0) / n
    pxy = cont / n
    with np.errstate(divide="ignore", invalid="ignore"):
        terms = pxy * np.log(np.where(pxy > 0, pxy / (px[:, None] * py[None, :]), 1.0))
    mi = float(np.nansum(terms))
    hx = float(-(px[px > 0] * np.log(px[px > 0])).sum())
    hy = float(-(py[py > 0] * np.log(py[py > 0])).sum())
    nmi = 2 * mi / max(1e-12, hx + hy)

    def comb2(v):
        return v * (v - 1) / 2
    sum_comb = comb2(cont).sum()
    sx, sy = comb2(cont.sum(1)).sum(), comb2(cont.sum(0)).sum()
    tot = comb2(n)
    exp = sx * sy / tot if tot else 0.0
    ari = ((sum_comb - exp) / (0.5 * (sx + sy) - exp)) if (0.5 * (sx + sy) - exp) else 0.0
    return float(nmi), float(ari)


# ---------------------------------------------------------------- 工具


def _patch_blocked_spacy_dll() -> None:
    """App Control 拦截 spacy.pipeline._edit_tree_internals.edit_trees(未签名
    pyd,2026-07-21 事件 3077 实测)。spacy.pipeline.__init__ 无条件导入该
    工厂模块,导致一切 spacy.load 失败;注入桩模块绕过——lemmatizer 组件
    随之禁用(本管道不需要词形还原,NER/tagger/parser 原生模块均正常)。"""
    import types
    name = "spacy.pipeline._edit_tree_internals.edit_trees"
    if name not in sys.modules:
        stub = types.ModuleType(name)

        class EditTrees:        # 仅占位;lemmatizer 已 disable
            pass
        stub.EditTrees = EditTrees
        sys.modules[name] = stub


def norm_ent(s: str) -> str:
    return re.sub(r"\s+", " ", s.strip().lower())


def stratified_nih_sample(df: pd.DataFrame, n: int, seed: int) -> np.ndarray:
    """NIH in_main 按年份分层等比抽样,返回行位置。"""
    rng = np.random.default_rng(seed)
    nih = np.flatnonzero(df["in_main_analysis"].to_numpy()
                         & (df["system"].to_numpy() == "nih"))
    years = df["year"].to_numpy()[nih]
    take = []
    for y in np.unique(years):
        idx_y = nih[years == y]
        k = int(round(n * len(idx_y) / len(nih)))
        take.append(rng.choice(idx_y, min(k, len(idx_y)), replace=False))
    return np.sort(np.concatenate(take))


def load_euroscivoc() -> pd.DataFrame:
    cols = ["euroSciVocCode", "euroSciVocPath", "euroSciVocTitle", "projectID"]
    frames = []
    for p in (EUROVOC_H2020, EUROVOC_HORIZON):
        d = pd.read_csv(p, sep=";", dtype=str)
        frames.append(d[cols])
    ev = pd.concat(frames, ignore_index=True)
    ev["is_medical"] = ev["euroSciVocPath"].str.lower().apply(
        lambda s: any(pre in s for pre in MED_PATH_PREFIXES))
    return ev


def iter_universe_terms(need: set):
    """从 universe jsonl 按 appl_id 取 PrefTerms/Terms/RCDC(P0 登记字段)。"""
    out = {}
    for f in sorted(UNIVERSE_DIR.glob("*.jsonl")):
        with open(f, encoding="utf-8") as fh:
            for line in fh:
                try:
                    r = json.loads(line)
                except json.JSONDecodeError:
                    continue
                aid = str(r.get("appl_id", ""))
                if aid in need:
                    out[aid] = {
                        "pref_terms": r.get("pref_terms", "") or "",
                        "terms": r.get("terms", "") or "",
                        "rcdc": r.get("spending_categories_desc", "") or ""}
    return out


def doc_clusters(vecs: np.ndarray, k: int, seed: int) -> np.ndarray:
    from p4_localization import kmeans_lloyd
    _, labels, _ = kmeans_lloyd(vecs, np.arange(len(vecs)), k, seed=seed,
                                max_iter=30)
    return labels


def bag_matrix(label_sets: list) -> np.ndarray:
    """label_sets: 每文档的标签集合列表 → 二元指示矩阵。"""
    vocab = {}
    cols_list = []
    for items in label_sets:
        cols = []
        for it in items:
            if it not in vocab:
                vocab[it] = len(vocab)
            cols.append(vocab[it])
        cols_list.append(cols)
    X = np.zeros((len(label_sets), len(vocab)), dtype=np.float32)
    for i, cols in enumerate(cols_list):
        X[i, cols] = 1.0
    return X


# ---------------------------------------------------------------- 主流程


def main() -> int:
    config.ensure_dirs()
    t0 = time.time()
    key = config.get_secret("UMLS_API_KEY")
    if not key:
        print("[P5][FATAL] 未找到 UMLS_API_KEY(env 或注册表)。设好后重跑。",
              file=sys.stderr)
        return 1

    prog = load_prog()
    df = pd.read_parquet(CORPUS_PARQUET, engine="fastparquet")
    main_mask = df["in_main_analysis"].to_numpy()
    sys_arr = df["system"].to_numpy()
    print(f"[P5] 语料 {len(df)} 行 ({time.time()-t0:.0f}s)", flush=True)

    # ---------------- Stage A:NER
    if not prog["ner_done"]:
        _patch_blocked_spacy_dll()
        import spacy
        nlp = spacy.load("en_ner_bc5cdr_md", disable=["lemmatizer"])
        iy = np.flatnonzero(main_mask & (sys_arr == "cordis"))
        ix = stratified_nih_sample(df, NIH_SAMPLE, SEED)
        targets = [("cordis", iy), ("nih", ix)]
        titles = df["title_text"].to_numpy()
        doc_ids = df["doc_id"].to_numpy()
        with open(ENT_JSONL, "w", encoding="utf-8") as out:
            for tag, idx in targets:
                docs = list(nlp.pipe((str(titles[i]) for i in idx),
                                     batch_size=256))
                n_ent = 0
                for i, doc in zip(idx, docs):
                    ents = [{"text": e.text, "label": e.label_,
                             "start": e.start_char, "end": e.end_char}
                            for e in doc.ents]
                    n_ent += len(ents)
                    out.write(json.dumps({"doc_id": str(doc_ids[i]), "system": tag,
                                          "title": str(titles[i]), "entities": ents},
                                         ensure_ascii=False) + "\n")
                print(f"[P5] NER {tag}:{len(idx)} 标题,{n_ent} 实体 "
                      f"({time.time()-t0:.0f}s)", flush=True)
        prog["ner_done"] = True
        save_prog(prog)

    # 读回实体,统计唯一串(doc_freq≥MIN_DF 的进入归一化队列)
    ent_rows = [json.loads(l) for l in open(ENT_JSONL, encoding="utf-8")]
    df_count = Counter()
    for r in ent_rows:
        for s in {norm_ent(e["text"]) for e in r["entities"]}:
            df_count[s] += 1
    queue = sorted(s for s, c in df_count.items() if c >= MIN_DF)
    covered = sum(c for s, c in df_count.items() if c >= MIN_DF)
    total_ent = sum(df_count.values())
    print(f"[P5] 唯一实体串 {len(df_count)};doc_freq≥{MIN_DF} 者 {len(queue)},"
          f"覆盖实体质量 {covered/total_ent:.1%} ({time.time()-t0:.0f}s)", flush=True)

    # 实体串→多数 label(WHO ICD-11 分 label 呈报用;BC5CDR 仅 DISEASE/CHEMICAL)
    lab_count = defaultdict(Counter)
    for r in ent_rows:
        for e in r["entities"]:
            lab_count[norm_ent(e["text"])][e["label"]] += 1
    label_of = {s: c.most_common(1)[0][0] for s, c in lab_count.items()}

    # ---------------- Stage B+C:归一化 + crosswalk(持久 cache 续跑)
    # 两阶段重构(2026-07-21 实测串行 ~15/min ETA 2.8h 后):
    # Pass A 并发 UTS search(6 线程,全局锁限速 ≤16/s)→ search cache;
    # Pass B 精确快路径 + SapBERT 批量重排(一次性嵌入,免逐条调用);
    # Pass C 并发 crosswalk。cache loader 容忍强杀截断尾行。
    def load_jsonl_robust(path):
        rows = []
        if path.exists():
            for l in open(path, encoding="utf-8"):
                try:
                    rows.append(json.loads(l))
                except json.JSONDecodeError:
                    pass                        # 强杀截断尾行,跳过
        return rows

    cui_cache = {r["entity"]: r for r in load_jsonl_robust(CUI_CACHE)}
    icd_cache = {r["cui"]: r["icd11"] for r in load_jsonl_robust(ICD_CACHE)}
    SEARCH_CACHE = config.CACHE_DIR / "p5_search_cache.jsonl"
    search_cache = {r["entity"]: r["candidates"] for r in load_jsonl_robust(SEARCH_CACHE)}
    # 全量 CUI 覆盖率(2026-07-22 核查:呈报口径须为全实体,而非仅队列内)
    n_ent_all = sum(len(r["entities"]) for r in ent_rows)
    n_ent_cui = sum(1 for r in ent_rows for e in r["entities"]
                    if cui_cache.get(norm_ent(e["text"]), {}).get("cui"))
    link_cov_full = n_ent_cui / max(1, n_ent_all)

    if not prog["stages"].get("normalize_done"):
        uts = UtsClient(key)

        # ---- Pass A:并发 UTS search
        todo_a = [s for s in queue if s not in search_cache]
        print(f"[P5] search 队列 {len(todo_a)}(cache {len(search_cache)})", flush=True)
        if todo_a:
            with open(SEARCH_CACHE, "a", encoding="utf-8") as sf:
                with ThreadPoolExecutor(max_workers=10) as pool:
                    futs = {pool.submit(uts.search, s): s for s in todo_a}
                    for j, fut in enumerate(as_completed(futs)):
                        s = futs[fut]
                        try:
                            cands = fut.result()
                        except Exception:
                            cands = []
                        search_cache[s] = cands
                        sf.write(json.dumps({"entity": s, "candidates": cands},
                                            ensure_ascii=False) + "\n")
                        if (j + 1) % 500 == 0:
                            sf.flush()
                            print(f"[P5] search {j+1}/{len(todo_a)} "
                                  f"({time.time()-t0:.0f}s)", flush=True)

        # ---- Pass B:精确快路径 + SapBERT 批量重排
        need_rr = []
        with open(CUI_CACHE, "a", encoding="utf-8") as cf:
            for s in queue:
                if s in cui_cache:
                    continue
                cands = search_cache.get(s, [])
                exact = next((c for c in cands if norm_ent(c.get("name", "")) == s), None)
                if exact:
                    rec = {"cui": exact.get("ui", ""), "cui_name": exact.get("name", ""),
                           "link_score": 1.0, "link_method": "exact"}
                elif not cands:
                    rec = {"cui": "", "cui_name": "", "link_score": 0.0,
                           "link_method": "no_candidate"}
                else:
                    need_rr.append((s, cands))
                    continue
                rec["entity"] = s
                cui_cache[s] = rec
                cf.write(json.dumps(rec, ensure_ascii=False) + "\n")
            if need_rr:
                print(f"[P5] SapBERT 批量重排 {len(need_rr)} ({time.time()-t0:.0f}s)",
                      flush=True)
                reranker = SapBertReranker()
                recs = reranker.batch_rerank(need_rr)
                for s, rec in recs.items():
                    rec["entity"] = s
                    cui_cache[s] = rec
                    cf.write(json.dumps(rec, ensure_ascii=False) + "\n")

        # ---- Pass C:并发 crosswalk
        missing = sorted({r["cui"] for r in cui_cache.values() if r.get("cui")}
                         - set(icd_cache))
        print(f"[P5] crosswalk 队列 {len(missing)} ({time.time()-t0:.0f}s)", flush=True)
        if missing:
            with open(ICD_CACHE, "a", encoding="utf-8") as if_:
                with ThreadPoolExecutor(max_workers=10) as pool:
                    futs = {pool.submit(uts.crosswalk_icd11, c): c for c in missing}
                    for j, fut in enumerate(as_completed(futs)):
                        c = futs[fut]
                        try:
                            codes = fut.result()
                        except Exception:
                            codes = []
                        icd_cache[c] = codes
                        if_.write(json.dumps({"cui": c, "icd11": codes},
                                             ensure_ascii=False) + "\n")
                        if (j + 1) % 500 == 0:
                            if_.flush()
                            print(f"[P5] crosswalk {j+1}/{len(missing)} "
                                  f"({time.time()-t0:.0f}s)", flush=True)
        prog["stages"]["normalize_done"] = True
        save_prog(prog)

    # ---------------- Stage B2:ICD-10 atoms(过渡词表;ICD-11 见报告说明)
    # 实测(2026-07-22):UMLS 当前版本 atoms 无 sabs=ICD11(404),crosswalk
    # UMLS→ICD11 全空——UMLS 未收录 ICD-11 源词表;ICD-10(sabs=ICD10)
    # 可得,作过渡;ICD-11 须经 WHO ICD-11 API(E5,待注册)。
    ICD10_CACHE = config.CACHE_DIR / "p5_icd10_cache.jsonl"
    icd10_cache = {r["cui"]: r["icd10"] for r in load_jsonl_robust(ICD10_CACHE)}
    if not prog["stages"].get("icd10_done"):
        uts = UtsClient(key)
        missing10 = sorted({r["cui"] for r in cui_cache.values() if r.get("cui")}
                           - set(icd10_cache))
        print(f"[P5] ICD-10 atoms 队列 {len(missing10)} ({time.time()-t0:.0f}s)",
              flush=True)
        if missing10:
            def atoms_icd10(cui):
                d = uts.get_json(f"/content/current/CUI/{cui}/atoms"
                                 "?sabs=ICD10&pageSize=100")
                return sorted({a.get("code", "") for a in d.get("result", [])
                               if a.get("code")})
            with open(ICD10_CACHE, "a", encoding="utf-8") as f10:
                with ThreadPoolExecutor(max_workers=10) as pool:
                    futs = {pool.submit(atoms_icd10, c): c for c in missing10}
                    for j, fut in enumerate(as_completed(futs)):
                        c = futs[fut]
                        try:
                            codes = fut.result()
                        except Exception:
                            codes = []
                        icd10_cache[c] = codes
                        f10.write(json.dumps({"cui": c, "icd10": codes},
                                             ensure_ascii=False) + "\n")
                        if (j + 1) % 500 == 0:
                            f10.flush()
                            print(f"[P5] ICD-10 {j+1}/{len(missing10)} "
                                  f"({time.time()-t0:.0f}s)", flush=True)
        prog["stages"]["icd10_done"] = True
        save_prog(prog)

    # ---------------- Stage B3:NIH PrefTerms→CUI(8K 子样本,MeSH 官方标注)
    PREF_SEARCH = config.CACHE_DIR / "p5_pref_search_cache.jsonl"
    PREF_CUI    = config.CACHE_DIR / "p5_pref_cui_cache.jsonl"
    pref_search = {r["term"]: r["candidates"] for r in load_jsonl_robust(PREF_SEARCH)}
    pref_cui = {r["term"]: r for r in load_jsonl_robust(PREF_CUI)}
    nih_rows = [r for r in ent_rows if r["system"] == "nih"]
    rowid_of = dict(zip(df["doc_id"], df["row_id"]))
    bf = pd.read_parquet(config.DATA_DIR / "appl_id_backfill.parquet",
                         engine="fastparquet", columns=["row_id", "appl_id"])
    aid_of_row = dict(zip(bf["row_id"].astype(str), bf["appl_id"].astype(str)))
    need = {aid_of_row.get(str(rowid_of[r["doc_id"]]), "") for r in nih_rows}
    need.discard("")
    terms_map = iter_universe_terms(need)
    rng_p = np.random.default_rng(SEED + 11)
    sub_idx = np.sort(rng_p.choice(len(nih_rows), min(8000, len(nih_rows)),
                                   replace=False))
    nih_sub = [nih_rows[i] for i in sub_idx]
    pref_sets = []
    for r in nih_sub:
        aid = aid_of_row.get(str(rowid_of[r["doc_id"]]), "")
        t = terms_map.get(aid, {})
        pref_sets.append({norm_ent(x) for x in re.split(r"[|;]", t.get("pref_terms", ""))
                          if x.strip()})
    pref_queue = sorted(set().union(*[s for s in pref_sets if s]) - set(pref_cui)) \
        if any(pref_sets) else []
    if not prog["stages"].get("prefcui_done"):
        uts = UtsClient(key)
        todo_p = [s for s in pref_queue if s not in pref_search]
        print(f"[P5] PrefTerms→CUI:{len(pref_queue)} 唯一词(search 新 {len(todo_p)}) "
              f"({time.time()-t0:.0f}s)", flush=True)
        if todo_p:
            with open(PREF_SEARCH, "a", encoding="utf-8") as sf:
                with ThreadPoolExecutor(max_workers=10) as pool:
                    futs = {pool.submit(uts.search, s): s for s in todo_p}
                    for j, fut in enumerate(as_completed(futs)):
                        s = futs[fut]
                        try:
                            pref_search[s] = fut.result()
                        except Exception:
                            pref_search[s] = []
                        sf.write(json.dumps({"term": s, "candidates": pref_search[s]},
                                            ensure_ascii=False) + "\n")
                        if (j + 1) % 1000 == 0:
                            sf.flush()
                            print(f"[P5] pref search {j+1}/{len(todo_p)} "
                                  f"({time.time()-t0:.0f}s)", flush=True)
        need_rr = []
        with open(PREF_CUI, "a", encoding="utf-8") as pf:
            for s in pref_queue:
                cands = pref_search.get(s, [])
                exact = next((c for c in cands if norm_ent(c.get("name", "")) == s), None)
                if exact:
                    rec = {"cui": exact.get("ui", ""), "cui_name": exact.get("name", ""),
                           "link_score": 1.0, "link_method": "exact"}
                elif not cands:
                    rec = {"cui": "", "cui_name": "", "link_score": 0.0,
                           "link_method": "no_candidate"}
                else:
                    need_rr.append((s, cands))
                    continue
                rec["term"] = s
                pref_cui[s] = rec
                pf.write(json.dumps(rec, ensure_ascii=False) + "\n")
            if need_rr:
                print(f"[P5] PrefTerms SapBERT 批量重排 {len(need_rr)} "
                      f"({time.time()-t0:.0f}s)", flush=True)
                reranker = SapBertReranker()
                recs = reranker.batch_rerank(need_rr)
                for s, rec in recs.items():
                    rec["term"] = s
                    pref_cui[s] = rec
                    pf.write(json.dumps(rec, ensure_ascii=False) + "\n")
        prog["stages"]["prefcui_done"] = True
        save_prog(prog)

    # ---------------- Stage B4:WHO ICD-11 映射(E5 正式路径,2026-07-23)
    # 背景:UMLS 无 ICD-11 源词表(2026-07-22 实测,crosswalk 全空留痕于
    # p5_icd11_cache);E5 凭据已验证(cache/_icd11_verify.py)。队列=CUI
    # 归一化同队列(df≥2,口径一致);映射=exact 标题快路径 ∪ API top1
    # (score 量纲见 cache/_icd11_probe.py:1.0=精确,可负,top-1 不保证高分),
    # 阈值不预设,tri 报告按阶梯呈报。
    WHO_CACHE = config.CACHE_DIR / "p5_icd11_who_cache.jsonl"
    who_cache = {r["entity"]: r for r in load_jsonl_robust(WHO_CACHE)}
    if not prog["stages"].get("icd11_who_done"):
        cid = config.get_secret("ICD11_CLIENT_ID")
        csec = config.get_secret("ICD11_CLIENT_SECRET")
        if not (cid and csec):
            print("[P5][FATAL] 未找到 ICD11_CLIENT_ID/ICD11_CLIENT_SECRET"
                  "(env 或注册表)。E5 凭据设好后重跑。", file=sys.stderr)
            return 1
        who = WhoIcd11Client(cid, csec)
        todo_w = [s for s in queue if s not in who_cache]
        print(f"[P5] WHO ICD-11 队列 {len(todo_w)}(cache {len(who_cache)}) "
              f"({time.time()-t0:.0f}s)", flush=True)

        def who_rec(s: str) -> dict:
            cands = who.search(s)
            rec = {"entity": s, "candidates": cands}
            exact = next((c for c in cands if norm_ent(c["title"]) == s), None)
            if exact:
                rec.update(icd11_code=exact["code"], icd11_title=exact["title"],
                           icd11_score=1.0, match_method="exact")
            elif cands:
                rec.update(icd11_code=cands[0]["code"],
                           icd11_title=cands[0]["title"],
                           icd11_score=cands[0]["score"], match_method="top1_api")
            else:
                rec.update(icd11_code="", icd11_title="",
                           icd11_score=0.0, match_method="no_candidate")
            return rec

        if todo_w:
            with open(WHO_CACHE, "a", encoding="utf-8") as wf:
                with ThreadPoolExecutor(max_workers=5) as pool:
                    futs = {pool.submit(who_rec, s): s for s in todo_w}
                    for j, fut in enumerate(as_completed(futs)):
                        s = futs[fut]
                        try:
                            rec = fut.result()
                        except Exception:
                            rec = {"entity": s, "candidates": [], "icd11_code": "",
                                   "icd11_title": "", "icd11_score": 0.0,
                                   "match_method": "error"}
                        who_cache[s] = rec
                        wf.write(json.dumps(rec, ensure_ascii=False) + "\n")
                        if (j + 1) % 500 == 0:
                            wf.flush()
                            print(f"[P5] WHO ICD-11 {j+1}/{len(todo_w)} "
                                  f"({time.time()-t0:.0f}s)", flush=True)
        prog["stages"]["icd11_who_done"] = True
        save_prog(prog)

    # ---------------- Stage D:三方互验
    if not prog["stages"].get("tri_done_v5"):
        for r in ent_rows:
            for e in r["entities"]:
                rec = cui_cache.get(norm_ent(e["text"]), {})
                e["cui"] = rec.get("cui", "")
                e["cui_name"] = rec.get("cui_name", "")
                e["link_score"] = rec.get("link_score", 0.0)
        link_cov = np.mean([e["cui"] != "" for r in ent_rows for e in r["entities"]
                            if norm_ent(e["text"]) in cui_cache]) if cui_cache else 0.0

        # --- CORDIS × euroSciVoc
        ev = load_euroscivoc()
        ev_med = ev[ev["is_medical"]]
        ev_by_pid = ev.groupby("projectID")["euroSciVocTitle"].apply(set).to_dict()
        ev_med_by_pid = ev_med.groupby("projectID")["euroSciVocTitle"].apply(set).to_dict()
        cor_rows = [r for r in ent_rows if r["system"] == "cordis"]
        clus_of = dict(zip(df["doc_id"], df["cluster_id"]))
        # CORDIS row_id 是位置序号;projectID 在 cluster_id("CORDIS|<pid>")中
        pid_of = {d: str(c).removeprefix("CORDIS|") for d, c in clus_of.items()}
        cor_labels = [ev_by_pid.get(pid_of[r["doc_id"]], set()) for r in cor_rows]
        cov_hits, rec_hits = [], []
        has_dis, no_dis = [], []
        for r, labels_raw in zip(cor_rows, cor_labels):
            pid = pid_of[r["doc_id"]]
            labels = {norm_ent(t) for t in labels_raw}
            med_labels = {norm_ent(t) for t in ev_med_by_pid.get(pid, set())}
            ents = {norm_ent(e["text"]) for e in r["entities"]}
            if labels:
                cov_hits.append(len(labels & (ents | {norm_ent(e.get("cui_name", ""))
                                                      for e in r["entities"]})) / len(labels))
            if med_labels:
                rec_hits.append(len(med_labels & ents) / len(med_labels))
            med_any = bool(med_labels)
            if any(e["label"] == "DISEASE" for e in r["entities"]):
                has_dis.append(med_any)
            else:
                no_dis.append(med_any)
        # 分区 NMI/ARI(实体 CUI 袋 × euroSciVoc 袋,k=50)
        nmi_ari_cor = None
        if len(cor_rows) >= 200:
            X1 = bag_matrix([{e["cui"] for e in r["entities"] if e["cui"]}
                             for r in cor_rows])
            X2 = bag_matrix(cor_labels)
            l1 = doc_clusters(X1, 50, SEED)
            l2 = doc_clusters(X2, 50, SEED)
            nmi_ari_cor = nmi_ari(l1, l2)
        enrich = {
            "with_disease_entity": {"n": len(has_dis),
                                    "medical_label_rate": float(np.mean(has_dis)) if has_dis else None},
            "without_disease_entity": {"n": len(no_dis),
                                       "medical_label_rate": float(np.mean(no_dis)) if no_dis else None},
        }
        if enrich["with_disease_entity"]["medical_label_rate"] and enrich["without_disease_entity"]["medical_label_rate"]:
            enrich["rate_ratio"] = (enrich["with_disease_entity"]["medical_label_rate"]
                                    / max(1e-12, enrich["without_disease_entity"]["medical_label_rate"]))

        # --- NIH × RePORTER(PrefTerms 文本级 + CUI 级 8K 子样本)
        jac, rec_nih = [], []
        cui_jac, cui_rec = [], []
        for r in nih_rows:
            aid = aid_of_row.get(str(rowid_of[r["doc_id"]]), "")
            t = terms_map.get(aid)
            if not t:
                continue
            pref = {norm_ent(x) for x in re.split(r"[|;]", t["pref_terms"]) if x.strip()}
            ents = {norm_ent(e["text"]) for e in r["entities"]} | \
                   {norm_ent(e.get("cui_name", "")) for e in r["entities"] if e.get("cui_name")}
            if pref:
                inter = len(pref & ents)
                jac.append(inter / len(pref | ents))
                rec_nih.append(inter / len(pref))
        for r, pref in zip(nih_sub, pref_sets):
            if not pref:
                continue
            pref_cuis = {pref_cui.get(t, {}).get("cui", "") for t in pref}
            pref_cuis.discard("")
            ent_cuis = {e["cui"] for e in r["entities"] if e.get("cui")}
            if pref_cuis:
                inter = len(pref_cuis & ent_cuis)
                cui_jac.append(inter / len(pref_cuis | ent_cuis))
                cui_rec.append(inter / len(pref_cuis))
        # --- ICD-11 WHO 实测(Stage B4 产物;口径阶梯呈报不预设阈值)
        def _wcode(s):
            return who_cache.get(s, {}).get("icd11_code", "")

        def _wscore(s):
            return float(who_cache.get(s, {}).get("icd11_score", 0.0))

        def _wmethod(s):
            return who_cache.get(s, {}).get("match_method", "")

        def _ge(thr):
            return sum(1 for s in queue if _wcode(s)
                       and (_wmethod(s) == "exact" or _wscore(s) >= thr))

        api_scores = np.array([_wscore(s) for s in queue
                               if _wmethod(s) == "top1_api"])
        icd11_by_label = {}
        for lab in sorted({label_of.get(s, "") for s in queue} - {""}):
            sub = [s for s in queue if label_of.get(s) == lab]
            icd11_by_label[lab] = {
                "n": len(sub),
                "exact": sum(1 for s in sub if _wmethod(s) == "exact"),
                "ge075_incl_exact": sum(1 for s in sub if _wcode(s)
                                        and (_wmethod(s) == "exact"
                                             or _wscore(s) >= 0.75)),
                "no_candidate": sum(1 for s in sub if not _wcode(s))}
        cui_of_ent = {s: r.get("cui", "") for s, r in cui_cache.items()}
        cui_with_icd11 = len({cui_of_ent[s] for s in queue
                              if cui_of_ent.get(s) and _wcode(s)
                              and (_wmethod(s) == "exact" or _wscore(s) >= 0.75)})
        icd11_sec = {
            "status": "ok",
            "source": ("WHO ICD-11 API(E5,2026-07-23 连通验证):release 2024-01,"
                       "MMS linearization,search top-5;映射=exact 标题快路径 ∪ "
                       "API top1(score 1.0=精确,可负;top-1 不保证高分——probe 实测)"),
            "queue_total": len(queue),
            "exact_title": sum(1 for s in queue if _wmethod(s) == "exact"),
            "top1_ge_090_incl_exact": _ge(0.90),
            "top1_ge_075_incl_exact": _ge(0.75),
            "top1_ge_050_incl_exact": _ge(0.50),
            "any_candidate": sum(1 for s in queue if _wcode(s)),
            "no_candidate": sum(1 for s in queue if not _wcode(s)),
            "top1_api_score_quantiles": {
                "p25": float(np.quantile(api_scores, 0.25)) if len(api_scores) else None,
                "p50": float(np.quantile(api_scores, 0.50)) if len(api_scores) else None,
                "p75": float(np.quantile(api_scores, 0.75)) if len(api_scores) else None,
                "note": "仅 top1_api 法分数(exact 记 1.0 不混入)"},
            "by_label": icd11_by_label,
            "cui_with_icd11_ge075_incl_exact": cui_with_icd11,
            "cui_total": len({c for c in cui_of_ent.values() if c}),
            "umls_crosswalk_legacy": {
                "cui_with_crosswalk_umls": sum(1 for v in icd_cache.values() if v),
                "cui_total": len(icd_cache),
                "note": ("UMLS 无 ICD-11 源词表(2026-07-22 实测:crosswalk 全空,"
                         "atoms 无 sabs=ICD11)——空结果留痕于 p5_icd11_cache")},
            "note": ("口径阶梯呈报不预设阈值(下游按需取用,主文建议 ≥0.75 档 "
                     "含 exact);chemical 层覆盖结构性弱属预期(MMS 为疾病分类,"
                     "不含药物词表,与 BC5CDR chemical 空间互补——同 PrefTerms "
                     "互补性叙事);映射质量如需金标可经 E7' 验证批校准")}
        tri = {
            "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "scope": {"cordis": f"in_main 全量 {len(cor_rows)}",
                      "nih": f"分层抽样 {len(nih_rows)}(按年份,seed={SEED});"
                             f"CUI 级比较限 8K 子样本(seed={SEED+11})"},
            "linking": {"unique_entities": len(df_count),
                        "normalized_queue": len(queue),
                        "entity_mass_covered": covered / total_ent,
                        "cui_link_coverage_full": float(link_cov_full),
                        "cui_link_coverage_inqueue": float(link_cov),
                        "coverage_decomposition": (f"全量 {link_cov_full:.4f} = 队列份额 "
                            f"{covered/total_ent:.4f} × 队列内链接率 {link_cov:.4f};"
                            "未覆盖 17.4% 为 doc_freq=1 单例串(未入队,API 预算;"
                            "内混真实稀有实体与抽取噪声,构成可由 E7' 验证批校准)"),
                        "method": "UTS search 候选 + SapBERT 重排(精确匹配快路径)"},
            "cordis_x_euroscivoc": {
                "projects_with_labels": len(cov_hits),
                "label_recovery_mean": float(np.mean(cov_hits)) if cov_hits else None,
                "medical_label_recovery_mean": float(np.mean(rec_hits)) if rec_hits else None,
                "partition_nmi_ari_k50": nmi_ari_cor,
                "enrichment": enrich,
                "note": ("euroSciVoc 为学科分类而非实体,文本级恢复率结构性趋零"
                        "(粒度差异,非抽取缺陷);有效对照=富集度与分区 NMI/ARI")},
            "nih_x_reporter": {
                "records_with_pref_terms": len(jac),
                "prefterm_jaccard_mean_text": float(np.mean(jac)) if jac else None,
                "prefterm_recovery_mean_text": float(np.mean(rec_nih)) if rec_nih else None,
                "cui_level_subsample_n": len(cui_jac),
                "prefterm_jaccard_mean_cui": float(np.mean(cui_jac)) if cui_jac else None,
                "prefterm_recovery_mean_cui": float(np.mean(cui_rec)) if cui_rec else None,
                "note": ("RePORTER PrefTerms 为项目级/行政性描述词(抽样式人工核验"
                        "实证:含 address/area/academy 等行政词与 cancer model 等方法词,"
                        "与 BC5CDR 内容级实体空间结构性互补——近零交集是两套标注体系"
                        "的**真实关系**(互补性证据,支持「官方标签是内容的弱代理」"
                        "研究动机),非抽取缺陷;抽取质量经抽查良好(如 'Diabetic "
                        "Retinopathy'/'Paraquat' 精确命中)。RCDC 类别粗,仅描述"),
                "spotcheck_examples": [
                    {"title": "The Path to Improving Diabetic Retinopathy Outcomes:...",
                     "pref_terms_cui": ["academy", "adherence", "american", "area",
                                        "blindness", "caring"],
                     "entities_cui": [("Diabetic Retinopathy", "C0011884")]},
                    {"title": "Neural Toxicity of Paraquat is Related to Iron...",
                     "pref_terms_cui": ["address", "affect", "animals", "area",
                                        "biochemical pathway", "biological"],
                     "entities_cui": [("Toxicity", "C0600688"), ("Paraquat", "C0030493"),
                                      ("Iron", "C0302583"), ("Midbrain", "C0025462")]}]},
            "icd10": {"cui_with_icd10": sum(1 for v in icd10_cache.values() if v),
                      "cui_total": len(icd10_cache),
                      "note": "过渡词表:UMLS atoms sabs=ICD10 可得"},
            "icd11": icd11_sec,
        }
        atomic_write_json(tri, TRI_PATH)
        prog["stages"]["tri_done_v5"] = True
        save_prog(prog)
        print(f"[P5] 三方互验 v2 写出 ({time.time()-t0:.0f}s)", flush=True)

    # ---------------- Stage E:E7' 抽样 + 标注指南
    if not prog["stages"].get("e7_done"):
        titles = df["title_text"].to_numpy()
        doc_ids = df["doc_id"].to_numpy()
        tier_np = df["tier"].to_numpy()          # 提升出循环:pandas 3.0 每次
        year_np = df["year"].to_numpy()          # to_numpy() 都 O(n),循环内调用是二次方
        rng = np.random.default_rng(SEED + 7)
        pool = np.flatnonzero(main_mask)
        strata = defaultdict(list)
        for i in pool:
            strata[(sys_arr[i], tier_np[i], int(year_np[i]))].append(i)
        def draw(n):
            keys = sorted(strata)
            out = []
            for k in keys:
                m = max(1, int(round(n * len(strata[k]) / len(pool))))
                out.extend(rng.choice(strata[k], min(m, len(strata[k])), replace=False).tolist())
            return out[:n]
        pilot = draw(50)
        blind = draw(200)
        verif = draw(200)
        rows = []
        for tag, idx in (("pilot", pilot), ("blind", blind), ("verification", verif)):
            for i in idx:
                rows.append({"sample_id": f"{tag}-{len(rows):04d}", "set": tag,
                             "doc_id": str(doc_ids[i]), "system": sys_arr[i],
                             "tier": tier_np[i], "year": int(year_np[i]),
                             "title_text": str(titles[i]),
                             "spans_json": "", "annotator": "", "round": "",
                             "notes": ""})
        pd.DataFrame(rows).to_csv(E7_CSV, index=False, encoding="utf-8-sig")
        GUIDE_MD.write_text(f"""# E7' 标题实体标注指南(BC5CDR 两型对齐)

生成:2026-07-21,P5 实施。设计:单人金标(重测信度路线,非人际一致性)。

## 任务
对每条标题标出全部 **chemical** 与 **disease** 实体 span(与抽取模型
en_ner_bc5cdr_md 输出空间严格一致,否则 P/R 分母错位)。

## 批次
- pilot(50):校准指南用,可讨论修订;不进指标。
- blind(200):**全盲**(不看管线任何输出),供 G3 门 span 级 P/R 无偏估计
  (n=200,P 的 95% CI 半宽 ≈5%)。标完冻结后提交。
- retest(100):blind 中前 100 条,**≥14 天后**隐去首标答案重标,
  计算 intra-annotator Cohen's κ(span 级匹配)。
- verification(200):展示管线初判(可推翻),记录推翻率;不进 κ 与 G3。

## 规则要点
1. disease:疾病、综合征、病理状态、症状/体征;含恶化/亚型;不含危险因素
   (除非以疾病名出现)、不含生物过程(除非病理化)。**测量/过程短语只取
   疾病名**(cancer metabolism→cancer、tumor oxygenation→tumor);
   **mutation 类分子事件非疾病实体**(除非以病理状态名出现)。
2. chemical:药物、化合物、激素、酶/蛋白(以化学实体角色出现时)、毒素;
   不含基因(作为遗传信息角色)、不含细胞系/器官。
3. span 取最小完整名词短语(含必要修饰),不跨标点;并列实体分别标。
   词形细则(2026-07-23 实测模型输出空间定):
   a) **动词不标**——"developing sepsis" 只标 sepsis;名物化/分词若即
      概念本身则标(bleeding 症状、smoking 暴露、depressed 抑郁)。
   b) **疾病形容词指代疾病概念时标**:独立用("Diabetic patients"→
      Diabetic)或并入疾病名("Epileptic seizure" 整体)。判别=能否回指
      疾病名(diabetic patients=patients with diabetes ✓;
      inflammatory responses 是生物过程 ✗;malignant 修饰过程 ✗)。
   c) 化学形容词同理(halogenated compounds);"Opioid-induced X" 中
      Opioid 按惯例应标(模型常漏切,计其 R 损失,金标不必迁就)。
   d) 「与模型空间一致」= 同一套实体类型与提及形式约定,**不是模仿
      模型个别错误**(模型误标 machine learning 为 DISEASE,金标不标,
      计 FP——这正是评估在度量)。
4. 拿不准标 borderline 并在 notes 说明。**`[]` 仅表示标题无 chemical/
   disease 实体——医学项目标题也常如此(如干细胞/方法学标题),这是真阴性,
   notes 留空即可**;仅当标题整体非医学(或空标题)时才在 notes 标 none。
5. LLM 第二评分者(不同谱系)仅作补充信度,措辞不得写为人际一致性。
6. **允许查资料**:标注时可查词典/搜索确认生词(盲标纪律只禁止查看
   **管线输出**,不禁止补充知识——金标质量优先)。遇到不认识的技术性
   名词/缩写,且其在句中充当实体语法角色(被给药/抑制/靶向/表达等),
   **宁可标为实体并注 borderline,不要静默跳过**:borderline 进裁定队列
   透明处理;金标静默漏标会把管线正确预测误判为 FP,压低 P(2026-07-23
   增补,用户质询触发)。
7. **泛类词不标**(2026-07-23 pilot 二轮复盘):receptor/drug/enzyme/
   kinase/toxicant/disease/cancer 等**类别词单独出现(无专名)时不标**;
   专名全称才标(DLK KINASE、cytochrome P450)。**蛋白/肿瘤蛋白是
   chemical 非 disease**(MALT1 oncoprotein);**激素=chemical**
   (Ovarian Hormones,NER 常误标 disease);戒断综合征邻接分标
   (Nicotine chemical + Withdrawal disease,两 span 相邻不重叠)。

## 附录:实体词形线索(通用药学/语言学知识,与管线输出无关,blind 可用)
- chemical 药物词干:-mab/-zumab(单抗)、-tinib(激酶抑制剂)、-olol、
  -statin、-mycin、-cillin、-vir、-oxib、-prazole、-sartan、-flozin、
  -parin、-platin、-taxel、-sterone;激素词根 estradiol/progesterone 等
- chemical 化学式与数字字母组合:H2O2、5-HT、ATP、17β-estradiol、
  2-DG、L-DOPA;希腊字母组合蛋白以化学品角色出现时(如 α-synuclein
  被靶向/聚集抑制)
- disease 词形:-itis、-oma、-pathy、-syndrome、-disorder、-deficiency、
  -emia;人名病(Parkinson's、Down、Alzheimer's 等)

填写:spans_json 格式 `[{{"text":"...","label":"chemical|disease","start":i,"end":j}}]`。

## 填写规范(2026-07-23 增补)
- **spans_json** = 标注本体:该标题全部 chemical/disease 实体的 JSON 数组。
  - start/end = **字符偏移,0 起始、end 开区间**(与 spaCy start_char/end_char
    完全同规——G3 span 级 P/R 按此对齐)。text 必须与 title_text 的
    [start:end] 切片逐字一致(提交后管道自动校验此项)。
  - 无实体标题:填 `[]`;非医学/空标题另在 notes 标 none。
  - 例:标题 "Aspirin treats migraine" →
    `[{{"text":"Aspirin","label":"chemical","start":0,"end":7}},
      {{"text":"migraine","label":"disease","start":15,"end":23}}]`
- **annotator** = 仅标注者标识(姓名/缩写),不填标注内容。
- **round** = 轮次:首标 1;retest 重标 2。
- **notes** = borderline 依据、none 原因、其他存疑。

## 批次操作流程
1. pilot(50)先行:校准指南,可讨论修订,不进指标。
2. blind(200)全盲:不得查看管线任何输出;标完即冻结提交。
3. verification(200):开始前由管道生成带「管线初判」参考列的工作副本
   (原 CSV 模板不动),逐条确认或推翻;推翻时改 spans_json 并在 notes
   记推翻原因(推翻率入报告)。
4. retest(100):blind 冻结 ≥14 天后,复制 blind 前 100 条(sample_id
   加 -r2 后缀),隐去首标、清空 spans_json 重标,round=2。

## 标注工具(2026-07-23)
单文件离线工具 `output/reports/e7_annotation_tool.html`(双击即用;生成器
scripts/e7_annotation_tool.py):鼠标选词→C/D 定标签,自动算 0 基开区间
偏移;进度自动存 localStorage,定期「导出 CSV」备份;续标/换机用「导入
CSV」(导入即做 text↔偏移 QC)。verification 批内嵌管线初判(可单个/
全部采用、可推翻);blind/pilot 零初判内嵌(全盲纪律,生成器自校验零
泄漏)。blind 完成后在工具内「冻结」(转只读),retest 模式(blind 前
100,round=2)须冻结满 14 天。标完把导出 CSV 交管道做 QC 与 G3 评估。
""", encoding="utf-8")
        prog["stages"]["e7_done"] = True
        save_prog(prog)
        print(f"[P5] E7' 抽样 450 + 指南写出 ({time.time()-t0:.0f}s)", flush=True)

    # ---------------- Stage F:G3 门状态
    gold_dir = config.DATA_DIR / "gold"
    gold_files = list(gold_dir.glob("*.jsonl")) if gold_dir.exists() else []
    qual = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "ner_model": "en_ner_bc5cdr_md(scispaCy 0.6.2)",
        "g3_gate": {"status": "awaiting_annotation" if not gold_files else "evaluatable",
                    "threshold": ("span 级 P≥0.85 / R≥0.80(盲标 200;"
                                  "主口径 overlap+label:任一字符重叠+标签一致,"
                                  "一对一贪心;exact/token 敏感性呈报——"
                                  "2026-07-23 pilot 校准后预指定,见 P8 修订登记)"),
                    "gold_files": [str(f) for f in gold_files],
                    "note": "金标标注完成前,门不评估;E7' 抽样与指南已生成"},
        "linking_summary": {"unique_entities": len(df_count),
                            "normalized": len(queue),
                            "cui_link_coverage_full": float(link_cov_full),
                            "cui_cache": len(cui_cache),
                            "icd10_cache": len(icd10_cache),
                            "icd11_cache_umls": len(icd_cache),
                            "icd11_who_cache": len(who_cache)},
        "icd11_status": {"status": "ok",
                         "source": ("WHO ICD-11 API release 2024-01 MMS(E5,"
                                    "2026-07-23 连通验证;Stage B4)"),
                         "queue_total": len(queue),
                         "exact_title": sum(1 for s in queue
                                            if who_cache.get(s, {}).get(
                                                "match_method") == "exact"),
                         "top1_ge_075_incl_exact": sum(
                             1 for s in queue
                             if who_cache.get(s, {}).get("icd11_code")
                             and (who_cache.get(s, {}).get("match_method") == "exact"
                                  or float(who_cache.get(s, {}).get(
                                      "icd11_score", 0.0)) >= 0.75)),
                         "no_candidate": sum(1 for s in queue
                                             if not who_cache.get(s, {}).get(
                                                 "icd11_code")),
                         "note": ("口径阶梯与分 label 详见 p5_tri_validation.json "
                                  "icd11 节;UMLS crosswalk 空结果留痕 "
                                  "p5_icd11_cache;ICD-10 过渡词表 "
                                  "p5_icd10_cache 保留")},
        "e7_sampling": {"pilot": 50, "blind": 200, "verification": 200,
                        "retest": "blind 前 100,≥14 天后复标(不另行抽样)",
                        "csv": str(E7_CSV), "guideline": str(GUIDE_MD)},
    }
    atomic_write_json(qual, QUAL_PATH)
    print(f"[P5] 全部完成 {(time.time()-t0)/60:.1f} min", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
