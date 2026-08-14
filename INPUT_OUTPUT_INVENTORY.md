# INPUT / OUTPUT INVENTORY — stem_cell_v2 一键运行链

生成日期:2026-08-14
依据:本次全链复跑(`python run_all.py` 续跑至 S31 全部完成)
验收状态:`output/reports/s31_reproduction_report.json` → `all_pass=true`,
canonical ledger 610 个值 0 mismatch / 0 missing;链上 29 步中 28 步 `ok`,
S16 为 R4 废止桩(`not_implemented`,预期终态,不计异常)。

路径约定:

- 仓库根:`fund/stem_cell_v2/`(下文相对路径以此为基准)
- 冻结输入包:`fund/stem_cell_v2_inputs/`(环境变量 `STEM_CELL_INPUTS` 可覆盖)
- 原始数据源:`D:\education\sources`(环境变量 `STEM_CELL_SOURCES` 可覆盖)

---

## 0. 运行环境与依赖

- Python 3.12.10(实测)
- 依赖见 `requirements.txt`(逐位钉版;最小层=前 11 项,全链含 `[full-chain]` 段)
  - 关键版本:numpy 1.26.4 / pandas 3.0.3 / pyarrow 25.0.0 / fastparquet 2026.5.0 /
    scipy 1.17.1 / torch 2.13.0 / transformers 5.14.1 / spacy 3.7.5 +
    en-ner-bc5cdr-md 0.5.4
- 环境变量:
  - `STEM_CELL_SOURCES`(默认 `D:\education\sources`)— 原始数据源根
  - `STEM_CELL_INPUTS`(默认 `<仓同级>/stem_cell_v2_inputs`)— 冻结输入包根
  - `UMLS_API_KEY` — S4 离线占位值即可(检查先于缓存查找)
  - `HF_ENDPOINT` — P2E 内默认 `https://hf-mirror.com`(全链重嵌时需可达)
- 首次全链运行需联网取 HuggingFace 模型权重(commit 锁 `e1354b7a…`,meta 在册);
  仅复现图表(S29)可用最小依赖层。

---

## 1. 输入面(上游,只读)

### 1.1 原始数据源 `sources/`(仅列一键链实际消费的文件)

| 路径(相对 sources/) | 内容 | 数量/规模 | 消费步骤 |
|---|---|---|---|
| nih/reporter_universe_2014_2016/*.jsonl | NIH FY2014–2016 宇宙 | 117 文件,≈1.12 GB | S0 |
| nih/reporter_universe_2017_2026/*.jsonl | NIH FY2017–2026 宇宙 | 418 文件,≈4.66 GB | S0 |
| nih/backfill_applid_24fields/cit_2014_2021.jsonl | 引文/补充字段 | 1 文件 | S0, S17 |
| nih/backfill_applid_24fields/abstracts_2014_2016/batch_*.jsonl | 2014–2016 摘要批次 | 809 文件 | S0, S17(缓存命中的话不读), S28 |
| nih/backfill_applid_24fields/abstracts_2017_2026/batch_*.jsonl | 2017–2026 摘要批次 | 2,933 文件 | S0, S17(同前), S28 |
| cordis/h2020_extracted/project.csv | H2020 项目(工期/objective) | ≈78.6 MB | S0, S17 |
| cordis/h2020_extracted/topics.csv | H2020 topics | ≈2.5 MB | S0, S5;经 READONLY_INPUTS 登记 |
| cordis/h2020_extracted/euroSciVoc.csv | H2020 词表 | ≈13.7 MB | S0, S5, vendored p5 |
| cordis/horizon_extracted/project.csv | HE 项目(工期/objective) | ≈51.8 MB | S0, S17 |
| cordis/horizon_extracted/topics.csv | HE topics | ≈1.9 MB | S0, S5;经 READONLY_INPUTS 登记 |
| cordis/horizon_extracted/euroSciVoc.csv | HE 词表 | ≈5.9 MB | S0, S5, vendored p5 |

说明:`sources/nih/{annotations,per_ic_2017_2026}` 与
`backfill_applid_24fields/fields25_*`、`cordis/*/organization.csv` 等其余文件
为一键链**不消费**的溯源材料(母管道/历史勘误用),Zenodo 打包时可单独成卷或不随
复现最小集发行——但 PROVENANCE 提到 sources 为唯一数据源,建议保留整树备查。

### 1.2 冻结输入包 `stem_cell_v2_inputs/`(随数据 DOI 发行)

| 分组 | 文件 | 用途 |
|---|---|---|
| title_pipeline/data/ | analytical_dataset_v3.parquet, appl_id_backfill.parquet, cordis_project_years.parquet, p5_entities.jsonl, style_features.parquet, title_corpus.parquet | 母管道 v3 冻结件(P0E/P1E 输入) |
| title_pipeline/cache/ | emb_{pubmedbert,sapbert,scibert}_{mean,cls}.f16 + meta.json(×9), cordis_durations_v2.parquet | 母管道三模型嵌入与工期表(只读) |
| title_pipeline/output/reports/ | p0_report.json, p1_style_asymmetry.json, p2_report.json | 母管道报告(G1 继承/锚) |
| formal/data/ | nih_all_2017-2026_v2.csv | S26 门基线(08-13 重建) |
| cache_seeds/ | emb_ext_* f16+meta(×9), emb_abs_s28_*(×3), reporter_universe_2014_2016.parquet, s4_entities.jsonl, s4_cui_cache.jsonl, s4_search_cache.jsonl, s4b_umls_dict.json, lca_abs_hits.json(共 18 件) | 播种至 `cache/`(仅补缺) |
| gate_samples_seeds/ | precision_400_annotation_export.csv, precision_400_annotation_export_retest.csv | 腿1 人工标注冻结件 → 播种至 `output/gate_samples/` |
| INPUTS_MANIFEST.json | 输入包自身清单 | 对账 |

仓内镜像基线:`input_manifest_baseline.json`(逐文件 SHA256)→ 首跑复制为
`output/input_manifest.json`,此后 `sc_config.verify_inputs()` 逐件校验。

### 1.3 随仓发行的冻结件(GitHub 侧,已 git 跟踪)

| 文件 | 用途 |
|---|---|
| vocab/vocab_v3.1_2026-07-23.json, vocab_v3.2_2026-07-24.json | 冻结词表 |
| vocab/anchor_unit_tests.json, s23_type_unit_tests.json, s26_flag_unit_tests.json | 锚单测用例 |
| qc/canonical_ledger.json | S31 正典对账基线(610 值,Phase C 已验证) |
| qc/frozen_reports/s26_flag_applicability_audit.json | S26 适用性核查冻结件(播种至 output/reports/) |
| qc/frozen_reports/p0e_pull_summary.json | 2014–2016 拉取对账摘要(P0E --skip-pull 的 G1a 来源;播种至 output/reports/) |
| qc/_build_canonical_ledger.py, _rebuild_nih_v2_csv.py, _*.js | 正典生成器/DOM 回归(检核工具) |
| external/title_pipeline/{config.py, PROVENANCE.md, scripts/p0_data_foundation.py, scripts/p5_entities.py} | 母管道 vendored 纯函数/常量(共享纪律) |

---

## 2. 输出面(工作区产物,gitignored,可全量重算)

### 2.1 data/

| 文件 | 生产者 | 内容 |
|---|---|---|
| s0_corpus.parquet | S0 | 全语料(≈1.28 GB) |
| s12_lexical.parquet | S0 | 词法筛选层(≈1.28 GB) |
| screening_set.parquet | S0/S4/S4B/S4B2/S5 | 筛选集(实体/门特征逐步写入) |
| s4_entities.parquet | S4 | 实体腿 |
| analytical_dataset_v4.parquet | P0E | v4 数据集(v3+2014–2016) |
| nih_2014_2016_records.parquet | P0E | 新 NIH 记录 |
| appl_id_backfill_v4.parquet | P0E | v4 回补表 |
| cordis_project_years_v4.parquet | P0E | CORDIS 项目×年(2014–2026) |
| title_corpus_v4.parquet | P1E | v4 语料(944,065 行) |
| style_features_v4.parquet | P1E | v4 风格特征 |
| screening_groups_v3.parquet | S13 | 三组结构(992,378 行) |
| era_post_s19.parquet | S19 | 时代分层后验(992,378 行) |
| s20_cells.parquet | S20 | 12 格+FY(116,840 行) |
| s23_stem_types.parquet | S23 | stem 类型抽取 |
| s26_genre_flags.parquet | S26 | 22 旗标+并集(992,378 行) |
| s28_abstract_sample.parquet | S28 | 摘要臂抽样 |

### 2.2 cache/(播种 + 运行自生)

| 文件 | 来源 | 用途 |
|---|---|---|
| emb_ext_{pubmedbert,sapbert,scibert}_{mean,cls}.f16 + meta(×9) | cache_seeds 播种(P2E no-op) | P2E 增量嵌入 |
| emb_abs_s28_pubmedbert_mean.f16, emb_abs_s28_detrunc_mean.f16 + meta | cache_seeds 播种 | S28 摘要嵌入 |
| reporter_universe_2014_2016.parquet | cache_seeds 播种 → P0E --skip-pull 消费 | 2014–2016 冻结宇宙 |
| reporter_universe_2014_2016/*.jsonl/.done | P0E(仅在线拉取模式) | 拉取断点缓存(本次未用) |
| s4_entities.jsonl, s4_cui_cache.jsonl, s4_search_cache.jsonl, s4b_umls_dict.json | cache_seeds 播种 | S4 实体缓存 |
| lca_abs_hits.json | cache_seeds 播种 | S17 摘要命中缓存 |
| s21_prog.json | S21 | 对比 checkpoint(指纹守卫) |
| s25_prog.json | S25 | k=200 冻结标签 |
| s26_sw2_prog.json | S26B | 双臂 checkpoint |

### 2.3 output/reports/(单一事实源 JSON/CSV)

| 文件 | 生产者 | 文件 | 生产者 |
|---|---|---|---|
| screening_report.json | S0 | s4_report.json / s4b_report.json | S4 / S4B·S4B2 |
| s5_gates_prep.json | S5 | p0e_report.json, p0e_pull_summary.json(冻结播种) | P0E |
| p1e_report.json | P1E | p2e_report.json | P2E |
| groups_v3_report.json, purge_registry_v3.json | S13 | lca_report.json | S17 |
| l1_precision_report.json | S18B/S18C | era_lca_report.json | S19 |
| s20_cells_report.json | S20 | s21_sw2_main.json, s21_report.json | S21 |
| s25_localization.json, s25_top_themes.csv, s25_report.json | S25 | v31_probes_report.json | S22 |
| s23_stem_types_report.json | S23 | s26_flags_report.json, s26_flag_applicability_audit.json | S26/播种 |
| s26_cluster_audit.csv, s26_cluster_audit.json | S26A | s26_sw2_dual.json, s26_sw2_dual_report.json | S26B |
| s27_robustness_pack.json | S27 | s28_abstract_arm.json | S28 |
| s24_unified_numbers.json | S24 | s29_report.json | S29 |
| s31_reproduction_report.json | S31 | | |

### 2.4 output/gate_samples/(人工标注/门样本)

precision_400.csv, recall_400.csv, false_excl_200.csv, abstract_200.csv,
multilingual_100.csv, d1_acro_full.csv, d1_anchor_400.csv(S0);
leg7_nonhealth_hits.csv, leg6_out_non_en.csv, u4_topics_for_manual.csv(S5);
s4b_out_dict_candidates.csv(S4B/S4B2);purge_registry_v3.csv(S13);
calib_v3_blind.csv, calib_v3_manifest.json(S14);
precision_400_annotation_export.csv, precision_400_annotation_export_retest.csv(播种);
precision_400_annotation_tool.html(S18);precision_400_retest_discordance.csv(S18C);
ANNOTATION_GUIDELINE.md(随仓说明书)。

### 2.5 output/figures + output/tables(S29)

- Fig1–Fig6.eps + Fig1–Fig6.tiff(600dpi)+ captions.md
- P1_tables.docx + Tab1–Tab7.csv

### 2.6 output/checkpoints + output/logs(运行簿记,非数据产物)

- run_state.json(断点状态)+ s0/s12/s3/s4/s4_ner/s4_norm/out.done
- logs/s*.log 与 run_all_resume*.log(可删;`*.pre-fix.bak.json` 为本次修复留档,
  **发行前应剔除**)

---

## 3. GitHub / Zenodo 打包建议

- **GitHub 仓库**(代码+仓内冻结件+文档):根目录全部跟踪文件,含
  `vocab/`、`qc/`(含 `frozen_reports/`)、`external/title_pipeline/`、
  `requirements.txt`、`input_manifest_baseline.json`。`.gitignore` 已排除
  `data/`、`cache/`、`output/`——三者均为可再生产物,不入 Git。
- **Zenodo 数据卷(只读输入)**:`stem_cell_v2_inputs/` 整包 +
  `sources/`(至少 §1.1 所列消费子集;建议整树保留以维持“唯一数据源”溯源)。
  可另设第三卷存放一次完整 `output/` 快照供无重算核查,但非必需。
- **验收锚**:`qc/canonical_ledger.json`(610 值)与
  `output/reports/s31_reproduction_report.json`(`all_pass=true`)成对发布;
  复现者以 S31 一键对账为准。
- **发布前事项**:本次核查产生的 7 个代码/文档改动与新增
  `qc/frozen_reports/s26_flag_applicability_audit.json` 需先提交;删除
  `output/logs/*.pre-fix.bak.json`;在 README 标注 `P0E --skip-pull` 冻结宇宙
  口径(已写入 run_all 步骤标题)。
