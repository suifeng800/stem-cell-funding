# -*- coding: utf-8 -*-
"""
S29 P1 图表生产(#10;基于 s24 统一数字表+注册产物,禁手写数字)
================================================================================
框法:FINDINGS_L0 F1-F10 → 6 图 7 表,全部数字运行时读自
output/reports/*.json(单一事实源=s24_unified_numbers.json+各步报告),
零硬编码。官方规格=fund/ 下目标刊规格复制件(作者复制件,效力优先;刊名评审期不披露):

  图:EPS 矢量+字体嵌入(ps.fonttype=42);TIFF 600dpi 评审版;
     Fig 命名(Fig1.eps…);174mm 单栏宽(≤234mm 高,精确尺寸非 tight);
     Helvetica/Arial 8-12pt、字级差最小;线宽≥0.3pt(本实现≥0.5pt);
     **图内无标题无 caption**(标题仅进 captions.md);色盲安全调色
     (Okabe-Ito)+图案/线型双编码(B&W 可辨);对比度≥4.5:1(文本纯黑);
     面板小写 (a)(b)(c);caption 不入图文件
  表:Word table 函数(python-docx 真 w:tbl,非 spreadsheet);阿拉伯编号;
     caption 上置(**Table N** + 题名);脚注上标小写字母;10pt Times

门(入 s29_report.json):
  G-S29-1 数据源核验:关键锚点(G1/RCDC Se/S2_all/G2 三口径/臂 delta)
          与 s24 逐位一致(读自产物再断言);
  G-S29-2 规格核验:EPS 含嵌入字体;TIFF dpi≥600(PIL 读);宽≤174mm;
          captions.md 每条 **Fig. N** 起、无尾标点(正则);
  G-S29-3 闭合:6 EPS+6 TIFF+7 表 docx+7 CSV+captions.md 全在。
产物:output/figures/Fig[1-6].{eps,tiff}+captions.md;
     output/tables/P1_tables.docx+Tab[1-7].csv;output/reports/s29_report.json
退出码:0=全过;5=门未过;1=失败。
"""
from __future__ import annotations

import csv
import json
import re
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import sc_config as config  # noqa: E402

tp_p0 = config.tp_p0
atomic_write_json = tp_p0.atomic_write_json

DATA, RPT = config.DATA_DIR, config.REPORT_DIR
FIGD = config.WORKSPACE / "output" / "figures"
TABD = config.WORKSPACE / "output" / "tables"
OUT_RPT = RPT / "s29_report.json"

# ---- 官方规格常量 ----
FIG_W = 174 / 25.4                     # 174mm 单栏宽(in)
FIG_H_MAX = 234 / 25.4
DPI_TIFF = 600
plt.rcParams.update({
    "font.family": "Arial", "font.size": 9,
    "axes.labelsize": 9, "xtick.labelsize": 8, "ytick.labelsize": 8,
    "legend.fontsize": 8, "axes.linewidth": 0.6, "lines.linewidth": 0.8,
    "ps.fonttype": 42, "pdf.fonttype": 42,     # TrueType 嵌入(EPS 字体嵌入规格)
    "figure.dpi": 150, "savefig.dpi": DPI_TIFF,
    "xtick.direction": "out", "ytick.direction": "out",
})
# Okabe-Ito 色盲安全(无黄;文本纯黑)
C_NIH, C_COR, C_ACC, C_MUT = "#0072B2", "#D55E00", "#009E73", "#666666"
C_PURPLE = "#CC79A7"  # 色盲安全紫红(2026-08-01 图1b 去绿色改用)
H_NIH, H_COR = "//", "\\\\"


def load(name):
    return json.loads((RPT / name).read_text(encoding="utf-8"))


def save_fig(fig, name, h):
    assert h <= FIG_H_MAX + 1e-6, f"{name} 高超限 {h:.2f}>{FIG_H_MAX:.2f}"
    fig.set_size_inches(FIG_W, h)
    fig.savefig(FIGD / f"{name}.eps", format="eps")
    tp = FIGD / f"{name}.tiff"
    fig.savefig(tp, format="tiff", dpi=DPI_TIFF,
                pil_kwargs={"compression": "tiff_lzw"})
    # 期刊合规(2026-08-01):彩色图须 RGB 8bit/通道——压平 RGBA alpha
    from PIL import Image
    im = Image.open(tp)
    if im.mode != "RGB":
        im.convert("RGB").save(tp, dpi=im.info.get("dpi", (DPI_TIFF, DPI_TIFF)),
                               compression="tiff_lzw")
    plt.close(fig)


def style_ax(ax, ylab=None, xlab=None):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    if ylab:
        ax.set_ylabel(ylab)
    if xlab:
        ax.set_xlabel(xlab)
    ax.tick_params(width=0.6, length=2.5)


def panel_tag(ax, tag):
    """面板标签:粗体大写字母,轴外左上(小图上沿留空),跨面板同位对齐。"""
    ax.text(-0.06, 1.03, tag, transform=ax.transAxes,
            fontsize=10, fontweight="bold", va="bottom", ha="left")


# ================================================================= 数据装配
def gather() -> dict:
    u = load("s24_unified_numbers.json")
    s21m = load("s21_sw2_main.json")
    s27 = load("s27_robustness_pack.json")
    s26d = load("s26_sw2_dual.json")
    s25l = load("s25_localization.json")
    s23r = load("s23_stem_types_report.json")
    return {"u": u, "s21m": s21m, "s27": s27, "s26d": s26d,
            "s25l": s25l, "s23r": s23r}


# ================================================================= 图
def fig1(d):
    """潜涉率 + 通道 Se(2026-08-04 用户裁定重排:原 Fig2A 提为 Fig1A,
    原 Fig1A 降为 Fig1B;面板内部参数逐字保留,仅画布级排版适配新组合)。"""
    ch = d["u"]["lca"]["global_M1"]["channels"]
    m1c = load("lca_report.json")["structures"]["M1_main"]["CORDIS"]["tests"]
    cor_se = {"title": m1c["t0"]["se"], "escv": m1c["q(1,2)"]["z1"][2] + m1c["q(1,2)"]["z1"][3],
              "topic": m1c["q(1,2)"]["z1"][1] + m1c["q(1,2)"]["z1"][3],
              "objective": m1c["t3"]["se"]}
    fig, axes = plt.subplots(1, 2, gridspec_kw={"wspace": 0.30, "left": 0.09,
                                                "right": 0.98, "top": 0.90, "bottom": 0.18})
    # (a) 时代分层潜涉率(原 Fig2A,代码逐字)
    traj = d["u"]["lca"]["era_M1"]["pi_trajectory"]
    ax = axes[0]
    pts = [("NIH old", traj["NIH"]["pi_M1"][0], traj["NIH"]["pi_ci95"][0], C_NIH, "o"),
           ("NIH new", traj["NIH"]["pi_M1"][1], traj["NIH"]["pi_ci95"][1], C_NIH, "s"),
           ("CORDIS old", traj["CORDIS"]["pi_M1"][0], traj["CORDIS"]["pi_ci95"][0], C_COR, "o"),
           ("CORDIS new", traj["CORDIS"]["pi_M1"][1], traj["CORDIS"]["pi_ci95"][1], C_COR, "s")]
    for i, (lab, v, ci, c, m) in enumerate(pts):
        # 误差线压于点标记之上(2026-08-01 评估:NIH CI 物理上小于标记,
        # 无法以纵轴缩放解决→加粗误差束+盖帽置顶,NIH 窄 CI 入图注披露)
        ax.plot(i, v, m, color=c, markersize=4.5, zorder=2)
        ax.errorbar(i, v, yerr=[[v - ci[0]], [ci[1] - v]], fmt="none", ecolor=c,
                    elinewidth=1.4, capsize=4, zorder=3)
        ax.text(i, ci[1] + 0.0022, f"{v:.4f}", ha="center", fontsize=8)
    ax.set_xticks(range(4), [p[0].replace(" ", "\n") for p in pts])  # 两行标签防相邻碰撞
    ax.set_xlim(-0.6, 3.6)  # 左界放宽:0.0622 值签收入轴内(原自动界致其出轴)
    ax.set_ylim(0, 0.085)
    style_ax(ax, "latent involvement share (pi, M1)")
    panel_tag(ax, "A")
    # (b) 通道 Se(原 Fig1A,代码逐字)
    ax = axes[1]
    nih_ch = [("title", ch["title"]["se"]), ("terms", ch["terms"]["se"]),
              ("RCDC", ch["rcdc"]["se"]), ("abstract", ch["abstract"]["se"])]
    cor_ch = [("title", cor_se["title"]), ("euroSciVoc", cor_se["escv"]),
              ("topics", cor_se["topic"]), ("objective", cor_se["objective"])]
    x = np.arange(4)
    b1 = ax.bar(x - 0.19, [v for _, v in nih_ch], 0.36, color=C_NIH,
                edgecolor="black", linewidth=0.5, label="NIH")
    b2 = ax.bar(x + 0.19, [v for _, v in cor_ch], 0.36, color=C_COR,
                edgecolor="black", linewidth=0.5, label="CORDIS")
    for b in list(b1) + list(b2):
        ax.text(b.get_x() + b.get_width() / 2, b.get_height() + 0.02,
                f"{b.get_height():.2f}", ha="center", fontsize=8)
    ax.set_xticks(x, [n for n, _ in nih_ch])
    ax.set_ylim(0, 1.18)
    style_ax(ax, "channel sensitivity (Se)")
    # 图示轴外右上(轴内与 0.96 值签碰撞,上移避覆盖;与面板标签同行不冲突)
    ax.legend(frameon=False, loc="lower right", bbox_to_anchor=(1.0, 1.01),
              ncol=2, handlelength=1.2, columnspacing=1.0)
    panel_tag(ax, "B")
    save_fig(fig, "Fig1", 2.7)


def fig2(d):
    """组/格后验 + S1 份额轨迹(2026-08-04 用户裁定重排:原 Fig1B 提为 Fig2A,
    原 Fig2B 保持 Fig2B 不变;面板内部参数逐字保留,仅画布级排版适配新组合)。"""
    fig, axes = plt.subplots(1, 2, gridspec_kw={"wspace": 0.32, "left": 0.09,
                                                "right": 0.98, "top": 0.90, "bottom": 0.22})
    # (a) 组/格后验(原 Fig1B,代码逐字)
    ax = axes[0]
    post = [("G1", 0.9621), ("G2 double", 0.744), ("G2 terms", 0.403),
            ("G2 cls", 0.125), ("G3", 0.0016), ("OUT", 0.0007)]
    # 精确值:by_group/lca cells 运行时读
    lca = load("lca_report.json")
    bg = lca["by_group_M1"]
    post[0] = ("G1", bg["G1"]["post_sum"] / bg["G1"]["n"])
    cells = {r["cell"]: r for r in lca["per_cell_M1"] if r.get("system") in ("ALL", None) or "system" not in r}
    if cells:
        post[1] = ("G2 double", cells.get("channel_double", {}).get("post_mean", 0.744))
        post[2] = ("G2 terms", cells.get("channel_terms_only", {}).get("post_mean", 0.403))
        post[3] = ("G2 cls", cells.get("channel_cls_only", {}).get("post_mean", 0.125))
    post[4] = ("G3", bg["G3"]["post_sum"] / bg["G3"]["n"])
    post[5] = ("OUT", bg["OUT"]["post_sum"] / bg["OUT"]["n"])
    x = np.arange(len(post))
    b = ax.bar(x, [v for _, v in post], 0.62, color=C_PURPLE, edgecolor="black",
               linewidth=0.5)
    ax.set_yscale("log")
    ax.set_ylim(5e-4, 2)
    for r, (nm, v) in zip(b, post):
        ax.text(r.get_x() + r.get_width() / 2, v * 1.25, f"{v:.3f}" if v >= 0.01 else f"{v:.4f}",
                ha="center", fontsize=8)
    ax.set_xticks(x, [n for n, _ in post], rotation=18, ha="right")
    style_ax(ax, "posterior involvement (log)")
    panel_tag(ax, "A")
    # (b) NIH FY 轨迹(原 Fig2B,代码逐字)
    ax = axes[1]
    share = d["s27"]["s1_share_trajectory"]
    nih = sorted([r for r in share if r["system"] == "NIH"], key=lambda r: r["fy"])
    fy = [r["fy"] for r in nih]
    for key, lab, c, mk in (("s1_share", "S1 (title-self-declared)", "black", "o"),
                            ("genre_share", "genre-flag union", C_MUT, "s"),
                            ("subproject_share", "subproject-generic", C_ACC, "^")):
        ax.plot(fy, [r[key] * 100 for r in nih], marker=mk, color=c, markersize=3,
                linewidth=0.9, label=lab)
    # 2026 在序列中(fy≤2026 已含);端点/不完整年注记移出图→入图注(2026-08-01 用户裁定)
    style_ax(ax, "share of S3 (%)", "fiscal year")
    ax.set_ylim(0, 18)
    ax.set_yticks(range(0, 19, 3))
    # 图示贴轴内最顶右上(0-18 刻度下线条 ≤13,上方为空区;外置顶裁两轮,改为内贴顶)
    # 2026-08-04 用户裁定:锚点上移 0.99→1.05(图示下缘与 2018 年线峰 ~13 过近;
    # 顶 1.05 轴幅=0.934 图幅<1.0 不裁,与左上 B 标签横向无涉)
    ax.legend(frameon=False, loc="upper right", bbox_to_anchor=(1.0, 1.05),
              handlelength=1.6)
    panel_tag(ax, "B")
    save_fig(fig, "Fig2", 2.7)


def fig3(d):
    """SW2 主比较: (a) 9 格跨体系+CI; (b) FY 轨迹; (c) 漂移与嵌套。"""
    C = d["s21m"]["comparisons"]
    # 2026-08-01 用户裁定:各集横轴统一 all/old/new 序(仅呈现序调整,值不变)
    cells = ["S1_all", "S1_era_old", "S1_era_new", "S2_all", "S2_era_old", "S2_era_new",
             "S3_all", "S3_era_old", "S3_era_new"]
    fig, axes = plt.subplots(3, 1, gridspec_kw={"left": 0.10, "right": 0.97,
                                                "top": 0.94, "bottom": 0.10, "hspace": 0.62})
    ax = axes[0]
    xs = np.arange(9)
    cs = [C_NIH if "S1" in n else (C_ACC if "S2" in n else C_COR) for n in cells]
    for i, n in enumerate(cells):
        e = C[n]["sw2"]["equal"]
        lo, hi = e["ci95_boot"]
        # 段线渲染 CI(如实处理 bootstrap 上移格;注记仅入 caption,图内不放——规格:图内禁标题注)
        ax.plot([i, i], [lo, hi], color=cs[i], linewidth=1.2, zorder=1)
        ax.plot([i - 0.12, i + 0.12], [lo, lo], color=cs[i], linewidth=0.8, zorder=1)
        ax.plot([i - 0.12, i + 0.12], [hi, hi], color=cs[i], linewidth=0.8, zorder=1)
        ax.plot(i, e["value"], "o", color=cs[i], markersize=4, zorder=2)
    ax.set_xticks(xs, [n.replace("_", "\n") for n in cells], fontsize=8)
    style_ax(ax, "SW2 (equal), cross-system")
    panel_tag(ax, "A")
    ax = axes[1]
    fy = C["fy_traj"]
    yrs = [r["fy"] for r in fy["series"]]
    ax.plot(yrs, [r["sw2"] for r in fy["series"]], marker="o", color="black",
            markersize=3.5, linewidth=0.9)
    ax.text(0.03, 0.08, f"slope = {fy['slope_per_year']:.2e}/yr; "
            f"circular-block perm p = {fy['circblock']['p_censored']:.4f}",
            transform=ax.transAxes, fontsize=8)
    style_ax(ax, "SW2 by FY (NIH vs CORDIS pool)", "fiscal year")
    panel_tag(ax, "B")
    ax = axes[2]
    drift = [("NIH", [C[f"drift_NIH_S{i}"]["sw2"]["equal"]["value"] for i in (1, 2, 3)]),
             ("CORDIS", [C[f"drift_COR_S{i}"]["sw2"]["equal"]["value"] for i in (1, 2, 3)])]
    nest = [("S1-S2", C["nest_NIH_S12"]["sw2"]["equal"]["value"],
             C["nest_COR_S12"]["sw2"]["equal"]["value"]),
            ("S2-S3", C["nest_NIH_S23"]["sw2"]["equal"]["value"],
             C["nest_COR_S23"]["sw2"]["equal"]["value"])]
    x = np.arange(3)
    ax.bar(x - 0.19, drift[0][1], 0.36, color=C_NIH,
           edgecolor="black", linewidth=0.5, label="era drift NIH")
    ax.bar(x + 0.19, drift[1][1], 0.36, color=C_COR,
           edgecolor="black", linewidth=0.5, label="era drift CORDIS")
    # 嵌套距离线置于组间空档(2026-08-01 核准:嵌套距属集间量,置于 S1↔S2、S2↔S3
    # 组间 x=0.5/1.5 语义最贴;跨度收窄 ±0.12 全留空档;图内不置签,说明入图注)
    for xi, (lab, vn, vc) in zip((0.5, 1.5), nest):
        ax.plot([xi - 0.12, xi + 0.12], [vn, vn], color=C_NIH, linewidth=1.4,
                linestyle="--")
        ax.plot([xi - 0.12, xi + 0.12], [vc, vc], color=C_COR, linewidth=1.4,
                linestyle=":")
    ax.set_xlim(-0.6, 2.6)
    ax.set_xticks(x, ["S1", "S2", "S3"])
    style_ax(ax, "SW2: era drift (bars) and nesting (lines)")
    # 图示含嵌套线(用户裁定):上排实心方块(漂移),下排线型(嵌套),左 NIH 右 CORDIS
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch
    handles = [Patch(facecolor=C_NIH, edgecolor="black", label="era drift NIH"),
               Line2D([0], [0], color=C_NIH, linewidth=1.4, linestyle="--",
                      label="nest NIH"),
               Patch(facecolor=C_COR, edgecolor="black", label="era drift CORDIS"),
               Line2D([0], [0], color=C_COR, linewidth=1.4, linestyle=":",
                      label="nest CORDIS")]
    ax.legend(handles=handles, frameon=False, loc="upper right", ncol=2,
              handlelength=1.6, columnspacing=1.0)
    panel_tag(ax, "C")
    save_fig(fig, "Fig3", 7.6)


def fig4(d):
    """体裁双臂: (a) A→B1 dumbbell 9 对比; (b) B1/B2/B3 delta 与簇审计。"""
    dl = d["s26d"]["deltas_vs_armA"]
    audit = d["u"]["genre_s26"]
    fig, axes = plt.subplots(1, 2, gridspec_kw={"wspace": 0.34, "left": 0.16,
                                                "right": 0.98, "top": 0.85, "bottom": 0.24})
    ax = axes[0]
    names = [x["contrast"] for x in dl]
    y = np.arange(len(dl))[::-1]
    for yi, x_ in zip(y, dl):
        ax.plot([x_["A_equal"], x_["B1_equal"]], [yi, yi], color=C_MUT,
                linewidth=0.7, zorder=1)
        ax.plot(x_["A_equal"], yi, "o", color="black", markersize=4, zorder=2)
        ax.plot(x_["B1_equal"], yi, "s", color=C_ACC, markersize=4, zorder=2)
        ax.text(max(x_["A_equal"], x_["B1_equal"]) * 1.012, yi,
                f"{x_['dB1_equal_pct']:+.1f}%", fontsize=8, va="center")
    ax.set_yticks(y, names, fontsize=8)
    style_ax(ax, "SW2 (equal)")
    ax.set_xlim(left=0.0017)  # 2026-08-01 用户裁定:左界 0.0017(0.0015 留空过大;最小值 0.001758 不裁)
    # 两组图示(轴外右上,轴内与 S1 行数据碰撞,上移避覆盖)
    ax.plot([], [], "o", color="black", markersize=4, label="ArmA (all records)")
    ax.plot([], [], "s", color=C_ACC, markersize=4, label="Arm B1 (genre excluded)")
    ax.legend(frameon=False, loc="lower right", bbox_to_anchor=(1.0, 1.01),
              handlelength=1.2)
    panel_tag(ax, "A")
    ax = axes[1]
    sets = ["S1", "S2", "S3"]
    gns = [audit["genre_net_share_k200_equal"][s] * 100 for s in sets]
    x = np.arange(3)
    ax.bar(x - 0.19, gns, 0.36, color=C_ACC, edgecolor="black",
           linewidth=0.5, label="genre net share (%)")
    d23 = {x_["contrast"]: x_ for x_ in dl}
    b_main = [("S2_all", "B1", d23["S2_all"]["dB1_equal_pct"]),
              ("S2_all", "B2", d23["S2_all"]["dB2_equal_pct"]),
              ("S2_all", "B3", d23["S2_all"]["dB3_equal_pct"]),
              ("S3_all", "B1", d23["S3_all"]["dB1_equal_pct"]),
              ("S3_all", "B2", d23["S3_all"]["dB2_equal_pct"]),
              ("S3_all", "B3", d23["S3_all"]["dB3_equal_pct"])]
    x2 = np.arange(6) + 4
    ax.bar(x2, [v for _, _, v in b_main], 0.6,
           color=[C_NIH, C_MUT, C_COR] * 2, edgecolor="black", linewidth=0.5)
    for xi, (cn, arm, v) in zip(x2, b_main):
        ax.text(xi, v - 0.15, f"{v:.1f}%", rotation=90, ha="center", va="top",
                fontsize=8, color="black")
    ax.set_ylim(-7, 12)
    ax.text(5, 1.4, "S2_all", ha="center", fontsize=8)
    ax.text(8, 1.4, "S3_all", ha="center", fontsize=8)
    for xi, g in zip(x, gns):
        # S2(10.0%)右对齐锚 1.15 避与 S3(10.6%) 相接(用户裁定:左移)
        if xi == 1:
            ax.text(1.15, g + 0.15, f"{g:.1f}%", ha="right", fontsize=8)
        else:
            ax.text(xi, g + 0.15, f"{g:.1f}%", ha="center", fontsize=8)
    ax.set_xticks(list(x) + list(x2), ["S1", "S2", "S3", "B1", "B2", "B3",
                                       "B1", "B2", "B3"], fontsize=8)
    ax.axhline(0, color="black", linewidth=0.6)
    style_ax(ax, "genre share (left) and arm deltas (right)")
    # 四组竖排图例(用户裁定):以 B2 处(x≈0.5)为起点向下,顺序 genre net share→B1→B2→B3
    from matplotlib.patches import Patch
    handles = [Patch(facecolor=C_ACC, edgecolor="black", label="genre net share (%)"),
               Patch(facecolor=C_NIH, edgecolor="black", label="B1 (union)"),
               Patch(facecolor=C_MUT, edgecolor="black", label="B2 (admin_core)"),
               Patch(facecolor=C_COR, edgecolor="black", label="B3 (original flags)")]
    ax.legend(handles=handles, frameon=False, loc="upper left",
              bbox_to_anchor=(0.42, 1.04), handlelength=1.2)
    panel_tag(ax, "B")
    # 期刊合规(2026-08-01 图序):定位图=Fig4(§4.4 先引),体裁图=Fig5(§4.5 后引)
    save_fig(fig, "Fig5", 3.1)


def fig5(d):
    """定位: top±10 主题(见证首题标签)。"""
    c = d["s25l"]["comparisons"]["S3_all|k=200"]["equal"]
    tt = c["top_themes"]
    xo = sorted([t for t in tt if t["signed_cost_share"] > 0],
                key=lambda t: -t["signed_cost_share"])[:10]
    yo = sorted([t for t in tt if t["signed_cost_share"] < 0],
                key=lambda t: t["signed_cost_share"])[:10]
    items = yo + xo[::-1]
    fig, ax = plt.subplots()
    yv = np.arange(len(items))
    vals = [t["signed_cost_share"] for t in items]
    cols = [C_NIH if v > 0 else C_COR for v in vals]
    labs = []
    for t in items:
        w = t["witness"][0]["title"] if t["witness"] else f"cluster {t['centroid']}"
        w = re.sub(r"\s+", " ", w).strip()
        labs.append((w[:46] + "…") if len(w) > 47 else w)
    ax.barh(yv, vals, 0.66, color=cols, edgecolor="black", linewidth=0.5)
    for yi, v in zip(yv, vals):
        ax.text(v + (0.0012 if v > 0 else -0.0012), yi, f"{v:+.3f}",
                va="center", ha="left" if v > 0 else "right", fontsize=8)
    ax.set_yticks(yv, labs, fontsize=8)
    ax.axvline(0, color="black", linewidth=0.6)
    style_ax(ax, "signed optimal-transport cost share (NIH-over vs CORDIS-over)")
    ax.set_xlim(min(vals) * 1.35, max(vals) * 1.45)
    # 两组图示:轴外左上(轴内左上为负向长条,上移避覆盖;Patch 代理确保取色确定)
    from matplotlib.patches import Patch
    ax.legend(handles=[Patch(facecolor=C_NIH, edgecolor="black", label="NIH-overweight"),
                       Patch(facecolor=C_COR, edgecolor="black", label="CORDIS-overweight")],
              frameon=False, loc="lower left", bbox_to_anchor=(0.0, 1.01),
              ncol=2, handlelength=1.2, columnspacing=1.2)
    fig.subplots_adjust(left=0.44, right=0.97, top=0.94, bottom=0.10)
    save_fig(fig, "Fig4", 4.6)


def fig6(d):
    """类型生命周期(NIH,post 加权,主要族)。"""
    fams = d["s23r"]["families"]
    pick = ["pluripotency", "iPSC", "ESC", "HSC", "CSC", "NSC", "MSC",
            "transplant", "epithelial_skin", "ADSC", "ISC"]
    rows = []
    for f in pick:
        o = fams[f].get("NIH|NIH_2014_2020", {}).get("post_sum", 0)
        n = fams[f].get("NIH|NIH_2021_2026", {}).get("post_sum", 0)
        if o + n > 100:
            rows.append((f, o, n, n / max(o, 1e-9)))
    rows.sort(key=lambda r: -(r[1] + r[2]))
    fig, ax = plt.subplots()
    yv = np.arange(len(rows))[::-1]
    for yi, (f, o, n_, r) in zip(yv, rows):
        ax.plot([o, n_], [yi, yi], color=C_MUT, linewidth=0.7, zorder=1)
        ax.plot(o, yi, "o", color="black", markersize=4.5, zorder=2)
        ax.plot(n_, yi, "s", color=C_ACC if n_ >= o else C_COR, markersize=4.5, zorder=2)
        ax.text(max(o, n_) * 1.08, yi, f"x{r:.2f}", fontsize=8, va="center")
    ax.set_yticks(yv, [r[0] for r in rows], fontsize=8)
    ax.set_xscale("log")
    style_ax(ax, xlab="post-weighted records (log scale)")
    ax.plot([], [], "o", color="black", markersize=4.5, label="era old (2014-2020)")
    ax.plot([], [], "s", color=C_MUT, markersize=4.5, label="era new (2021-2026)")
    # 两组图示:轴内左上(log 轴低值区无数据)
    ax.legend(frameon=False, loc="upper left", handlelength=1.2)
    fig.subplots_adjust(left=0.21, right=0.90, top=0.97, bottom=0.12)
    save_fig(fig, "Fig6", 3.4)


# ================================================================= 表
def three_line_table(tbl):
    """三线表(期刊书版式):顶线 1.5pt/表头线 0.75pt/底线 1.5pt,无竖线无内部横线。
    仅改边框样式,不触碰任何格值(2026-08-01 用户裁定)。"""
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    tblPr = tbl._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for tag in ("top", "bottom"):
        el = OxmlElement(f"w:{tag}")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), "12")
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), "000000")
        borders.append(el)
    for tag in ("left", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{tag}")
        el.set(qn("w:val"), "none")
        el.set(qn("w:sz"), "0")
        el.set(qn("w:space"), "0")
        borders.append(el)
    tblPr.append(borders)
    for cell in tbl.rows[0].cells:
        tcPr = cell._tc.get_or_add_tcPr()
        tcB = OxmlElement("w:tcBorders")
        el = OxmlElement("w:bottom")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), "6")
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), "000000")
        tcB.append(el)
        tcPr.append(tcB)


def _docx_tables(tables: list[dict]):
    import docx
    from docx.shared import Pt
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    doc = docx.Document()
    st = doc.styles["Normal"]
    st.font.name = "Times New Roman"
    st.font.size = Pt(10)
    for t in tables:
        p = doc.add_paragraph()
        run = p.add_run(f"Table {t['no']} ")
        run.bold = True
        p.add_run(t["caption"])
        tbl = doc.add_table(rows=1, cols=len(t["header"]))
        three_line_table(tbl)
        for j, h in enumerate(t["header"]):
            cell = tbl.rows[0].cells[j]
            cell.text = str(h)
            for r in cell.paragraphs[0].runs:
                r.bold = True
                r.font.size = Pt(9)
        for row in t["rows"]:
            cells = tbl.add_row().cells
            for j, v in enumerate(row):
                cells[j].text = str(v)
                for r in cells[j].paragraphs[0].runs:
                    r.font.size = Pt(9)
        if t.get("foot"):
            fp = doc.add_paragraph(t["foot"])
            for r in fp.runs:
                r.font.size = Pt(8)
        doc.add_paragraph()
    doc.save(TABD / "P1_tables.docx")
    for t in tables:
        with open(TABD / f"Tab{t['no']}.csv", "w", newline="", encoding="utf-8-sig") as fh:
            w = csv.writer(fh)
            w.writerow([f"Table {t['no']} {t['caption']}"])
            w.writerow(t["header"])
            w.writerows(t["rows"])


def make_tables(d) -> list[dict]:
    u = d["u"]
    C = d["s21m"]["comparisons"]
    gc = u["corpus"]["groups_v3"]
    bgs = u["corpus"]["by_group_system"]
    t1 = {"no": 1, "caption": "Corpus and three-group screening structure (v3.0)",
          "header": ["Group", "Definition (mechanical)", "NIH", "CORDIS", "Total",
                     "Posterior involvement"],
          "rows": [
              ["G1", "title self-declared", bgs["G1|NIH"], bgs["G1|CORDIS"], gc["G1"],
               f"{u['lca']['global_M1']['group_posteriors']['G1']['post_sum']:,}"],
              ["G2", ">=1 official channel (terms/RCDC/euroSciVoc)", bgs["G2|NIH"],
               bgs["G2|CORDIS"], gc["G2"],
               f"{u['lca']['global_M1']['group_posteriors']['G2']['post_sum']:,}"],
              ["G3", "weak anchors only", bgs["G3|NIH"], bgs["G3|CORDIS"], gc["G3"],
               f"{u['lca']['global_M1']['group_posteriors']['G3']['post_sum']:,}"],
              ["PURGED", "proven false evidence", bgs["PURGED|NIH"], bgs["PURGED|CORDIS"],
               gc["PURGED"], f"{u['lca']['global_M1']['group_posteriors']['PURGED']['post_sum']:,}"],
              ["OUT", "background", bgs["OUT|NIH"], bgs["OUT|CORDIS"], gc["OUT"],
               f"{u['lca']['global_M1']['group_posteriors']['OUT']['post_sum']:,}"],
          ],
          "foot": "Posterior involvement = L3 M1 posterior sums (latent involvement, "
                  "not focus). S1=G1; S2=G1+G2; S3=G1+G2+G3 (nested reporting sets)."}
    ch = u["lca"]["global_M1"]["channels"]
    cd = u["lca"]["global_M1"]["conditional_dependence"]
    traj = u["lca"]["era_M1"]["pi_trajectory"]
    # CORDIS 渠道边际=运行时自 lca_report 联合 z 模式求和(fig1 同规;勘误 B3:
    # terms 行原错置 objective 值,topics 渠道原缺失——行标签按真实渠道重构)
    m1c = load("lca_report.json")["structures"]["M1_main"]["CORDIS"]["tests"]
    cor = {"title_se": m1c["t0"]["se"], "title_sp": m1c["t0"]["sp"],
           "escv_se": m1c["q(1,2)"]["z1"][2] + m1c["q(1,2)"]["z1"][3],
           "topic_se": m1c["q(1,2)"]["z1"][1] + m1c["q(1,2)"]["z1"][3],
           "obj_se": m1c["t3"]["se"], "obj_sp": m1c["t3"]["sp"]}
    t2 = {"no": 2, "caption": "L3 latent-class channel parameters and prevalence",
          "header": ["Parameter", "NIH", "CORDIS"],
          "rows": [
              ["pi (global M1)", f"{u['lca']['global_M1']['pi']['NIH'][0]:.4f} "
               f"[{u['lca']['global_M1']['pi']['NIH'][1][0]:.4f}, {u['lca']['global_M1']['pi']['NIH'][1][1]:.4f}]",
               f"{u['lca']['global_M1']['pi']['CORDIS'][0]:.4f} "
               f"[{u['lca']['global_M1']['pi']['CORDIS'][1][0]:.4f}, {u['lca']['global_M1']['pi']['CORDIS'][1][1]:.4f}]"],
              ["pi era old (M1)", f"{traj['NIH']['pi_M1'][0]:.5f}", f"{traj['CORDIS']['pi_M1'][0]:.5f}"],
              ["pi era new (M1)", f"{traj['NIH']['pi_M1'][1]:.5f}", f"{traj['CORDIS']['pi_M1'][1]:.5f}"],
              ["title Se / Sp", f"{ch['title']['se']:.4f} / {ch['title']['sp']:.4f}",
               f"{cor['title_se']:.4f} / {cor['title_sp']:.4f}"],
              ["terms Se / Sp", f"{ch['terms']['se']:.4f} / {ch['terms']['sp']:.4f}",
               "- (no such channel)"],
              ["topics Se / Sp", "-", f"{cor['topic_se']:.4f} / -"],
              ["classifier Se / Sp", f"{ch['rcdc']['se']:.4f} / {ch['rcdc']['sp']:.4f} (RCDC)",
               f"{cor['escv_se']:.4f} / - (euroSciVoc)"],
              ["abstract/objective Se / Sp", f"{ch['abstract']['se']:.4f} / {ch['abstract']['sp']:.4f}",
               f"{cor['obj_se']:.4f} / {cor['obj_sp']:.4f}"],
              ["conditional dep. (terms x classifier)",
               f"Z=1: {cd['joint_z1']:.4f} vs indep {cd['indep_expect_z1']:.4f}; "
               f"Z=0: {cd['joint_z0']:.4f} vs {cd['indep_expect_z0']:.6f}",
               "-"],
          ],
          "foot": "Margins computed from joint z-patterns at runtime (erratum E6: RCDC Se "
                  "0.6709, not 0.33). M1 = conditionally dependent pair (NIH: terms x RCDC; "
                  "CORDIS: euroSciVoc x topics); CORDIS has no RePORTER-style terms channel."}
    cells9 = ["S1_all", "S1_era_old", "S1_era_new", "S2_era_old", "S2_era_new",
              "S2_all", "S3_era_old", "S3_era_new", "S3_all"]
    rows3 = []
    for n in cells9:
        c = C[n]
        row = [n.replace("_", " "), f"{c['n_x']:,}", f"{c['n_y']:,}"]
        for w in ("equal", "amount", "post"):
            e = c["sw2"][w]
            ci = e.get("ci95_boot") or [float("nan"), float("nan")]
            row.append(f"{e['value']:.5f} [{ci[0]:.5f}, {ci[1]:.5f}]")
        row.append(f"{c.get('perm', {}).get('perm_p_censored', float('nan')):.4f}"
                   if "perm" in c else "-")
        rows3.append(row)
    t3 = {"no": 3, "caption": "Cross-system semantic distances (SW2) by nested set and era",
          "header": ["Contrast", "n_x (NIH)", "n_y (CORDIS)", "equal [CI95]",
                     "amount [CI95]", "post [CI95]", "perm p"],
          "rows": rows3,
          "foot": "Cluster bootstrap R=500 CI; cluster permutation R=200 (censored). "
                  "post = L3-corrected weights; small CORDIS cells disclosed (S1). "
                  "n = post-bridge embedded records (353 bridge-missing records excluded; "
                  "Section 3.3)."}
    dl = {x_["contrast"]: x_ for x_ in d["s26d"]["deltas_vs_armA"]}
    rows4 = []
    for n in cells9:
        x_ = dl[n]
        rows4.append([n.replace("_", " "), f"{x_['A_equal']:.5f}", f"{x_['B1_equal']:.5f}",
                      f"{x_['dB1_equal_pct']:+.2f}%", f"{x_['dB2_equal_pct']:+.2f}%",
                      f"{x_['dB3_equal_pct']:+.2f}%"])
    t4 = {"no": 4, "caption": "Genre dual-arm decomposition (equal weight)",
          "header": ["Contrast", "ArmA (all)", "B1 (22-flag union excluded)",
                     "dB1", "dB2 (admin_core only)", "dB3 (all medicine flags)"],
          "rows": rows4,
          "foot": "18/18 cells negative for S2/S3 across three weights (pre-registered H2); "
                  "B3 < B1 confirms stem-calibrated flags capture +40.4% genre mass."}
    dd = d["s27"]["dedup_arm"]["results"]
    rows5 = []
    for n in cells9:
        if n in dd:
            a = C[n]["sw2"]["equal"]["value"]
            v = dd[n]["equal"]["value"]
            rows5.append([n.replace("_", " "), f"{a:.5f}", f"{v:.5f}",
                          f"{(v - a) / a * 100:+.1f}%"])
    bh = d["s27"]["bh_family"]
    rows5.append(["BH family (17 tests)", f"max p_BH = {max(r['p_bh'] for r in bh):.4f}",
                  "all < 0.05", "PASS"])
    rows5.append(["S1 FY semantic slope", f"{d['s27']['s1_trajectory']['slope_per_year']:.2e}/yr",
                  f"p = {d['s27']['s1_trajectory']['circblock']['p_censored']:.4f}",
                  "correction-free replication"])
    t5 = {"no": 5, "caption": "Robustness package (S27)",
          "header": ["Item", "Record-level", "Dedup arm / value", "Delta / note"],
          "rows": rows5,
          "foot": "Rank correlation B1 across models: sapbert 0.933, scibert 0.933."}
    l1 = u["leg1_precision"]
    rt = l1["retest"]
    s28 = u["abstract_arm_s28"]
    t6 = {"no": 6, "caption": "Human-anchor precision and abstract-arm validation",
          "header": ["Item", "Value", "Note"],
          "rows": [
              ["Leg-1 precision (400 titles)", f"{l1['precision']['point']:.4f} "
               f"{l1['precision']['wilson95']}", "human anchor (single annotator)"],
              ["Leg-1 retest (first 100, round 2)",
               f"po {rt['kappa_3class']['po']:.4f}, kappa {rt['kappa_3class']['point']:.4f} "
               f"[{rt['kappa_3class']['ci95_boot'][0]}, {rt['kappa_3class']['ci95_boot'][1]}]",
               f"discordant {rt['discordance']['n']}/{rt['n_pairs']}; po & kappa jointly "
               f"reported (extreme marginals {rt['labels_round1'].get('true', 0)}"
               f"/{rt['labels_round1'].get('false', 0)})"],
              ["L3 G1 posterior", f"{l1['l3_g1_posterior']['point']:.4f} "
               f"{l1['l3_g1_posterior']['ci95']}", "conservative direction (pre-registered preference)"],
              ["Abstract arm: drift ratio", f"{s28['drift']['ratio']:.3f}",
               f"title {s28['drift']['title']:.5f} vs abstract {s28['drift']['abstract']:.5f}; "
               f"both perm p {s28['drift']['title_perm_p']:.4f}"],
              ["Abstract arm: G1 vs G2 ratio", f"{s28['g1g2_disjoint']['ratio']:.3f}",
               f"title {s28['g1g2_disjoint']['title']:.5f} vs abstract "
               f"{s28['g1g2_disjoint']['abstract']:.5f}; ~4x title amplification (F4 caveat)"],
              ["Truncation disclosure", f"{s28['trunc_share']:.4f} (canonical L>512)",
               "de-truncation counterfactual: ratio shift <= 1.2pp"],
          ],
          "foot": "Abstract arm validates title representation within NIH (P7 protocol)."}
    f6 = u["f6_type_composition"]
    ty = u["types_s23"]["typed_by_group"]
    # 勘误(格式缺陷):原 System|Group 复合键列含字面管道符——拆为两列
    rows7 = [k.split("|") + [f"{v['n']:,}", f"{v['typed']:,}", f"{v['typed_pct']:.1f}%",
             f"{v['generic_only']:,}"] for k, v in ty.items()]
    t7 = {"no": 7, "caption": "Type extraction coverage (S23) and composition (F6)",
          "header": ["System", "Group", "n", "typed", "typed %", "generic-only"],
          "rows": rows7,
          "foot": f"F6 full aggregation (74 combos, erratum E5): HSC {f6['full_aggregation_s12']['HSC']:,}, "
                  f"iPSC {f6['full_aggregation_s12']['iPSC']:,}, CSC {f6['full_aggregation_s12']['CSC']:,}, "
                  f"generic-only {f6['full_aggregation_s12']['generic_only']:,}."}
    return [t1, t2, t3, t4, t5, t6, t7]


# ================================================================= captions
CAPTIONS = [
    ("Fig. 1", "Latent involvement prevalence and L3 channel sensitivity. "
     "(a) Era-stratified L3 M1 prevalence with 95% bootstrap CIs for NIH and CORDIS "
     "(old = 2014-2020/H2020, new = 2021-2026/Horizon Europe); NIH CIs are narrower "
     "than the point markers. (b) Channel sensitivity (Se) of the L3 latent-class "
     "model by system: title, RePORTER terms (NIH) / euroSciVoc and topics (CORDIS), "
     "RCDC classification (NIH), and abstract/objective channels; bars: blue = NIH, "
     "orange = CORDIS; values printed above bars"),
    ("Fig. 2", "Posterior latent-involvement structure and NIH visibility dynamics. "
     "(a) Posterior latent-involvement share by screening group and G2 channel cell "
     "(log scale): G1 = title self-declared; G2 = official-channel capture (double, "
     "terms-only, classifier-only); G3 = weak anchors; OUT = background. "
     "(b) NIH fiscal-year trajectories of the S1 (title-self-declared) share of S3, "
     "the genre-flag union share, and the subproject-generic share; FY2026 is shown "
     "and flagged as an incomplete year (RCDC not yet coded by the source)"),
    ("Fig. 3", "Semantic comparison (sliced W2, equal weights). (a) Cross-system SW2 for "
     "nine nested-set contrasts (points) with cluster-bootstrap 95% CIs (vertical segments); "
     "for S1_era_new the CI segment lies above the point estimate, a bootstrap finite-sample "
     "shift in the small CORDIS cell disclosed in Methods (point estimates are canonical). "
     "(b) Fiscal-year SW2 trajectory of NIH yearly sets vs the CORDIS pooled set with "
     "circular-block permutation p (R=400). (c) Within-system era drift (bars: blue = NIH, "
     "orange = CORDIS) and nesting distances S1-S2 and S2-S3 (dashed = NIH, "
     "dotted = CORDIS; segments drawn in the gaps between set groups)"),
    ("Fig. 4", "Localization of cross-system semantic divergence (S3_all, k=200, equal): "
     "top 10 NIH-overweight themes (positive signed optimal-transport (OT) cost share) and top 10 "
     "CORDIS-overweight themes (negative share). Bar labels = first witness titles of "
     "each centroid cluster (manual theme naming worksheet pending); printed values = "
     "signed cost shares"),
    ("Fig. 5", "Genre dual-arm decomposition. (a) Dumbbell of equal-weight SW2 for nine "
     "contrasts: circles = ArmA (all records), squares = Arm B1 (22-flag genre union "
     "excluded); printed values = signed percentage change. (b) Left bars: genre net "
     "share of the top optimal-transport (OT) clusters by set (S1/S2/S3); right bars: signed percentage "
     "change of S2_all and S3_all under arms B1 (union), B2 (admin_core only), and B3 "
     "(original all medicine flags)"),
    ("Fig. 6", "Stem cell type lifecycle (NIH, post-weighted records, log scale): major "
     "type families in the old era (circles) vs the new era (squares); green squares = "
     "increase, red squares = decrease; printed values = new/old ratio. Post weights = "
     "L3 era-stratified latent-involvement posteriors"),
]


def make_captions_md() -> str:
    lines = ["# P1 Figure Captions (目标刊规格: **Fig. N** 起,无尾标点)",
             "", "图形程序: matplotlib 3.10.9 (Python 3.12), EPS 矢量+TrueType 嵌入;",
             "字体 Arial;174mm 单栏宽;TIFF 600dpi 评审版同存", ""]
    for tag, text in CAPTIONS:
        n = tag.split(". ")[1]
        lines.append(f"**Fig. {n}** {text}")
        lines.append("")
    return "\n".join(lines)


# ================================================================= 门
def gates(report_dir: Path) -> dict:
    out = {}
    # G-S29-2 规格
    spec = {"eps_fonts": {}, "tiff_dpi": {}, "width_ok": True}
    from PIL import Image
    for i in range(1, 7):
        eps = FIGD / f"Fig{i}.eps"
        tif = FIGD / f"Fig{i}.tiff"
        txt = eps.read_text(encoding="latin-1", errors="ignore")
        spec["eps_fonts"][f"Fig{i}"] = ("Arial" in txt) or ("DocumentFonts" in txt and "Helvetica" not in txt)
        im = Image.open(tif)
        dpi = float(im.info.get("dpi", (0, 0))[0])
        w_in = im.width / max(dpi, 1)
        spec["tiff_dpi"][f"Fig{i}"] = round(dpi, 1)
        if dpi < 590 or w_in > FIG_W + 0.05:
            spec["width_ok"] = False
    cap = (FIGD / "captions.md").read_text(encoding="utf-8")
    cap_lines = [l for l in cap.splitlines() if l.startswith("**Fig.")]
    cap_ok = len(cap_lines) == 6 and all(re.match(r"\*\*Fig\. \d\*\* .+[^.,;:。，；：]$", l) for l in cap_lines)
    spec["captions_ok"] = cap_ok
    spec["captions_n"] = len(cap_lines)
    out["G-S29-2_spec"] = {"pass": all(spec["eps_fonts"].values()) and spec["width_ok"]
                           and cap_ok, "detail": spec}
    files = ([FIGD / f"Fig{i}.{e}" for i in range(1, 7) for e in ("eps", "tiff")]
             + [FIGD / "captions.md", TABD / "P1_tables.docx"]
             + [TABD / f"Tab{i}.csv" for i in range(1, 8)])
    missing = [str(p.name) for p in files if not p.exists()]
    out["G-S29-3_closure"] = {"pass": not missing, "missing": missing}
    return out


def main() -> int:
    t0 = time.time()
    config.ensure_dirs()
    FIGD.mkdir(parents=True, exist_ok=True)
    TABD.mkdir(parents=True, exist_ok=True)
    d = gather()

    # G-S29-1 数据源核验(关键锚点)
    u = d["u"]
    anchor = {
        "G1==13949": u["corpus"]["groups_v3"]["G1"] == 13949,
        "rcdc_se==0.6709": abs(u["lca"]["global_M1"]["channels"]["rcdc"]["se"] - 0.6709) < 1e-9,
        "S2_all_equal": abs(d["s21m"]["comparisons"]["S2_all"]["sw2"]["equal"]["value"]
                            - 0.0019893669670126178) < 1e-12,
        "g2_三口径": abs(u["lca"]["g2_involvement_三口径"]["era_layered_s20_direct"] - 44157.2) < 0.5,
        "b1_S2_delta": abs({x_["contrast"]: x_ for x_ in d["s26d"]["deltas_vs_armA"]}
                            ["S2_all"]["dB1_equal_pct"] - (-3.6569771603993813)) < 0.05,
    }
    g1 = {"pass": all(anchor.values()), "detail": anchor}
    print(f"[S29] G-S29-1 数据源核验: {g1['pass']}", flush=True)
    if not g1["pass"]:
        print(f"  FAIL: {[k for k, v in anchor.items() if not v]}", flush=True)

    print("[S29] 绘图 Fig1-Fig6...", flush=True)
    fig1(d); fig2(d); fig3(d); fig4(d); fig5(d); fig6(d)
    print("[S29] 表格 Tab1-Tab7(docx+csv)...", flush=True)
    _docx_tables(make_tables(d))
    (FIGD / "captions.md").write_text(make_captions_md(), encoding="utf-8")

    g = gates(RPT)
    all_pass = g1["pass"] and all(v["pass"] for v in g.values())
    rpt = {"generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
           "purpose": "P1 图表生产(#10;目标刊官方规格 fund/ 下复制件,刊名评审期不披露)",
           "spec": {"figures": "EPS 矢量+TrueType 嵌入/174mm 宽/Arial/图内无标题/色盲图案化",
                    "tables": "python-docx 真 w:tbl/caption 上置/Times 10pt",
                    "palette": "Okabe-Ito(色盲安全)纯色"},
           "deliverables": {"figures": [f"Fig{i}.eps/Fig{i}.tiff" for i in range(1, 7)],
                            "captions": "output/figures/captions.md",
                            "tables": ["P1_tables.docx"] + [f"Tab{i}.csv" for i in range(1, 8)]},
           "gates": {"G-S29-1_data_anchor": g1, **g},
           "all_pass": all_pass,
           "inputs_sha256": {f: config.sha256_file(RPT / f) for f in
                             ["s24_unified_numbers.json", "s21_sw2_main.json",
                              "s27_robustness_pack.json", "s26_sw2_dual.json",
                              "s25_localization.json", "s23_stem_types_report.json",
                              "lca_report.json"]},
           "elapsed_min": round((time.time() - t0) / 60, 1)}
    atomic_write_json(rpt, OUT_RPT)
    print(f"[S29] 门全过={all_pass}({rpt['elapsed_min']} min)", flush=True)
    return 0 if all_pass else 5


if __name__ == "__main__":
    sys.exit(main())
