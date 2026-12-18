"""Data checks kept independent of target coefficients."""
from pathlib import Path
import time
from bs4 import BeautifulSoup
import requests
import pandas as pd
import numpy as np
from prepare import SRC, DER, DIAG, ROOT


def class_example():
    base=ROOT/'cache'/'classes'
    base.mkdir(parents=True,exist_ok=True)
    rows=[]
    for code in ['161024','150181','150182']:
        target=base/('hold_'+code)
        if not target.is_file():
            time.sleep(.5)
            r=requests.get('https://fundf10.eastmoney.com/FundArchivesDatas.aspx',
                           params={'type':'jjcc','code':code,'topline':10,'year':2015,'month':''},
                           headers={'Referer':f'https://fundf10.eastmoney.com/ccmx_{code}.html'},timeout=45)
            r.raise_for_status()
            target.write_bytes(r.content)
        doc=BeautifulSoup(target.read_text(encoding='utf8'),'html.parser')
        for box in doc.select('div.box'):
            day=box.select_one('font').text.strip()
            for tr in box.select('tbody tr')[:10]:
                vals=[x.text.replace(',','').strip() for x in tr.select('td')]
                rows.append([code,day,int(vals[0]),vals[1],float(vals[-2]),float(vals[-1]),
                             float(vals[-3].replace('%',''))])
    d=pd.DataFrame(rows,columns=['fund','period','number','code','shares_10k','value_10k','nav_pct'])
    d.to_csv(SRC/'class_example.csv',index=False,encoding='utf-8-sig')
    return d


def data_audit(u):
    a=pd.read_parquet(SRC/'holdings.parquet')
    assert not a.duplicated(['period','fund','code']).any()
    audit=pd.read_csv(SRC/'class_example.csv',dtype={'fund':str,'code':str})
    assert len(audit)==120 and audit.fund.nunique()==3
    g=audit.groupby(['period','number'])[['code','shares_10k','value_10k','nav_pct']].nunique()
    assert len(g)==40 and g.le(1).all().all()
    a1=a[(a.fund=='161024')&(a.period=='2015-06-30')&(a.code=='002465')].held.item()
    a2=audit[(audit.period=='2015-06-30')&(audit.code=='002465')].shares_10k
    assert len(a2)==3 and ((a2*10000-a1).abs()<=50).all()
    rows=[]
    for t,sub in u.groupby('period'):
        holds=a[a.period.eq(t)]
        assert sub.csi300.sum()==300 and len(sub)==800 and sub.code.is_unique
        row=dict(period=t,date=sub.trade_date.iloc[0],csi300=int(sub.csi300.sum()),
                 csi500=int(800-sub.csi300.sum()),n_rows=len(holds),funds=holds.fund.nunique(),
                 n_any=holds.code.nunique(),n_passive=int(sub.unique_passive.gt(0).sum()),
                 min_direct=int(sub.direct_funds.min()),min_trade=int(sub.n_trade.min()),
                 stale30=int((sub.lag_stale>30).sum()))
        for idx,fund in [(1,'159919'),(0,'510500')]:
            own=holds[(holds.fund==fund)&(holds.held>0)]
            match=sub.loc[sub.csi300.eq(idx),'code'].isin(own.code)
            row['coverage_'+fund]=int(match.sum())
            row['absent_'+fund]='|'.join(sub.loc[sub.csi300.eq(idx),'symbol'][~match].tolist())
            row['weight_'+str(300 if idx else 500)]=sub.loc[sub.csi300.eq(idx),'weight'].sum()
        rows.append(row)
    tab=pd.DataFrame(rows)
    tab.to_csv(DIAG/'data_coverage.csv',index=False)
    assert (tab.n_any==800).all() and (tab.n_passive==800).all()
    assert abs(tab.weight_300-100).max()<1 and abs(tab.weight_500-100).max()<1
    # Independent code-level BaoStock snapshot from this research workspace.
    alt=pd.read_parquet(SRC/'baostock_check.parquet')
    pair=['period','code','csi300']
    check=u[pair].merge(alt,how='outer',on=pair,indicator=True,validate='one_to_one')
    check.loc[check._merge.ne('both')].to_csv(DIAG/'membership_difference.csv',index=False)
    assert (check._merge=='both').sum()==11999
    check=u[['period','review_code','csi300']].rename(columns={'review_code':'code'}).merge(
           alt,how='inner',on=pair,validate='one_to_one')
    assert len(check)==12000
    return tab


if __name__=='__main__':
    from ownership import universe
    class_example()
    coverage=data_audit(universe())
    print(coverage[['coverage_159919','coverage_510500']].sum())
