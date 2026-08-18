# stem_cell_v2 — 干细胞资助组合双层分析(复现包)

**一键复现**:以 `D:\education\sources` 为唯一原始数据源,经本仓 29 步链
端到端重算并与正典值(canonical ledger)逐值对账。全部冻结中间件均为
sources 派生或人工标注冻结件,溯源见 `PROVENANCE.md`,对旧公开件的勘误见
`ERRATA.md`。

## 布局

```
fund/
  stem_cell_v2/            本仓(代码 + 词表 + canonical ledger)
  stem_cell_v2_inputs/     冻结输入包(随 Zenodo 数据 DOI 发行;可用
      title_pipeline/          STEM_CELL_INPUTS 环境变量指向他处)
          data/ cache/ output/reports/    母管道 19 件(v3 数据集/语料/三模型嵌入/报告)
      formal/data/                      nih_all_2017-2026_v2.csv(08-13 重建)
      cache_seeds/                      18 件冻结中间件(扩展嵌入/实体词典缓存等)
      gate_samples_seeds/               2 件人工标注导出(腿1 证据链)
  sources/                 唯一原始数据源(NIH RePORTER 宇宙/摘要批次 + CORDIS 抽取)
```

## 环境

- Python 3.12;`pip install -r requirements.txt`(逐位钉版,CPU 即可,无需 GPU)。
- 首次运行需联网取 HuggingFace 模型(pubmedbert/sapbert/scibert;仪器钉版见
  `stem_cell_v2_inputs/title_pipeline/cache/emb_*.meta.json`)。
- 环境变量(默认值即本机布局,他机按需设置):
  - `STEM_CELL_SOURCES`(默认 `D:\education\sources`)— 原始数据源根
  - `STEM_CELL_INPUTS`(默认 `<仓同级>/stem_cell_v2_inputs`)— 冻结输入包根
  - `UMLS_API_KEY`(S4 需要;播种缓存后零 UTS 请求,离线占位值即可)

## 一键运行

```bash
cd stem_cell_v2
python run_all.py            # 全链 29 步;CPU 约 10–12 小时
```

审稿人最小两步复现(依赖/路径/清理/播种全封装)见 `REPRODUCTION.md`:

```bash
python prepare.py            # 第 1 步:一次性准备(依赖 + 路径定位 + SHA 校验)
python run_all.py --fresh    # 第 2 步:清空可再生产物 → 播种 → 全链复跑
```

启动时自动:输入清单 SHA 校验(随仓基线 `input_manifest_baseline.json`)→
冻结种子播种(仅补缺)→ 逐步执行。断点续跑:`python run_all.py --from S13`;
单步重跑:`--force S13`;步清单:`--list`;从零全链:`--fresh`。

> 运维注记(08-14 整改实证):**改动 `sc_config.READONLY_INPUTS` 后,须先删
> `output/input_manifest.json` 运行时副本再运行**——该校验以它为基线,旧副本会把
> 新增键误判为"只读输入被改动"。随仓基线本身不受影响(仅无基线时才被拷贝采用)。

## 验收

终步 **S31** 输出 `output/reports/s31_reproduction_report.json`:
各步门布尔聚合 + 与 `qc/canonical_ledger.json`(Phase C 已验证正典值,610 值)
逐值对账,**all_pass=true 即复现成立**。判据容差:int 精确;float ≤1e-9
(实证:2026-08-13 全链重跑 S21 主比较 57 值、S26B 双臂 833 值与正典 max|Δ|=0)。

复现验收记录(2026-08-15):

- 代码态:commit `e4150124ce329f38267d9686008757d28524a567`
  (`Fix one-click chain gaps exposed by 2026-08-14 full re-run`)
- 全链 29 步复跑:S31 `all_pass=true`,canonical ledger 610 值 0 mismatch / 0 missing;
  链状态 28 步 `ok` + S16 `not_implemented`(R4 废止桩,预期)。
- 交叉核对:与 `stem_cell`(最早原始结果)共享数值逐位一致;数据件
  `s0_corpus/screening_groups_v3/era_post_s19/s20_cells/s23/s26_genre_flags/
  title_corpus_v4/style_features_v4/emb_ext` 字节级一致;差异仅为时间戳、elapsed、
  已登记的 08-13 s0 语义修正、procurement 1,452、S28 E8 与 R4 废止等既定变更。
  输入/输出全量清单见 `INPUT_OUTPUT_INVENTORY.md`。
- 2026-08-18 GitHub Release v2.0.0 铸版前置:master 回灌 E13(prepare 的 inputs/sources
  解析对齐 sc_config 默认)与 E16(verify 缺键回退仓内基线)两项基础设施修复;
  正典数值不受影响,输出值级档案沿用 2026-08-15 验收,FREEZE_manifest.json 随新
  canon tag 重算。canon tag=`v2.0-p1-canon-20260818`。

主要步时长参考(CPU):S0 ~80 min、S17/S19 各 ~30 min、S21 ~3.3 h、
S26B ~3 h、S28 ~28 min,其余分钟级。

## 目录说明

- `scripts/` 链步脚本(S0→S31;`_l1_*.py` 为腿1 评分,经 S18B/S18C 入链)
- `vocab/` 冻结词表 v3.1/v3.2 + 锚单测;`qc/` canonical ledger 与其生成器、DOM 回归
- `external/title_pipeline/` 母管道 vendored 拷贝(派生证据+共享纯函数)
- `FINDINGS_L0_2026-07-30.md`、`STEM_CELL_S26_DUALARM_DESIGN_2026-07-30.md` 设计/发现文档

## 引用 / DOI

- 代码发布:GitHub Release v2.0.0
  (https://github.com/suifeng800/stem-cell-funding/releases/tag/v2.0.0),
  含 master 正典与 rescreen 敏感性臂两分支,supersede 旧 v1.0.x releases;
  v1.0.x 的 Zenodo 归档(概念 DOI 10.5281/zenodo.21873624)仅作历史引用。
- 数据:DOI-2(10.5281/zenodo.21875871,冻结输入与 sources)与 DOI-3(Zenodo,
  缺失输入增量;版本 DOI 发布时指配)。
- 完整 P1 双复现 = GitHub Release v2.0.0 + DOI-2 + DOI-3。
