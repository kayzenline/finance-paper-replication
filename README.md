# 沪深 300 与中证 500 的调样断点

复现申宇、王博煊、杨青青、毛希林（2026）[《指数基金是否稳定了股价？》](https://www.jryj.org.cn/CN/abstract/abstract1584.shtml)第 194 页的图 1 和表 1。使用同花顺 iFinD 的历史成分、Wind 持仓与股本、CSMAR 交易数据及[公开补充数据](data/README.md)。

**[三页复现报告](output/pdf/图1与表1_复现报告.pdf)**　[图 1](output/figures/figure1.png)　[表 1](output/figures/table1.png)　[清洗方案比较](output/tables/cleaning.csv)　[逐期核对](output/tables/periods.csv)

## 哪种取样方式更符合原文

数据更支持把**本期调样后的两份成分表合并为 800 只，再按调样前的日均市值排名**。上轮名单和调样前名单用于识别换组。没有作者代码，仍无法确认取样先后顺序。

| 方案 | 有效观测 | 图 1 左减右（百分点） | 表 1 A（3） | 表 1 B（3，百分点） |
|---|---:|---:|---:|---:|
| 论文 | 3,000 | 约 0.2601 | 0.2601 | 4.9596 |
| 本期调样后，主方案 | 3,000 | 0.2652 | 0.3922 | 1.1825 |
| 本期调样后，推测方案 | 3,000 | 0.2388 | 0.2676 | 2.0006 |
| 上一轮调样后，主方案参数 | 2,997 | -0.1101 | 0.0965 | -3.3722 |
| 本次调样前，主方案参数 | 2,997 | -0.1237 | 0.0601 | -5.8772 |

图 1 的高差由曲线估读。A 衡量跨过排名断点后纳入沪深 300 的概率变化，B 衡量纳入指数对持股比例的估计影响。主方案 B（3）的 p 值为 0.0548，推测方案为 0.0958。**两种方案均未复现论文的效应大小和 5% 显著性。**

![图 1 与论文读数在同一纵轴上的对照](output/figures/figure1.png)

- 15 次调整中有 348 次新入沪深 300。其中 115 次来自调样前的中证 500，233 次来自这两个指数之外。仅把前者记为处理组时，A（3）为 0.0043。详见[换组表](output/tables/flows.csv)。
- 同期各取沪深 300 尾部和中证 500 头部 100 只再混排，仅替换 2 条观测，固定带宽结果相同。直接拼接本期 300 和上轮 500 则有重叠，每期去重仅余 782 至 796 只。
- 主方案 20 组持股比例均低于论文图 1，平均低 0.9995 个百分点。12,000 条当前成分记录中，持股比最高为 12.0304%，无法仅靠重新排序得到论文表 2 的 22.3128%。

## 如何重跑

从本分支下载。实测环境为 Python 3.12，以下命令适用于 macOS 或 Linux。

```bash
git clone --depth 1 --branch codex/csi800-wind-replication https://github.com/kayzenline/finance-paper-replication.git
cd finance-paper-replication
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python run.py --replay
python -m unittest discover -s tests -v
```

**公开复核**使用跨期名次均值与加权交叉乘积，重新计算两套方案的图 1 和表 1 固定带宽下的 12 个点估计，核对后绘制报告。聚类 z 值和其他方案来自完整运行保存的汇总表。

**完整复现**需将授权文件 `指数身份.zip`、`原始数据.zip` 放进 `data/`，无需解压，执行 `python run.py`。程序重建样本、运行 39 组方案及自动带宽和附表检验，输出 129 组回归结果。可选用安装了 `rdrobust` 的 R 执行 `Rscript reestimate.R` 独立重排并核对系数、聚类 z 值和图形。macOS 也可双击 `重跑复现.command`，缺少任一压缩包时自动进入公开复核模式。

[数据说明与清洗顺序](data/README.md)列出输入格式、股本补齐、ST 规则和参数。公开结果在 [output/](output/)。逐股记录仅写入本地 `outputs/成分股复算/`，不随仓库发布。
