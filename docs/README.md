# 图 1 与表 1 的复现流程

[项目首页](../README.md) · [快速阅读](../00_先读我.md) · [复现步骤与参数](复现步骤与参数.md) · [数据来源与核验](数据来源与核验.md) · [数据清洗流程与核验](数据清洗流程与核验.md) · [原作者数据对照](原作者数据对照与复现.md) · [发布包校验](发布包校验.md)

## 从哪一步开始

| 想完成的任务 | 使用的输入 | 运行入口 | 查看结果 |
|---|---|---|---|
| 核对已发布的估计 | [逐股样本](../output/tables/sample_3000.csv)和已导出的带宽 | [verify.py](../verify.py) | 终端显示的逐列系数和跨语言误差 |
| 从快照重建样本、图表和参数试验 | [19 个指定输入](../data/SHA256SUMS) | [run.py](../run.py) | [报告和结果清单](../output/README.md) |
| 改动单项参数并独立估计 | 运行后生成的中间表 | [单项试验示例](复现步骤与参数.md) | 系数、标准误、p 值和断点拟合值 |
| 在 R 中重新选带宽并交叉验证 | [逐股样本](../output/tables/sample_3000.csv) | [reestimate.R](../reestimate.R) | [R 导出表](../output/diagnostics/table1_R.csv) |
| 审查来源与历史分类 | 成分名单、股本变动、基金公告和持仓 | [来源与字段说明](数据来源与核验.md) | [逐期覆盖率](../output/diagnostics/data_coverage.csv) |

## 处理顺序

```mermaid
flowchart TD
    subgraph S1["1. 原始与基准数据层 (data/)"]
        A1["data/sources/<br/>成分股·日行情·股本变动·基金持仓快照"]
        A2["data/SHA256SUMS<br/>输入完整性校验"]
        A3["data/reference/<br/>论文表1·图1·附表9基准坐标"]
    end

    subgraph S2["2. 清洗与面板构建层 (src/)"]
        B1["panel.py<br/>15期市值窗口·停牌处理·流通市值控制项"]
        B2["ownership.py & fund_reports.py<br/>剔除 ETF 联接·跨代码组合去重"]
        B3["rank_variants.py<br/>多口径A股日均市值排序变体"]
        B4["data/derived/<br/>universe / caps / direct_holdings / rank_metrics"]
    end

    subgraph S3["3. 计量识别与网格校验层 (src/ & R)"]
        C1["model.py & analysis.py<br/>按流通 A 股计算持股比例<br/>模糊断点回归（三次·三角核·公司聚类）"]
        C2["explore.py & denominators.py<br/>18,240 组设定与同样本分母检验"]
        C3["explorer.py<br/>384组去重交互方案估计"]
        C4["reestimate.R & verify.py<br/>R 独立估计与 Python 复核"]
    end

    subgraph S4["4. 成果输出层 (output/)"]
        D1["output/figures/<br/>图 1 与表 1（PNG / SVG）"]
        D2["output/tables/<br/>sample_3000·table1.csv/tex·summary.json"]
        D3["output/diagnostics/<br/>43 项审计与网格诊断表"]
        D4["output/pdf/ & 交互页<br/>6页复现报告PDF & 参数对照HTML"]
    end

    A1 --> A2
    A2 --> B1
    A2 --> B2
    B1 --> B3
    B1 --> B4
    B2 --> B4
    B3 --> B4
    B4 --> C1
    A3 --> C1
    B4 --> C2
    A3 --> C2
    B4 --> C3
    C1 --> C4
    C1 --> D1
    C1 --> D2
    C2 --> D3
    C3 --> D4
    D1 --> D4
    D2 --> D4
```

## 核对口径

股票期记录来自公开市场和持仓快照。主方案使用报告期末流通 A 股股数。参见[同样本分母对照](../output/figures/figure1_denominators.png)和[9 项配对估计](../output/diagnostics/denominator_paired.csv)。论文披露的带宽用于固定带宽回归，自动带宽由本样本估计。论文的系数与图上读数用作事后比较，未写入股票期持仓或市值。探索性方案经过结果筛选，解释时请同时检查分母、样本量和显著性。

[数据分层](../data/README.md) · [源码与模块依赖](../src/README.md) · [测试说明](../tests/README.md) · [结果目录](../output/README.md)
