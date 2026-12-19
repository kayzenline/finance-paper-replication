# 指数基金是否稳定了股价？｜图 1 与表 1 复现

[如何复现](#一如何复现本实验) · [数据清洗规则](#二数据清洗规则) · [核心代码](#三核心代码入口) · [结果与原文差距](#四结果与原文差距) · [完整报告](output/pdf/图1与表1_复现报告.pdf) · [清洗与差距详表](docs/数据清洗流程与核验.md)

本项目用公开数据复现申宇、王博煊、杨青青、毛希林（2026）《金融研究》第 2 期[《指数基金是否稳定了股价？——来自断点回归的证据》](http://www.jryj.org.cn/CN/abstract/abstract1584.shtml)第 194 页的 **图 1** 和 **表 1**。主方案以报告期末**流通 A 股股数**（`LISTED_A_SHARES`）为分母，表 1 面板 B 第（3）列估计为 **1.4831 个百分点**（固定原文带宽 `44.985`，`p = 0.0703`；自动 `mserd` 带宽为 `45.114`，`B = 1.4775`，`p = 0.0710`），方向与原文一致，未重现原文的 `4.9596` 与 5% 显著性。

> **发行版说明**：下方 `git clone` 默认获取 `main` 分支，包含完整的复现代码与最新的清洗审计脚本 `src/cleaning_audit.py`；[v1.1.0 发布包](https://github.com/kayzenline/finance-paper-replication/releases/tag/v1.1.0)（标签 `7a6afda`）保留打包后的报告、Excel、离线交互页和完整快照，[v1.0.0](https://github.com/kayzenline/finance-paper-replication/releases/tag/v1.0.0) 为旧版公司总股本口径。

---

## 一、如何复现本实验

### 1. 获取仓库

```bash
git clone --depth 1 https://github.com/kayzenline/finance-paper-replication.git
cd finance-paper-replication
```

若不想克隆仓库，也可直接从 [v1.1.0 发布页](https://github.com/kayzenline/finance-paper-replication/releases/tag/v1.1.0) 下载[完整复现包](https://github.com/kayzenline/finance-paper-replication/releases/download/v1.1.0/finance-paper-replication-v1.1.0.zip)或[仅下载结果](https://github.com/kayzenline/finance-paper-replication/releases/download/v1.1.0/finance-paper-results-v1.1.0.zip)（打包内容不含后续新增的 `src/cleaning_audit.py`）。

### 2. 三条复现路径（按需要选择）

```bash
# 路径 A：零依赖核对已生成结果（Python 标准库）
python3 -S verify.py
python3 -S -m unittest discover -s tests -v

# 路径 B：从 19 个校验快照离线全量重建面板、图表、报告与交互页（推荐 Python 3.12）
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python run.py
.venv/bin/python -S verify.py

# 路径 C：复现数据清洗审计与 42 组敏感性对照（不覆盖主结果）
.venv/bin/python src/cleaning_audit.py
```

### 3. 核对成功标准与可选选项

- **看到这些数字即代表复算一致**：图 1 左减右落差 `0.231995` pp；表 1（3）固定带宽 `h=44.985` 得 `A=0.3922, B=1.4831`、自动 `mserd` 得 `h=45.114, A=0.3919, B=1.4775`；`unittest` 13/13 通过。
- **可选加速与跨语言核验**：`run.py --quick` 跳过网格和交互页，`--numbers-only` 只出数值；安装 R 与 `rdrobust` 后可运行 `Rscript reestimate.R --check` 独立重选带宽并比对 Python（系数差 `< 1e-7`）。
- **平台提示**：Windows 用 `py -3.12 -m venv .venv` 并将 `.venv/bin/python` 换成 `.venv\Scripts\python.exe`；macOS 也可双击 [重跑复现.command](重跑复现.command)。详见[复现步骤与参数](docs/复现步骤与参数.md)。
- **为什么表 1 不带入图 1 的 100 带宽拟合值？** 图 1（`h=100`）仅用于可视化；表 1 的 `mserd` 最优带宽直接以 `±100` 窗口的 **3,000 行原始微观样本**为输入（原文第 192–194 页与附表 9 同理），表 2 才将 `44.985` 取整为 `44`（1,320 条）。

---

## 二、数据清洗规则

本实验严格区分“原始快照 → 清洗与去重 → 排名构建 → 断点估计”四层，**任何论文系数和图点读数都不进入样本构建**。完整计数与敏感性对照见 [docs/数据清洗流程与核验.md](docs/数据清洗流程与核验.md)。

| 环节 | 执行规则 | 未剔除边界与依据 |
| :--- | :--- | :--- |
| **1. 成分股** | 取 2013-12 至 2020-12 共 15 个半年度最后交易日的沪深 300（300 只）与中证 500（500 只），合计 12,000 个股票期；与 BaoStock 核对（11,999 直配 + `2015-12-31` 招商地产 `000024`→招商蛇口 `001979` 合并衔接，12,000/12,000 全匹配） | **ST/\*ST、暂停上市与重大违规股**由中证官方样本空间上游剔除；离线快照不含历史股票简称与行业字段，无法离线二次标记调样后 ST 或金融股 |
| **2. 日行情与停牌** | 2011-01-04 至 2020-12-31 **不复权收盘价**，保留 `closePrice > 0` 且 `transCount > 0`；4 只主快照缺失的已退市股从新浪补齐 3,689 条；停牌交易日沿用最近有效市值，上市前留空 | 保留 `n_trade < 120` 股票（底池 193 / 主样本 46）；反向测试证明停牌不填充会使第一阶段 `A` 跌至 `0.0590` |
| **3. 退市与股本** | 按股票代码与报告日做向后 `merge_asof`，严格保证 `share_event_date <= period`（无前视）；校验 `0 < tradable <= ashares <= total`，主分母取 `LISTED_A_SHARES`（流通 A 股） | **保留 `IS_USE=0` 的当前已退市股**（底池 740 / 主样本 175）避免幸存者偏差；未误用缓存中等于总股本的 `FREE_SHARES`；保留创业板（196）、科创板（2）、含非 A 股（256） |
| **4. 基金持仓分子** | 仅取 `ORG_TYPE == '01'`，清除 `(SECURITY_CODE, HOLDER_CODE)` 精确重复行；用**报告期历史定期报告标题、转型决议和合同**识别被动/增强/ETF 联接基金（402 个基金期次修正了联接标记，显式处理 `270010` 转型日与 `320022/159921` 合同）；按公告编号 `notice` 做投资组合级去重 | 剔除 ETF 联接与增强指数基金；`2014-06` `002573` 的 `150098/160806` 同公告重复持仓已去重；全样本零持仓记录为 `0` |
| **5. 市值排名与断点** | 6 月调样取上年 5-1 至当年 4-30，12 月取上年 11-1 至当年 10-30；按日均 A 股市值（`mvA30_carry`）对合并 800 只股票降序排列（同值按代码升序），取第 201–400 名，共 **3,000 行 / 730 只股票**；定义 `x = 300 − rank`、`T = 1[x ≥ 0]` | 允许缓冲区与换股上限造成的实际入选交叉（门槛内外各 244 条）；**不缩尾、不截尾**（`holding` 范围 `0.0903%–12.1533%`）；`lnMV` 标准化三次项 + 上月末 `lnFloatMV` + 14 期固定效应 |

**为什么不做排名前删股或窗口内二次剔除？**
- 原文表 1 样本量精确为 `3,000`（`15×200`），表 2 为 `1,320`（`15×88`），附表 6 在 `h=25..150` 也精确等于 `15×2h`——作者仅在**调样后**波动率计算时剔除了长期停牌股（`1,272`）。
- 实测显示：**排名前删股**（退市、A+H/A+B、低交易日、新股）会移位第 300 名门槛，让第一阶段 `A` 从 `0.3922` 崩塌到 `−0.0294 ~ 0.1690`；**窗口内删股**破坏 `N=3,000` 且 `B` 仍在 `1.1123 ~ 1.8778`（其中删退市股或删 19 条估值差记录导致的 `p < 0.05` 属幸存者偏差与事后删点）；**缩尾/截尾**下 `B` 仅在 `1.3887 ~ 1.5121`。

---

## 三、核心代码入口

完整依赖图见 [src/README.md](src/README.md)，数据分层见 [data/README.md](data/README.md)。

| 阶段 | 文件 | 作用 |
| :--- | :--- | :--- |
| **一键入口** | [run.py](run.py) | 校验 `data/SHA256SUMS`（19 份输入），串联面板重建、估计、网格、绘图、报告与交互页 |
| **底层采集（可选在线）** | [src/fetch_market.py](src/fetch_market.py) · [src/fetch_em.py](src/fetch_em.py) · [src/prices.py](src/prices.py) · [src/supplement.py](src/supplement.py) | 抓取成分权重、股本变动、机构持仓；构建不复权收盘价并补全 4 只缺失退市股 |
| **清洗与去重** | [src/prepare.py](src/prepare.py) · [src/fund_reports.py](src/fund_reports.py) · [src/share_classes.py](src/share_classes.py) · [src/ownership.py](src/ownership.py) | 历史报告标题识别联接/分级/转型、多代码公告号核查、组合级持仓去重汇总 |
| **市值与排名面板** | [src/panel.py](src/panel.py) · [src/rank_variants.py](src/rank_variants.py) | 15 期考察窗日均 A 股市值、停牌前向填充、合并衔接、`lnFloatMV` 及数十种排序变体 |
| **清洗审计与敏感性** | [src/cleaning_audit.py](src/cleaning_audit.py) | 输出 23 项标记计数、3,000 行逐股标记与 42 组对照估计（排名前/窗口内剔除、缩尾、分子与排序） |
| **Wind/CSMAR 原始包对照** | [src/wind_csmar_replication.py](src/wind_csmar_replication.py) | 读取本地 `data/原始数据.zip`（已忽略不入库），生成差异审计及自由流通/ST/Dsmvtl3 汇总表，详见[原作者数据对照](docs/原作者数据对照与复现.md) |
| **断点回归与分母检验** | [src/model.py](src/model.py) · [src/analysis.py](src/analysis.py) · [src/denominators.py](src/denominators.py) | Fuzzy RDD（`rdrobust` 三次、三角核、按公司聚类）+ 独立 WLS 2SLS 交叉校验、配对分母检验、流通股反推核对 |
| **网格探索与交互页** | [src/explore.py](src/explore.py) · [src/explorer.py](src/explorer.py) | 18,240 组全网格诊断与 384 组去重交互方案（`output/图1与表1_参数对照.html`） |
| **独立复核与测试** | [verify.py](verify.py) · [reestimate.R](reestimate.R) · [tests/test_replication.py](tests/test_replication.py) | 零依赖 Python 复算、R `rdrobust` 独立重选带宽核验、13 项离线单元测试 |
| **图表与报告** | [src/artwork.py](src/artwork.py) · [src/report.py](src/report.py) | 生成矢量图 1、分母对照图、表 1 与 6 页中文 PDF 复现报告 |

---

## 四、结果与原文差距

[![图 1 的同样本对照。流通 A 股口径的 20 个分组均值高于总股本口径，仍低于论文图中读数。](output/figures/figure1_denominators.png)](output/figures/figure1_denominators.png)

**图 1**　换用流通 A 股后，断点左、右两侧拟合值为 `1.7973%` 和 `1.5653%`，落差由 `0.1758` 增至 **`0.2320` 个百分点**（原图读数约 `0.2601`）；20 个分组点平均绝对误差从 `0.8989` 降到 `0.5120` 个百分点，相关系数为 `0.8745`。[原图叠图](output/figures/figure1_comparison.png)仅供对照。

**表 1**　使用论文公布的带宽，A 为入选概率跳跃，B 为入选对持股比例的估计影响（百分点）。

| 估计项 | 原文 | 流通 A 股（主方案） | A 股总股本 | 公司总股本（旧版） |
| :--- | ---: | ---: | ---: | ---: |
| A（1） | 0.2523 | 0.4083 | 0.4083 | 0.4083 |
| A（2） | 0.2639 | 0.3869 | 0.3869 | 0.3869 |
| A（3） | 0.2601 | 0.3922 | 0.3922 | 0.3922 |
| B（1） | 5.2279 | 1.5019 | 1.2997 | 1.0827 |
| B（2） | 4.4330 | 1.3975 | 1.0731 | 0.9048 |
| **B（3）** | **4.9596** | **1.4831** | **1.1802** | **0.9855** |
| B（3）双侧 p 值 | < 0.05 | 0.0703 | 0.0713 | 0.1115 |
| 窗口内观测数 | 3,000 | 3,000 | 3,000 | 3,000 |

- **同样本只换分母**（公司总股本 → 流通 A 股，2,309 条分母变小）：`A` 不变，第（3）列 `B` 上升 `0.4975` pp（[配对检验](output/diagnostics/denominator_paired.csv) 95% CI `[−0.2041, 1.1992]`，`p = 0.1646`）。
- **与原文仍差在哪里**：自动带宽几乎一致（`45.114` vs `44.985`）；主要缺口在 `mean44`（`1.6854%` vs `2.1492%`）、第一阶段 `A`（`0.3922` vs `0.2601`）和简约式 `RF`（`0.5817` vs 隐含 `1.2900`）。详见 [docs/数据清洗流程与核验.md](docs/数据清洗流程与核验.md#五如何贴近原文以及与原文实际数据的差距)。
- **事后筛选对照为何只作参考**：改用自然日平均市值 + 断点 `±1` 计分 + 自由流通股本代理字段并剔除 60 条无效记录后，`B(3) = 4.9632`（`p = 0.0888`），但 `mean44 = 2.8176%` 已高于原文、样本量与口径均改变且仍未达到 5% 显著性。

| 需要的材料 | 入口 |
| :--- | :--- |
| 报告与论文格式图表 | [6 页复现报告](output/pdf/图1与表1_复现报告.pdf) · [图 1](output/figures/figure1.png) · [对照图](output/figures/figure1_comparison.png) · [表 1](output/figures/table1.png) · [LaTeX](output/tables/table1.tex) |
| 数据与估计表 | [3,000 行样本](output/tables/sample_3000.csv) · [分组点](output/tables/figure1_points.csv) · [表 1 数值](output/tables/table1.csv) · [Excel（v1.1.0）](https://github.com/kayzenline/finance-paper-replication/releases/download/v1.1.0/results.xlsx) |
| 清洗审计与参数对照 | [清洗标记计数](output/diagnostics/cleaning_summary.csv) · [逐股标记](output/diagnostics/cleaning_flags_sample.csv) · [42 组清洗敏感性](output/diagnostics/cleaning_sensitivity.csv) · [离线交互页（v1.1.0）](https://github.com/kayzenline/finance-paper-replication/releases/download/v1.1.0/parameters.html) |
| 溯源与核验 | [数据来源与核验](docs/数据来源与核验.md) · [流通股数核对](output/diagnostics/tradable_source.csv) · [R 独立复算](output/diagnostics/table1_R.csv) · [全部结果目录](output/README.md) |

原文使用 Wind 与国泰安 CSMAR，本项目使用公开替代数据，无法保证还原作者当时的历史基金分类、逐股排名和软件参数。论文与第三方数据的权利归各自权利人，使用时请核对相应来源条款。

[快速阅读](00_先读我.md) · [期刊附录](http://www.jryj.org.cn/fileup/1002-7246/SUPPL/20260227140057.pdf) · [文档索引](docs/README.md) · [数据结构](data/README.md) · [源码说明](src/README.md) · [测试](tests/README.md) · [发布包校验](docs/发布包校验.md)
