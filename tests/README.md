# 复现结果核验

[九项测试](test_replication.py)只使用 Python 标准库，完整测试需要 Python 3.11 或更高版本，推荐 3.12。请在完整复现包或仓库根目录中运行。

```bash
python3 -S verify.py
python3 -S -m unittest discover -s tests -v
```

- [verify.py](../verify.py) 从逐股持股数量和总股本重算比例，检验断点归属、图 1 分组与曲线、表 1 点估计、企业聚类标准误和区间。这里直接读取存档带宽。
- [reestimate.R](../reestimate.R) 独立重选带宽。在已安装 R 和 `rdrobust` 的环境中执行 `Rscript reestimate.R --check`，会将结果写到 `output/diagnostics/` 下的 `table1_R.csv`、`figure1_points_R.csv`、`figure1_curves_R.csv`，再与 Python 结果比较。
- 测试还覆盖 19 份输入文件、3,000 条观测、18,240 组筛查、384 组交互估计、诊断表及交付文件。负向测试会主动扰动一个系数，确认能检出错误。没有 R 导出结果时会跳过跨语言核验。

精简结果包包含两个独立核验程序。重建样本、检查输入快照和执行九项测试需要[完整复现包](https://github.com/kayzenline/finance-paper-reproduce/releases/download/v1.0.0/finance-paper-replication-v1.0.0.zip)。
