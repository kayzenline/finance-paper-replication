"""Estimate the two panels, check the identification algebra and export the replication."""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import json, warnings
import numpy as np
import pandas as pd
from scipy.stats import norm
from rdrobust import rdplot
from model import (DENOM, HOLDER, PRIMARY, REF, OUT, ARTICLE, APP, H, REF_FIG, rank_panel, outcome, compare, plot_stats,
                   controls, design, rd, wald, running)
from prepare import ROOT, SRC, DER, DIAG
from explore import load_panel, grid
from audit_sources import data_audit
from denominators import assess, audit_reported_fields, paired_check
from ownership import universe

TAB=OUT/'tables'
FIG=OUT/'figures'
for dest in [TAB,FIG,OUT/'pdf']: dest.mkdir(parents=True,exist_ok=True)

# Main ownership is the share of listed tradable A shares. Keep v1.0.0 as a matched control.
# The final two cases count shared portfolios once per observed code (diagnostic only).
CASES={
 'base':          (PRIMARY,            'rank', HOLDER, DENOM),
 'total':         (PRIMARY,            'rank', HOLDER, 'total'),
 'a_shares':      (PRIMARY,            'rank', HOLDER, 'ashares'),
 'end31':         ('mvA31_carry',      'rank', HOLDER, DENOM),
 'alt_market':    ('tcf30',            'rank', HOLDER, DENOM),
 'trade_only':    ('mvA30',            'rank', HOLDER, DENOM),
 'all_cap':       ('mv30_carry',       'rank', HOLDER, DENOM),
 'shares_live':   ('a_live30',         'rank', HOLDER, DENOM),
 'business':      ('a_weekday30',      'rank', HOLDER, DENOM),
 'last250':       ('a_avg250_30',      'rank', HOLDER, DENOM),
 'limit60':       ('a_limit60_30',     'rank', HOLDER, DENOM),
 'by_month':      ('a_mean_capped30',  'rank', HOLDER, DENOM),
 'plus_enhanced': (PRIMARY,            'rank','unique_broad', DENOM),
 'latest_names':  (PRIMARY,            'rank','passive', DENOM),
 'midpoint':      (PRIMARY,            'mid',  HOLDER, DENOM),
 'gap':           (PRIMARY,            'gap',  HOLDER, DENOM),
 'flip':          (PRIMARY,            'flip', HOLDER, DENOM),
 'near_passive':  ('a_mean_capped30',  'gap',  HOLDER, DENOM),
 'near_broad':    ('a_mean_capped30',  'gap','unique_broad','total'),
 'near_float':    ('a_mean_capped30',  'gap','unique_broad', DENOM),
 'cal_unique':    ('a_calendar_live31','gap',  HOLDER, 'total'),
 'cal_float':     ('a_calendar_live31','gap',  HOLDER, DENOM),
 'repeat_base':   (PRIMARY,            'rank','codes_all', DENOM),
 'repeat_near':   ('a_calendar_live31','gap','codes_all','total')
}

def save(d,name):
    d.to_csv(name,float_format='%.12g',index=False,encoding='utf-8-sig')

def sample(u,case='base'):
    m,bd,f,d=CASES[case]
    a=outcome(rank_panel(u,m),f,d)
    if case=='alt_market':a['float_lag']=a.ts_float_lag
    assert np.isfinite(a.holding).all() and a.holding.ge(0).all() and a.holding.lt(100).all()
    return a

def check_direct(a,col,h):
    """A second estimate via the weighted 2SLS normal moments, firm clustered across sides."""
    x=running(a,'rank')
    Z,w,mask=design(x,h,3,controls(a,col),'tri')
    frm=a.loc[mask]
    y=frm.holding.to_numpy()
    D=frm.csi300.to_numpy(float)
    X=Z.copy()
    X[:,1]=D
    # Instruments (T, rank polynomials, interactions and controls) solve Z'W(Y-Xb)=0.
    sw=np.sqrt(w)
    Q,R=np.linalg.qr(Z*sw[:,None])
    inverse=np.linalg.solve(R,Q.T)*sw
    coeff=np.linalg.solve(inverse@X,inverse@y)
    first=inverse@D
    reduced=inverse@y
    resid_d=D-Z@first
    resid_y=y-X@coeff
    firms=pd.factorize(frm.code)[0]
    n,k=X.shape; g=int(firms.max()+1)
    def cse(infl):
        scores=np.bincount(firms,weights=infl)
        return np.sqrt(scores@scores*g/(g-1)*(n-1)/(n-k))
    se_A=cse(inverse[1]*resid_d)
    se_B=cse((np.linalg.solve(inverse@X,inverse)[1])*resid_y)
    return dict(col=col,h=h,A_direct=first[1],RF_direct=reduced[1],B_direct=coeff[1],
               A_joint_se=se_A,B_joint_se=se_B,cluster_count=g,
               A_joint_z=first[1]/se_A,B_joint_z=coeff[1]/se_B,
               max_moment=np.max(np.abs(Z.T@(w*resid_y)))/w.sum())

def figure_values(samples):
    dots,lines,fit=plot_stats(samples['base'])
    a=samples['base']
    with redirect_stdout(StringIO()):
        chart=rdplot(a.holding.to_numpy(),a.x.to_numpy(float),p=3,h=100,kernel='tri',
                     nbins=[10,10],binselect='es',hide=True)
    alt=chart.vars_bins.iloc[::-1]
    assert np.allclose(dots.x,-alt.rdplot_mean_bin,atol=1e-9)
    assert np.allclose(dots.holding,alt.rdplot_mean_y,atol=1e-9)
    assert np.allclose(dots.n,alt.rdplot_N) and (dots.n==150).all()
    assert np.allclose([fit['left'],fit['right']],chart.coef.iloc[0,::-1],atol=1e-9)
    for side,tag in [('left','Right'),('right','Left')]:
        z=lines[lines.side==side]
        assert np.max(abs(np.polynomial.polynomial.polyval(-z.x,chart.coef[tag])-z.holding))<1e-8
    out=dots.rename(columns={'holding':'base'}).merge(REF_FIG[['bin','paper_x','paper_y']],on='bin')
    out['start_rank']=201+10*(out.bin-1)
    out['end_rank']=out.start_rank+9
    out['difference']=out.base-out.paper_y
    raw=pd.read_csv(REF/'figure1_line_pixels.csv')
    lines=lines.rename(columns={'holding':'base'})
    for side,m in [('left',raw.paper_x.lt(0)),('right',raw.paper_x.gt(0))]:
        beta=np.polyfit(raw.loc[m,'paper_x'],raw.loc[m,'paper_y'],3)
        keep=lines.side.eq(side)
        lines.loc[keep,'paper']=np.polyval(beta,lines.loc[keep,'x'])
    for case in ['total','a_shares','alt_market','near_passive','near_float','repeat_base','repeat_near']:
        p,l,_=plot_stats(samples[case])
        out[case]=p.holding
        lines[case]=l.holding
    save(out,TAB/'figure1_points.csv')
    save(lines,TAB/'figure1_curves.csv')
    tests=[]
    for key in ['base','total','alt_market','near_passive','near_float','repeat_base','repeat_near']:
        for orient in ['mirror','plot','mid']:
            for p in [1,2,3,4]:
                for kernel in ['tri','uni','epa']:
                    pts,_,r=plot_stats(samples[key],p=p,kernel=kernel,orient=orient)
                    tests.append(dict(case=key,p=p,orientation=orient,kernel=kernel,**r,
                                  bin_corr=np.corrcoef(pts.holding,out.paper_y)[0,1],
                                  bin_mae=np.mean(abs(pts.holding-out.paper_y))))
    save(pd.DataFrame(tests),DIAG/'figure_specifications.csv')
    return out,lines

def table_values(samples):
    estimates=[]; statistics=[]; app=[]
    for case,a in samples.items():
        metric,bd,f,den=CASES[case]
        design_tag=dict(case=case,metric=metric,boundary=bd,num=f,den=den,diagnostic=f.startswith('codes_'))
        statistics.append({**design_tag,**compare(a)})
        for j in H:
            for use_auto in ([False,True] if case in ['base','total','alt_market','near_passive','near_float','repeat_near'] else [False]):
                s=rd(a,col=j,h=None if use_auto else H[j],boundary=bd)
                for k in ['A','B','A_z','B_z','h']:
                    s['paper_'+k]=ARTICLE.loc[j,k]
                    s['delta_'+k]=s[k]-s['paper_'+k]
                estimates.append({**design_tag,**s})
        if case in ['base','near_passive','near_float','alt_market','repeat_near']:
            for p,r in APP.iterrows():
                z=rd(a,col=3,p=p,h=r.h,boundary=bd)
                app.append({**design_tag,**z,**{'paper_'+k:r[k] for k in ['A','B','A_z','B_z']}})
    d=pd.DataFrame(estimates)
    assert d.A_diff_check.abs().max()<1e-7 and d.RF_diff_check.abs().max()<1e-7
    base=d[d.case=='base'].copy()
    save(d,DIAG/'cases.csv')
    save(base,TAB/'table1.csv')
    save(pd.DataFrame(statistics),DIAG/'moments.csv')
    save(pd.DataFrame(app),DIAG/'appendix9_check.csv')
    tests=[]
    for r in base.itertuples():
        z=check_direct(samples['base'],r.col,r.h)
        for k in ['A','RF','B']:
            z[k+'_rdrobust']=getattr(r,k)
            z[k+'_abs_diff']=abs(z[k+'_direct']-z[k+'_rdrobust'])
            assert z[k+'_abs_diff']<1e-8
        z['rule']=r.rule
        tests.append(z)
    save(pd.DataFrame(tests),DIAG/'direct_2sls.csv')
    return d

def extra_tests(a):
    leave=[]
    for when in sorted(a.period.unique()):
        omit=a.loc[a.period!=when].copy()
        r=rd(omit,col=3,h=H[3])
        leave.append(dict(omitted=when,**r))
    save(pd.DataFrame(leave),DIAG/'omit_one_period.csv')
    choices=[
        ('main',{}),('masspoints_off',{'masspoints':'off'}),('unclustered_nn',{'vce':'nn'}),
        ('unclustered_hc1',{'vce':'hc1'}),('uniform',{'kernel':'uni'}),
        ('epanechnikov',{'kernel':'epa'}),('msecomb1',{'bwselect':'msecomb1'}),
        ('cerrd',{'bwselect':'cerrd'}),('linear_mv',{'mv_order':1}),
        ('quadratic_mv',{'mv_order':2}),('float_end',{'float_col':'float_lag_end'}),
        ('float_review',{'float_col':'float_review'}),('float_report',{'float_col':'float_report'}),
        ('float_ts',{'float_col':'ts_float_lag'}),('full_mv_controls',{'mv_col':'mv30_carry'})]
    checks=[]
    for tag,opts in choices:
        for h in [None,H[3]]:
            if h is not None and 'bwselect' in opts:continue
            r=rd(a,col=3,h=h,**opts)
            checks.append(dict(variant=tag,**r))
    save(pd.DataFrame(checks),DIAG/'controls_bandwidth_se.csv')
    by_h=[]
    for disp in [20,25,30,35,40,44,45,50,55,60,65,70,75,80,90,100]:
        # For integer h, the boundary has exactly zero triangular weight.
        r=rd(a,col=3,h=disp)
        r['positive_n']=int((a.x.abs()<disp).sum())
        by_h.append(r)
    save(pd.DataFrame(by_h),DIAG/'bandwidth_sweep.csv')
    # Full raw ranks and weights for the coefficient decomposition.
    for j,h in H.items():
        r=wald(a,h,j,weights=True)
        a[f'weight{j}']=r['weights']
        a[f'tri{j}']=(1-a.x.abs()/h).clip(lower=0)
    a['A_contrib']=a.csi300*a.weight3
    a['RF_contrib']=a.holding*a.weight3
    at=a.groupby('period').agg(n=('code','size'),n_CSI300=('csi300','sum'),n_T=('T','sum'),
           mean_holding=('holding','mean'),n_effective=('tri3',lambda x:(x>0).sum()),
           A_contrib=('A_contrib','sum'),RF_contrib=('RF_contrib','sum')).reset_index()
    save(at,DIAG/'period_contributions.csv')
    return pd.DataFrame(leave)

def write_panel(a):
    a['bin']=(a['rank']-201)//10+1
    a['lnMV']=np.log(a.mv)
    a['lnFloatMV']=np.log(a.float_lag)
    a['post44']=a['rank'].between(257,344).astype(int)
    a['holding_total']=100*a.unique_passive/a.total
    a['holding_ashares']=100*a.unique_passive/a.ashares
    a['holding_broad']=100*a.unique_broad/a.tradable
    a['holding_tradable']=100*a.unique_passive/a.tradable
    a['holding_codes_diagnostic']=100*a.codes_all/a.tradable
    assert np.allclose(a.holding, a.holding_tradable, rtol=0, atol=1e-12)
    assert (a.holding_total<=a.holding_ashares).all() and (a.holding_ashares<=a.holding).all()
    a['rank_review_symbol']=a.review_code+'.'+a.symbol.str[-2:]
    columns=['period','symbol','trade_date','index_code','csi300','weight','start','paper_end',
             'rank_review_symbol','n_calendar','n_trade','mv','float_lag','lag_trade_date',
             'lnMV','lnFloatMV','rank','x','T','x_plot','bin','total','ashares','tradable',
             'unique_passive','direct_funds','holding','post44','tri1','tri2','tri3','weight1',
             'weight2','weight3','A_contrib','RF_contrib','holding_broad','holding_tradable',
             'holding_codes_diagnostic','holding_total','holding_ashares','share_event_date']
    save(a[columns],TAB/'sample_3000.csv')
    a[columns].to_parquet(TAB/'sample_3000.parquet',index=False)
    assert len(a)==3000 and a[['period','code']].drop_duplicates().shape[0]==3000
    assert a.post44.sum()==1320 and a.groupby('period').size().eq(200).all()
    assert a.groupby('period').csi300.sum().eq(100).all()
    assert a.groupby('period')['T'].sum().eq(100).all()
    assert a.groupby('bin').size().eq(150).all()
    assert abs(a.weight3.sum())<1e-8
    assert (a.loc[a['rank']==300,'T']==1).all()
    assert (a.loc[a['rank']==301,'T']==0).all()

def analyze(rebuild=False,run_grid=True):
    u=universe(rebuild=rebuild)
    coverage=data_audit(u)
    all_panel=load_panel(u)
    if run_grid: grid(all_panel)
    print('Checking alternative denominators on common samples.',flush=True)
    assess(all_panel, CASES)
    samples={case:sample(all_panel,case) for case in CASES}
    a=samples['base']
    a['share_event_date']=audit_reported_fields(a)
    points,curves=figure_values(samples)
    print('Microdata and rdplot match on all 20 bins and fitted values.',flush=True)
    values=table_values(samples)
    paired_check(samples, values)
    print('2SLS and rdrobust agree.',flush=True)
    omit=extra_tests(a)
    write_panel(a)
    measured=compare(a)
    target=curves.loc[curves.x.eq(0),'paper'].to_list()
    assert len(target)==2
    summary=dict(denominator=DENOM,numerator=HOLDER,n_different=int(a.tradable.lt(a.total).sum()),
                 n=len(a),n_stocks=a.code.nunique(),n_periods=a.period.nunique(),**measured,
                 paper_left=target[0],paper_right=target[1],paper_jump=target[0]-target[1],
                 min_loo=omit.B.min(),max_loo=omit.B.max(),loo_pos=int(omit.B.gt(0).sum()),
                 loo_p05=int(omit.B_p.lt(.05).sum()),n_csi300=int(coverage.coverage_159919.sum()),
                 n_csi500=int(coverage.coverage_510500.sum()),
                 max_diff_A=float(values.A_diff_check.abs().max()),
                 max_diff_RF=float(values.RF_diff_check.abs().max()))
    (TAB/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2,default=float)+'\n')
    print(values[values.case=='base'][['col','rule','h','eff_n','A','A_z','B','B_z','B_p','B_lo','B_hi']].round(5).to_string(index=False))
    print('Omit one period, range',summary['min_loo'],summary['max_loo'],flush=True)
    return values

if __name__=='__main__':
    analyze(run_grid=False)
