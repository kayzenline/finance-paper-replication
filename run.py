#!/usr/bin/env python3
"""离线重建图 1 和表 1。默认从 15 期成分、日行情、股本和持仓快照开始。"""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import sys
from time import perf_counter
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'src'))

def verify_sources():
    for item in (ROOT/'data/SHA256SUMS').read_text().splitlines():
        sha,fn=item.split('  ',1)
        path=ROOT/fn
        if not path.is_file():raise FileNotFoundError(fn)
        with path.open('rb') as f:observed=hashlib.file_digest(f,'sha256').hexdigest()
        if observed!=sha:raise ValueError(f'数据文件与存档校验值不同：{fn}。如有意更换数据，可使用 --changed-inputs。')

def run():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--quick',action='store_true',help='跳过完整设定网格和交互页试验。若已有中间表，直接读取。')
    p.add_argument('--numbers-only',action='store_true',help='仅计算数据和回归结果，不绘图或写报告。')
    p.add_argument('--changed-inputs',action='store_true',help='用于自行更换输入后的数值实验，不生成基于原样本说明的固定报告。')
    p.add_argument('--portable-fonts',action='store_true',help='使用可移植字体替代 macOS 字体。')
    args=p.parse_args()
    if args.portable_fonts:os.environ['PORTABLE_FONTS']='1'
    if args.changed_inputs: args.quick=False
    then=perf_counter()
    def log(msg):print(f'[{perf_counter()-then:6.1f}s] {msg}',flush=True)
    if not args.changed_inputs:verify_sources()
    from prepare import SRC,DER,DIAG
    from panel import build
    from rank_variants import market_variants
    from analysis import analyze
    log('输入检查完成。')
    for src,dst in [('provider_coverage.csv','coverage.csv'),('price_comparison.csv','price_comparison.csv')]:
        shutil.copyfile(SRC/src,DIAG/dst)
    calc=(not args.quick) or any(not (DER/f).is_file() for f in [
        'universe.parquet','caps.parquet','direct_holdings.parquet','rank_metrics.parquet'])
    if calc:
        log('重建 15 期成分股的历史市值、流通市值与持股比例。')
        build()
        market_variants()
    log('进行回归、核对和参数试验。')
    analyze(rebuild=calc,run_grid=not args.quick)
    if not args.quick and not args.changed_inputs:
        from explorer import fit, load_panel
        log('为本地对照页估计 384 种设定，每种包括三列回归。')
        fit(load_panel())
    if not args.numbers_only and not args.changed_inputs:
        from artwork import data,make_images
        from report import make_report
        log('生成图 1、表 1、对照图和报告。')
        d=data();make_images(d);make_report(d)
        if not args.quick:
            from explorer import make_page
            make_page()
    log('完成。结果在 '+str(ROOT/'output'))
if __name__=='__main__':run()
