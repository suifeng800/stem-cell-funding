# Vendored provenance — external/title_pipeline/

本目录三文件为 `fund/title_pipeline`(母管道,已冻结、未公开发表)**字节级原样拷贝**,
仅收录本论文直接消费且经其质量门验证的部分(P0 过 G1、P2 过 G2/G4、P5 仪器复用)。
拷贝时间 2026-08-04;母管道全仓不公开,此处仅为本仓可独立运行所需的最小代码面。

| 文件 | 原路径 | SHA256(与原件逐位一致) |
|---|---|---|
| `config.py` | `fund/title_pipeline/config.py` | `1eaa844f1b161e746b9d3bbf48e47883ab1ff730a447c81c44844672448dc15a` |
| `scripts/p0_data_foundation.py` | `fund/title_pipeline/scripts/p0_data_foundation.py` | `3df81b618f5bd020e1ff91235cfc094afed2e24a4739be1178dccca4f88a2a13` |
| `scripts/p5_entities.py` | `fund/title_pipeline/scripts/p5_entities.py` | `af4f62cafda5afba4700bf26c62834b0e2a600e3b19efe99378837ef42e307d6` |

消费方式(sc_config 实证):`config.py` 与 `p0_data_foundation.py` 由 `sc_config.py`
以独立模块名(tp_config/tp_p0)加载,仅取常量与纯函数(`norm_text`、
`core_project_num`、`atomic_write_json/parquet`、`ACTIVITY_CATALOG`、RePORTER 拉取参数、
`get_secret`、`sha256_file`);`p5_entities.py` 由 `s4_entity.py`/`s4b_entity_dict.py`
import(UTS 客户端、SapBERT 重排器、spaCy DLL 补丁)。

母管道其余部分(含已知多处与本论文无关的错误)不在本仓;本论文不引用其任何未列件。
注:`p5_entities.py:456` 内部有 `from p4_localization import kmeans_lloyd` 引用,仅在
其自身三方互验流程(非本仓复现路径)触发;s4/s4b 的消费面(UtsClient/SapBertReranker/
DLL 补丁)不经过该函数,故 p4_localization 不需随档。
