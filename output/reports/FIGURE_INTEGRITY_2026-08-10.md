# 图件完整性固化清单(2026-08-10,Phase B 前)

> 目的:为 6 张 P1 图件(TIFF 600dpi 评审版)在归档前固化字节基线与独立见证链。
> 权威层哈希=SHA256(对齐 PROVENANCE 惯例),md5 为工作层便利双列。
> 图件本体不入 git(output/figures/ 忽略,由 s29 确定性复现);本清单钉死"复现须产出的字节"。
> EPS 含 CreationDate 非字节稳定,不在本清单;以 TIFF 为字节锚。

## 1. 当前 6 TIFF(2026-08-10,s29 重跑后;s29 绘图代码自 d1ded31 起 git 实证零改动)

| 文件 | bytes | md5 | sha256 |
|---|---|---|---|
| Fig1.tiff | 409,884 | b6a866a872014fbe2c645866c7c8984e | f0c60136e623a1004246db2a4b6326178a96673929daacfd021e5d4f471fdbf5 |
| Fig2.tiff | 434,754 | 0b8930017b6c34648a71107db3e92219 | aa8e29bb63a1b9d2dbdb700b3a21f3c7e70841bd1573d4329bede0d21f461b36 |
| Fig3.tiff | 782,696 | 71b50bdc54e031c5e29df5e693183a08 | 4671e81b8d0ff86b61d3faa4354daddc4b3bcdc4ca7e5f502c1a3024f9cde349 |
| Fig4.tiff | 870,796 | a9828bf1bd3308d08c7fe4a93055fda6 | be691f3ba59a02908e6961edb0591957b2ecd60e601ea3c44eeaec6b08a7d2ad |
| Fig5.tiff | 481,042 | dedc759c4158eb069a7e486dddc3c7dc | 36583cab44c76a1f10b018c385310cc3ddec062ae1f36bba71ca0094fb647166 |
| Fig6.tiff | 307,378 | 2ac4137217c286e3b4b3c3a4211db035 | 170bbe2ce671f628f757884de3d9fe9352a54b5fbd39b078bdf785793694a1bd |

## 2. 08-04 终态目检见证 PNG(已随本档入 output/reports/figure_witnesses_20260804/,源件在 cache/ 不入库)

| 文件 | 角色 | md5 | sha256 |
|---|---|---|---|
| _relayout_check_Fig1.png | Fig1 终态见证(08-04 13:59,面板重排后;Fig1 当日后续批次未再改) | 966d37f775f099bd74120be0783aca57 | 29fa1bd90b14b03d92a5cc00ead5d362d4ef86d4e2047f35bf59ea95b13904a7 |
| _relayout_check_Fig2b_legend.png | Fig2 终态见证(08-04 14:43,图例上移后=当日最终态) | ac4c74124630857b8c610f1725f08e23 | cbe52ba5b612d9070c84552e7435e0a048424ff3ab3e2379bd55cba810f4d983 |

## 3. 字节存档基线(output/figures/ 内,不入 git,本地留存)

| 存档 | 角色 | 关键哈希(md5) |
|---|---|---|
| `_backup_20260804_pre_relayout/`(08-04 13:53,重排前全 6 张) | **Fig3–6 字节基线**:四张与当前 TIFF 双哈希逐位全等(见 §1 同值);Fig1/2=重排前前态 | Fig1 238de268…/Fig2 902a1605…/Fig3–6 同 §1 |
| `_backup_20260804_pre_fig2b_legend/Fig2.tiff`(08-04 14:42) | Fig2 中间态(重排后/图例上移前) | 79a6d715b518f8a5b9c994fd09edab6a |

## 4. 复现验证方法(第三方可执行)

见证 PNG 系当前 TIFF 的 4× 降采样目检件。验证:对当前 TIFF 执行 `PIL Image.resize((1027,405), Image.LANCZOS)` 后与见证 PNG 逐像素比对。
**2026-08-10 实测**:Fig1 与 Fig2 均**最大通道差 0(逐像素全等)**;判别力阴性对照——Fig2 对中间态 PNG 差异 6,160 像素(>8 通道差),Fig1 换 BICUBIC/BILINEAR/NEAREST/BOX 重采样差 5,184–22,602 像素——唯独"LANCZOS×终态"归零,见证链有效。

## 5. 边界声明

- §1 钉的是当前字节;s29 任何未来重跑应复现同值,否则须查明绘图代码/输入数据/依赖版本漂移并留痕。
- 见证 PNG 锚定 1027×405 内容层,非 4110×1620 主字节层;叠合证据=s29 绘图代码 git 零改动(d1ded31 起)+G-S29 数据锚点门+Phase 0 当日字节一致验收。
