# `output/` 复现产物目录说明

[六页报告](pdf/图1与表1_复现报告.pdf) · [图 1 对照](figures/figure1_comparison.png) · [同样本分母对照](figures/figure1_denominators.png) · [表 1](figures/table1.png) · [核算工作簿](图1与表1_数据与核算.xlsx) · [复现步骤与参数](../docs/复现步骤与参数.md)

本目录存放图表、核心样本、敏感性试验、报告与离线交互页。主结果为 `100 × unique_passive / tradable`，分母取报告期末流通 A 股股数。`holding_total` 保存公司总股本口径。工作簿单独导出。R 的校验结果由 `Rscript reestimate.R --check` 生成。

---

## 目录结构与产物清单

```text
output/
├── pdf/
│   └── 图1与表1_复现报告.pdf          # 6页出版级矢量复现报告（含主结果、敏感性、去重审计与分母检验）
├── 图1与表1_数据与核算.xlsx          # 4 个工作表，黄色持股数单元格可在副本中编辑
├── 图1与表1_参数对照.html              # 离线交互式网页，支持切换 384 组去重设定实时对比表 1 与图 1
├── figures/                           # 矢量与高清位图（均提供 .png 与 .svg 双格式）
│   ├── figure1.{png,svg}              # 主方案复现图 1
│   ├── figure1_comparison.{png,svg}   # 复现图 1 与论文原图叠加对比
│   ├── figure1_denominators.{png,svg} # 同一批股票的流通 A 股与公司总股本口径对照
│   ├── figure1_published.{png,svg}    # 论文原图数字化重绘对照
│   ├── figure1_class_audit.{png,svg}  # 多份额/分级基金重复计入审计示意
│   └── table1.{png,svg}               # 主方案表 1 排版图
├── tables/                            # 核心结果与主回归样本数据
│   ├── sample_3000.{csv,parquet}      # 最终用于表 1 与图 1 的 3,000 行标准样本
│   ├── table1.{csv,tex}               # 表 1 数值表与 LaTeX 源码
│   ├── figure1_points.csv             # 图 1 的 20 个分组散点数据
│   ├── figure1_curves.csv             # 图 1 左右两侧局部三次多项式曲线坐标
│   └── summary.json                   # 核心复现指标机器可读摘要
└── diagnostics/                       # 43 份核验和敏感性试验明细
    ├── wind_csmar_diff_audit.csv      # 本地 Wind/CSMAR 原始包与公开快照的 16 项差异核对
    ├── wind_csmar_summary.csv         # Wind/CSMAR 多口径表 1（3）与图 1 对照（含 ST 核验）
    ├── wind_csmar_table1.csv          # 核心方案三列完整回归（fixed 与 mserd）
    ├── wind_csmar_appendix9.csv       # Wind/CSMAR 口径下附表 9 多项式阶数核对
    ├── cleaning_summary.csv           # 23 项清洗/异常标记在底池、主样本和 ±44 窗口中的计数
    ├── cleaning_flags_sample.csv      # 3,000 行主样本逐股逐期的布尔清洗标记
    ├── cleaning_sensitivity.csv       # 42 组设定（排名前/窗口内剔除、缩尾、分子与排序）对照结果
    ├── specification_grid.csv.gz      # 18,240 组清洗/排序/持股设定全网格结果
    ├── explorer_comparison.csv        # 384 组去重设定对比明细
    ├── explorer_summary.csv           # 按分子/分母口径汇总的显著性与误差统计
    ├── exploratory_matches.csv        # 与论文表 1 六系数最接近的 Top 方案清单
    ├── table1_R.csv                   # R 语言 rdrobust 独立复算结果（交叉验证）
    ├── cases.csv                      # 基准及关键对照方案的完整回归输出（含常规与稳健 SE）
    ├── moments.csv                    # 带宽 ±44 下表 2 矩条件核对
    ├── bandwidth_sweep.csv            # 带宽敏感性扫描
    ├── omit_one_period.csv            # 15 期逐期剔除（留一法）稳健性检验
    ├── appendix9_check.csv            # 对应论文附表 9（0/1/2 阶多项式）复算对比
    ├── denominator_paired.csv         # 三对分母、三列回归，同样本估计差及公司聚类区间
    ├── denominator_check.csv          # 252 个分母及缺失处理对照
    ├── tradable_source.csv            # 3,000 行期末流通股数与行情反推值的差异
    ├── reported_field_check.csv       # 持股数、披露比例、持仓市值与反推流通股数的估计
    ├── reported_field_exceptions.csv  # 比例或折算价格异常的 48 条主样本记录
    └── shared_position.csv / fund_status.csv / ranking_grid.csv / holding_grid.csv 等
```

---

## 阅读建议

1. 快速了解结果可打开 [pdf/图1与表1_复现报告.pdf](pdf/图1与表1_复现报告.pdf)。
2. 要交互查看参数影响，请将[交互页](图1与表1_参数对照.html)下载到本地再用浏览器打开，也可从[发布页直接下载](https://github.com/kayzenline/finance-paper-replication/releases/download/v1.1.0/parameters.html)。
3. 核对具体回归样本与系数时，请查看 `tables/sample_3000.csv`、`tables/table1.csv` 以及 `diagnostics/table1_R.csv`。
4. 若要分辨哪些改变与原文最接近，可先查阅[去重方案](diagnostics/explorer_comparison.csv)，再分析[完整网格](diagnostics/specification_grid.csv.gz)。含 `codes_` 的设定刻意重复统计部分持仓，只供诊断。
5. 要在固定股票和带宽的条件下查看分母影响，可对照[配对估计](diagnostics/denominator_paired.csv)与[各口径均值、落差和误差](diagnostics/moments.csv)。
