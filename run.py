"""Run the replication from both licensed exports, or verify the published aggregates."""

import argparse
import hashlib
from pathlib import Path

from src.inputs import DATA, ROOT, read_exports, require
from src.replay import verify


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def check_public_inputs():
    for item in (DATA / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
        expected, name = item.split("  ", 1)
        require(digest(ROOT / name) == expected, f"请检查输入文件 {name}")


def main():
    parser = argparse.ArgumentParser(description="复现图 1 和表 1，默认从两份原始 ZIP 文件计算")
    parser.add_argument("--replay", action="store_true", help="仅用公开汇总值复核主方案和推测方案，重绘报告")
    parser.add_argument("--index-zip", type=Path, default=DATA / "指数身份.zip", help="iFinD 成分名单")
    parser.add_argument("--raw-zip", type=Path, default=DATA / "原始数据.zip", help="Wind 与 CSMAR 数据")
    args = parser.parse_args()
    check_public_inputs()
    if not args.replay:
        files = {"ifind": args.index_zip, "wind_csmar": args.raw_zip}
        for file in files.values():
            if not file.is_file():
                parser.error(f"完整复现缺少 {file}。公开汇总复核请运行 python run.py --replay")
        from src.analysis import run_analysis
        from src.market import market_panel

        u, daily, audit = read_exports(args.index_zip, args.raw_zip)
        audit["sha256"] = {key: digest(path) for key, path in files.items()}
        panel = market_panel(u, daily)
        run_analysis(panel, audit)
    else:
        print("公开复核模式，重算图 1、表 1 六套核心方案的固定带宽点估计，并从汇总表绘制四页报告。")
    verify()
    from src.report import render

    render()


if __name__ == "__main__":
    main()
