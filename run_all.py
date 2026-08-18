# -*- coding: utf-8 -*-
"""
stem_cell 主编排器(全链单一入口:S0 筛选 → S4 实体腿 → S5 门预备 → 阶段 0
P0-E → P1-E → P2-E → S13 … S28 → S29 → S26 双臂 → S27)
======================================================================

与 title_pipeline run_all 同构:断点续跑、实时日志、pid+30s 心跳、
产物前向声明核验(质量门 2.0)、运行前只读输入 SHA 校验。

2026-08-12 裁定:前置链(S0/S4/S4B/S4B2/S5)注册入列,`python run_all.py`
即全链一键,开始至全部结束;S29 仍在列且保持独立可运行
(scripts/s29_figures_tables.py 只读仓内报告、不触只读输入)——
审稿人可一键全生成,也可只复现图表结果。

退出码约定(步骤脚本):
    0 = 成功;3 = 未实现(桩);4 = 外部资源失败(可续跑);5 = 质量门未过(停);其他 = 失败。

用法:
    python run_all.py --list
    python run_all.py
    python run_all.py --steps P0E,P1E
    python run_all.py --from P1E
    python run_all.py --force P2E
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path


# 本地路径配置(由审稿人 `python prepare.py` 生成):须在 sc_config 读取环境变量之前生效
def _load_repro_env() -> None:
    p = Path(__file__).resolve().parent / "repro.env.json"
    if not p.exists():
        return
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return
    for key in ("STEM_CELL_INPUTS", "STEM_CELL_SOURCES"):
        val = d.get("inputs" if key == "STEM_CELL_INPUTS" else "sources")
        if val and not os.environ.get(key):
            os.environ[key] = str(val)


_load_repro_env()

import sc_config as config  # noqa: E402

EXIT_NOT_IMPLEMENTED = 3


@dataclass(frozen=True)
class Step:
    key: str
    title: str
    script: str
    outputs: tuple[str, ...]
    gate: str = ""
    args: tuple[str, ...] = ()


STEPS: list[Step] = [
    # ---- 前置链(2026-08-12 裁定注册入列:run_all 即全链单一入口;此前为 README
    # 文档化的 5 条独立命令)。五步均无 CLI 参数、成功自然退出码 0;自带
    # output/checkpoints 断点(s0.done/s12.done/s3.done、s4_ner.done/s4_norm.done),
    # 质量证据以报告登记(screening_report/s4_report/s4b_report/s5_gates_prep)。----
    Step("S0", "语料装配+三组筛选(sources 唯一源;S1 排除→S2 词法→S3 锚双轨+摘要旗标;门样本)",
         "s0_screening.py",
         ("data/s0_corpus.parquet", "data/s12_lexical.parquet",
          "data/screening_set.parquet", "output/reports/screening_report.json"),
         gate="by_system_layer 闭合入 screening_report;门样本 6 组落 gate_samples"),
    Step("S4", "实体腿(BC5CDR NER→UMLS 归一化→白名单;search/CUI 缓存播种后零 UTS 请求)",
         "s4_entity.py",
         ("cache/s4_entities.jsonl", "data/s4_entities.parquet",
          "data/screening_set.parquet", "output/reports/s4_report.json"),
         gate="UMLS_API_KEY 须在环境(离线占位即可,检查先于缓存查找)"),
    Step("S4B", "实体词典候补审计(OUT 词典候选落门样本)",
         "s4b_entity_dict.py",
         ("data/screening_set.parquet", "output/reports/s4b_report.json",
          "output/gate_samples/s4b_out_dict_candidates.csv")),
    Step("S4B2", "实体词典修正(覆写 s4b 报告与候选表)",
         "s4b2_entity_dict_fix.py",
         ("data/screening_set.parquet", "output/reports/s4b_report.json",
          "output/gate_samples/s4b_out_dict_candidates.csv")),
    Step("S5", "质量门机器预备包(腿7 阴性对照/腿6 多语种/腿2·3 锚被捕率终值)",
         "s5_gates_prep.py",
         ("data/screening_set.parquet", "output/reports/s5_gates_prep.json"),
         gate="10 腿样本落 gate_samples;终值入 s5_gates_prep.json"),
    Step("P0E", "NIH 2014–2016 回补(RePORTER 全宇宙→v4 数据集;--skip-pull 用冻结宇宙种子,确定性复现)",
         "p0e_nih_backfill.py",
         ("data/nih_2014_2016_records.parquet", "data/analytical_dataset_v4.parquet",
          "data/appl_id_backfill_v4.parquet", "data/cordis_project_years_v4.parquet",
          "output/reports/p0e_report.json"),
         gate="G1 重验:2014–2016 逐年对账 ±200;appl_id 结构完备; "
              "tier 规则 v3 复现率 ≥0.999;无未解拉取截断",
         args=("--skip-pull",)),
    Step("P1E", "语料扩展(NIH 2014–2016 并入;风格特征增量)",
         "p1e_corpus_extend.py",
         ("data/title_corpus_v4.parquet", "data/style_features_v4.parquet",
          "output/reports/p1e_report.json")),
    Step("P2E", "嵌入增量(新唯一文本三模型 mean+CLS,同 commit 校验)",
         "p2e_embed_extend.py",
         ("cache/emb_ext_pubmedbert.meta.json", "cache/emb_ext_sapbert.meta.json",
          "cache/emb_ext_scibert.meta.json", "output/reports/p2e_report.json")),
    # ---- 筛选稿 v3.0(2026-07-26):三组结构。D1 裁定/试点门/§6.1 缩减方案已注销,
    # 见 title_pipeline/STEM_CELL_2x2_SCREENING_V3_2026-07-26.md §0 留痕链 ----
    Step("S13", "三组结构物化 G1/G2/G3+tag+清除注册表(v3.0)",
         "s13_groups_v3.py",
         ("data/screening_groups_v3.parquet", "output/reports/groups_v3_report.json",
          "output/reports/purge_registry_v3.json", "output/gate_samples/purge_registry_v3.csv"),
         gate="构造断言 8/8:G1=13,949 / G2=81,028 / flag 路由 2,593+2,015 / "
              "TOPIC_A 清除 1,857(保留 25)/ 闭合 992,378"),
    Step("S14", "校准样本 266 抽样+盲标工具(v3.0;**R4 废止:人标校准取消,样本冻结备援 PPI**)",
         "s14_calib_sample.py",
         ("output/gate_samples/calib_v3_blind.csv",
          "output/gate_samples/calib_v3_manifest.json")),
    Step("S16", "校准报告(**R4 废止**,由 S17 L3 报告取代;CELL_POOL 陈旧数 t2 2,015/acro 31 注记)",
         "s16_calib_report.py",
         ("output/reports/calib_v3_report.json",)),
    # ---- v3.0 修订 R4(2026-07-26):L1 机械层+L3 潜类别机器有效性,人标校准废止 ----
    Step("S17", "L3 潜类别(EM Hui-Walter,全语料,条件相关对,模拟验证+bootstrap;v3.0 R4)",
         "s17_lca.py",
         ("output/reports/lca_report.json",),
         gate="模拟恢复 3/3 PASS 方许真实拟合;方向规整=title 检验正信息"),
    Step("S18", "腿1 precision_400 标注工具(R4 唯一个人锚点;TRUE/FALSE/borderline;v2 冻结计时+retest 前100)",
         "s18_precision_html.py",
         ("output/gate_samples/precision_400_annotation_tool.html",),
         gate="DOM 回归 39/39(qc/_l1tool_regression.js)"),
    # ---- S18B/S18C 腿1 评分(2026-08-14 补链):人工标注冻结件(输入包播种)
    # → round-1 精度报告 → retest κ 回填;S24/S29/稿件的腿1数字源出此。
    # rescreen 分支(2026-08-17 裁定 E10):不做 v3.3 第三轮人标、无 κ 门。
    # S18D 已落地(s18d_precision_v33.py,冻结 400 人标
    # × v3.3 L3,不重标);S18C′/retest_v33 删除。sc_config 不增 v33 输入键。
    Step("S18B", "腿1 round-1 精度评分(Wilson CI+与 L3 G1 后验交叉验证;读冻结人标导出)",
         "_l1_precision.py",
         ("output/reports/l1_precision_report.json",),
         gate="导出 400 行全标 QC;FALSE 归因入 v3.1 词表治理"),
    Step("S18C", "腿1 retest κ 评分(前 100 条重标;改写报告 retest 键)",
         "_l1_retest_kappa.py",
         ("output/reports/l1_precision_report.json",
          "output/gate_samples/precision_400_retest_discordance.csv"),
         gate="κ 与 bootstrap CI 入报告;不一致表落 gate_samples"),
    # ---- S18D rescreen 分支(2026-08-17 落地,E10):冻结 400 人标 × v3.3 L3,不重标 ----
    Step("S18D", "腿1 精度 v3.3 复算(冻结 400 人标 × v3.3 L3 后验交叉验证;E10 不重标)",
         "s18d_precision_v33.py",
         ("output/reports/l1_precision_report_v33.json",),
         gate="400 行全标 QC;v3.3 L3 交叉验证入报告"),
    Step("S19", "时代分层 L3(EM Hui-Walter × 4 时代层 × 3 结构;后验 parquet 供 S20 装配)",
         "s19_era_lca.py",
         ("output/reports/era_lca_report.json", "data/era_post_s19.parquet"),
         gate="模拟恢复 3/3 PASS 方许真实拟合;时代层 post 和与全局 M1 对账入报告"),
    Step("S20", "2×2×era 子集装配(S1/S2/S3 × 体系 × 时代 12 格+ESS+FY 轨迹;纯表格)",
         "s20_cells_assembly.py",
         ("output/reports/s20_cells_report.json", "data/s20_cells.parquet"),
         gate="四校验门:era_lca 勾稽/嵌套/PURGED·OUT 零混入/v3 组量一致"),
    Step("S21", "语义段 SW2 主比较(2×2×era;三权重/簇 bootstrap CI/8 种子/置换/三模型秩相关)",
         "s21_sw2.py",
         ("output/reports/s21_sw2_main.json", "output/reports/s21_report.json"),
         gate="G-S21-1..5 全过(桥覆盖≥99.5%/恒等抽检/秩相关≥0.8/自校准冒烟/ESS 审计)"),
    # ---- rescreen 分支:敏感性臂 delta(仅本分支;master 无此步) ----
    # 前置:S0(语料/screening_set)+S13(组籍)+S17(π)+S19(era 后验)+S20(格量)+S21(SW2,G 段);
    # 不依赖 S23/S27。v3.0 侧基线根由 STEM_CELL_V30_ROOT 指定(铸版前固定为 DOI-3 冻结件)。
    Step("S30", "v3.0→v3.3 重筛 delta 报告(A–H 八块;G 段读 s21_sw2_main,未重跑则如实 PENDING)",
         "s30_rescreen_delta.py",
         ("output/reports/rescreen_delta_v30_to_v33.json",),
         gate="A–H 八块生成;A.G1_delta_pct 与 §9 第5条 ±5% 阈值判定入报告"),
    # rescreen 分支注意(R8 §③/LINEAGE §2.5):S25/S26A/S26B/S28/S24/S29 属 v3.0 冻结段,
    # 敏感性臂不重跑(s24′ 由 S30 delta 取代);由 S31′ 的 chain-status 标记为
    # v3.0-inherited。S26(genre flags parquet)与词表无关,须重跑供 S27′ 消费。
    Step("S25", "定位分析(S3 唯一标题 k-means × 精确 OT 双侧归因;top±10 主题见证)",
         "s25_localization.py",
         ("output/reports/s25_localization.json", "output/reports/s25_top_themes.csv",
          "output/reports/s25_report.json"),
         gate="G-S25-1 OT 自洽 |G-S25-2 k-means 冒烟 ≥0.9 |G-S25-3 见证非空"),
    Step("S22", "v3.1 备料三探针(红线 L3 审计/BMT 移植族/锚单测框架;不改动冻结产物)",
         "s22_v31_probes.py",
         ("output/reports/v31_probes_report.json",),
         gate="锚单测框架可执行;违规与治理清单入报告(不改词表不动产物)"),
    # ---- S23 stem_type 机械类型抽取器(2026-07-31;v3.0 §9 前向登记 L_A 前置;
    # 打包序第二批 #2)。T0 24 族分类法(T1/T2 非类型结构性排除);四证据层
    # fw/acro/ml/bare + plus 词形扩展臂(默认不入 fams);s0/s13 匹配器 import
    # 同规。确定性快速(0.9 min),无需防覆写短路。
    Step("S23", "stem_type 机械类型抽取器(S3 宇宙双通道词形抽取;24 族+族聚合 F6 同规)",
         "s23_stem_type.py",
         ("data/s23_stem_types.parquet", "output/reports/s23_stem_types_report.json"),
         gate="G-S23-1 词表一致 |G-S23-2 单测 46 组 |G-S23-3 s12 复现 0 不符 |"
              "G-S23-4 闭合 116,840"),
    # ---- S26 体裁旗标双臂(2026-07-30,D-S26-1=v2 尾锚/D-S26-2=stem 校准并集/
    # D-S26-3=画像骨架 裁定;07-29「如实优先」配套双臂欠账交付)。
    # 探针拓扑(兄弟非父子,用户裁定):scripts/_s26_flag_audit.py →
    # s26_flag_applicability_audit.json(冻结,SHA 在册);scripts/_s26_flag_mining.py →
    # s26_flag_mining_report.json(mining **不消费** audit.json 作输入;交叉验证门=
    # 独立复算塌缩 top3+audit 口径 ≥50% 簇集断言相等)。规则单源=
    # scripts/s26_genre_flags.py(build_flags),mining 与 S26B 一律 import 禁重写。
    # 顺序注记(2026-08-14 修复):S24 统一数字表消费 S26/S26A/S26B/S27/S28 报告,
    # 故 S26 系列先于 S24 运行。
    Step("S26", "体裁旗标层(22 旗标生产单源;登记册对账含 procurement 1,438 勘误/"
         "institution Δ50/admin_core v2 代 v1;锚单测 39 组)",
         "s26_genre_flags.py",
         ("data/s26_genre_flags.parquet", "output/reports/s26_flags_report.json"),
         gate="G-S26-1 登记册对账 8/8 |G-S26-2 锚单测 39/39 |G-S26-4 闭合"),
    Step("S26A", "簇归因审计(S25 冻结簇;top±10 旗标占比+flag_net_contribution;"
         "旗标画像骨架=规模/金额/RCDC,D-S26-3)",
         "s26_cluster_audit.py",
         ("output/reports/s26_cluster_audit.csv",
          "output/reports/s26_cluster_audit.json"),
         gate="G-A1 net_mass 对 S25 冻结值独立复现 <1e-9 |G-A2 质量闭合"),
    Step("S26B", "SW2 双臂(B1=22 并集全机械/B2=admin_core_v2 敏感/B3=07-29 忠实重建;"
         "ArmA=s21 冻结只读;同 proj_matrix(seed) 臂无关)",
         "s26_sw2_dual.py",
         ("output/reports/s26_sw2_dual.json",
          "output/reports/s26_sw2_dual_report.json"),
         gate="G-S26-3 仪器同一(全真掩码复现 s21 S2/S3_all |Δ|<1e-9)|"
              "G-S26-4b 格量闭合 |G-S26-5 ESS 审计"),
    Step("S27", "P1 稳健性打包(文本唯一化 SW2 臂+BH 17 检族+S1 校正无关轨迹+"
         "B1 秩相关;打包序第一批尾账 #5/#6/#7)",
         "s27_robustness_pack.py",
         ("output/reports/s27_robustness_pack.json",),
         gate="G-S27-1 去重×count==记录级 |Δ|<1e-9 |G-S27-2 S1 格量披露 |"
              "G-S27-3 BH 族 17 检 |G-S27-4 秩相关 ≥0.8"),
    # ---- S28 摘要臂(2026-07-31;打包序 #11,用户裁定做):F2 冰山(title Se 0.22)
    # 引出的标题代表性干语料专项验证(P7 协议同构;判据预注册于脚本 docstring)。
    # 不挡 P1 成稿;产物入 P1 稳健性节。
    Step("S28", "摘要臂:标题代表性验证(title vs abstract SW2,抽样 ~20.6K,"
         "pubmedbert mean 同 P 投影)",
         "s28_abstract_arm.py",
         ("data/s28_abstract_sample.parquet", "output/reports/s28_abstract_arm.json"),
         gate="G-S28-1 覆盖≥90%+截断披露 |G-S28-2 仪器同一 |G-S28-3 方向一致 "
              "(drift 两模态 p≤0.05) |G-S28-4a drift ratio∈[0.3,1.0] |"
              "G-S28-5 序保持(G1↔G2 更正对比) |"
              "G-S28-4b 判据废止(误设:可见度混杂对比不适用 P7 带,阴性发现 F10)"),
    # ---- S24 统一数字表(2026-07-31;#8;P8 纪律:论文禁手写数字,单一事实源)。
    # 汇编=运行时全量重算(区间/边际/聚合禁手抄);实施期抓出 FINDINGS 勘误
    # E5(F6 top-20 截断聚合)/E6(F2 RCDC Se 0.33 无源→0.6709)已登记修订。
    Step("S24", "统一数字表(P1 单一事实源;FINDINGS 全数字汇编+互洽对账)",
         "s24_unified_numbers.py",
         ("output/reports/s24_unified_numbers.json",),
         gate="G-S24-1 键存在 |G-S24-2 互洽对账 12 项(闭合/三口径/ArmA 冻结/"
              "18 负号/BH/份额端点/边际自算/F6 锚) |G-S24-3 双口径登记"),
    # ---- S29 P1 图表(2026-07-31;#10;官方规格=fund/ 下目标刊规格复制件[刊名评审期不披露])。
    # 全数字读自产物(s24 统一数字表+各步报告,禁手写);规格硬约束:EPS 矢量+
    # TrueType 嵌入/174mm 宽/Arial/图内无标题/色盲图案化;表格 python-docx 真
    # w:tbl+caption 上置;实施期视觉 QC 五轮(图例碰撞/端点误标/CI 上移段线化)。
    Step("S29", "P1 图表生产(6 图 EPS+TIFF600+7 表 docx/csv+captions;"
         "目标刊官方规格)",
         "s29_figures_tables.py",
         ("output/figures/Fig1.eps", "output/figures/Fig6.eps",
          "output/figures/captions.md", "output/tables/P1_tables.docx",
          "output/reports/s29_report.json"),
         gate="G-S29-1 数据锚点 5/5 |G-S29-2 规格(EPS 字体/TIFF 600dpi/宽≤174mm/"
              "captions 格式) |G-S29-3 闭合 21 件"),
    # ---- S31 复现报告(2026-08-14 设):全链终步,聚合各步门布尔 +
    # canonical ledger(qc/canonical_ledger.json,Phase C 已验证正典值)逐值对账,
    # 出 PASS/FAIL 总报——「一键跑通且复现正典」的验收证据。
    Step("S31", "复现报告(全链门聚合+canonical ledger 逐值对账→PASS/FAIL 总报)",
         "s31_reproduction_report.py",
         ("output/reports/s31_reproduction_report.json",),
         gate="G-S31 全链复现总门(各步门布尔+610 值对账)"),
    # ---- S31B rescreen 分支(2026-08-17 落地):v3.3 ledger 对账 + inherited 标记 ----
    Step("S31B", "复现报告 v3.3(全链门聚合+canonical_ledger_v33 逐值对账+inherited 标记)",
         "s31b_reproduction_report.py",
         ("output/reports/s31b_reproduction_report.json",),
         gate="G-S31B v3.3 复现总门(各步门布尔+canonical_ledger_v33 对账)"),
]

STATE_PATH = config.CHECKPOINT_DIR / "run_state.json"


# ---------------------------------------------------------------- 状态存取(原子写)


def load_state() -> dict:
    if STATE_PATH.exists():
        return json.loads(STATE_PATH.read_text(encoding="utf-8"))
    return {"steps": {}}


def save_state(state: dict) -> None:
    tmp = STATE_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, STATE_PATH)


def step_status(state: dict, key: str) -> str:
    return state["steps"].get(key, {}).get("status", "pending")


# ---------------------------------------------------------------- 全新跑清理

def clean_regenerable() -> None:
    """--fresh:清空可再生产物(仅工作区内 data/cache/output),不动 inputs/sources/.git。"""
    dirs = (config.DATA_DIR, config.CACHE_DIR, config.REPORT_DIR,
            config.OUTPUT_DIR / "gate_samples",
            config.OUTPUT_DIR / "figures",
            config.OUTPUT_DIR / "tables",
            config.LOG_DIR)
    for d in dirs:
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True, exist_ok=True)
    for p in config.CHECKPOINT_DIR.glob("*.done"):
        p.unlink()
    state = config.CHECKPOINT_DIR / "run_state.json"
    if state.exists():
        state.unlink()
    print("[run_all] --fresh:可再生产物已清空(冻结输入与 .git 未动)")


# ---------------------------------------------------------------- 单步执行


def run_step(step: Step, state: dict) -> str:
    log_path = config.LOG_DIR / f"{step.key.lower()}.log"
    script_path = config.WORKSPACE / "scripts" / step.script
    started = time.strftime("%Y-%m-%d %H:%M:%S")
    print(f"\n===== {step.key} {step.title} =====")
    print(f"      日志 → {log_path}")

    rec = state["steps"][step.key] = {"status": "running", "started": started,
                                      "log": str(log_path)}
    save_state(state)

    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    t0 = time.time()
    with open(log_path, "ab") as logf:
        logf.write(f"\n===== {step.key} started {started} =====\n".encode("utf-8"))
        logf.flush()
        proc = subprocess.Popen(
            [sys.executable, str(script_path), *step.args],
            cwd=str(config.WORKSPACE),
            env=env,
            stdout=logf,
            stderr=subprocess.STDOUT,
        )
        rec.update(pid=proc.pid, heartbeat=started)
        save_state(state)
        while True:
            rc = proc.poll()
            if rc is not None:
                break
            time.sleep(30)
            rec["heartbeat"] = time.strftime("%Y-%m-%d %H:%M:%S")
            save_state(state)
    elapsed = time.time() - t0
    rec.pop("pid", None)
    rec.pop("heartbeat", None)

    if rc == EXIT_NOT_IMPLEMENTED:
        rec.update(status="not_implemented", exit_code=rc, elapsed_s=round(elapsed, 1))
        print(f"      [未实现] 桩模块,规格见 scripts/{step.script} docstring")
    elif rc != 0:
        rec.update(status="failed", exit_code=rc, elapsed_s=round(elapsed, 1))
        print(f"      [失败] exit={rc},见日志")
    else:
        missing = [o for o in step.outputs if not (config.WORKSPACE / o).exists()]
        if missing:
            rec.update(status="failed", exit_code=rc, missing_outputs=missing,
                       elapsed_s=round(elapsed, 1))
            print(f"      [失败] 退出码 0 但产物缺失:{missing}(质量门 2.0:不放行)")
        else:
            rec.update(status="ok", exit_code=0, elapsed_s=round(elapsed, 1),
                       finished=time.strftime("%Y-%m-%d %H:%M:%S"))
            print(f"      [完成] {elapsed/60:.1f} min")
    save_state(state)
    return rec["status"]


# ---------------------------------------------------------------- 主流程


def main() -> int:
    # 控制台 UTF-8(2026-08-14:GBK 控制台遇 ↔/≥ 等字符会 UnicodeEncodeError,
    # 直接崩溃于横幅打印;子进程另有 PYTHONIOENCODING=utf-8 兜底)
    for _s in (sys.stdout, sys.stderr):
        try:
            _s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    ap = argparse.ArgumentParser(description="stem_cell 主编排器")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--steps", type=str, default="")
    ap.add_argument("--from", dest="from_step", type=str, default="")
    ap.add_argument("--force", type=str, default="")
    ap.add_argument("--skip-verify", action="store_true")
    ap.add_argument("--fresh", action="store_true",
                    help="清空可再生产物(data/cache/output)后从零全链运行")
    args = ap.parse_args()

    config.ensure_dirs()

    if args.list:
        state = load_state()
        print(f"{'步骤':<5} {'状态':<16} {'标题'}")
        for s in STEPS:
            print(f"{s.key:<5} {step_status(state, s.key):<16} {s.title}")
            if s.gate:
                print(f"      {'':16} 门:{s.gate}")
        return 0

    if args.fresh:
        clean_regenerable()
        config.ensure_dirs()

    state = load_state()

    if not args.skip_verify and not config.verify_inputs(strict=True):
        print("[run_all] 输入校验失败,终止。", file=sys.stderr)
        return 2
    config.seed_cache()  # 冻结种子中间件补缺播种(无 GPU 环境的一键前提;仅补缺不覆盖)

    keys = [s.key for s in STEPS]
    if args.steps:
        wanted = [k.strip().upper() for k in args.steps.split(",") if k.strip()]
        unknown = set(wanted) - set(keys)
        if unknown:
            print(f"[run_all] 未知步骤:{unknown}", file=sys.stderr)
            return 2
        # 顺序纪律:--steps 的逗号书写顺序不决定执行顺序,只作集合筛选;
        # 实际一律按 STEPS 注册表顺序执行(注册表即依赖安全的干链顺序)。
        # rescreen 官方干链顺序:S0,S5,S13,S17,S18D,S19,S20,S21,S30,S23,S31B。
        todo = [s for s in STEPS if s.key in wanted]
    elif args.from_step:
        start = args.from_step.upper()
        if start not in keys:
            print(f"[run_all] 未知步骤:{start}", file=sys.stderr)
            return 2
        todo = [s for s in STEPS[keys.index(start):]]
    else:
        todo = list(STEPS)

    force = {k.strip().upper() for k in args.force.split(",") if k.strip()}
    failed, skipped_done, not_impl = [], [], []
    for step in todo:
        st = step_status(state, step.key)
        if st == "ok" and step.key not in force:
            print(f"[跳过] {step.key} 已完成(--force {step.key} 可重跑)")
            skipped_done.append(step.key)
            continue
        st = run_step(step, state)
        if st == "failed":
            failed.append(step.key)
            print(f"[run_all] {step.key} 失败,停止后续步骤(先修复再 --from {step.key} 续跑)。")
            break
        if st == "not_implemented":
            not_impl.append(step.key)
            continue

    print("\n===== 运行小结 =====")
    print(f"  完成(此前):{len(skipped_done)}  未实现(桩):{len(not_impl)}  失败:{len(failed)}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
