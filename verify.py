#!/usr/bin/env python3
"""只用标准库重算图表。无须加载项目代码、估计库、原文系数或已存的线性权重。"""
import csv
from collections import defaultdict
from datetime import date
from math import erfc, fsum, isclose, log, sqrt
from pathlib import Path
from statistics import mean

HERE = Path(__file__).resolve().parent / 'output' / 'tables'


def read(name):
    with (HERE / name).open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def check(a, b, label):
    if not isclose(float(a), float(b), rel_tol=2e-8, abs_tol=2e-8):
        raise ValueError(f'{label} 核对失败。计算值 {a}，存档值 {b}')


def dot(a, b):
    return fsum(x * y for x, y in zip(a, b))


def solve(A, b):
    """用带部分选主元的消元法解本样本中的小型满秩方程组。"""
    m = [list(row) + [t] for row, t in zip(A, b)]
    k = len(b)
    for i in range(k):
        j = max(range(i, k), key=lambda j: abs(m[j][i]))
        m[i], m[j] = m[j], m[i]
        p = m[i][i]
        if abs(p) < 1e-12:
            raise ValueError('设计矩阵不满秩')
        m[i] = [v / p for v in m[i]]
        for j in range(k):
            if j != i:
                p = m[j][i]
                m[j] = [u - p*v for u, v in zip(m[j], m[i])]
    return [row[-1] for row in m]


def wls(X, weights, *ys):
    cols = list(zip(*X))
    weighted = [[v*w for v, w in zip(col, weights)] for col in cols]
    G = [[dot(c, d) for d in cols] for c in weighted]
    return G, [solve(G, [dot(c, y) for c in weighted]) for y in ys]


def powers(t):
    return [1., t, t*t, t*t*t]


def observations():
    rows = read('sample_3000.csv')
    check(len(rows), 3000, '总行数')
    check(len({(r['period'], r['symbol']) for r in rows}), len(rows), '唯一股票期')
    groups = defaultdict(list)
    for r in rows:
        groups[r['period']].append(r)
    check(len(groups), 15, '报告期数')
    for period, group in groups.items():
        check(len(group), 200, period)
        for k, r in enumerate(sorted(group, key=lambda s: -float(s['mv'])), 201):
            check(k, r['rank'], '市值顺序')
            check(300-k, r['x'], '运行变量')
            check(k-300, r['x_plot'], '图中横轴')
            check(int(k <= 300), r['T'], '断点归属')
            check(1 + (k-201)//10, r['bin'], '作图组号')
            if r['index_code'] not in {'399300.SZ', '000905.SH'}:
                raise ValueError(f"成分指数代码异常 {r['index_code']}")
            r['x'] = 300 - k
            r['T'] = int(k <= 300)
            r['D'] = int(r['index_code'] == '399300.SZ')
            total, issued, traded = (float(r[field]) for field in ('total','ashares','tradable'))
            if not 0 < traded <= issued <= total:
                raise ValueError(f"流通 A 股或总股本异常 {period} {r['symbol']}")
            if date.fromisoformat(r['share_event_date']) > date.fromisoformat(period):
                raise ValueError('股本变动晚于持仓报告期')
            held = float(r['unique_passive'])
            r['Y'] = 100 * held / traded
            check(r['Y'], r['holding_tradable'], '占流通 A 股比例')
            check(100*held/issued, r['holding_ashares'], '占 A 股总数比例')
            check(100*held/total, r['holding_total'], '占公司总股本比例')
            r['bin'] = 1 + (k - 201)//10
            check(r['D'], r['csi300'], '成分归属')
            check(r['Y'], r['holding'], '持股比例')
    return rows, sorted(groups)


def figure(rows):
    dots = read('figure1_points.csv')
    lines = read('figure1_curves.csv')
    check(len(dots), 20, '图点数')
    check(len(lines), 602, '曲线坐标数')
    series = {'base': 'tradable', 'a_shares': 'ashares', 'total': 'total'}
    def pct(r, denom):
        return 100 * float(r['unique_passive']) / float(r[denom])
    for j, pt in enumerate(dots, 1):
        group = [r for r in rows if r['bin'] == j]
        check(len(group), 150, f'第 {j} 组人数')
        for label, denom in series.items():
            check(mean(pct(r, denom) for r in group), pt[label], f'第 {j} 组均值 {label}')
        check((-99 + (j-.5)*9.9) if j <= 10 else (j-10.5)*10, pt['x'], '组中点')
    jump = 0
    for tag in ('left', 'right'):
        sub = [r for r in rows if r['T'] == int(tag == 'left')]
        t = [-r['x']/100 for r in sub]
        ys = [[pct(r, denom) for r in sub] for denom in series.values()]
        _, betas = wls([powers(x) for x in t], [1-abs(x) for x in t], *ys)
        curve = [r for r in lines if r['side'] == tag]
        check(len(curve), 301, tag)
        for label, beta in zip(series, betas):
            for point in curve:
                check(dot(powers(float(point['x'])/100), beta), point[label], tag + ' ' + label)
        jump += betas[0][0] * (1 if tag == 'left' else -1)
    print(f'图 1    三种分母各 20 个图点、602 个拟合坐标通过核对，流通 A 股口径左减右为 {jump:.6f} 个百分点。')


def table(rows, periods, target, verbose=True):
    """加权最小二乘估计两条方程，再按照 rdrobust 的常规 CR1 约定分侧聚类。"""
    col, h = int(target['col']), float(target['h'])
    sub = [r for r in rows if abs(r['x']) < h]
    check(len(sub), target['eff_n'], '正核权重行数')
    X, w, D, Y = [], [], [], []
    for r in sub:
        u = r['x'] / h
        t = r['T']
        z = powers(u) + [t*v for v in powers(u)]
        if col >= 2:
            z += powers(log(float(r['mv']))-24)[1:] + [log(float(r['float_lag']))-24]
        if col == 3:
            z += [int(r['period'] == p) for p in periods[1:]]
        X.append(z)
        w.append(1-abs(u))
        D.append(r['D'])
        Y.append(r['Y'])
    G, (bd, by) = wls(X, w, D, Y)
    A, RF = bd[4], by[4]
    B = RF / A
    # 对比整条导出权重。它们不参与上面的回归。
    if target['rule'] == 'fixed':
        a = solve(G, [int(i == 4) for i in range(len(G))])
        for i, r in enumerate(sub):
            check(w[i]*dot(X[i], a), r[f'weight{col}'], '固定带宽的等效权重')
    vA = vB = 0.
    for side in (0, 1):
        ids = [i for i, r in enumerate(sub) if r['T'] == side]
        # 共同控制项已经进入残差，方差核使用各侧三次局部多项式的截距权重。
        H, _ = wls([X[i][:4] for i in ids], [w[i] for i in ids])
        s = solve(H, [1, 0, 0, 0])
        gA, gB = defaultdict(float), defaultdict(float)
        for i in ids:
            firm = sub[i]['symbol']
            influence = w[i]*dot(X[i][:4], s)
            ed, ey = D[i]-dot(X[i], bd), Y[i]-dot(X[i], by)
            gA[firm] += influence*ed
            gB[firm] += influence*(ey-B*ed)/A
        # rdrobust 2.1.2 的 CR1 自由度校正按估计窗与偏差校正窗的并集计数。
        # h 之外的观测权重仍为零。固定带宽时 b = h。
        window = max(h, float(target['b']))
        units = [r['symbol'] for r in rows if abs(r['x']) < window and r['T'] == side]
        n, g = len(units), len(set(units))
        correction = (n-1)/(n-4)*g/(g-1)
        vA += correction*dot(gA.values(), gA.values())
        vB += correction*dot(gB.values(), gB.values())
    check(RF, target['RF'], '简约式')
    for name, coef, se in (('A', A, sqrt(vA)), ('B', B, sqrt(vB))):
        z = coef/se
        for suffix, value in [('',coef), ('_se',se), ('_z',z), ('_p',erfc(abs(z)/sqrt(2))),
                              ('_lo',coef-1.95996398454*se), ('_hi',coef+1.95996398454*se)]:
            check(value, target[name+suffix], name+suffix)
    if verbose:
        print(f"表 1    {target['rule']}  ({col})  h={h:.3f}  A={A:.4f}  z={A/sqrt(vA):.4f}  "
              f"B={B:.4f}  z={B/sqrt(vB):.4f}")


def check_paired(rows, periods, records):
    """独立估计逐股持股比例之差，并核对配对检验的系数、标准误和区间。"""
    with (HERE.parent / 'diagnostics' / 'denominator_paired.csv').open(encoding='utf-8-sig', newline='') as f:
        pairs = list(csv.DictReader(f))
    contrasts = [('total','tradable'),('total','ashares'),('ashares','tradable')]
    keys = {(b,a,str(j)) for b,a in contrasts for j in (1,2,3)}
    if len(pairs)!=9 or {(r['baseline'],r['alternative'],r['col']) for r in pairs}!=keys:
        raise ValueError('分母配对检验不完整或有重复')
    fixed = {r['col']:r for r in records if r['rule']=='fixed'}
    for pair in pairs:
        pre, post, j = (pair[k] for k in ('baseline','alternative','col'))
        target = dict(fixed[j])
        check(pair['h'],target['h'],'配对带宽')
        check(pair['n'],len(rows),'配对样本数')
        check(pair['eff_n'],target['eff_n'],'配对正权重样本数')
        check(pair['A'],target['A'],'配对入选概率')
        delta = [dict(r, Y=100*float(r['unique_passive'])/float(r[post])
                       -100*float(r['unique_passive'])/float(r[pre])) for r in rows]
        check(sum(r['Y']>0 for r in delta),pair['n_changed'],'分母改变的股票期')
        for name, side in [('B_before',pre),('B_after',post)]:
            rf = fsum(100*float(r['unique_passive'])/float(r[side])*float(r['weight'+j]) for r in rows)
            check(rf/float(target['A']), pair[name], '配对估计 '+side)
        B = float(pair['delta_B'])
        check(float(pair['B_after'])-float(pair['B_before']),B,'分母效应之差')
        target.update(B=B, B_se=pair['delta_se'], B_z=B/float(pair['delta_se']),
                      B_p=pair['delta_p'], B_lo=pair['delta_lo'], B_hi=pair['delta_hi'],
                      RF=float(target['A'])*B)
        table(delta,periods,target,verbose=False)
    print('分母核验    3 组分母对照 × 3 列配对检验通过。')


def check_r_exports():
    """若附有 R 的独立估计，按键核对，保留不安装 R 也能验证主样本的用法。"""
    diag = HERE.parent / 'diagnostics'
    specs = [
        ('table1', ('rule', 'col'), ('h', 'b', 'eff_n', 'A', 'A_se', 'A_z', 'A_p',
                                   'B', 'B_se', 'B_z', 'B_p', 'A_rb', 'A_rb_se', 'B_rb', 'B_rb_se')),
        ('figure1_points', ('bin',), ('x', 'n', 'base')),
        ('figure1_curves', ('side', 'x'), ('base',)),
    ]
    if not any((diag / (name + '_R.csv')).exists() for name, _, _ in specs):
        print('未附 R 结果，跳过跨语言比对。可运行 Rscript reestimate.R --check 生成。')
        return
    for name, keys, cols in specs:
        def index(rows):
            out = {}
            for row in rows:
                key = tuple(round(float(row[k]), 7) if k == 'x' else row[k] for k in keys)
                if key in out:
                    raise ValueError(f'{name} 有重复键 {key}')
                out[key] = row
            return out
        original = index(read(name + '.csv'))
        with (diag / (name + '_R.csv')).open(encoding='utf-8-sig', newline='') as f:
            rerun = index(csv.DictReader(f))
        if original.keys() != rerun.keys():
            raise ValueError(f'{name} 的 Python 与 R 输出键不一致')
        largest = 0.
        for key, ref in original.items():
            for col in cols:
                expected, value = float(ref[col]), float(rerun[key][col])
                tol = 1e-5 if col in ('h','b') else 2e-7 if name == 'table1' else 1e-8
                if not isclose(expected, value, abs_tol=tol, rel_tol=0.):
                    raise ValueError(f'{name} {key} {col} 复算不一致，Python {expected}，R {value}')
                largest = max(largest, abs(expected-value))
        print(f'与 R 存档对照    {name}    {len(original)} 行，最大绝对差 {largest:.3g}')


if __name__ == '__main__':
    data, periods = observations()
    figure(data)
    records = read('table1.csv')
    check(len(records), 6, '带宽与列的组合数')
    if any(r['den'] != 'tradable' or r['num'] != 'unique_passive' for r in records):
        raise ValueError('主表应采用去重后的被动基金持股数和流通 A 股股本')
    check_paired(data, periods, records)
    for record in records:
        table(data, periods, record)
    check_r_exports()
    print('核验通过。带宽直接取自结果文件，带宽选择和偏差校正可用 run.py 重估。')
