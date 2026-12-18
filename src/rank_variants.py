"""Market value conventions. Only quote, share and calendar data go into rankings.

Some constructions are deliberately unlike the article. They are diagnostics
for the sensitivity of ranks to data handling, never preferred by significance.
"""
import pandas as pd
import numpy as np
from prepare import SRC,DER,DIAG

def market_variants():
    base=pd.read_parquet(DER/'caps.parquet')
    prices=pd.read_parquet(SRC/'daily.parquet')
    events=pd.read_parquet(SRC/'share_events.parquet')
    close=prices.pivot(index='date',columns='code',values='close').sort_index()
    dates=close.index
    at=events.pivot(index='date',columns='code',values='ashares').reindex(columns=close.columns)
    ca=at.reindex(at.index.union(dates)).ffill().loc[dates]
    af=close.ffill()
    age=close.notna().cumsum()
    tr=close*ca
    carried=tr.ffill()
    fresh=af*ca
    interpolated=tr.interpolate(method='linear', limit_area='inside')
    capped={n:tr.ffill(limit=n) for n in (5,20,60)}
    panels=[]
    for t,s in base.groupby('period'):
        end=pd.Timestamp(t)-pd.offsets.MonthEnd(2)
        start=end-pd.offsets.MonthEnd(12)+pd.Timedelta(days=1)
        a=pd.DataFrame(index=s.review_code)
        a['period']=t
        for suffix,ed in [('30',end.replace(day=30)),('31',end)]:
            windows={}
            d=dates[(dates>=start)&(dates<=ed)]
            w=carried.loc[d]
            trad=tr.loc[d]
            live=fresh.loc[d]
            days=age.loc[d]
            windows['cf']=w.mean()
            windows['live']=live.mean()
            windows['skip5']=w.where(days>5).mean()
            windows['live5']=live.where(days>5).mean()
            windows['tr5']=trad.where(days>5).mean()
            windows['skip1']=w.where(days>1).mean()
            windows['live1']=live.where(days>1).mean()
            windows['drop5']=trad[days>5].ffill().mean()
            windows['skip0']=trad.ffill().mean()
            windows['calendar']=carried.reindex(pd.date_range(start,ed),method='ffill').mean()
            windows['weekday']=carried.reindex(pd.bdate_range(start,ed),method='ffill').mean()
            # A stock suspended at a window boundary gets no future prices.
            within=interpolated.loc[d].where(trad.bfill().notna(),w)
            windows['linear']=within.mean()
            for n,q in capped.items():windows[f'limit{n}_']=q.loc[d].mean()
            windows['weekly']=w.groupby(d.to_period('W-FRI')).last().mean()
            windows['month']=w.groupby(d.to_period('M')).last().mean()
            windows['mean_month']=w.groupby(d.to_period('M')).mean().mean()
            windows['tp_month']=trad.groupby(d.to_period('M')).last().mean()
            for n in [240,242,244,250,252]:
                windows['avg'+str(n)+'_']=carried.loc[:ed].tail(n).mean()
                windows['cut'+str(n)+'_']=tr.loc[:ed].tail(n).mean()
            windows['first_open']=w.iloc[1:].mean()
            windows['end_exclusive']=carried.loc[(dates>=start)&(dates<ed)].mean()
            windows['start_previous']=carried.loc[(dates>=start-pd.Timedelta(days=1))&(dates<=ed)].mean()
            windows['start_exclusive']=carried.loc[(dates>start)&(dates<=ed)].mean()
            windows['days365']=carried.loc[(dates>ed-pd.Timedelta(days=365))&(dates<=ed)].mean()
            windows['days364']=carried.loc[(dates>ed-pd.Timedelta(days=364))&(dates<=ed)].mean()
            windows['end_prior']=w.iloc[:-1].mean()
            windows['calendar_live']=fresh.reindex(pd.date_range(start,ed),method='ffill').mean()
            # Simple 12 monthly observations when no trade took place in the month.
            windows['monthfirst']=w.groupby(d.to_period('M')).first().mean()
            windows['mean_trade_month']=trad.groupby(d.to_period('M')).mean().mean()
            windows['mean_capped']=trad.groupby(d.to_period('M')).mean().ffill().mean()
            windows['firstquarter']=w.where(days>60).mean()
            windows['firstmonth']=w.where(days>20).mean()
            windows['age_year']=w.where(days>240).mean()
            windows['trade_age']=trad.where(days>60).mean()
            windows['first5']=w.iloc[5:].mean()
            windows['full']=w.fillna(0).mean()
            windows['weighted_days']=trad.fillna(0).mean()
            for name,values in windows.items():a['a_'+name+suffix]=values
        panels.append(a.reset_index())
    extra=pd.concat(panels,ignore_index=True)
    for c in extra.columns[2:]:
        extra[c]=extra[c].fillna(extra['a_cf31'])
    assert extra.iloc[:,2:].gt(0).all().all()
    extra.to_parquet(DER/'rank_metrics.parquet',index=False)
    return extra
if __name__=='__main__':market_variants()
