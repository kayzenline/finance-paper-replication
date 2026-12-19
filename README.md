# 指数基金是否稳定了股价？｜图 1 与表 1 复现

[完整复现包](https://github.com/kayzenline/finance-paper-reproduce/releases/download/v1.0.0/finance-paper-replication-v1.0.0.zip) · [仅下载结果](https://github.com/kayzenline/finance-paper-reproduce/releases/download/v1.0.0/finance-paper-results-v1.0.0.zip) · [阅读报告](output/pdf/图1与表1_复现报告.pdf) · [复现流程与参数](docs/复现步骤与参数.md) · [数据来源](docs/数据来源与核验.md)

跨过市值排名第 300 名的门槛后，股票入选沪深 300 的概率和指数基金持股比例怎样变化？本项目用公开数据复算申宇、王博煊、杨青青、毛希林（2026）在《金融研究》发表的[《指数基金是否稳定了股价？——来自断点回归的证据》](http://www.jryj.org.cn/CN/abstract/abstract1584.shtml)第 194 页的图 1 和表 1。

**复现了断点方向和入选概率上升，未复现原文持股效应的大小及 5% 显著性。** 按总股本计算，表 1 第（3）列估计入选沪深 300 对持股比例的影响为 **0.9855 个百分点**，原文为 **4.9596 个百分点**。图 1 和表 1 只检验入选与持股的关系，无法单独判断股价是否更稳定。

## 查看结果

[![图 1 对照图。论文数字化读数和公开样本估计均在第 300 名处向右下跳，复现的持股水平较低。](output/figures/figure1_comparison.png)](output/figures/figure1_comparison.png)

**图 1**　原图的 20 个分组点与复算点的相关系数为 **0.931**，平均绝对误差为 **0.899 个百分点**。断点两侧拟合值之差为 0.1758 个百分点，原图读数约为 0.260 个百分点。原图坐标只用于对照。

**表 1**　A 表示入选概率的变化，B 表示入选对持股比例的估计影响，单位为百分点。以下各列使用论文公布的带宽，括号内列号与原文相同。

| 估计项 | 原文 | 基准复现 | 探索性对照 |
|:---|---:|---:|---:|
| A（1） | 0.2523 | 0.4083 | 0.2490 |
| A（2） | 0.2639 | 0.3869 | 0.2572 |
| A（3） | 0.2601 | 0.3922 | 0.2604 |
| B（1） | 5.2279 | 1.0827 | 5.3161 |
| B（2） | 4.4330 | 0.9048 | 4.1396 |
| **B（3）** | **4.9596** | **0.9855** | **4.9632** |
| B（3）双侧 p 值 | < 0.05 | 0.1115 | 0.0888 |
| 窗口内观测数 | 3,000 | 3,000 | 2,940 |

基准复现按基金投资组合去重，以公司总股本作分母。第（3）列有 1,335 条正权重观测，B 的 95% 置信区间为 [−0.2282, 2.1993] 个百分点。

> **为什么 4.9632 只能用于对照？** 该设定从 384 组去重方案中事后筛出。它改用自然日平均市值、断点两侧从 ±1 开始计分、自由流通股本作分母，并剔除 60 条分母无效的记录。六个系数平均绝对相对误差为 2.06%，但样本和持股比例的含义已改变，B（3）仍未达到 5% 显著性。

| 需要的材料 | 入口 |
|---|---|
| 论文格式的图表 | [图 1](output/figures/figure1.png) · [表 1](output/figures/table1.png) · [矢量图](output/figures/) · [LaTeX 表格](output/tables/table1.tex) |
| 复核数据和估计值 | [Excel 工作簿](https://github.com/kayzenline/finance-paper-reproduce/releases/download/v1.0.0/results.xlsx) · [3,000 行样本](output/tables/sample_3000.csv) · [分组点](output/tables/figure1_points.csv) · [回归结果](output/tables/table1.csv) |
| 更换参数 | [下载离线交互页](https://github.com/kayzenline/finance-paper-reproduce/releases/download/v1.0.0/parameters.html) 后用浏览器打开 · [384 组估计](output/diagnostics/explorer_comparison.csv) · [18,240 组筛查](output/diagnostics/specification_grid.csv.gz) |
| 追溯差异 | [分母检验](output/diagnostics/denominator_check.csv) · [逐期剔除](output/diagnostics/omit_one_period.csv) · [R 独立复算](output/diagnostics/table1_R.csv) · [全部结果目录](output/README.md) |

## 快速复现

从 [v1.0.0 发布页](https://github.com/kayzenline/finance-paper-reproduce/releases/tag/v1.0.0) 下载完整复现包，解压后进入含 `run.py` 的目录。也可以直接获取同一版源码和数据。

```bash
git clone --depth 1 --branch v1.0.0 https://github.com/kayzenline/finance-paper-reproduce.git
cd finance-paper-reproduce
```

**只核对已发布的结果**　完整包和结果包都可以运行第一条命令，用 Python 标准库从股票持股数、总股本与排名复算图表。第二条命令在完整包或仓库中运行，还会检查输入快照和参数试验。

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
2. **计算持股。** 按报告期识别被动指数基金，同一组合对同一股票只计一次。以持股数除以报告期末公司总股本，再乘 100。
3. **画图和估计。** 图 1 每侧分 10 组，分别拟合三次曲线。表 1 用模糊断点回归，以排名门槛作为实际入选的工具变量，使用三角核和按公司聚类的标准误。
4. **核对与试验。** 分别核对论文带宽和自动带宽下的结果。18,240 组筛查包含用于识别重复计入的诊断设定，另有 384 组去重方案可交互查看。两组有重合。

原文使用 Wind 与国泰安 CSMAR。这里使用公开替代数据，无法保证还原作者当时的历史基金分类、逐股排名和软件参数。数据来源与处理规则见[字段及核验记录](docs/数据来源与核验.md)。论文与第三方数据的权利归各自权利人，使用时请核对相应来源条款。

[期刊附录](http://www.jryj.org.cn/fileup/1002-7246/SUPPL/20260227140057.pdf) · [流程图与文档索引](docs/README.md) · [数据结构](data/README.md) · [源码说明](src/README.md) · [测试](tests/README.md) · [发布包校验](docs/发布包校验.md)
