# `tests/` 测试与回归校验目录

本目录预留用于存放 `pytest` 单元测试与端到端回归测试脚本。

当前项目的自动化完整性校验位于仓库根目录：

- **`../verify.py`**：执行全链路数据与结果核验（检查样本量 3,000、独立 2SLS 与 `rdrobust` 代数一致性、R 语言交叉复算误差及输出完整性）。
- **`../reestimate.R`**：调用 R 语言 `rdrobust` 包对 `output/tables/sample_3000.csv` 进行独立复算，结果输出至 `output/diagnostics/table1_R.csv`。

运行校验命令：

```bash
python verify.py
```
