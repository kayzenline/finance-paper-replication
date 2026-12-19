# `src/` 源码架构说明

本目录包含数据采集、清洗、估计与报告生成代码。离线复现从快照开始，不调用在线采集接口。固定带宽使用论文披露的数值，自动带宽由样本重新估计。论文图点和回归系数只用于对照。

---

## 模块依赖流程图

```mermaid
flowchart LR
    subgraph L1["采集与底层快照 (可选在线)"]
        F1["fetch_market.py<br/>成分权重与行情"]
        F2["fetch_em.py<br/>股东与股本变动"]
        F3["prices.py & supplement.py<br/>不复权收盘价与退市补全"]
        F4["fund_reports.py & share_classes.py<br/>定期报告识别与多份额审计"]
    end

    subgraph L2["离线清洗与面板构建"]
        P1["prepare.py<br/>路径常量与基础清洗"]
        P2["panel.py<br/>15期市值窗口与控制变量"]
        P3["ownership.py<br/>组合级去重与持股口径"]
        P4["rank_variants.py<br/>多口径市值排序矩阵"]
    end

    subgraph L3["计量识别与敏感性检验"]
        M1["model.py<br/>局部多项式 Fuzzy RDD 核心"]
        M2["analysis.py<br/>表1/图1主估计与留一法"]
        M3["explore.py<br/>18,240组设定网格"]
        M4["denominators.py<br/>股本时点与分母配对检验"]
        M5["explorer.py<br/>384组交互方案估计"]
    end

    subgraph L4["图表·报告与交互导出"]
        O1["artwork.py<br/>矢量图1与表1绘制"]
        O2["report.py<br/>6页研究复现报告PDF"]
        O3["explorer.html<br/>离线参数对照交互页"]
        O4["excel_payload.py & workbook.mjs<br/>结构化Excel展示导出"]
    end

    F1 --> P1
    F2 --> P1
    F3 --> P1
    F4 --> P3
    P1 --> P2
    P2 --> P4
    P3 --> M1
    P2 --> M1
    P4 --> M3
    M1 --> M2
    M1 --> M3
    M1 --> M4
    M1 --> M5
    M2 --> O1
    M2 --> O2
    O1 --> O2
    M5 --> O3
    M2 --> O4
```

---

## 模块功能清单

### 1. 数据采集与外部交叉核验（在线阶段，离线复现无需重跑）
| 文件 | 职责说明 |
| :--- | :--- |
| `fetch_market.py` | 固定日行情快照并抓取月末指数成分权重 |
| `fetch_em.py` | 抓取公开披露的股本变动与机构持仓明细（带本地分页缓存） |
| `prices.py` | 从 Hikyuu 导出的原始行情构建紧凑的不复权日收盘价面板（单位：元） |
| `supplement.py` | 补全快照中缺失的已退市股票历史收盘价并交叉核验重叠日期 |
| `check_market.py` | 引入第二家独立数据源复核日度市值 |
| `check_members.py` | 可选在线复核 BaoStock 成分股存档（不改动主成分表） |
| `audit_sources.py` | 独立于目标系数的数据完整性与异常值审计 |

### 2. 数据清洗、去重与排序构建
| 文件 | 职责说明 |
| :--- | :--- |
| `prepare.py` | 定义全局路径常量（`SRC`、`DER`、`DIAG`）、15 个调样期列表及基础汇总函数 |
| `panel.py` | 计算 15 期考察期日均总市值/A股总市值、停牌前向填充、上月末流通市值，处理 `001979/000024` 吸收合并 |
| `fund_reports.py` | 根据基金定期报告标题识别历史 ETF 联接基金、分级基金与转型基金状态 |
| `share_classes.py` | 审计指向同一份底层定期报告公告编号（`notice`）的多个基金子代码 |
| `ownership.py` | 按底层投资组合严格去重并汇总各口径指数基金持股数量（`unique_passive`、`unique_broad`、`codes_all` 等） |
| `rank_variants.py` | 生成自然日、工作日、月均值、线性插值、窗口截断等数十种 A 股总市值排序变体 |
| `cleaning_audit.py` | 独立运行可复现清洗审计与 42 组设定（1 组基准 + 41 组对照：排名前/窗口内剔除、缩尾、分子与排序规则），不改写主结果 |
| `wind_csmar_replication.py` | 适配本地 `data/原始数据.zip`（Wind/CSMAR，商业原始包已忽略不入库），输出差异审计、Table 1 / 附表 9 与 ST 核验汇总 |

### 3. 计量建模与敏感性分析
| 文件 | 职责说明 |
| :--- | :--- |
| `model.py` | 核心估计引擎：实现 `rank_panel`、`rd`（封装 `rdrobust`）、独立加权 2SLS 交叉核验（`wald`）与图 1 分箱拟合（`plot_stats`） |
| `analysis.py` | 输出表 1、图 1 主结果，执行带宽扫描、逐期剔除（留一法）与附表 9 多项式阶数检验 |
| `explore.py` | 运行全维度设定网格（18,240 种组合），计算与原文 6 项系数的平均绝对相对误差（`six_mape`） |
| `denominators.py` | 独立核对报告日流通 A 股股数、持股字段及同样本分母差异，另检验更换为自由流通股本（`freefloat`）的影响 |
| `explorer.py` | 为离线交互对照页批量估计 384 组严格去重场景的三列回归 |
| `reference.py` | 从指定版本的论文 PDF 读取图 1 的点位和曲线，写入 `data/reference/`。离线复现直接读取已保存的参照文件 |

### 4. 可视化与报告生成
| 文件 | 职责说明 |
| :--- | :--- |
| `artwork.py` | 基于 ReportLab/Matplotlib 绘制出版级中文矢量图（图 1、对照图、多份额审计图与表 1） |
| `report.py` | 自动拼装 6 页矢量研究复现报告（`output/pdf/图1与表1_复现报告.pdf`） |
| `explorer.html` | 离线交互式参数对照网页模板 |
| `excel_payload.py` / `workbook.mjs` | 可选的 Excel 工作簿导出。需要额外的 Node.js 表格运行环境，另见[复现步骤](../docs/复现步骤与参数.md) |
