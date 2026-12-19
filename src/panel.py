"""Construct assignment, covariates, and share-ownership alternatives from compact inputs."""
import pandas as pd
import numpy as np
from prepare import SRC,DER,DIAG,PERIODS,aggregate

def at_date(base,events,date,cols,by='code'):
    z=base[[by]].copy()
    z['at']=pd.to_datetime(date)
    z['_i']=np.arange(len(z))
    e=events[[by,'date',*cols]].sort_values('date')
    out=pd.merge_asof(z.sort_values('at'),e,by=by,left_on='at',right_on='date',direction='backward')
    return out.sort_values('_i').set_index(base.index)

def build_caps(m,e,d):
    # Start from observed bars. The baseline later carries capitalization over suspensions.
    d=d[['date','code','close']].sort_values(['code','date']).reset_index(drop=True)
    d['age']=d.groupby('code').cumcount()+1
    daily=at_date(d,e,d.date,['total','tradable','ashares'])
    for col in ['total','tradable','ashares']:d[col]=d.close*daily[col]
    calendar=d.groupby('date').code.count()
    calendar=calendar.loc[calendar>=100].index.sort_values()
    assert len(d[~d.date.isin(calendar)&(d.date>='2012-11-01')])==0
    d['m_end']=d.date.dt.to_period('M')
    cols=['total','tradable','ashares','close']
    yearly=[]
    for t,g in m.groupby('period',sort=True):
        g=g.copy()
        # 001979 replaced 000024 after the 2015-12 review. Retain the actual
        # report-date security for holdings, but rank its predecessor at review.
        g['review_code']=g.code
        g.loc[(g.period=='2015-12-31')&(g.code=='001979'),'review_code']='000024'
        g=g.set_index('review_code')
        assert g.index.is_unique
        dt=pd.Timestamp(t)
        end=dt-pd.offsets.MonthEnd(2)
        paper=end.replace(day=30)
        start=end-pd.offsets.MonthEnd(12)+pd.Timedelta(days=1)
        prev=dt-pd.offsets.MonthEnd()
        a=d[d.code.isin(g.index)&(d.date<=dt)].copy()
        short=a[a.date.between(start,end)]
        sp=short[short.date<=paper]
        base=sp.groupby('code')
        g['start']=start
        g['paper_end']=paper
        g['review_end']=end
        g['n_trade']=base.size().reindex(g.index,fill_value=0)
        g['n_calendar']=calendar.to_series().between(start,paper).sum()
        g['mv30']=base.total.mean()
        g['mv31']=short.groupby('code').total.mean()
        g['mvA30']=base.ashares.mean()
        g['mvA31']=short.groupby('code').ashares.mean()
        g['mv31_ipo6']=short[short.age>=6].groupby('code').total.mean()
        g['mvA31_ipo6']=short[short.age>=6].groupby('code').ashares.mean()
        g['mv_float']=base.tradable.mean()
        g['mv30_month']=sp.drop_duplicates(['code','m_end'],keep='last').groupby('code').total.mean()
        g['mv31_month']=short.drop_duplicates(['code','m_end'],keep='last').groupby('code').total.mean()
        g['mv31_monthavg']=short.groupby(['code','m_end']).total.mean().groupby('code').mean()
        # Carry the last observed capitalization over exchange trading days with
        # no quote. Leave pre-listing dates missing. The main field is mvA30_carry.
        prior=a[a.date<start].groupby('code').tail(1)
        grid=pd.concat([prior,short])
        extra=calendar[(calendar>=start)&(calendar<=end)]
        for field,suffix in [('total',''),('ashares','A')]:
            px=grid.pivot(index='date',columns='code',values=field)
            filled=px.reindex(px.index.union(extra)).sort_index().ffill().loc[extra]
            g[f'mv{suffix}30_carry']=filled.loc[:paper].mean()
            g[f'mv{suffix}31_carry']=filled.mean()
            g[f'mv{suffix}31_sum']=short.groupby('code')[field].sum(min_count=1)
        for field,when in [('review',end),('lag',prev),('report',dt),('oct30',paper)]:
            z=a.loc[a.date<=when].groupby('code').tail(1).set_index('code')
            g[f'mv_{field}']=z.total
            if field=='lag':
                g['float_lag']=z.tradable
                g['lag_price']=z.close
                g['lag_trade_date']=z.date
            if field=='review':
                g['float_review']=z.tradable
                g['mv31_fixed']=short.groupby('code').close.mean()*z.total/z.close
                g['mv30_fixed']=sp.groupby('code').close.mean()*z.total/z.close
            if field=='report':
                g['float_report']=z.tradable
                g['report_price']=z.close
        # Alternate 12-month period ending immediately before index rebalancing.
        g['mv_pre12']=a[a.date.between(prev-pd.offsets.MonthEnd(12)+pd.Timedelta(days=1),prev)].groupby('code').total.mean()
        if t=='2015-12-31':
            at_report=d.loc[(d.code=='001979')&(d.date<=dt)].iloc[-1]
            for key,value in [('mv_report',at_report.total),('float_report',at_report.tradable),('report_price',at_report.close)]:
                g.loc['000024',key]=value
        yearly.append(g.reset_index())
    caps=pd.concat(yearly,ignore_index=True)
    z=at_date(caps,e,caps.period,['total','tradable','ashares','freefloat'])
    for col in ['total','tradable','ashares','freefloat']:caps[col]=z[col]
    lag=at_date(caps.assign(code=caps.review_code),e,pd.to_datetime(caps.period)-pd.offsets.MonthEnd(),['tradable','freefloat'])
    caps['float_lag_end']=caps.lag_price*lag.tradable
    caps['free_lag']=caps.lag_price*lag.freefloat
    caps['lag_stale']=(pd.to_datetime(caps.period)-pd.offsets.MonthEnd()-caps.lag_trade_date).dt.days
    skip=caps[caps.mv30.isna()|caps.mv31.isna()|caps.float_lag.isna()]
    skip.to_csv(DIAG/'missing_windows.csv',index=False)
    print('No trades / missing lag',len(skip),flush=True)
    # If the entire review year is suspended, use only the last known value.
    for f in [i for i in caps if i.startswith('mv')]:
        ref='mvA31_carry' if f.startswith('mvA') else 'mv31_carry'
        caps[f]=caps[f].fillna(caps[ref])
    for col in ['mv30','mv31','float_lag','total','tradable','ashares']:
        if not caps[col].gt(0).all():print('WARNING',col,caps.loc[~caps[col].gt(0),['period','code']])
    return caps

def build():
    m=pd.read_parquet(SRC/'members.parquet')
    e=pd.read_parquet(SRC/'share_events.parquet')
    d=pd.read_parquet(SRC/'daily.parquet')
    caps=build_caps(m,e,d)
    caps.to_parquet(DER/'caps.parquet',index=False)
    a=pd.read_parquet(SRC/'holdings.parquet')
    h=aggregate(a)
    out=caps.merge(h,on=['period','code'],validate='one_to_one',how='left')
    assert out.n_passive.gt(0).all()
    # Preliminary vendor checks for all 12,000 stock-periods, before historical
    # classification and portfolio de-duplication. See denominators.py for the final sample.
    out['check_float']=100*out.passive/out.tradable-out.pct_float_em
    out['check_shares']=100*out.passive/out.total-out.pct_total_em
    out['price_from_funds']=out.value/out.passive
    out['price_gap']=out.price_from_funds-out.report_price
    out.to_parquet(DER/'universe.parquet',index=False)
    print('Panel',out.shape)
    print(out[['check_float','check_shares','price_gap','lag_stale']].describe())
    print('return nulls',out.isna().sum()[lambda x:x>0].to_dict())
    cols=['period','code','passive','tradable','pct_float_em','check_float','total','pct_total_em','check_shares']
    print('Largest absolute differences in pre-screen tradable-share ratios')
    print(out.loc[out.check_float.abs().nlargest(5).index,cols].to_string(index=False))
    flagged=out.check_float.abs().gt(.001) | out.check_shares.abs().gt(.001)
    out.loc[flagged,cols].to_csv(DIAG/'shares_diff.csv',index=False)

if __name__=='__main__':build()
