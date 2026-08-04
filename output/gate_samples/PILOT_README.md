# D1 判据 LLM-人工一致性试点——人工判读包(2026-07-24)

> **⚠ 已注销(2026-07-26)**:门 FAIL(一致率 0.69)→ 用户裁定改采三组机械结构(v3.0),
> D1 裁定/门/缩减方案整体注销,round-1 金标 superseded(留档)。处置全文见
> `PILOT_GATE_DECISION_2026-07-26.md` 与 `title_pipeline/STEM_CELL_2x2_SCREENING_V3_2026-07-26.md`;
> **现行标注任务 = 校准样本 266(`CALIBRATION_README.md`)**(首轮 268,NSC-XX 守卫修复 −2,登记见 v3.0 修订登记 R3)。


## 包内容
| 文件 | 说明 |
|---|---|
| `pilot_d1_annotation_tool.html` | **盲标工具(推荐)**:浏览器直接打开,数据已内嵌,无需服务器 |
| `pilot_d1_100_blind.csv` | 盲标底表(纯文本备选,可用 Excel 填 `adj_label`/`stem_type`/`notes`) |
| `pilot_d1_100_manifest.json` | 抽样清单(分层/来源) |
| `pilot_d1_100_llm_labels_sealed.json` | **LLM 标签(密封,判读完成前勿开)** |
| `pilot_compare.py` | 一致性报告脚本:读标注导出 + 密封 JSON → 一致率/混淆矩阵 |

## 任务
对 100 条记录做 **D1 三分类**(`adj_label`)+ 类型(`stem_type`),判据与既有《ANNOTATION_GUIDELINE.md》完全一致:

- **focus(聚焦)**:干细胞生物学/移植/治疗是研究**终点**(endpoint)
- **tool(工具性使用)**:干细胞/类器官等仅作模型/工具,非终点
- **borderline**:拿不准

辅助判据:标题/标注中干细胞相关词 ≥2 个独立命中(不同类)→ focus 倾向;单一弱命中 → tool 倾向。
判级依据**标题为主**;需要时参考同行的 `anchor_text`/`rcdc`(NIH)或 `topic_title`(CORDIS)。

**非干项目处置规则(2026-07-25 定稿)**:项目根本不是干细胞项目 → 标 **tool** +
stem_type 选「不适用」+ notes 以「非干」开头。两种亚型:①词法误中(acro 层,
如 EPC=Enhanced Patient Care、ESC=管理/方法学核心、NSC=NCI 化合物编号);
②锚通道噪声(轨A锚-terms 层,topic 标题含 "system" 致 'stem' 子串误燃,
如 P037 航天推进、P047 航空发动机;该 bug 已修,重筛归 v3.1)。**判别(v2 工具)**:
展开锚信息看首行「锚相关词」——非空(有真干细胞词,如 "Stem Cell Transplantation")
→ 关联真实,按常规判 focus/tool/borderline,**不是非干**(该层抽样目的即估计官方
宽口径锚的聚焦率,这批是测量主体);为空且标题无关 → 非干。NIH 记录锚按构造即词组
命中,基本无假。**notes 写法**:中文叙述+英文术语原样;已知目录内(EPC/ESC/NSC/
topic-system)可简写「非干,无任何干细胞信息」;两类必须写全「非干:词=实际含义」
——(a)标题看不出实际含义、经查资料确认的;(b)目录外的新误中模式(直进 v3.1
词表修订输入)。理由:核心集只收 focus,tool 即正确排除;LLM 评分者同为三选 rubric,
无第四桶,对齐测量才公平;notes 归因供精度分析与词表修订。**勿标 borderline**
(仅限拿不准,有单列+翻转披露纪律)。

**工具修复与复核要求(2026-07-25 v2)**:旧版工具锚文本截断 3,000 字符,14 条记录
(P002/P004/P010/P017/P026/P035/P038/P039/P040/P042/P043/P049/P051/P068)的
锚词(小写排序在后,如 "cancer stem cell")被隐藏——已按旧版标注的这些条**必须
用 v2 工具复核重判**(进度经 localStorage 自动保留,pilot_id 不变)。

## HTML 工具使用(推荐)
1. 浏览器打开 `pilot_d1_annotation_tool.html`,填写标注者缩写;
2. 快捷键 `1/2/3` = focus/tool/borderline,`←/→` 翻页;`stem_type` 下拉、`notes` 可选(borderline 建议注明卡点);
3. 进度自动保存(浏览器 localStorage),中断后重开自动续标;换机/换浏览器用「导出 CSV」→「导入续标」;
4. 顶部可按分层筛选(轨A/RCDC-only/轨B/acro/未标),「跳到未标」一键定位;
5. 完成后「导出 CSV」(`pilot_d1_100_annotation_export.csv`),发我运行一致性报告。

## 填写(若用 CSV 底表)
- `adj_label`:focus / tool / borderline
- `stem_type`:HSC / MSC / NSC / ESC / iPSC / CSC / ADSC / 神经外其他 / 不适用
- `notes`:可选(borderline 建议注明卡点)

## 纪律(E7' 单人协议)
1. **盲标**:判读完成前**勿开** `pilot_d1_100_llm_labels_sealed.json`(LLM 标签密封);HTML 工具内嵌数据**不含**任何 LLM 标签;
2. 判读完成后告知我,我运行 `pilot_compare.py` 出一致性报告;
3. 门槛:三分类精确一致率 **≥90% → 启用 v2.3 缩减方案**;85–90% 由您裁定;**<85% → 回退原人工全量方案**;
4. 本 100 条系既有标注包子集(d1_anchor_400 85 条 + d1_acro_full 15 条),**计入正式标注量**,非额外工作;
5. 14 天重测:试点条目可并入 E7' 重测子样本。

## 分层构成
轨A锚-terms 55 / RCDC-only 15 / 轨B 15 / 裸缩写 acro 15;NIH 95 / CORDIS 5。
