# stem_cell 工作区(干细胞全链条比较,2014–2026)

设计文档(单一事实源):`../title_pipeline/STEM_CELL_FULLCHAIN_DESIGN_2026-07-22.md`
(v2.6,§14 全部闭合,2026-07-22 用户下达阶段 0 启动指令)

## 定位

干细胞研究资助组合全链条比较(NIH × EU 框架计划:政策意图→资助组合→
知识产出→临床转化→产业影响)。本工作区依托 title_pipeline 的数据与仪器
(**只读引用**,SHA 基线),扩展时间窗至 2014–2026(主口径 2014–2025
完整年,2026 不完整年旗标)。

## 阶段 0(先行阻断,本目录当前内容)

| 步骤 | 脚本 | 内容 | 门 |
|---|---|---|---|
| P0E | `scripts/p0e_nih_backfill.py` | NIH 2014–2016 RePORTER 回补 → analytical_dataset_v4(v3 冻结不动,新文件) | **G1 重验**:逐年对账 ±200;appl_id 结构完备;tier 规则 v3 复现率 ≥0.999;零未解截断 |
| P1E | `scripts/p1e_corpus_extend.py` | title_corpus_v4(v3 原序+新行追加,行位兼容断言)+ 风格特征增量 | — |
| P2E | `scripts/p2e_embed_extend.py` | 新唯一文本(delta)三模型嵌入增量,commit 锁母管道登记值;行级混合装配 | — |

运行:`python run_all.py --list` / `python run_all.py`(顺序执行)。
长跑步骤经 run_all 心跳监控;断点续跑内建于各脚本。

## 纪律(继承 title_pipeline)

- 只读输入:`sc_config.READONLY_INPUTS`(title_pipeline 产物 + cordis_data
  正本 + formal combined_clean),SHA256 基线 `output/input_manifest.json`;
  `--rebaseline` 仅限输入清单新增并登记理由(P8 纪律)。
- 新产物一律写本目录(data/cache/output),**不回写任何只读输入**。
- 报告数字运行时计算,禁硬编码;质量门不过即停(退出码 5)。
- 外部数据源新引入须先过设计 §11.1-A 分级登记再入库(合规边界)。
- data/cache/output 不入 git。

## 关键口径

- 时代 = **框架归属**(combined_clean.source),非起始年(D5,设计 §3.2)。
- 主分析口径 = 2014–2025;2026 旗标(is_incomplete_year);CORDIS 2027
  起始项目不入窗。
- NIH 新记录 join_confidence = native_api(API 原生 appl_id,无 join 不确定性)。
- 金额交叉核验:2017–2026 继承 v3 的 0.999834;2014–2016 无本地独立源
  (ExPORTER 2026-07-22 实测 DNS 不可达),降级声明见 p0e_report.json。
