"""Prepare de-duplicated, fully estimated scenarios for the offline comparison page.

All results use rdrobust, including auto bandwidth re-selection for each model.
The paper supplies only benchmark coordinates and three fixed bandwidths.
"""
from pathlib import Path
import json
from itertools import product
import pandas as pd
import numpy as np
from prepare import DIAG, ROOT
from model import DENOM, HOLDER, PRIMARY, OUT, H, ARTICLE, REF_FIG, rank_panel, outcome, rd, plot_stats
from explore import load_panel

METRICS = [
    ('mvA30_carry','交易所交易日，停牌沿用市值'),
    ('mvA31_carry','12 月考察期延至 10 月末'),
    ('a_mean_capped30','先算月均值，再按月等权'),
    ('a_calendar_live31','自然日均值，考察至月末'),
    ('a_weekday30','周一至周五，包含休市日'),
    ('tcf30','第二套日市值数据'),
    ('mvA30','仅个股实际交易日'),
    ('mv30_carry','按公司全部股本算市值'),
]
FUNDS = [('unique_passive','被动指数基金'),('unique_broad','被动与增强指数基金')]
DENOMS = [(DENOM,'流通 A 股股本'),('total','公司总股本'),('ashares','A 股总股本'),
          ('freefloat','自由流通股本（仅有效项）')]
BOUNDS = [('rank','第 300 名为 0'),('gap','两侧从 ±1 开始'),('mid','两侧从 ±0.5 开始')]
RULES = [('fixed','论文带宽'),('mserd','自动选择')]
MODELS = DIAG / 'explorer_regressions.csv.gz'
FIGURES = DIAG / 'explorer_figures.json'
PAGE = OUT / '图1与表1_参数对照.html'


def fit(u):
    graphs = {}
    rows = []
    for m, _ in METRICS:
        print('Estimating comparison page:', m, flush=True)
        a = rank_panel(u, m)
        if m == 'tcf30':
            a['float_lag'] = a.ts_float_lag
        valid = a.freefloat.gt(0) & a.freefloat.le(a.tradable)
        for (num, _), (den, _) in product(FUNDS,DENOMS):
            sample = a.loc[valid] if den == 'freefloat' else a
            t = outcome(sample, num, den)
            assert t.holding.between(0,100).all()
            dots, curve, ints = plot_stats(t)
            assert np.array_equal(dots.n.to_numpy(), t.groupby((t['rank']-201)//10).size().to_numpy())
            parts = t['rank'].between(257,344)
            # Keep the values of the fitted cubic at four knots per side. The page
            # uses the unique cubic through those knots; the regression never uses bins.
            knots=[]
            for side, z in curve.groupby('side',sort=False):
                sample_y = z.holding.to_numpy()[::100]
                coords = np.linspace(0,1,301)
                pred = np.polynomial.polynomial.polyval(coords, np.polynomial.polynomial.polyfit(
                    [0,1/3,2/3,1], sample_y, 3))
                assert np.max(abs(z.holding.to_numpy()-pred)) < 1e-10
                knots.append(sample_y.round(10).tolist())
            graphs['|'.join([m,num,den])] = dict(
                y=dots.holding.round(9).tolist(), counts=dots.n.tolist(), knots=knots,
                mean44=t.loc[parts,'holding'].mean(), n44=int(parts.sum()), n=len(t),
                firms=t.code.nunique(), jump=ints['jump'],
                mae=abs(dots.holding-REF_FIG.paper_y).mean())
            for (bd, _), (rule, _), j in product(BOUNDS, RULES, H):
                stats = rd(t,col=j,h=H[j] if rule=='fixed' else None,boundary=bd)
                assert np.isfinite(list(stats[k] for k in ['h','A','A_z','B','B_z','B_p','B_lo','B_hi'])).all()
                assert max(abs(stats[k]) for k in ['A_diff_check','RF_diff_check'])<1e-7
                rows.append(dict(metric=m,num=num,den=den,boundary=bd,**stats))
    result = pd.DataFrame(rows)
    keys = ['metric','num','den','boundary','rule','col']
    assert not result.duplicated(keys).any()
    assert len(result)==len(graphs)*len(BOUNDS)*len(RULES)*3
    cross = pd.read_csv(DIAG/'cases.csv')
    cross = cross.merge(result,on=keys,suffixes=('_src','_new'),validate='one_to_one')
    assert len(cross)>=40
    for field in ['h','A','A_z','B','B_z','B_p']:
        assert (cross[field+'_src']-cross[field+'_new']).abs().max()<1e-7
    result.to_csv(MODELS,index=False,float_format='%.12g',
                  compression={'method':'gzip','compresslevel':5,'mtime':0})
    FIGURES.write_text(json.dumps(graphs,separators=(',',':'),allow_nan=False)+'\n', encoding='utf-8')
    summarize(result,graphs)
    print('Comparison page:',len(graphs),'charts and',len(result),'regressions,',len(cross),'cross-checks.',flush=True)


def summarize(table, graph):
    # Descriptive summaries only. No outcome or cutoff is changed by this scoring.
    keys = ['metric','num','den','boundary','rule']
    rows=[]
    for key, v in table.groupby(keys,sort=False):
        z = v.set_index('col').sort_index()
        j = z.loc[3]
        stats = graph['|'.join(key[:3])]
        err = abs(z[['A','B']]/ARTICLE[['A','B']]-1)
        joint = (z.A>0)&(z.A_p<.05)&(z.B>0)&(z.B_p<.05)
        rows.append(dict(zip(keys,key)) | dict(n=int(j.n),mean44=stats['mean44'],n44=stats['n44'],
            bin_mae=stats['mae'], jump=stats['jump'],
            six_mape=err.to_numpy().mean(), A3=j.A, A3_p=j.A_p, B3=j.B,B3_p=j.B_p,
            A3_positive_p05=bool(j.A>0 and j.A_p<.05), B3_positive_p05=bool(j.B>0 and j.B_p<.05),
            both3_positive_p05=bool(joint.loc[3]),all6_positive_p05=bool(joint.all())))
    c=pd.DataFrame(rows)
    c.to_csv(DIAG/'explorer_comparison.csv',index=False,float_format='%.12g')
    x=c.groupby(['num','den']).agg(settings=('rule','size'),A3_positive_p05=('A3_positive_p05','sum'),
        B3_positive_p05=('B3_positive_p05','sum'),both3_positive_p05=('both3_positive_p05','sum'),
        all6_positive_p05=('all6_positive_p05','sum'),min_B3_p=('B3_p','min'),min_six_mape=('six_mape','min'))
    x.to_csv(DIAG/'explorer_summary.csv',float_format='%.12g')


def make_page():
    table = pd.read_csv(MODELS)
    graph = json.loads(FIGURES.read_text(encoding='utf-8'))
    summarize(table, graph)
    keys = ['metric','num','den','boundary','rule']
    fields = ['h','eff_n','firms','A','A_z','A_p','B','B_z','B_p','B_lo','B_hi','RF']
    windows = {}
    for key, rows in table.groupby(keys,sort=False):
        assert len(rows)==3 and set(rows.col)=={1,2,3}
        windows['|'.join(key)] = rows.sort_values('col')[fields].round(9).to_dict('records')
    main = '|'.join([PRIMARY,HOLDER,DENOM,'rank','fixed'])
    fixed = pd.read_csv(OUT/'tables/table1.csv').query('rule=="fixed"').sort_values('col')
    for key in ['A','B','B_p']:
        assert np.allclose([z[key] for z in windows[main]], fixed[key], atol=1e-8, rtol=0)
    assert [x[0][0] for x in [METRICS,FUNDS,DENOMS,BOUNDS,RULES]] == main.split('|')
    curves = pd.read_csv(OUT/'tables/figure1_curves.csv')
    published = dict(x=REF_FIG.paper_x.tolist(), y=REF_FIG.paper_y.tolist(),
                     knots=[z.paper.to_numpy()[::100].round(10).tolist() for _,z in curves.groupby('side',sort=False)],
                     tab=ARTICLE[['h','A','A_z','B','B_z']].to_dict('records'))
    data = dict(graphs=graph, windows=windows, paper=published,
                choices=dict(zip(keys,[METRICS,FUNDS,DENOMS,BOUNDS,RULES])))
    raw = json.dumps(data,separators=(',',':'),ensure_ascii=False,allow_nan=False).replace('<',r'\u003c')
    source = (ROOT/'src/explorer.html').read_text(encoding='utf-8')
    assert source.count('@@TRIALS@@')==1
    page = source.replace('@@TRIALS@@',raw)
    assert len(page.encode('utf-8')) < 990000
    PAGE.write_text(page,encoding='utf-8')
    print('Saved',PAGE,flush=True)


if __name__=='__main__':
    import sys
    if '--page-only' not in sys.argv:
        fit(load_panel())
    if '--fit-only' not in sys.argv:
        make_page()
