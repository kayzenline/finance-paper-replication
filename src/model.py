"""Transparent local polynomial models for the public-data replication. No fitted targets."""
from contextlib import redirect_stdout
from io import StringIO
from functools import lru_cache
import warnings
import numpy as np
import pandas as pd
from scipy.stats import norm
from rdrobust import rdrobust
from prepare import ROOT, DER, DIAG
REF=ROOT/'data'/'reference'
OUT=ROOT/'output'
ARTICLE=pd.read_csv(REF/'table1.csv').set_index('col')
REF_FIG=pd.read_csv(REF/'figure1_points.csv')
APP=pd.read_csv(REF/'appendix9.csv').set_index('p')
H=ARTICLE.h.to_dict()
PRIMARY='mvA30_carry'
HOLDER='unique_passive'
DENOM='tradable'  # report-end LISTED_A_SHARES, distinct from freefloat and lagged FloatMV

def rank_panel(u,metric=PRIMARY,selection='pool',width=100):
    """Rank the actual constituent union. Membership itself is the observed treatment."""
    a=u.sort_values(['period',metric,'code'],ascending=[True,False,True]).copy()
    assert a[metric].gt(0).all(),metric
    a['mv']=a[metric]
    a['overall']=a.groupby('period').cumcount()+1
    if selection=='pool':
        a['rank']=a.overall
    elif selection=='tails':
        within=a.groupby(['period','csi300']).cumcount()+1
        a=a[((a.csi300==1)&(within>300-width))|((a.csi300==0)&(within<=width))].copy()
        a['rank']=a.groupby('period').cumcount()+301-width
    else: raise ValueError(selection)
    a=a[a['rank'].between(301-width,300+width)].copy()
    assert len(a)==2*width*u.period.nunique()
    a['x']=300-a['rank']
    a['T']=(a.x>=0).astype(int)
    a['x_plot']=-a.x
    return a.reset_index(drop=True)

def outcome(a,num=HOLDER,den=DENOM):
    # percentages in points, never fractions or market-value weights
    a=a.copy()
    if num in ['pct_total_em','pct_float_em']:
        a['holding']=a[num]
    else:
        a['holding']=a[num]*100/a[den].where(a[den]>0)
    return a

def running(a,boundary):
    x=a.x.to_numpy(float)
    if boundary=='rank':return x
    if boundary=='mid':return x+0.5
    if boundary=='gap':return x+(x>=0)
    if boundary=='flip':return -x
    if boundary=='shift':return x+1
    if boundary=='minus':return x-1
    raise ValueError(boundary)

def controls(a,col,float_col='float_lag',mv_col='mv',mv_order=3):
    if col==1:return None
    v=np.log(a[mv_col].to_numpy(float))
    f=np.log(a[float_col].to_numpy(float))
    # Centering/scaling the polynomial stabilizes its span in the presence of an intercept.
    v=(v-v.mean())/v.std()
    z=np.column_stack([v**j for j in range(1,mv_order+1)]+[(f-f.mean())/f.std()])
    if col==3:z=np.column_stack([z,pd.get_dummies(a.period,drop_first=True,dtype=float)])
    return z

def design(x,h,p=3,z=None,kernel='tri'):
    u=x/h
    t=(u>=0).astype(float)
    mask=np.abs(u)<1
    if kernel=='tri':w=(1-np.abs(u)).clip(min=0)
    elif kernel=='uni':w=mask.astype(float)
    elif kernel=='epa':w=(1-u*u).clip(min=0)
    else:raise ValueError(kernel)
    s=np.column_stack([np.ones(len(u)),t]+[u**j for j in range(1,p+1)]+[t*u**j for j in range(1,p+1)])
    if z is not None:s=np.column_stack([s,z])
    return s[mask], w[mask],mask

def wald(a,h,col=3,p=3,boundary='rank',float_col='float_lag',mv_col='mv',mv_order=3,kernel='tri',
         weights=False):
    """Independent WLS reduced form and first stage. The ratio equals just-identified 2SLS."""
    x=running(a,boundary)
    z=controls(a,col,float_col,mv_col,mv_order)
    s,w,take=design(x,h,p,z,kernel)
    v=np.column_stack([a.csi300,a.holding])[take]
    root=np.sqrt(w)
    sw=s*root[:,None]
    b,_,k,_=np.linalg.lstsq(sw,v*root[:,None],rcond=None)
    if k!=s.shape[1]: raise ValueError(f'Rank deficient design: {k}/{s.shape[1]}')
    first,rf=b[1]
    if boundary=='flip':first,rf=-first,-rf
    ans=dict(A=first,RF=rf,B=rf/first if abs(first)>1e-12 else np.nan,eff_n=len(s))
    if weights:
        infl=np.linalg.pinv(sw)[1]*root
        out=np.zeros(len(a));out[take]=infl
        if boundary=='flip':out=-out
        ans['weights']=out
    return ans

def rd(a,col=3,h=None,p=3,boundary='rank',float_col='float_lag',mv_col='mv',mv_order=3,
       kernel='tri',vce='cr1',masspoints='adjust',bwselect='mserd',**kw):
    x=running(a,boundary)
    z=controls(a,col,float_col,mv_col,mv_order)
    y=a.holding.to_numpy(float)
    d=a.csi300.to_numpy(float)
    assert np.isfinite(y).all() and (z is None or np.isfinite(z).all())
    cluster=pd.factorize(a.code)[0] if vce.startswith('cr') else None
    with redirect_stdout(StringIO()):
        r=rdrobust(y,x,fuzzy=d,p=p,q=p+1,h=h,covs=z,kernel=kernel,vce=vce,
                   cluster=cluster,bwselect=bwselect,all=True,masspoints=masspoints,**kw)
    width=float(r.bws.iloc[0,0])
    sign=-1 if boundary=='flip' else 1
    result={'col':col,'p':p,'h':width,'b':float(r.bws.iloc[1,0]),'n':sum(r.N),
            'n_neg':r.N_h[0],'n_pos':r.N_h[1],'eff_n':sum(r.N_h),
            'firms':a.loc[abs(x)<width,'code'].nunique(),'vce':vce,'rule':bwselect if h is None else 'fixed'}
    for tag,vals,ses,sgn in [('A',r.tau_T,r.se_T,sign),('B',r.coef,r.se,1)]:
        for j,kind in [(0,''),(2,'_rb')]:
            v=float(vals.iloc[j,0])*sgn
            se=float(ses.iloc[j,0])
            result[tag+kind]=v
            result[tag+kind+'_se']=se
            result[tag+kind+'_z']=v/se
            result[tag+kind+'_p']=2*norm.sf(abs(v/se))
            result[tag+kind+'_lo']=v-norm.ppf(.975)*se
            result[tag+kind+'_hi']=v+norm.ppf(.975)*se
    result['RF']=result['A']*result['B']
    check=wald(a,width,col,p,boundary,float_col,mv_col,mv_order,kernel)
    result['A_diff_check']=result['A']-check['A']
    result['RF_diff_check']=result['RF']-check['RF']
    return result

def plot_stats(a,p=3,kernel='tri',h=100,orient='mirror',ng=10,split='es'):
    """Match even-spaced bins and fit polynomial to microdata, independently on both sides."""
    x=a.x_plot.to_numpy(float)
    if orient=='mid':x=x-.5
    if orient=='rd':x=np.where(x<=0,x-1,x)
    y=a.holding.to_numpy(float)
    pts=[];curves=[];ints=[]
    # The paper defines x=300-rank and T=I(x>=0), but prints larger firms
    # on the left. Mirror the display after the split (rank 300 stays inside).
    # 'plot' is the sensitivity case of reversing x BEFORE assignment.
    first=(x<=0) if orient=='mirror' else (x<0)
    for side,m in [('left',first),('right',~first)]:
        t,v=x[m],y[m]
        l=min(t.min(),0); r=max(t.max(),0)
        edges=np.linspace(l,r,ng+1)
        ids=np.clip(np.searchsorted(edges,t,side='left' if orient=='mirror' else 'right')-1,0,ng-1)
        if split=='equal':ids=np.clip(((a['rank'].to_numpy()[m]-201)%100*ng//100),0,ng-1)
        for j in range(ng):
            z=ids==j
            pts.append([side,(edges[j]+edges[j+1])/2,t[z].mean(),v[z].mean(),z.sum()])
        if kernel=='tri':w=(1-np.abs(t/h)).clip(min=0)
        elif kernel=='uni':w=(abs(t)<=h).astype(float)
        elif kernel=='epa':w=(1-(t/h)**2).clip(min=0)
        else:raise ValueError(kernel)
        beta=np.polynomial.polynomial.polyfit(t/h,v,p,w=np.sqrt(w))
        ints.append(beta[0])
        grid=np.linspace(max(l,-h),min(r,h),301)
        curves.extend([[side,i,j] for i,j in zip(grid,np.polynomial.polynomial.polyval(grid/h,beta))])
    dots=pd.DataFrame(pts,columns=['side','x','mean_x','holding','n'])
    dots.insert(0,'bin',np.arange(1,len(dots)+1))
    line=pd.DataFrame(curves,columns=['side','x','holding'])
    return dots,line,dict(left=ints[0],right=ints[1],jump=ints[0]-ints[1])

def moments(a):
    sub=a[a['rank'].between(257,344)].holding
    y=a.holding
    d=a.csi300
    return dict(mean44=sub.mean(),sd44=sub.std(),min44=sub.min(),max44=sub.max(),
                mean=y.mean(),sd=y.std(),mean300=y[d==1].mean(),mean500=y[d==0].mean(),
                dif=y[d==1].mean()-y[d==0].mean(),n300=int(d.sum()),n_firms=a.code.nunique())

def compare(a):
    pts,_,r=plot_stats(a)
    err=pts.holding.to_numpy()-REF_FIG.paper_y.to_numpy()
    return {**moments(a),**r,'bin_mae':abs(err).mean(),'bin_rmse':np.sqrt(np.mean(err**2)),
            'bin_corr':np.corrcoef(pts.holding,REF_FIG.paper_y)[0,1]}

def get_universe():
    return pd.read_parquet(DER/'universe.parquet')
