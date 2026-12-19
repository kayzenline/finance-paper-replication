# `data/` 数据分层架构说明

本目录采用三层数据隔离设计，将**只读原始快照（`sources/`）**、**脚本重建的衍生面板（`derived/`）**以及**论文基准读数（`reference/`）**严格分离，并通过根目录的 `SHA256SUMS` 保障离线复现的输入一致性。

---

## 数据流转流程图

```mermaid
flowchart LR
    subgraph S["data/sources/ (只读原始快照)"]
        S1["members.parquet<br/>15期×800只成分股"]
        S2["daily.parquet<br/>269万条日收盘价"]
        S3["share_events.parquet<br/>3.8万条股本变动"]
        S4["holdings.parquet<br/>基金全持仓明细 (47MB)"]
        S5["fund_status & linked_codes<br/>基金分类与关联代码"]
    end

    subgraph D["data/derived/ (脚本可重建)"]
        D1["caps.parquet<br/>各口径考察期市值"]
        D2["direct_holdings.parquet<br/>去重/未去重多口径持股"]
        D3["universe.parquet<br/>12,000行完整底表"]
        D4["rank_metrics.parquet<br/>多口径市值排序矩阵"]
    end

    subgraph R["data/reference/ (仅作事后比对)"]
        R1["table1.csv & appendix9.csv<br/>论文表1与附表9原值"]
        R2["figure1_points/line_*.csv<br/>论文图1数字化散点与曲线"]
    end

    S1 --> D1
    S2 --> D1
    S3 --> D1
    S4 --> D2
    S5 --> D2
    D1 --> D3
    D2 --> D3
    D1 --> D4
    D3 --> OUT["模型估计 (src/model.py)"]
    D4 --> OUT
    R1 -.-> CMP["事后误差对比"]
    R2 -.-> CMP
    OUT --> CMP
```

---

## 子目录与核心文件说明

### 1. `data/sources/`（原始输入快照）
标准运行按 [SHA256SUMS](SHA256SUMS) 检查 14 个来源文件与 5 个参照文件。下表列出来源快照，详细出处和样本覆盖情况请看[数据来源与核验](../docs/数据来源与核验.md)。

| 文件 | 规模 / 维度 | 内容说明 |
| :--- | :--- | :--- |
| `members.parquet` | 12,000 行 × 7 列 | 2013-12 至 2020-12 共 15 期沪深 300（300 只）与中证 500（500 只）成分股及权重 |
| `daily.parquet` | 2,697,081 行 × 3 列 | A 股历史不复权日收盘价（`date`, `code`, `close`） |
| `share_events.parquet` | 38,733 行 × 7 列 | 上市公司历次股本变动事件（`total` 总股本、`tradable` 流通 A 股股数（主分母）、`ashares` A 股总股本、`freefloat` 自由流通股） |
| `holdings.parquet` | 约 47.6 MB | 15 个报告期公募基金全持仓明细 |
| `fund_status.parquet` | 7,129 行 × 21 列 | 按报告期识别的基金类别、ETF 联接标识、分级基金标识与报告公告号（`notice`） |
| `linked_codes.parquet` | 11,480 行 × 27 列 | 指向同一份定期报告的多份额及分级子代码映射表 |
| `market_alternative.parquet` | 约 2.1 MB | 第二数据源独立市值交叉核验表 |
| `supplement.parquet` | 约 27 KB | 已退市股票补充收盘价 |
| `class_example.csv` | 约 6 KB | 分级基金多代码重复披露典型案例（富国中证军工 2015 年中报） |
| `provider_coverage.csv` / `price_comparison.csv` / `market_crosscheck.csv` | 诊断小表 | 数据源覆盖率与跨源价格核对记录 |
| `hikyuu_manifest.json` | 快照标识与校验值 | 对应日行情源文件的版本、字节数和 SHA-256 |

### 2. `data/derived/`（程序生成的中间面板）
完整包省略了中间表。`python run.py` 从头生成以下四张表。仓库另存了在线整理阶段的 `ownership.parquet`，主流程不读取该文件。

- `caps.parquet`：12,000 条样本在各市值窗口下的总市值、A 股总市值与滞后流通市值。
- `direct_holdings.parquet`：按底层组合去重（`unique_passive`, `unique_broad`）及按关联代码加总（`codes_structured`, `codes_all`）的持股股数汇总。
- `universe.parquet`：合并市值与持股后的 12,000 行核心底表。
- `rank_metrics.parquet`：自然日、工作日、月均值、线性插值等排序敏感性变体矩阵。

### 3. `data/reference/`（论文基准数据）
其中的带宽用于对应的固定带宽估计，系数和图点用于比较。参照读数不参与持股构造、排名或筛选样本。

- `table1.csv` / `appendix9.csv`：论文表 1（3 列）与附表 9（0–2 阶多项式）官方系数与带宽。
- `figure1_points.csv` / `figure1_line_pixels.csv` / `figure1_line_order.csv`：论文图 1 中 20 个分组散点及拟合曲线的数字化坐标。
