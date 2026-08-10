# D1 试点门裁决与注销备忘录(2026-07-26)

**事件链**:pilot round-1 人工盲标 100/100 完成(2026-07-26 00:33 导出)→ `pilot_compare.py`
运行 → 密封档按设计开启 → **门 FAIL** → 用户声明 round-1 金标系「捞回口径」误解作废 →
用户裁定**不走 re-pilot**,改采三组机械结构(v3.0)→ D1 门与裁定体系整体注销。

## 门结果(留档,不删除)

| 指标 | 值 |
|---|---|
| 三分类精确一致率(判门指标) | **0.69**(阈值 ≥0.90 启用 / <0.85 回退,均不满足) |
| 二元 | 0.70 |
| κ | 0.182 |
| 分层 exact | A_anchor_terms 0.709 / A_rcdc_only 0.333 / B_anchor 0.733 / acro_bare 0.933 |

报告:`pilot_d1_100_compare_report.json`;备忘录级诊断见 v3.0 文档 §0。

## 失败模式(事实层)

- 分歧 31 条,**29 条单向**(人工 focus/LLM 非 focus),反向 1 条;
- LLM focus 率 6% vs 人工 34%——系统性校准差,非随机噪声;
- **震中=双通道(terms∧RCDC 同含干词)标题沉默记录**(pilot 内 14 条);
- 根因判定:**构念效度问题**——同一标注者两口径(捞回/严格)系统性不同判定,
  「标题沉默 focus」标签无稳定真值可测。

## 处置(用户裁定,2026-07-26)

1. round-1 金标 **superseded**(捞回口径误解;留档不删除;pilot 100 不计入任何正式量);
2. **不执行** rubric v2+新样本二次试点(避免已知情条件下的污染测量);
3. D1 裁定 468、D1 门、§6.1 缩减方案、LLM 全量标池+PPI **整体注销**;
4. 改采**三组机械结构**(G1/G2/G3+tag+嵌套集),见
   `fund/title_pipeline/STEM_CELL_2x2_SCREENING_V3_2026-07-26.md`;
5. 组构成测量改由**校准样本 266**(两阶段验证,非门)承担,工具 `calib_v3_annotation_tool.html`
   (首轮交付 268;NSC-XX 守卫修复后 2 条入 PURGED,cal_acro 33→31——delta 见 v3.0 文档修订登记 R1/R3)。

## 本包文件状态

| 文件 | 状态 |
|---|---|
| pilot_d1_100_annotation_export.csv | round-1 金标(superseded,留档) |
| pilot_d1_100_llm_labels_sealed.json | 已开启(2026-07-26,门评估完毕;LLM 标签永不作真值)。附注:2026-08-10 `llm_annotator.model` 字段去除会话工具括注、仅留模型名(归档披露策略;`labels` 等全部实质内容零改动,pilot_compare.py 仅读 labels 字段不受影响) |
| pilot_d1_100_compare_report.json | 门 FAIL 正式记录 |
| pilot_d1_annotation_tool.html / pilot_d1_100_blind.csv | 工具与底表(历史) |
| **calib_v3_*** | **现行**:v3.0 校准样本(盲表/工具/manifest/README) |
| purge_registry_v3.csv | 现行:清除注册表逐记录清单 |
