# CONTRIBUTING / 维护纪律

本仓为论文复现包,提交与发布遵守以下口径:

1. **作者与提交身份**:以 `CITATION.cff`(Wang Tao)为唯一准绳;提交身份
   `stem_cell <local@noreply>`,与已公开镜像(stem_cell_public_mirror /
   GitHub)现行历史保持一致;如未来变更,须两仓同步。
2. **数据治理**:一切数据输入以 sources 为唯一源(见 PROVENANCE.md);
   改动 `sc_config.READONLY_INPUTS` 后须删 `output/input_manifest.json`
   运行时副本再运行(详见 README「一键运行」节注记)。
3. 登记性/指导性文档的入仓范围与勘误流程,见 ERRATA.md 与项目治理文档。
