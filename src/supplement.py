"""Recover delisted securities missing from the price snapshot. Audit overlapping closes."""
import json,time
import pandas as pd
import requests
from prepare import SRC,DIAG,ROOT
from fetch_market import MKT
PATH=ROOT/'cache/sina'
SINA='https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/CN_MarketData.getKLineData'
def get_sina(c):
    PATH.mkdir(exist_ok=True,parents=True)
    file=PATH/f'sina_{c}'
    if not file.exists():
        time.sleep(0.5)
        symbol=('sh' if c[0]=='6' else 'sz')+c
        r=requests.get(SINA,params={'symbol':symbol,'scale':240,'ma':'no','datalen':6000},timeout=60)
        r.raise_for_status()
        assert r.json()
        file.write_bytes(r.content)
    a=pd.DataFrame(json.loads(file.read_text()))
    a['date']=pd.to_datetime(a.day)
    a['code']=c
    a['close']=a.close.astype('float64')
    a=a[a.date.between('2011-01-01','2020-12-31')&(a.close>0)&(a.volume.astype(float)>0)]
    assert len(a)>0 and a.date.is_unique,c
    return a[['date','code','close']]
def supplement():
    m=pd.read_parquet(SRC/'members.parquet')
    main=pd.concat([pd.read_parquet(MKT/f'{i}.parquet') for i in ['SH','SZ']])
    miss=sorted(set(m.code)-set(main.code))
    if miss:
        addon=pd.concat([get_sina(c) for c in miss],ignore_index=True)
        addon.to_parquet(SRC/'supplement.parquet',index=False)
        print('supplement',addon.groupby('code').date.agg(['min','max','count']))
    audit(main)
def audit(main):
    a=[]
    for c in ['600000','600028','600066','600104','600900','000001','000021','000063','002024','300059']:
        x=main[main.code==c]
        if x.empty:continue
        q=x.merge(get_sina(c),on=['date','code'],suffixes=['','_sina'],how='outer')
        q=q[q.date.between('2012-11-01','2020-12-31')]
        both=q.dropna()
        gap=(both.close-both.close_sina).abs()
        a.append([c,len(both),int((gap>0.0005).sum()),float(gap.max()),int(q.close.isna().sum()),int(q.close_sina.isna().sum())])
        print(a[-1],flush=True)
    pd.DataFrame(a,columns=['code','matched','price_different','max_abs_diff','only_sina','only_hikyuu']).to_csv(DIAG/'price_comparison.csv',index=False)
if __name__=='__main__':supplement()
