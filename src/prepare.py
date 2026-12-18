"""Clean the cached public index snapshots, equity history and fund reports."""
from pathlib import Path
import json,gzip, argparse
import pandas as pd
import numpy as np
from fetch_em import CACHE, PERIODS, ROOT
from fetch_market import IDX, TRADES, SIZES
SRC=ROOT/'data'/'sources'
DER=ROOT/'data'/'derived'
DIAG=ROOT/'output'/'diagnostics'
for folder in [SRC,DER,DIAG]:folder.mkdir(parents=True,exist_ok=True)

def read_em(key):
    pages=sorted((CACHE/key).glob('*.json.gz'))
    if not pages: raise FileNotFoundError(key)
    frames=[]
    for path in pages:
        data=json.load(gzip.open(path))
        if len(pages)!=data['pages']:raise FileNotFoundError(f'{key}: incomplete')
        frames.append(pd.DataFrame(data['data']))
    df=pd.concat(frames,ignore_index=True)
    assert len(df)==data['count'],key
    return df

def members():
    frames=[]
    for t,dt in zip(PERIODS,TRADES,strict=True):
        for index,n in SIZES.items():
            d=json.load((IDX/f'{index}_{dt}.json').open())
            assert d['query_execution_status']=='Success'
            a=pd.DataFrame(d['rows']).rename(columns={'stock_code':'symbol'})
            assert len(a)==n and a.symbol.is_unique and (a.trade_date==dt).all()
            a['period']=t
            a['csi300']=int(n==300)
            a['index_code']=index
            a['code']=a.symbol.str[:6]
            a['weight']=pd.to_numeric(a.weight)
            frames.append(a)
    m=pd.concat(frames,ignore_index=True)
    assert len(m)==12000 and not m.duplicated(['period','code']).any()
    assert (m.groupby('period').csi300.sum()==300).all()
    m.to_parquet(SRC/'members.parquet',index=False)
    print('Index',len(m),'unique',m.code.nunique(),flush=True)
    return m

def equity(m):
    df=read_em('equity')
    df=df[df.SECUCODE.isin(m.symbol)].copy()
    df=df.rename(columns=dict(SECURITY_CODE='code',END_DATE='date',TOTAL_SHARES='total',
                              LISTED_A_SHARES='tradable',TOTAL_A_SHARES='ashares',FREELIQCI_SHARES='freefloat'))
    df['date']=pd.to_datetime(df.date)
    df=df[['code','date','total','tradable','ashares','freefloat','IS_USE']].sort_values(['code','date'])
    # IS_USE is a current security flag. Delisted stocks must remain in historical samples.
    assert not df.duplicated(['code','date']).any()
    assert set(df.code)==set(m.code)
    df.to_parquet(SRC/'share_events.parquet',index=False)
    print('Share records',len(df),'total missing',df.total.isna().sum(),flush=True)
    return df

def holdings(m,partial=False):
    keep=[]
    diag=[]
    for t in PERIODS:
        try: df=read_em(t)
        except FileNotFoundError:
            if partial:continue
            raise
        assert df.REPORT_DATE.str[:10].eq(t).all() and (df.ORG_TYPE=='01').all()
        n=len(df)
        d=df.loc[df.SECURITY_CODE.isin(m.loc[m.period==t,'code'])].copy()
        dup=d.duplicated(['SECURITY_CODE','HOLDER_CODE'],keep=False)
        if dup.any():
            d[dup].to_csv(DIAG/f'{t}_duplicates.csv',index=False)
            d=d.drop_duplicates()
            assert not d.duplicated(['SECURITY_CODE','HOLDER_CODE']).any(),t
        assert d.TOTAL_SHARES.notna().all() and d.TOTAL_SHARES.ge(0).all()
        d=d.rename(columns={'SECURITY_CODE':'code','HOLDER_CODE':'fund','HOLDER_NAME':'name',
                            'TOTAL_SHARES':'held','HOLD_VALUE':'value','TOTALSHARES_RATIO':'pct_total_em',
                            'FREESHARES_RATIO':'pct_float_em','FUND_TYPE':'type','NETVALUE_RATIO':'pct_nav'})
        d['period']=t
        d['kind']=np.select([d.type.eq('被动指数型基金').fillna(False),d.type.eq('增强指数型基金').fillna(False)],
                            ['passive','enhanced'],default='other')
        d['link']=d.name.str.contains('联接|联结|连接|連接',na=False)
        d['etf']=d.name.str.contains('ETF',case=False,na=False)&~d.link
        d['name_index']=(d.name.str.contains('指数|ETF|中证|沪深300|深证|上证|国证|MSCI|基本面',case=False,na=False) & ~d.name.str.contains('计划|中证金融',na=False) & d.fund.str.fullmatch(r'\d{6}',na=False))
        sub=d[d.kind!='other']
        diag.append([t,n,len(d),int(dup.sum()),d.code.nunique(),sub.code.nunique(),len(sub),
                     sub[sub.kind=='passive'].fund.nunique(),sub[sub.kind=='enhanced'].fund.nunique(),sub[sub.link].fund.nunique(),
                     sub[(sub.kind=='passive')&~sub.link].fund.nunique(),int(d.type.isna().sum())])
        keep.append(d[['period','code','fund','name','kind','type','link','etf','name_index','held','value','pct_total_em','pct_float_em','pct_nav']])
        print('Fund files',diag[-1],flush=True)
    a=pd.concat(keep,ignore_index=True)
    a=a.sort_values(['period','code','fund']).reset_index(drop=True)
    summary=pd.DataFrame(diag,columns=['period','all_rows','members_rows','duplicate_rows','stocks','stocks_index_held','index_positions',
                                     'n_passive','n_enhanced','n_link','passive_nonlink','unknown_type_positions'])
    if not partial:
        summary.to_csv(DIAG/'coverage.csv',index=False)
        a.to_parquet(SRC/'holdings.parquet',index=False,compression='zstd')
    return a

def aggregate(a):
    g=a[['period','code','held']].copy()
    passiv=(a.kind=='passive')
    enhanced=(a.kind=='enhanced')
    plain=passiv&~a.link
    broad=(passiv|enhanced)&~a.link
    schemes={'passive':plain,'broad':broad,'with_links':passiv,'all_index':passiv|enhanced,
             'etf':plain&a.etf,'name_index':(a.name_index|broad)&~a.link,
             'enhanced':enhanced&~a.link,'link':(passiv|enhanced)&a.link}
    for col,mask in schemes.items():
        g[col]=a.held.where(mask,0)
    for col in ['pct_total_em','pct_float_em','value']:
        g[col]=a[col].where(plain,0)
    g['n_passive']=(plain&(a.held>0)).astype(int)
    g['n_broad']=(broad&(a.held>0)).astype(int)
    g['n_funds']=(a.held>0).astype(int)
    return g.groupby(['period','code'],sort=False,as_index=False).sum()

def get_data(partial=False):
    m=members()
    equity(m)
    a=holdings(m,partial)
    totals=aggregate(a)
    assert not totals.duplicated(['code','period']).any()
    print('stock periods',len(totals),'min passive',totals.n_passive.min(),flush=True)
    if not partial:
        assert len(totals)==len(m)
        totals.to_parquet(DER/'ownership.parquet',index=False)
    return totals

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--partial',action='store_true')
    get_data(parser.parse_args().partial)
