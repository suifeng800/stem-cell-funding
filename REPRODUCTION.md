# REPRODUCTION — 审稿人复现指南

本指南面向从 GitHub / Zenodo 完整下载后的**最小步骤复现**。两个动作:

```bash
python prepare.py          # 第 1 步:一次性准备(依赖/路径/SHA 校验)
python run_all.py --fresh  # 第 2 步:清空可再生产物 → 播种 → 全链复跑
```

全链 29 步,CPU 约 8–9 小时;结束后以 `output/reports/s31_reproduction_report.json`
的 `all_pass=true`(610 个正典值 0 mismatch)为验收标准。

---

## 0. 下载与目录布局

三个来源,解包后建议与本仓同级:

```text
<任意目录>/
  stem_cell_v2/             # 本仓(GitHub:代码+词表+canonical ledger+冻结报告件)
  stem_cell_v2_inputs/      # 冻结输入包(Zenodo 数据卷)
  sources/                  # 原始数据源(Zenodo 数据卷;仅 §INPUT_OUTPUT_INVENTORY 所列消费子集必选)
  <可选> stem_cell_v2_products/   # 中间可再生产物快照(如需选择性复现,解包进仓内 data/cache/output)
```

若目录不叫上述名字,用环境变量指出:
`STEM_CELL_INPUTS` / `STEM_CELL_SOURCES`;`prepare.py` 会优先读这两个变量。
输入/输出全量清单见 `INPUT_OUTPUT_INVENTORY.md`。

## 1. 第 1 步:准备(一次性)

```bash
cd stem_cell_v2
python prepare.py
```

执行内容,全部幂等可重跑:

1. 检查 Python 3.12;
2. `pip install -r requirements.txt` + 下载 `en_ner_bc5cdr_md`(已满足则跳过;
   依赖已装好可加 `--skip-deps`);
3. 定位并校验 `stem_cell_v2_inputs` 与 `sources`,写入本地 `repro.env.json`;
4. 用随仓基线 `input_manifest_baseline.json` 校验全部冻结输入的 SHA256。

成功会打印“准备完成”。依赖安装是本指南唯一可能需要联网的步骤;运行期
不需要联网(冻结种子路径:P2E no-op、S4 零 UTS 请求、S28 用播种嵌入)。

## 2. 第 2 步:全链复跑

```bash
python run_all.py --fresh
```

`--fresh` 先清空仓内可再生产物(`data/ cache/ output/`),再自动播种冻结种子、
校验输入,然后从 S0 跑到 S31。它**不会**动 `.git`、`stem_cell_v2_inputs`、
`sources`。

- 每步日志:`output/logs/sXX.log`(UTF-8);总日志可用
  `python run_all.py --fresh 2>&1 | Tee-Object output\logs\run_full.log`。
- S16 显示“未实现(桩)”并以退出码 3 记录——R4 已废止人标校准,属预期,不是失败。
- S21(约 3.3 h)与 S26B(约 3.1 h)是纯耗时,不是卡死。
- 中断后继续:`python run_all.py --from <SXX>`;强制重算某步:`--force <SXX>`。
- 想先看步清单与状态:`python run_all.py --list`。

## 3. 验收

```bash
python -c "import json; d=json.load(open(r'output/reports/s31_reproduction_report.json', encoding='utf-8')); print(d['all_pass'], sum(e['n_values'] for e in d['steps'].values()))"
```

预期输出 `True 610`;同时 `python run_all.py --list` 中除 S16 外全部 `ok`。

## 4. 单独复现锚(不重算全链)

中间产物快照已解包进仓内 `data/ cache/ output/` 时,可直接:

```bash
python run_all.py --steps S29   # 图表/表格单独复现(6 图 EPS+TIFF600+7 表)
python run_all.py --steps S31   # 只对随包中间产物做 610 值正典对账(快速验收)
```

S29 是“图表单独复现”的正式锚;S31 是“随包产物即发布结果来源”的快速对账锚。

## 5. 选择性运行(按需)

中间产物快照在仓内时,`--steps` 可直接运行任意单步;未解包快照时,须先补齐
前置(表中列出的产物须已存在)。下表为常用单步及其前置:

| 步骤 | 命令 | 前置产物 | 说明 |
|---|---|---|---|
| S0 | `run_all.py --steps S0` | 仅 sources | 语料+筛选集,≈6.5 min |
| S4 | `run_all.py --steps S4` | S0 | 实体腿;冻结缓存全命中时无需 UMLS_API_KEY |
| S4B,S4B2 | `run_all.py --steps S4B,S4B2` | S4 | 实体词典审计/修正 |
| S5 | `run_all.py --steps S5` | S4B2 | 质量门预备 |
| P0E,P1E,P2E | `run_all.py --steps P0E,P1E,P2E` | 冻结种子(cache) | v4 数据集/语料/增量嵌入 |
| S13 | `run_all.py --steps S13` | S0,S4,S5 | 三组结构 |
| S14 | `run_all.py --steps S14` | S13 | 校准样本 |
| S16 | `run_all.py --steps S16` | 无 | R4 废止桩,恒按 not_implemented 退出 |
| S17 | `run_all.py --steps S17` | S13 | L3 潜类别 |
| S18,S18B,S18C | `run_all.py --steps S18,S18B,S18C` | S17+人标播种件 | 标注工具/腿1 精度/retest κ |
| S19,S20 | `run_all.py --steps S19,S20` | S13 | 时代分层/格子装配 |
| S21 | `run_all.py --steps S21` | S20,P2E | SW2 主比较,≈3.3 h |
| S25 | `run_all.py --steps S25` | S21 | 定位分析 |
| S23 | `run_all.py --steps S23` | S0,S13,S20 | stem 类型抽取(s20_cells=S3 宇宙) |
| S26,S26A,S26B | `run_all.py --steps S26,S26A,S26B` | S0,S20,S21,S25 | 体裁旗标/簇归因/双臂(≈3.1 h) |
| S27 | `run_all.py --steps S27` | S21,S26,S26B | 稳健性打包 |
| S28 | `run_all.py --steps S28` | S20,S21+sources 摘要批次 | 摘要臂,≈19 min |
| S24 | `run_all.py --steps S24` | S26,S26A,S26B,S27,S28 | 统一数字表 |
| S29 | `run_all.py --steps S29` | S24+全部报告 | 图表(单列锚) |
| S31 | `run_all.py --steps S31` | 全部报告+run_state | 610 值对账(单列锚) |

直接 `python scripts/<step>.py` 只适合已具备全部前置且由 `run_all` 完成播种后的
场景;推荐一律经 `run_all --steps`(它自动播种并记录状态)。

## 6. 常见问题

- `[run_all] 输入校验失败`:下载包不完整或 SHA 不符;重跑 `python prepare.py` 看明细。
- 某步 `[失败] exit=N`:看 `output/logs/sXX.log`;修复后 `python run_all.py --from SXX` 续跑。
- 步骤状态停在 `running`(被强杀):直接重跑同一条命令即可。
- 想强制从头重算而非续跑:用 `--fresh`;想重算单步但保留其余产物:先删该步
  `output/reports` 对应产物与 `cache` 对应 checkpoint,再用 `--force SXX`。

## 7. 敏感性臂(rescreen 分支,v3.3)

master(正典,v3.2 词表)之外,本仓另有一个 `rescreen` 分支承载 v3.3 敏感性臂。
两分支共用同一套 `prepare.py` 与冻结输入包,只有代码/词表/守卫随分支切换:

```bash
git checkout rescreen
python prepare.py --skip-deps      # 依赖已装;冷机首次用 python prepare.py(含装依赖)
python scripts/rescreen_clean.py   # 清 rescreen 干链可再生产物(保留 P0E–P2E 与 inherited 冻结报告)
set STEM_CELL_V30_ROOT=<DOI-3 v3.0 baseline dir>   # Windows;macOS/Linux: export STEM_CELL_V30_ROOT=...
python run_all.py --steps S0,S5,S13,S17,S18D,S19,S20,S21,S30,S23,S31B --force S0,S5,S13,S17,S18D,S19,S20,S21,S30,S23,S31B
```

说明:

- 执行顺序纪律:`run_all` 按 STEPS 注册表顺序执行,`--steps` 的逗号书写顺序
  不决定执行顺序(只作集合筛选)。官方干链顺序即上条命令顺序:
  S0,S5,S13,S17,**S18D**,S19,S20,S21,S30,**S23**,S31B——S18D 只依赖 S17 的
  v3.3 L3 后验、S30 只依赖至 S21 且不依赖 S23、S23 消费 s20_cells 故在 S20 之后、
  S31B 最后做全链对账,与该数据流一致。
- 验收干链 = S0/S5/S13/S17/**S18D**/S19/S20/S21/S30/**S23** + S31B。**S23 不可省**:
  它是 v3.3 类型层,canonical_ledger_v33 的 S23 条目依赖 `s23_stem_types_report.json`
  (冷跑不重生成则 S31B 必 FAIL)。P0E–P2E 产物(title_corpus_v4、emb_ext)与词表无关,
  直接复用 master 已验收产物,不重跑。
- **清件边界**:`rescreen_clean.py` 只删上述干链的可再生产物 + run_state/checkpoints/
  logs;保留 P0E–P2E 产物、inherited v3.0 冻结报告、gate_samples 播种件与冻结输入。
  **勿用 `--fresh`**:它会连 P0E–P2E 与 inherited 报告一并清掉且无种子回填,属
  master 线专用(2026-08-17 实测确认)。
- 冷工作区(首次):rescreen 干链对 P0E–P2E 的**唯一依赖=`data/title_corpus_v4.parquet`**
  (s21_sw2.py 消费;emb_ext 已由 cache_seeds 播种在包内)。缺该件时二选一:
  ①数据包补这 1 件(推荐,单命令冷启动);②离线再生 `run_all.py --steps P0E,P1E`
  (P0E 用 cache_seeds/reporter_universe_2014_2016.parquet,--skip-pull 内置;全程无需
  HF 联网,P2E 不必跑)。其余 v4 产物(style_features_v4/analytical_dataset_v4/
  appl_id_backfill_v4/cordis_project_years_v4/nih_2014_2016_records)rescreen 链零消费。
  prepare 的 inputs/sources 定位已对齐 sc_config 默认(env → 仓同级 →
  `D:\education\sources` / `D:\education\fund\stem_cell_v2_inputs`)。
- S0 的脚本级断点(s0/s12/s3/out.done)包含在 `rescreen_clean.py` 的 `*.done` 清理内,
  无需单独手删。
- S30 读取 v3.0 冻结基线:**必须设置** `STEM_CELL_V30_ROOT` 指向 DOI-3 提供的冻结
  v3.0 基线目录(五份 report JSON + era_post_s19/screening_set/
  screening_groups_v3/s0_corpus 四件 parquet + vocab_v3.1);S30 已铸版(2026-08-18):
  缺 env 或缺任一基线件即非零退出,不再有本机默认值。
- 验收判据=值级对账归档 v3.3 数字(delta 报告 A–H;剔除 generated_at/elapsed_min/
  write_note 等易变键),不等同于 S31 正典对账。
- **冻结清单(发行前置,2026-08-18 终版)**:
  1. **数据包补 1 件 `title_corpus_v4.parquet`**(已入 inputs 包;DOI-2 亦含同哈希件,
     解包后须置于 `title_pipeline/data/`);
  2. **DOI-3 终版清单(26 件/5 卷,2026-08-18)**:master 增量 6 件、V30 基线 5 报告
     +4 parquet(自 DOI-2)+vocab_v3.1、rescreen 冻结词表 v3.2/v3.3、legacy 敏感性
     臂证据 2 件、S31B inherited v3.0 报告 10 件;卷内路径带目标根前缀,重建图以
     DOI-3 `README.md`/`PROVENANCE.json` 为准;
  3. **inherited 恢复步骤**:DOI-3 第五卷 `stem_cell_v2_inherited/output/reports/*`
     解入本仓 `output/reports/` 后方可跑 S31B(该 10 件不在任何 git 历史,旧仓同名件
     为另一版本,不可代);
  4. **S30 铸版(已完成,2026-08-18)**:已去本地默认值,缺 env 或缺基线件即非零退出;
  5. **完结 tag(2026-08-18)=`v3.3-arm-freeze-20260818`**:S30 delta A–H 值级归档见
     `FREEZE_manifest_v33.json`;S31B all_pass(17 步/13 门/634 值/链异常 0)落档。
- **κ 裁定(2026-08-17,E10):rescreen 臂不做第三轮人标,无 κ 门**——S18D
  用冻结 400 人标对 v3.3 机器分类重算精度(不重标);S18C′/retest_v33 删除。
  归因勘正:消费入 v3.3 六守卫的是 **round-1 精度战役(07-27)的 7 条 FALSE
  归因(TIC×3/reprog×3/SCAP×1)**,首轮重标 κ=1.0000 零不符仅证标签稳定、
  无可消费之物。**S18D/S31B/v3.3 ledger 三件前置已于 2026-08-17 落地**
  (见 ERRATA E12;S31B 实测 PASS)——κ 等待已消除且最终一键前置已齐。本分支
  不打 master 的 `v2.0-p1-canon-20260815` 完结 tag 前均为 WIP。
