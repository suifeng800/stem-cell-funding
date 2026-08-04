# 干细胞筛选标注指南(E7' 单人协议,2026-07-23)

## 判级
- **focus(聚焦)**:干细胞生物学/移植/治疗是研究**终点**(endpoint)。
  例:「Mechanisms of HSC mobilization」「iPSC-derived cardiomyocyte maturation」
- **tool(工具性使用)**:干细胞/类器官等仅作模型/工具,非研究终点。
  例:「Role of CD44 in Cancer Metastasis」(CD44 为机制对象)
- **borderline**:拿不准。单列,不进主口径;翻转披露。

## 辅助判据
标题/标注中干细胞相关词 ≥2 个独立命中(不同类)→ focus 倾向;单一弱命中 → tool 倾向。

## 各类样本的特殊说明
- precision_400/core:判 T/F(是否真干聚焦)+ 类型
- recall_400/out:判是否漏网 focus
- false_excl_200:判排除是否正当(正当/误伤)
- abstract_200:读摘要判 focus/tool/borderline
- multilingual_100:判语言+是否聚焦
- d1_acro_full(68)/d1_anchor_400:判 focus/tool/borderline
- s4b_out_dict_candidates(1):判 focus/tool/borderline
- leg7_nonhealth_hits:判命中是否假阳性
- u4_topics_for_manual:判 topic 是否干细胞相关招标(A/B/否)

## 协议
盲标(不看管线初判)→ ≥14 天后隐去答案重标(前 100)→ 报 intra-annotator κ。
标注列:adj_label(focus/tool/borderline/true/false), stem_type, notes。
