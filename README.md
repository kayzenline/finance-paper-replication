# 指数基金是否稳定了股价？｜图 1 与表 1 复现

[完整复现包](https://github.com/kayzenline/finance-paper-replication/releases/download/v1.1.0/finance-paper-replication-v1.1.0.zip) · [仅下载结果](https://github.com/kayzenline/finance-paper-replication/releases/download/v1.1.0/finance-paper-results-v1.1.0.zip) · [阅读报告](output/pdf/图1与表1_复现报告.pdf) · [复现流程与参数](docs/复现步骤与参数.md) · [数据清洗与差距](docs/数据清洗流程与核验.md) · [数据来源](docs/数据来源与核验.md)

跨过市值排名第 300 名的门槛后，股票入选沪深 300 的概率和指数基金持股比例怎样变化？本项目用公开数据复算申宇、王博煊、杨青青、毛希林（2026）在《金融研究》发表的[《指数基金是否稳定了股价？——来自断点回归的证据》](http://www.jryj.org.cn/CN/abstract/abstract1584.shtml)第 194 页的图 1 和表 1。

**以报告期末流通 A 股股数为分母，表 1 面板 B 第（3）列估计为 1.4831 个百分点**，双侧 p = 0.0703，95% 置信区间为 [−0.1229, 3.0891]。方向与原文一致，未重现原文的 4.9596 个百分点和 5% 显著性。图 1 和表 1 只检验入选与持股的关系，无法单独判断股价是否更稳定。

本版衡量基金持股相对于可交易 A 股的规模。论文第 192 页没有明确 `Holding%` 使用的股本字段。主方案采用 `100 × 去重被动指数基金持股数 ÷ 期末流通 A 股股数`，保留[上版总股本口径](https://github.com/kayzenline/finance-paper-replication/releases/tag/v1.0.0)供同样本比较。自由流通股本另作探索。

## 查看结果

[![图 1 的同样本对照。流通 A 股口径的 20 个分组均值高于总股本口径，仍低于论文图中读数。](output/figures/figure1_denominators.png)](output/figures/figure1_denominators.png)

**图 1**　换用流通 A 股后，断点左、右两侧的拟合值为 1.7973% 和 1.5653%。落差由 0.1758 增至 **0.2320 个百分点**，原图读数约为 0.2601。20 个分组点的平均绝对误差从 0.8989 降到 0.5120 个百分点，相关系数从 0.931 降到 0.875。[原图读数](output/figures/figure1_comparison.png)只用于对照。

**表 1**　A 表示入选概率的变化，B 表示入选对持股比例的估计影响，单位为百分点。以下各列使用论文公布的带宽，括号内列号与原文相同。

| 估计项 | 原文 | 流通 A 股（主方案） | A 股总股本 | 公司总股本（旧版） |
|:---|---:|---:|---:|---:|
| A（1） | 0.2523 | 0.4083 | 0.4083 | 0.4083 |
| A（2） | 0.2639 | 0.3869 | 0.3869 | 0.3869 |
| A（3） | 0.2601 | 0.3922 | 0.3922 | 0.3922 |
| B（1） | 5.2279 | 1.5019 | 1.2997 | 1.0827 |
| B（2） | 4.4330 | 1.3975 | 1.0731 | 0.9048 |
| **B（3）** | **4.9596** | **1.4831** | **1.1802** | **0.9855** |
| B（3）双侧 p 值 | < 0.05 | 0.0703 | 0.0713 | 0.1115 |
| 窗口内观测数 | 3,000 | 3,000 | 3,000 | 3,000 |

**只换分母会怎样？** 3,000 条股票期中有 2,309 条流通 A 股股数小于公司总股本。保持持股数、股票、排名、控制项及带宽不变，第（3）列有 1,335 条正权重观测。第一阶段 A 保持不变，B 上升 0.4975 个百分点。按逐股比例差做[配对估计](output/diagnostics/denominator_paired.csv)，该增量的 95% 置信区间为 [−0.2041, 1.1992]，p = 0.1646。

> **为什么 4.9632 只能用于对照？** 该设定从 384 组去重方案中事后筛出。它改用自然日平均市值、断点两侧从 ±1 开始计分、自由流通股本作分母，并剔除 60 条分母无效的记录。六个系数平均绝对相对误差为 2.06%，但样本和持股比例的含义已改变，B（3）仍未达到 5% 显著性。

| 需要的材料 | 入口 |
|---|---|
| 论文格式的图表 | [图 1](output/figures/figure1.png) · [对照图](output/figures/figure1_comparison.png) · [表 1](output/figures/table1.png) · [矢量图](output/figures/) · [LaTeX 表格](output/tables/table1.tex) |
| 复核数据和估计值 | [Excel 工作簿](https://github.com/kayzenline/finance-paper-replication/releases/download/v1.1.0/results.xlsx) · [3,000 行样本](output/tables/sample_3000.csv) · [分组点](output/tables/figure1_points.csv) · [回归结果](output/tables/table1.csv) |
| 更换参数 | [下载离线交互页](https://github.com/kayzenline/finance-paper-replication/releases/download/v1.1.0/parameters.html) 后用浏览器打开 · [384 组估计](output/diagnostics/explorer_comparison.csv) · [18,240 组筛查](output/diagnostics/specification_grid.csv.gz) |
| 追溯差异 | [数据清洗与差距对照](docs/数据清洗流程与核验.md) · [清洗敏感性表](output/diagnostics/cleaning_sensitivity.csv) · [流通股数核对](output/diagnostics/tradable_source.csv) · [分母检验](output/diagnostics/denominator_check.csv) · [逐期剔除](output/diagnostics/omit_one_period.csv) · [R 独立复算](output/diagnostics/table1_R.csv) · [全部结果目录](output/README.md) |

## 快速复现

从 [v1.1.0 发布页](https://github.com/kayzenline/finance-paper-replication/releases/tag/v1.1.0) 下载完整复现包，解压后进入含 `run.py` 的目录。也可以直接获取同一版源码和数据。

```bash
git clone --depth 1 --branch v1.1.0 https://github.com/kayzenline/finance-paper-replication.git
cd finance-paper-replication
```

**只核对已发布的结果**　完整包和结果包都可以运行第一条命令，用 Python 标准库从逐股持股数、报告期末流通 A 股股数与排名复算图表及分母差异。第二条命令在完整包或仓库中运行，还会检查输入快照和参数试验。

```bash
python3 -S verify.py
python3 -S -m unittest discover -s tests -v
```

**从快照重建**　推荐 Python 3.12。首次安装依赖需要联网，之后可以离线运行。建议在副本中操作，程序会改写同名结果。

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python run.py
.venv/bin/python -S verify.py
```

- 快速复算可用 `run.py --quick`，跳过完整网格和交互页批量估计。只需数值可加 `--numbers-only`。
- Windows 下用 `py -3.12 -m venv .venv` 创建环境，将 `.venv/bin/python` 换为 `.venv\Scripts\python.exe`。macOS 也可使用 [重跑复现.command](重跑复现.command)。
- 可选的 R 交叉核验需安装 `rdrobust`，然后运行 `Rscript reestimate.R --check`。详见[环境、参数与单项试验](docs/复现步骤与参数.md)。

## 从成分名单到图表

1. **重建排名。** 合并 2013 年 12 月至 2020 年 12 月的 15 期沪深 300 和中证 500 名单，每期 800 只。按考察期日均 A 股市值降序排列，保留每期第 201–400 名，共 3,000 条观测、730 只股票。
2. **计算持股。** 按报告期识别被动指数基金，同一组合对同一股票只计一次。按股票向前查找截至报告日最近的股本变动记录，取流通 A 股股数（`LISTED_A_SHARES`）。用基金持股总数除以该值再乘 100。持仓明细未逐笔标明股份是否受限。
3. **画图和估计。** 图 1 每侧分 10 组，分别拟合三次曲线。表 1 用模糊断点回归，以排名门槛作为实际入选的工具变量，使用三角核和按公司聚类的标准误。
4. **核对与试验。** 分别核对论文带宽和自动带宽下的结果。18,240 组筛查包含用于识别重复计入的诊断设定，另有 384 组去重方案可交互查看。两组有重合。

原文使用 Wind 与国泰安 CSMAR。这里使用公开替代数据，无法保证还原作者当时的历史基金分类、逐股排名和软件参数。数据来源与处理规则见[字段及核验记录](docs/数据来源与核验.md)。论文与第三方数据的权利归各自权利人，使用时请核对相应来源条款。

[期刊附录](http://www.jryj.org.cn/fileup/1002-7246/SUPPL/20260227140057.pdf) · [流程图与文档索引](docs/README.md) · [数据结构](data/README.md) · [源码说明](src/README.md) · [测试](tests/README.md) · [发布包校验](docs/发布包校验.md)
