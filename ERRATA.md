# ERRATA — 对旧公开件的勘误台账(stem_cell_v2)

本仓取代旧公开件:DOI-1(代码仓 v1.0.1 及以前)与 DOI-2(数据包 2026-08-11 卷)。
以下缺陷均于 2026-08-13/14 Phase C 全链复现战役中实证定位,本仓已逐项修复。
**已发表数字全部不受影响**(正典产物均生成于各事故之前;Phase C 全链重跑
与正典逐位一致,S21 57 值 / S26B 833 值 max|Δ|=0)。

## DOI-1(代码侧)

| # | 缺陷 | 实证 | v2 修复 |
|---|---|---|---|
| E1 | s0 TOPIC_A 为 07-25 词组级修复版,与 07-23 生产产物(子串版语义)脱节——净跑 S13 组籍漂移(G1 +2,034、topic_purged 1,857→0) | 变体重算全命中归档向量(_diag/result_guarded_substr.json) | 生产语义基线化(子串版),注释留证 |
| E2 | 08-10 s12 恢复稿误采 bare T1_REPROG 语义(生产=守卫版;恢复稿证据 L1 三人组实中 STEM_CTX 子串:mesenchymal 词面、Systems/systemic 含 stem) | 生产 screening_set 实测 hit_t1=551 vs bare 2,586 | s0 恢复守卫版;v1 锚单测 TOPIC_A 用例改按 S13 清除层评估(S22 探针3) |
| E3 | S16 无尾逗号 bug | 08-12 沙盒首跑即崩 | 已修(08-12) |
| E4 | S13 断言失败静默 exit 0,run_all 误标 ok 放行下游 | 08-13 错组事件 | S13 断言失败非零退出 |
| E5 | 防覆写守卫只看「产物在库+checkpoint 完成」,输入版本切换后误留旧件(S27′ 短路假象、S21 回放两役) | 两役实证 | s21/s25/s26b/s27 全改输入指纹判据(size+头尾内容哈希,耐 mtime) |
| E6 | pandas 3.0.3 + fastparquet 2026.5 环境:fastparquet 读回 string[pyarrow],比较产 bool[pyarrow],其 writer 拒写(S20 崩溃) | 微测定界:仅 bool[pyarrow] 炸 | s13/s20 归一化 shim(值中立)+ 环境逐位钉版 |
| E7 | s0 等脚本反斜杠路径字面量,非跨平台 | 08-12 已记 | 全部改 os.path.join;源根走 STEM_CELL_SOURCES 环境变量 |
| E8 | run_all 在 GBK 控制台打印 ↔/≥ 等字符即 UnicodeEncodeError | 08-14 --list 实测 | 启动 stdout/stderr 重配 UTF-8 |
| E9 | v1.0.1 HEAD 含 v3.3 重筛词表/脚本与 v3.1 时代冻结报告并存(KI-1 已登记) | 08-12 发现 | v2 只含生产复现主线;v3.3 属重筛支线不入本仓 |

## DOI-2(数据侧)

| # | 缺陷 | 实证 | v2 处置 |
|---|---|---|---|
| D1 | **vol19 s12_lexical.parquet 系 08-10 误恢复件**(bare 语义,hit_t1=2,586≠生产 551;与同包 screening_set 自相矛盾;SHA dca9b1d9 对撞实锤) | 08-13 对撞 | s12 为链内自生件,一键重导即正;不入新数据包 |
| D2 | **S26 门基线 nih_all_2017-2026_v2.csv 未入 DOI-2**,公开复现者无法跑 S26 门;且该件本身有构建缺陷(与宇宙差 1,522 条) | PROVENANCE 8,128 件无此件;宇宙对撞 | 已从 sources 重建(732,707 行+appl_id 首列),随新数据包发行,SHA 7a0e0b60 |
| D3 | DOI-2 README「P0E 快照随 DOI-2」句不实 | 08-12 已记 | 新数据包 README 重写 |
| D4 | formal/cordis_data 原件均有小错误(用户裁定隔离):combined_clean 双版本 skew 等 | 08-13 用户裁定 | 本链零消费件出册;combined_clean 待 sources 重导对撞(收尾审计) |

## 处置总原则

- 旧 DOI 版本不篡改:Zenodo 发新版本,旧版挂勘误链注指向本台账。
- 本仓 = 修复后的可复现基线;S31 复现报告为一键验收证据。

## rescreen 分支裁定(2026-08-17)

| # | 事项 | 实证 | 裁定 |
|---|---|---|---|
| E10 | rescreen 完成路径原设"κ(≈08-25)后:retest_v33→S18B′/S18C′→v3.3 ledger+S31′→完结 tag" | `_l1_retest_kappa.py` 自述"E7′ 单人协议,描述性非门";首轮重标 κ=1.0000/0 不符(14.02 天)仅证标签稳定;s18 标注工具无词表版本依赖(真值判据不变);v3.3 六守卫消费的是 **round-1 精度战役(07-27)的 7 条 FALSE 归因(TIC×3/reprog×3/SCAP×1)**,非重标 | **删除 S18C′/retest_v33 与"κ 后"gating**;S18D 复用冻结 400 人标对 v3.3 重算精度;完结条件=prepare→--fresh→S0,S5,S13,S17,S19,S20,S21,S30+S18D+v3.3 ledger+S31B all_pass;κ 等待消除但 **S31B+inherited 落地仍为最终一键前置** |
| E11 | 旧工作区 stem_cell_rescreen 存 08-11 v3.3 战役 round-1 产物(precision_400_annotation_export_v33.csv + l1_precision_report_v33.json;新样本 400 标全 true,precision 1.0 [0.9905,1.0]) | 与 E10 的 S18B′(旧冻结 400 人标 × v3.3 机器分类)样本不同 | 两件分属不同"precision",勿混引;E10 口径以 S18B′(冻结 400)为准,旧 v33 产物为战役草案 |
| E12 | 三件前置落地(2026-08-17):①S18D 接线为 Step(`s18d_precision_v33.py` → `_l1_precision.py` v3.3,冻结 400 人标 × v3.3 L3,产物 `l1_precision_report_v33.json`:precision 0.9825[0.9643,0.9915]、L3 0.9533、差 +0.0292 同向保守);②`qc/canonical_ledger_v33.json`(17 步 634 值 13 门;inherited 9 步标 v3.0);③S31B 落地(`s31b_reproduction_report.py`,产物 `s31b_reproduction_report.json`) | S31B 实测:17 步/13 门布尔/634 值对账全过、链状态异常 0、总判 PASS | 一键口径见 E13;另登记:annotation_export×precision_400.csv 的 record_id 仅 11/400 相交(rescreen 重生了 sample),只影响 `_l1_precision.py` 的 FALSE 归因**控制台打印**(fa_block 为冻结 pids、precision/L3 为聚合量),不影响任何落盘报告,收尾审计厘清键语义 |
| E13 | 一键复现契约核查(2026-08-17)发现三处会中断或失真的问题:①prepare.py 的 sources/inputs 定位与 sc_config 默认不一致(本机 sources 在 `D:\education\sources`,prepare 只查仓同级 → exit=2);②一键命令漏 S23(ledger S23 条目依赖其产物,冷跑必 FAIL);③`--fresh` 会清掉 P0E–P2E 产物与 inherited v3.0 冻结报告且无种子回填,rescreen 线不可用 | prepare 实跑 exit=2 复现;ledger S23 依赖实测;--fresh 语义=清 data/cache/output 全部 | ①prepare 解析对齐 sc_config 默认;②命令补 S23;③新增 `rescreen_clean.py` 只清 rescreen 干链可再生产物(保留 P0E–P2E 与 inherited);最终一键=`prepare.py` → `python scripts/rescreen_clean.py` → `run_all.py --steps S0,S5,S13,S17,S18D,S19,S20,S21,S30,S23,S31B --force …` |
| E14 | 冻结清单钉一句(2026-08-17):**数据包补 1 件 `title_corpus_v4.parquet`;DOI-3 基线 5+4+1 件以 `STEM_CELL_V30_ROOT` 引用** | 实测:s21 是 rescreen 干链唯一消费 v4 的脚本(仅 title_corpus_v4;emb_ext 由 cache_seeds 播种);S30 的 V30 侧实际读 5 报告+4 parquet(era_post_s19/screening_set/screening_groups_v3/s0_corpus)+vocab_v3.1 | 见 REPRODUCTION §7 冻结清单;S30 铸版(去本地默认值)随冻结执行 |
| E15 | DOI-3 首版打包发表级复核(2026-08-18)发现三处须修:①vol04 裸前缀路径无根上下文,legacy `output/reports/l1_precision_report_v33.json` 与 S18D 正式同名报告存在解包覆盖风险,且 master LF v3.1 会替换 rescreen CRLF v3.1 致 S23 记录哈希漂移;②S31B 所读 inherited v3.0 报告(10 件)不在任何 git 历史(旧仓 v1.0.1/master 同名件为另一版本、phase0-baseline 无 reports),冷启动必 FAIL;③repo 基线 `input_manifest_baseline.json` 与 `sc_config` 均缺 `tp_title_corpus_v4` | ①tar 头中性化已验;legacy 报告名/值对撞与 v3.1 行尾差实锤;②10 件 rescreen 工作区副本 SHA 与旧仓全对不上、S31B 以 rescreen 版 all_pass;③baseline 43 键无 v4 实锤 | 重打包:路径前缀化(stem_cell_v2_inputs/stem_cell_v30_root/stem_cell_v2_rescreen/legacy_campaign_v33/stem_cell_v2_inherited)+第 5 卷归档 inherited 10 件+role/target_root+重建图;sc_config 与 baseline 补 tp_title_corpus_v4;§7 更新终版清单与恢复步骤 |
| E16 | 深挖复核(2026-08-18)发现本机 `stem_cell_v2_inputs/INPUTS_MANIFEST.json`(当时 43 键)缺 `cordis_field_shift_errata`,与 `READONLY_INPUTS`/仓内基线(44 键)漂移 → 本机 prepare 严格校验必然 FAIL | prepare 语义复刻:唯一 problem=该键 sha mismatch vs manifest;44 件全量哈希 0 失败;vol05 解包复刻 S31B 9 inherited 步 301 项 0 失败;10 件 blob 在 v2 全历史 0 命中;生成器 worktree=提交 blob | inputs 清单补该外部件条目(现 44 键);`verify_inputs` 增加"本地清单缺键时回退仓内 baseline"防御;其余维持 |
| E17 | rescreen 完结 tag 前置落地(2026-08-18):S30 铸版(`STEM_CELL_V30_ROOT` 必设+基线十件前置校验)、S30/S31B 重跑 PASS、A–H 值级归档、`FREEZE_manifest_v33.json` 生成 | S30 无 env 实测 exit=1;显式 V30 根重跑 exit=0(G1 13949→14277 +2.351%、π NIH 0.0613→0.06169、spearman 0.999656、G 19 项序保持、H 11 行 era 不变);S31B 17 步/13 门/634 值 PASS、链异常 0 | 完结 tag=`v3.3-arm-freeze-20260818`;归档件见 `FREEZE_manifest_v33.json`(81 tracked/20 reports/11 delta blocks);§7 冻结清单闭环 |
