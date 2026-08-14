# PROVENANCE — 冻结输入溯源登记册(stem_cell_v2)

> 纪律:**`D:\education\sources` 为唯一数据源**;本册逐件登记全部冻结输入的
> 派生链(sources 子集 → 经手脚本 → 产出时刻 → SHA)。「直取」= 字节级等同
> sources 件;「派生」= 给出可复查的产出脚本(母管道脚本收录于
> `external/title_pipeline/` 作证据)。SHA 前缀与随仓基线
> `input_manifest_baseline.json` 一致(全量 64 位在彼)。

## A 组:sources 直取(字节级等同,已验证)

| 键 | 文件 | SHA16 | 验证 |
|---|---|---|---|
| cordis_topics_h2020 | sources/cordis/h2020_extracted/topics.csv | 19043356a10a2e64 | 与旧 cordis_data 副本逐位一致(08-13) |
| cordis_topics_horizon | sources/cordis/horizon_extracted/topics.csv | b05d7025bd28f30a | 同上 |

## B 组:sources 派生 · 重建件(2026-08-13 用户裁定)

| 键 | 文件 | SHA16 | 派生链 |
|---|---|---|---|
| formal_nih_v2 | formal/data/nih_all_2017-2026_v2.csv | 7a0e0b60b04406f8 | sources/nih/reporter_universe_2017_2026(418 件,07-20 拉取)appl_id 首见去重 → 732,707 行 + backfill_applid_24fields/abstracts_2017_2026(1,466 批)摘要左连;层级列规则=TIER1_ACT(对旧件 731,185/731,185 逐位复现验证)。旧件(与宇宙差 1,522 条)裁定错误,隔离于 F:。S26 门锚随之勘误:procurement 1,438→1,452、capacity 707 不变 |

## C 组:sources 派生 · 母管道(title_pipeline)冻结件(19 件)

产出脚本收录于 `external/title_pipeline/scripts/p*.py`(vendored 拷贝,派生证据);
全部生成于 2026-07-20→07-21(GPU 可用期)。

| 键 | SHA16 | 产出时刻 | 产出脚本 | 直接输入 |
|---|---|---|---|---|
| tp_analytical_v3 | 1df4325f533d54aa | 07-20 07:26 | p0_data_foundation.py | 旧 v2 csv(NIH 侧)+combined_clean(CORDIS 侧)——见血统注记①② |
| tp_appl_id_backfill | 3317e5e4e252631a | 07-20 07:26 | p0 | RePORTER 按财年拉取;等价件=sources/nih/backfill_applid_24fields |
| tp_cordis_project_years | a1c1154611bdc8e1 | 07-20 07:26 | p0 | combined_clean ← sources/cordis 两框架 project.csv |
| tp_cordis_durations | 79a6e8ac170b5ce3 | 07-20 07:23 | p0/p6 工期派生 | 同上 |
| tp_title_corpus | c1d4e63b52182bc1 | 07-21 13:21 | p1_title_corpus.py | tp_analytical_v3 |
| tp_style_features | d403d9c2246506e0 | 07-21 13:21 | p1 | tp_title_corpus |
| tp_emb_pubmedbert_{mean,cls} | 26425341/cacbdbc8 | 07-21 14:58 | p2_embed.py | tp_title_corpus;pubmedbert 快照(仪器,钉 hash) |
| tp_emb_sapbert_{mean,cls} | 57347894/852b8d1c | 07-21 16:33 | p2_embed.py | 同上;SapBERT |
| tp_emb_scibert_{mean,cls} | ad639f50/cdc32d4f | 07-21 18:12 | p2_embed.py | 同上;SciBERT |
| tp_emb_meta_*(×3) | 8d98a09c/1e736d2f/cb08834d | 同各模型 | p2_embed.py | 嵌入 meta(模型版本/维度/行序) |
| tp_p5_entities | fad8ccc0cb01be27 | 07-21 23:34 | p5_entities.py | tp_title_corpus(NER) |
| tp_p0_report | b10e150b051868b5 | 07-21 12:38 | p0 | 自证报告 |
| tp_p1_style | 952304e8f20b9f64 | 07-21 13:21 | p1 | 自证报告 |
| tp_p2_report | 31015203765c500b | 07-21 18:13 | p2 | 自证报告 |

## D 组:冻结种子中间件(cache_seeds/,18 件)

stem_cell 自有;2026-07-30 GPU 期算自 sources 文本;随包发行,运行时播种至
工作区 `cache/`(仅补缺)。无 GPU 环境下为 P2E/S4/S28 回放校验的前提。

| 件 | 派生链 |
|---|---|
| emb_ext_{pubmedbert,sapbert,scibert}_{mean,cls}.f16 + meta(×9) | P2E 嵌入增量:sources 2014–2016 回补文本三模型 mean+CLS |
| emb_abs_s28_*(×3) | S28 摘要臂:sources 摘要批次抽样文本嵌入(含 detrunc 反事实臂) |
| s4_entities.jsonl / s4_cui_cache.jsonl / s4_search_cache.jsonl / s4b_umls_dict.json | S4 实体腿:BC5CDR NER + UMLS 归一化缓存(播种后零 UTS 请求) |
| lca_abs_hits.json | S17/S19 摘要命中缓存(源自 sources 摘要批次) |
| reporter_universe_2014_2016.parquet | P0E 用的 2014–2016 宇宙缓存(源自 sources/nih/reporter_universe_2014_2016) |

另:仓内 `qc/frozen_reports/` 随版发行两件冻结报告,运行时由 seed_cache 仅补缺
播种至 `output/reports/`:

- `s26_flag_applicability_audit.json`(2026-07-30 体裁旗标适用性核查,SHA
  `1b7f14a4…`)——S26 以其存在性+SHA 登记为输入(不重导);
- `p0e_pull_summary.json`(2026-07-23 2014–2016 宇宙拉取对账摘要,SHA
  `c5c61e10…`)——P0E `--skip-pull` 路径的 G1a 逐年对账 parent_totals 来源
  (冻结宇宙种子由此摘要派生,逐年差 8/6/5,阈值 ±200)。

## E 组:人工标注冻结件(gate_samples_seeds/,2 件)

人判产物,不可机器重导,随包发行;运行时播种至 `output/gate_samples/`,
供 S18B(round-1 精度)/S18C(retest κ)链内评分。

| 件 | 内容 | 锚值 |
|---|---|---|
| precision_400_annotation_export.csv | 腿1 round-1 人标 400 行(2026-07-27) | 精度 0.9825,Wilson [0.9643, 0.9915] |
| precision_400_annotation_export_retest.csv | 前 100 条 14 天后重标(2026-08-10) | κ=1.0000,零不符,间隔 14.02 天 |

## 血统注记(必须随册披露的两条)

**注记①(tp 产品 NIH 侧经旧 v2 csv 派生,带 1,522 条粒度缺口)**:旧 v2 csv 为
07-18 时代拉取所建(731,185 行),07-20 宇宙重拉后唯一 appl_id 为 732,707。
**影响面实证**:stem_cell 主语料 s0_corpus 由 S0 从 sources 宇宙(07-20 全粒度)
直接构建(08-13 重导与归档逐位一致),论文全部数字出自该干净主线;v3/v4 粒度
缺口仅触派生簿记,S21 桥覆盖门实证有界(99.6979% ≥ 99.5% 阈,353 条未中);
S26 的 v3 门基线为 NIH-only 口径。

**注记②(tp 产品 CORDIS 侧经 combined_clean.csv 派生,该件系 08-13 用户隔离件)**:
combined_clean 存在双版本(cordis_data 件 f532aec5 ≠ formal 件 548743f8),
原件均有小错误禁用。影响面:同注记①,论文数字不经此路。**本链零脚本消费
该件(已从登记册出册);其 sources 重导+对撞归收尾审计。**

## 不入册说明

- **键数沿革**(08-14 发表级验收整改留痕):staging 清单 38 键 → 随仓基线 41 键
  (+2 人工标注件;cordis topics 2 键直取 sources 在册)→ **42 键**(+formal_nih_v2
  入 SHA 预检面——S26 门基线文件,08-14 验收发现遗漏即补)。权威清单=仓内
  `input_manifest_baseline.json`;输入包内 `INPUTS_MANIFEST.json` 为其同步副本。
- **链内自生件**(s0_corpus/s12_lexical/screening_set/groups_v3/P0E/P1E 产物等):
  一键跑通时从 sources+本册冻结件现场重导,非输入,不入册。
- **模型权重**(pubmedbert/sapbert/scibert/BC5CDR):计算仪器非数据源,
  钉版本+hash 登记(见 requirements.txt 与 emb meta)。
