# S26 体裁旗标双臂分析设计（genre flag dual-arm）

> 状态：**设计稿 v1.0（2026-07-30）——D-S26-1~3 已裁定并全链实施完成**：S26 旗标物化（对账 8/8+单测 39/39）、mining 落盘+交叉验证门、簇归因审计（G-A1 复现 0.00e+00）、**S26B SW2 三臂完成（187.2 min，门 3/3；H2 成立：S2/S3 equal −3.6%~−3.7%，18/18 格负号一致；B3<B1 校准价值实证；结构保持全过）**。结果落档 FINDINGS_L0 F7+M6；登记册 v1.1（§E 三勘误+附录 A）。
> 依据：①旗标登记册 v1.0（`fund/nih_cordis_filter_v5/GENRE_FLAG_REGISTER.md`）；②07-29「如实优先」裁定配套操作②（预注册分解报告=P3 含/不含旗标双臂 SW2 + P4 top-N 过重簇旗标占比审计）；③S25 实证触发（NIH 过重 top 簇=中心/Admin Core 体裁簇，见 FINDINGS_L0 F-定位节）；④NIH_DUAL_SCHEME §7「体裁旗标含/不含双臂」强制敏感性臂（同设计思想，M 系列届时复用本步旗标实现）。
> 对象语料：stem_cell v3.0 三组嵌套集（S20 装配 116,840 行；旗标本身对全语料 992,378 计算供画像）。
> 仪器：S21 SW2（P3 同构，自包含）与 S25 OT 定位——**Arm A = 两步骤已冻结产物，本步只加 Arm B 与审计，不改任何冻结数**。

---

## §1 admin_core 规则重建结论（先行核查，2026-07-30）

登记册 admin_core 行仅存缩写规格（「首尾锚定词族：Administrative/Biostatistics/Shared Resource/Tissue/… Core|Facility；规则 v1 召回 76.3%、FP 探针 0」）。**07-29 普查与画像均系内联运行，无代码文件存留**（全库 grep 证实），精确词族不可恢复。重建核查三发现：

1. **登记册 RCDC 三联（Cancer 5,394/Clinical Research 4,407/Aging 4,086）与任何首词锚定规则在登记基线（662,769 主分析行）上不可同时成立**——以尾锚集 45 个首词组做指纹子集求解，误差和最小解仍差 Cancer +496/Aging −631。判定：三联系画像阶段另一规则变体（疑似 ~17K 的 v0 审计集）的转录混入，与 19,949 计数非同源（本项目口述/转录值 vs 产物值失配第四次同类教训）。**19,949 计数本身可逼近**：fam14 变体 19,979（Δ+30=0.15%）。
2. **尾锚集本质纯设施名**：title 以 Core|Facility|Shared Resource(s) 结尾（容忍尾随标点）=41,320 行（主分析 6.23%），其中研究语法标题仅 1 个唯一题（"…retention in the injured spinal lesion core"，biomedical 名词 core）；v1 词族的唯一作用是把召回砍到 ~48%，对精度零增益。
3. **塌缩点 7,791 不可复现**：norm_text 全等 "administrative core" 主分析 7,434 / 含 FY2026 7,762，无 7,791 组；登记值来源不明，随 v1 一并退役。

**v2 提案（推荐）**：`admin_core_v2` = 尾锚规则 + 「lesion core」排除守卫。stem S3 语料实测：NIH 4,656 行（4.02%）/ CORDIS 0。
**v1 近似（备选）**：fam14 首词家族∩尾锚 = 19,979（与登记 19,949 差 0.15%，但构成非原样）。

## §2 干细胞三组适用性核查与 stem 校准旗标集（2026-07-30 实测）

> 用户裁定触发（「旗标系全医学语料普查产物，干细胞三组经筛选大幅缩小，须按实见密簇重定旗标并严格核查」）。核查脚本 `cache/_s26_flag_audit.py`，产物 `output/reports/s26_flag_applicability_audit.json`；簇审计经 S25 桥（s21.build_rowmap 复算）+ s25_prog 冻结 k=200 标签，簇不动。

**Q1 筛选存活矩阵（NIH 全语料 934,461 → S3 115,678）**：capacity 全灭（0）、uc7 全灭（0）——07-29 旗标 2/14 被筛选排除；procurement 仅 187、conference 866 存活；admin_core_v2 4,651（S3 NIH 4.02%，**v1fam14 仅 1,937=42%——v1 词族在 stem 语料召回缺口比全库更劣**）。**CORDIS 侧全部旗标≈0**（S3 仅 3 条 institution_name）——体裁不对称在 stem 语料是结构事实（07-29 如实原则的直接对象）。

**Q2 密簇覆盖审计（k=200，簇冻结）**：原 07-29 规则仅 12/198 大簇旗标占比 ≥50%；**S25 实见的 c191（Northwestern Core Center 簇，0.37）/c150（"Cancer Center Support Grant"+"Research Program" 簇，0.43）/c22（Core Clinical Center/Network 簇，0.30）大面积漏捕**——根因=登记册规则按全库校准（institution_name ≤6 词、仅词尾锚定），stem 密簇为 P30/P50/SPORE 中心记录（长题、机构前缀、机制码后缀、中置 center）。**用户判断成立：必须按 stem 密簇重定**。

**Q3 新旗标挖掘（三轮残余驱动，每规则配 FP 抽验）**：残余逐簇 mining → 10 个新规则全部 FP≈0；残余收敛于裸题组件（"Mouse Biology"/"mRNA capping enzyme" 型，c169 残余 37%）——**登记为已知盲区**（P01 组件裸题，机械不可与研究题区分，归 short_title C 类+披露，不追）。

**stem 校准旗标集（21 旗标设计值；实施时增补 subproject_hyphen_ext→**生产 22 旗标**，见 §5 修订 v1.0）**：

| 组 | flag | 规则 | S3 NIH | 来源 |
|---|---|---|---|---|
| A 体裁 | `admin_core_v2` | 尾锚 Core\|Facility\|Shared Resource(s)（容忍尾随标点）+ lesion core 守卫 | 4,651 | §1 重建（代 v1） |
| A | `conference` | activity∈{R13,U13,G13} | 866 | 登记册（逐位复现 4,290） |
| A | `procurement` | activity∈{C06,G20,S10,S15} | 187 | 登记册 |
| A | `workshops_end` | 尾锚 workshop(s) | 17 | **stem 新增④**（补 activity 外 12 条） |
| B 记账 | `subproject_generic` | 登记册原 regex | 3,119 | 登记册（逐位 16,801） |
| B | `program_prefix` | `^program\s*[0-9]{1,2}\b` | 81 | **stem 新增④**（subproject 族扩展） |
| B | `overall_component` | `^\s*overall\b` | 6 | 登记册（逐位 44） |
| B | `institution_name6` | ≤6 词尾锚 center/program/network 等（登记册原表） | 1,536 | 登记册（Δ50 词元细则） |
| B | `institute6_ext` | ≤6 词尾锚 institute | 20 | **stem 新增④** |
| B | `center_named_long` | >6 词尾锚 center/institute/consortium/alliance/partnership | 324 | **stem 新增④**（>6 词臂不含 network/program=生物学 FP 守卫） |
| B | `center_mid_anchor` | 中置 (research\|clinical\|coordinating\|resource\|primate\|cancer\|…) center 后接任意 | 927 | **stem 新增④**（"X Center at/for Y"） |
| B | `network_long` | >6 词尾锚 network + 生物词守卫（gene\|regulatory\|signaling\|stem\|… 拒） | 123 | **stem 新增④**（BMT CTN 族） |
| B | `mech_suffix` | 尾锚机制码 P30\|P50\|P01\|U54\|UL1\|… | 26 | **stem 新增④**（ADRC 题名规约） |
| B | `support_grant` | 尾锚 support grant | 355 | **stem 新增④**（P30 boilerplate） |
| B | `training_grant` | 尾锚 training grant | 69 | **stem 新增④**（T32 boilerplate） |
| B | `developmental_funds` | 尾锚 fund(s) | 88 | **stem 新增④** |
| B | `research_program_prefix` | `^research program\b` | 141 | **stem 新增④**（SPORE 族） |
| B | `spore_formula` | `\bspore in\b\|^spore\b` | 147 | **stem 新增④** |
| B | `study_group_end` | 尾锚 study group | 10 | **stem 新增④** |
| B | `shared_resource_start` | `^shared resource\b` | 146 | **stem 新增④**（中置 SR 补漏） |
| B | `progress_report_prefix` | `^progress report\b` | 11 | **stem 新增④** |

**并集：NIH 11,546（S3 NIH 9.98%）/ CORDIS 3（0.26%）**；S1 425、S2 8,364、S3 11,546。簇覆盖终态（k=200）：**18 大簇 ≥50%**（原规则 12）；c191 0.94/c150 0.89/c22 0.69/c169 0.63/c179 0.92/c135 0.88/c121 0.76；新浮出 c48（core facility+training 簇 0.50）/c104（program/trials 簇 0.59）。已知盲区=c169 裸题组件残余（登记披露）。S25 y-过重簇 "Stem Cell/Organoid Core" 见证之谜解开：见证=簇内最近标题双侧混合，该题系 NIH 侧（admin_core_v2 命中），非 CORDIS。

**登记册联动**：旗标集中 stem 新增按纪律④同格式增补（**已入册 GENRE_FLAG_REGISTER v1.1 附录 A，2026-07-30**）；capacity/uc7 在 stem 语料全灭注记；admin_core_v2 取代 v1（§1 三发现入修订 §E-3；另 §E-1 procurement 勘误 2,145→1,438 六码误植、§E-2 institution Δ50 登记）。**推导链落盘**：第 2–4 轮残余挖掘+FP 抽验+21→22 并集+终态簇覆盖已持久化于 `output/reports/s26_flag_mining_report.json`（兄弟拓扑：mining 不消费 audit.json，交叉验证门=塌缩 top3+audit 口径 ≥50% 簇集独立复现断言相等，全过）。

## §3 双臂设计

**Arm A** = S21/S25 冻结产物（不改）。**Arm B** = 剔除旗标并集记录后同仪器重跑。

- **仪器同一性**：投影矩阵种子键=对比族标签（不含臂后缀），两臂共享同一投影集（P3-12 SeedSequence[SEED, crc32(tag)]，tag 臂无关化——否则 ±1.6–2.7% 种子噪声污染 A/B delta）；嵌入/memmap/桥接复用 S21；多种子 8 枚照常（seed-mean 对比）；CI/置换/bootstrap 各臂自洽重跑；ESS 逐对比披露。
- **排除口径**：主口径=§2 stem 校准旗标并集（生产实现 22 旗标，S3 NIH 11,632=10.06%、CORDIS 3）；敏感口径=仅 admin_core_v2（4,651，最大单侧簇单独分解，S25 预警的直接检验）；第三口径=**07-29 原规则忠实重建并集（fam14 版，S3 NIH 6,937）**=「不做 stem 校准会漏多少」的可证伪量化（4,695 记录=40.4% 的体裁质量；注：审计脚本中间口径 9,621 系 v2 尾锚 admin 混合版，两口径分别呈报不混读——同口径失配第五次同类教训）。C 类文本质量旗标不排（非体裁，P7 已有弱协变量分工）。
- **对比集**：与 S21 对称全 19 对（9 main_cross 优先→6 era_drift→4 nesting→FY 轨迹）；小格规则沿用（S1 CORDIS 时代合并；Arm B 后格量变动全披露）。
- **S25 簇审计（簇不动）**：k=100/200/300 簇冻结，记录→簇映射回 join 旗标；top±10 过重簇逐簇旗标占比（权重质量口径）+ signed_cost_share 的旗标归因分解（旗标记录承载的 net_mass 份额）；全簇表入 CSV 供人工命名工作单增列。

## §4 预注册预期（Arm B 运行前冻结）

- **H1**：S2_all/S3_all k=200 NIH 过重 top 簇旗标占比（stem 校准集，质量口径）：c191≥0.90/c150≥0.85/c135≥0.85/c179≥0.85/c121≥0.70/c22≥0.60（前置审计实测已达 0.94/0.89/0.88/0.92/0.76/0.69，H1 实为**覆盖断言的冻结**，防规则实施漂移而非预测）；另 07-29 原规则口径下 ≥50% 大簇=12 个、stem 校准后=18 个（c48/c104 新浮出）入报告对照。
- **H2**：跨体系 SW2 在 Arm B 下降（体裁不对称虚增跨体系距离）：S2_all 与 S3_all 的 equal/amount 均下降；admin_core_v2-only 口径给出下降幅度的主成分；**补充预测：原规则口径的下降幅度 < stem 校准口径**（漏捕的 1,925 条体裁记录留在池内会继续抬升跨体系距离——stem 校准的分析价值可证伪）。
- **H3**：「NIH 偏中心机制」定性读法在 Arm B 衰减；「CORDIS 偏组织工程/转化制造」读法保持（其 top 簇旗标占比预期近 0）。
- **H4**：塌缩点结构事实："administrative core" 全等 7,434 记录（主分析基线）在 S25 唯一标题空间=1 质心（构造保证，非新发现，入方法节预承诺句）。
- 任一条不成立=如实阴性呈报（体裁效应小于预警），不反向调规则。

## §5 门与产物

- **G-S26-1 规则对账门**：§2 表全项（逐位项必须逐位；institution_name Δ 落定=11,516 正典；procurement 全宇宙基线复算 **1,438**——登记册 2,145 系六码合计误植四码行，勘误入册；capacity 707/UC7 266 仅对账不入 stem 并集）。
- **G-S26-2 锚单测门**：每旗标配 must_hit/must_reject 串（v3.1 教训；含 "lesion core" 必拒、"Administrative-Core" 必中、"Core B: TCP" 双属断言、CORDIS "Project 4 - …" 必中 subproject）。
- **G-S26-3 仪器同一门**：两臂同对比投影集逐位一致抽检；同集 SW2≈0 冒烟；Arm B 全量重算防覆写短路（S21 同规）。
- **G-S26-4 闭合门**：并集剔除计数勾稽（Arm A n − 并集 = Arm B n，分体系分格）；旗标并集 ∩ PURGED/OUT 零。
- **G-S26-5 ESS/小格审计**：同 S21-5。
- 产物：`data/s26_genre_flags.parquet`（992,378 全语料记录级 22 旗标+遗留对照+2 并集+主归因列）、`s26_sw2_dual.json`（三臂 19 对单一事实源）、`s26_sw2_dual_report.json`（门+delta 表+措辞登记）、`s26_cluster_audit.{csv,json}`（簇归因+画像骨架）、`s26_flags_report.json`（对账/单测/闭合+输入 SHA）、`s26_flag_mining_report.json`（推导链+交叉验证门）、run_all 注册 S26/S26A/S26B（兄弟探针拓扑声明入注释）；登记册 v1.1（§E 三勘误+附录 A）；FINDINGS_L0 增补。
- 时间估计：旗标构建+对账 ~10 min；SW2 Arm B（复用嵌入/投影，单模型主+8 种子）~1.5–2h detached；簇审计分钟级。

## §6 待裁定项

- **D-S26-1**：admin_core 用 v2 尾锚（推荐：FP≈0 实证；stem 密簇实证 v1fam14 只捕 v2 的 42%，"Professional Development Core"/"Mouse Biology Shared Resource" 两个 S25 主簇全漏）还是 v1 近似 fam14（19,979，保登记计数连续但构成非原样、stem 召回再减半）。
- **D-S26-2**：主排除口径=§2 stem 校准 21 旗标并集（推荐；12 个 stem 新增按登记册纪律④增补入册 v1.1）还是仅 07-29 原规则子集（9,621，漏 16.7% 体裁质量）。
- **D-S26-3**：画像深度——双臂报告只带旗标规模/金额/RCDC 骨架（推荐，快），terms/摘要骨架留 P1 成稿期；或一次做全。

## 修订登记

| 版 | 内容 | 实证锚 |
|---|---|---|
| v0.1 | 首稿：§1 重建三发现+双臂/审计/预期/门 | 2026-07-30 重建探针（fam14=19,979、尾锚=41,320、FP=1 唯一题、子集求解证伪 RCDC 三联） |
| v0.2 | **§2 全章重写=stem 适用性核查+21 旗标校准集**（用户裁定「原旗标或不适用、须按 stem 密簇重定」触发）：capacity/uc7 全灭、原规则仅 12 大簇 ≥50%、c191/c150/c22 漏捕实证；10+2 新规则三轮残余挖掘全 FP≈0；并集 11,546/9.98%；18 大簇 ≥50%、c191 0.94；c169 裸题盲区登记；§3 排除口径三档、H1/H2 冻结更新 | 2026-07-30 `cache/_s26_flag_audit.py`+`s26_flag_applicability_audit.json`、S25 冻结 k=200 标签簇审计、四轮残余 mining 抽验 |
| v1.0 | **D-S26-1~3 裁定+实施落地**：生产 22 旗标（增补 subproject_hyphen_ext=「Core-010」型，v3 基线 1,080/S3 91；21→22）；spore 大小写严格化+overall 守卫（计数零影响生产硬化）；**并集 NIH 11,632=10.06%/CORDIS 3（S1 425/S2 8,435）**；**第三臂口径更正**：07-29 忠实重建=fam14 版 S3 6,937（审计脚本混合口径 9,621 系 v2-admin 版，两口径分报）；G-S26-1 对账 8/8（procurement 勘误 1,438/institution 11,516 正典/admin 41,316=尾锚 41,320−守卫 4）；G-S26-2 单测 39/39；mining 落盘+交叉验证门（塌缩 top3+12 簇集独立复现）；S26A 簇审计（G-A1 复现 0.00e+00；genre_net_share S1 3.9%/S2 10.0%/S3 10.6%，top10 旗标主导 7/20）；S26B detached（G-S26-3 复现 \|Δ\|<1e-9）；登记册 v1.1 | 2026-07-30 产物链：s26_flags_report/s26_flag_mining_report/s26_cluster_audit/s26_sw2_dual（运行中）+run_all 注册+GENRE_FLAG_REGISTER v1.1 |
| v1.1 | **S26B 重试事件可复现性登记**（外部审计观察触发，核实成立）：首次启动（pid 75460）于 G-S26-3 门前崩 `KeyError: 'results'`——s21_sw2_main.json 顶层键=`comparisons`，单行键名适配后重启（pid 74408）。**无污染**：崩点早于任何 checkpoint 写（结构性不可能）+重启前卫生删除；进程清点单写者。**修复零计算变更**；一致性证据=G-S26-3 复现 \|Δ\|≤7.4e-12（非「成功运行」本身）。最终报告将追加 run_history 字段（p2e 修订脚本模式：其余键逐位不动） | s26_sw2_detached.log 行 1–10（崩）/11+（成）；checkpoint 内容清点 |
</content>
