# stem_cell_v2 — 干细胞资助组合双层分析(复现包:master 正典 + rescreen 敏感性臂)

**正典(master)**:以 `D:\education\sources` 为唯一原始数据源,经 29 步链端到端重算并与
正典值(canonical ledger,610 值)逐值对账。**敏感性臂(rescreen)**:v3.3 冻结词表重筛
干链 S0,S5,S13,S17,S18D,S19,S20,S21,S30,S23,S31B,以 S31B 全链对账
(17 步/13 门/634 值)验收。全部冻结中间件溯源见 `PROVENANCE.md`,勘误见 `ERRATA.md`。

## 布局

```
fund/
  stem_cell_v2/            本仓(代码 + 词表 + canonical ledger + 分支冻结清单)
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
  - `STEM_CELL_V30_ROOT`(rescreen 臂 S30 必设,无默认)— 指向 DOI-3 提供的
    冻结 v3.0 基线目录(五报告 + 四 parquet + vocab_v3.1)
  - `UMLS_API_KEY`(S4 需要;播种缓存后零 UTS 请求,离线占位值即可)

## 一键复现(两分支)

master 正典(canon tag):

```bash
git checkout v2.0-p1-canon-20260818
python prepare.py --skip-deps      # 冷机首次用 python prepare.py(含装依赖)
python run_all.py --fresh          # 全链;验收=S31 all_pass(610 值对账)
```

rescreen 敏感性臂(完结 tag;DOI-3 第五卷 `stem_cell_v2_inherited/output/reports/*`
须先解入本仓 `output/reports/`,该 10 件不在任何 git 历史):

```bash
git checkout v3.3-arm-freeze-20260818
python prepare.py --skip-deps
python scripts/rescreen_clean.py
set STEM_CELL_V30_ROOT=<DOI-3 v3.0 baseline dir>   # macOS/Linux: export STEM_CELL_V30_ROOT=...
python run_all.py --steps S0,S5,S13,S17,S18D,S19,S20,S21,S30,S23,S31B --force S0,S5,S13,S17,S18D,S19,S20,S21,S30,S23,S31B
# 验收=S31B all_pass;执行顺序纪律与依赖依据见 REPRODUCTION.md §7
```

启动时自动:输入清单 SHA 校验(随仓基线 `input_manifest_baseline.json`)→
冻结种子播种(仅补缺)→ 逐步执行。断点续跑:`python run_all.py --from S13`;
单步重跑:`--force S13`;步清单:`--list`;从零全链:`--fresh`。

> 运维注记(08-14 整改实证):**改动 `sc_config.READONLY_INPUTS` 后,须先删
> `output/input_manifest.json` 运行时副本再运行**——该校验以它为基线,旧副本会把
> 新增键误判为"只读输入被改动"。随仓基线本身不受影响(仅无基线时才被拷贝采用)。

## 验收

正典(2026-08-15 全链复跑):S31 `all_pass=true`,canonical ledger 610 值
0 mismatch / 0 missing;链状态 28 步 ok + S16 not_implemented(R4 废止桩,预期)。
2026-08-18 GitHub Release v2.0.0 铸版仅回灌基础设施(E13/E16/run_all --list)与元数据,
正典数值不变;canon tag=`v2.0-p1-canon-20260818`,冻结清单见 `FREEZE_manifest.json`。

敏感性臂(2026-08-18):S31B `all_pass=true`,17 步/13 门布尔/634 值、链异常 0;
干链 11 步全 ok(run_state 严格递增)。完结 tag=`v3.3-arm-freeze-20260818`;
S30 delta A–H 值级归档见 `FREEZE_manifest_v33.json`(freeze.commit=64c8248)。

主要步时长参考(CPU):S0 ~80 min、S17/S19 各 ~30 min、S21 ~3.3 h、
S26B ~3 h、S28 ~28 min,其余分钟级。

## 目录说明

- `scripts/` 链步脚本(正典 S0→S31;rescreen 另有 S30/S31B;`_l1_*.py` 为腿1 评分)
- `vocab/` 冻结词表 master v3.1/v3.2、rescreen v3.3 + 锚单测;`qc/` 两个 canonical
  ledger 与其生成器、DOM 回归、冻结清单生成器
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
