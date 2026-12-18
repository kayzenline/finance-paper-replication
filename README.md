# 指数基金是否稳定了股价？——图 1 与表 1 公开数据实证复现

本项目是对论文《指数基金是否稳定了股价？——来自断点回归的证据》（申宇、王博煊、杨青青、毛希林，《金融研究》2026 年第 2 期，总第 548 期，第 188–206 页）中**图 1**与**表 1**的离线可复现工程实现。

项目基于公开市场快照数据（2013 年 12 月至 2020 年 12 月，共 15 次半年度成分股调样、12,000 条成分股期次观测、核心窗口 3,000 条观测），系统重建了沪深 300 尾部（“凤尾”）与中证 500 头部（“鸡头”）的**模糊断点回归（Fuzzy RDD）**，并完成了 18,240 组清洗口径网格排查、多份额基金去重审计、分母敏感性检验以及 R 语言独立交叉验证。

---

## 核心复现结果速览

| 方案口径 | 表 1 Panel A (`T → CSI300`) Col (1)/(2)/(3) | 表 1 Panel B (`CSI300 → Holding%`) Col (1)/(2)/(3) | 表 2 带宽 ±44 均值 / 标准差 / 最大值 | 图 1 分组相关性 / `MAE` |
| :--- | :---: | :---: | :---: | :---: |
| **论文原值（基准）** | `0.2523** / 0.2639** / 0.2601**` | `5.2279** / 4.4330** / 4.9596**` | `2.15% / 2.50% / 22.31%` | `1.000 / 0.000` |
| **主方案（严格按组合去重 / 总股本）** | `0.4083*** / 0.3869*** / 0.3922***` | `1.0827* / 0.9048 / 0.9855` | `1.32% / 1.17% / 8.17%` | `0.931 / 0.899` |
| **诊断方案（自然日 + 关联代码直加 / 总股本）** | `0.2549 / 0.2624 / 0.2676` | `5.2350 / 4.3818 / 5.1943` | `2.23% / 2.51% / 21.54%` | `0.834 / 0.126` |
| **分母对照（严格去重 / 自由流通股本）** | `0.2490 / 0.2572 / 0.2604` | `5.3161 / 4.1396 / 4.9632` | `2.82%`（偏高） | `— / 0.629` |

> **关键发现**：公开数据严格去重后，断点方向与图 1 形态与论文高度一致（相关系数 `0.931`），但持股比例水平偏低。进一步审计表明，分级基金（母基金与 A/B 份额）及多份额代码的跨代码重复计入（如富国中证军工 2015 年中报）以及停牌日市值填充规则，是决定复现数值与原文贴合度的核心变量。详细分析见 [output/pdf/图1与表1_复现报告.pdf](output/pdf/图1与表1_复现报告.pdf)。

---

## 端到端架构与复现流程图

```mermaid
flowchart TD
    subgraph S1["1. 原始与基准数据层 (data/)"]
        A1["data/sources/<br/>成分股·日行情·股本变动·基金持仓快照"]
        A2["data/SHA256SUMS<br/>输入完整性校验"]
        A3["data/reference/<br/>论文表1·图1·附表9基准坐标"]
    end

    subgraph S2["2. 清洗与面板构建层 (src/)"]
        B1["panel.py<br/>15期市值窗口·停牌处理·流通市值控制项"]
        B2["ownership.py & fund_reports.py<br/>剔除ETF联接·跨代码组合去重"]
        B3["rank_variants.py<br/>多口径A股日均市值排序变体"]
        B4["data/derived/<br/>universe / caps / direct_holdings / rank_metrics"]
    end

    subgraph S3["3. 计量识别与网格校验层 (src/ & R)"]
        C1["model.py & analysis.py<br/>Fuzzy RDD (p=3, 三角核, CR1聚类)"]
        C2["explore.py & denominators.py<br/>18,240组设定网格 & 分母敏感性检验"]
        C3["explorer.py<br/>384组去重交互方案估计"]
        C4["reestimate.R & verify.py<br/>R语言rdrobust独立交叉复核"]
    end

    subgraph S4["4. 成果输出层 (output/)"]
        D1["output/figures/<br/>图1与表1矢量图 (PNG/SVG)"]
        D2["output/tables/<br/>sample_3000·table1.csv/tex·summary.json"]
        D3["output/diagnostics/<br/>34项审计与网格诊断表"]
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

---

## 目录架构总览

| 目录 / 文件 | 职责定位 | 详细架构文档 |
| :--- | :--- | :--- |
| **`src/`** | 核心源码目录（24 个模块），覆盖数据采集、清洗去重、RDD 建模、网格排查与报告绘制 | [src/README.md](src/README.md) |
| **`data/`** | 分层数据目录，含 `sources/` 离线快照、`derived/` 衍生面板与 `reference/` 论文基准 | [data/README.md](data/README.md) |
| **`output/`** | 全部复现产物，含图表、核心数据表、34 份诊断表、6 页 PDF 报告与交互对照页 | [output/README.md](output/README.md) |
| **`docs/`** | 扩展文档、方法论笔记与补充说明归档目录 | [docs/README.md](docs/README.md) |
| **`tests/`** | 自动化校验与回归测试扩展目录 | [tests/README.md](tests/README.md) |
| **`run.py`** | 一键离线复现总入口，内置 SHA-256 校验与多模式开关 | — |
| **`verify.py`** | 全链路结果核验脚本（校验样本量、代数恒等式与 R/Python 误差） | — |
| **`reestimate.R`** | R 语言 `rdrobust` 独立复算脚本，用于交叉验证 Python 估计精度 | — |
| **`重跑复现.command`** | macOS 双击启动脚本，自动激活环境并运行 `run.py` | — |
| **`requirements*.txt`** | Python 依赖清单（核心离线依赖、锁定版本与可选抓取依赖） | — |

> 注：本地大体积缓存与运行目录（`.venv/`、`cache/`、`tmp/`、`logs/`、`outputs/`）已通过 `.gitignore` 排除，不纳入版本库。

---

## 快速开始

### 1. 安装依赖

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. 离线一键复现

```bash
# 完整复现（含 18,240 组设定网格、交互对照页与 6 页 PDF 报告）
python run.py

# 快速复现主方案与报告（跳过完整设定网格）
python run.py --quick

# 仅计算数据与回归结果，不绘图或生成 PDF
python run.py --numbers-only

# 自行替换输入数据后的数值实验模式
python run.py --changed-inputs
```

### 3. 独立核验（Python + R）

```bash
# 运行自动化核验脚本
python verify.py

# 使用 R 语言 rdrobust 包交叉验证表 1（需安装 rdrobust）
Rscript reestimate.R
```
