"""Resolve historical ETF-feeder and structured-fund status from report-period titles."""
import pandas as pd
import numpy as np
import time,json,re,gzip
from concurrent.futures import ThreadPoolExecutor
from fetch_em import ROOT,session
from prepare import SRC,DIAG,DER
API='https://api.fund.eastmoney.com/f10/JJGG'
CACHED=ROOT/'cache'/'announcements'
def catalogue(fund):
    path=CACHED/(fund+'.json.gz')
    if path.exists():return json.load(gzip.open(path))
    reports=[]
    page=1
    while page<=5:
        for k in range(5):
            try:
                time.sleep(.45)
                r=session().get(API,params={'fundcode':fund,'pageIndex':page,'pageSize':100,'type':3},
                         headers={'Referer':f'https://fundf10.eastmoney.com/jjgg_{fund}_3.html'},timeout=(10,28))
                r.raise_for_status()
                d=r.json()
                if d['ErrCode']!=0:raise ValueError(str(d)[:135])
                current=d['Data'] or []
                assert all(row['FUNDCODE']==fund for row in current)
                reports.extend(current)
                break
            except Exception as ex:
                if k==4:
                    print('unavailable',fund,str(ex)[:80],flush=True)
                    return []
                time.sleep(2.5*2**k)
        if not current or len(reports)>=d['TotalCount'] or min(i['PUBLISHDATEDesc'] for i in current)<'2014-01-01':break
        page+=1
    with gzip.open(path,'wt',encoding='utf8') as f:json.dump(reports,f,ensure_ascii=False)
    return reports
def base():
    a=pd.read_parquet(SRC/'holdings.parquet')
    # Some historical lines for a single fund use different modern abbreviations.
    valid=a[(a.kind!='other')|a.name_index].fund.unique()
    a=a[a.fund.isin(valid)]
    keys=['period','fund']
    labels=(a.groupby(keys+['name','kind','link'],dropna=False).size().reset_index(name='rows')
            .sort_values(['rows','name'],ascending=[False,True]).drop_duplicates(keys))
    d=a.groupby(keys,dropna=False).agg(nav800=('pct_nav','sum'),value800=('value','sum'),stocks=('code','size')).reset_index()
    return d.merge(labels,on=keys,validate='one_to_one')
def fetch():
    CACHED.mkdir(exist_ok=True,parents=True)
    d=base()
    codes=d.sort_values(['link','value800'],ascending=[False,False]).fund.drop_duplicates().tolist()
    print(len(codes),'identifiers',flush=True)
    with ThreadPoolExecutor(3) as pool:
        for i,r in enumerate(pool.map(catalogue,codes)):
            if i%50==0:print(i,codes[i],len(r),flush=True)
def titles(d):
    info=[]
    for code in d.fund.unique():
        path=CACHED/(code+'.json.gz')
        if not path.exists():continue
        for a in json.load(gzip.open(path)):
            when=a['PUBLISHDATEDesc']; y=when[:4]; mo=int(when[5:7])
            title=re.sub(r'\s+','',a['TITLE']).translate(str.maketrans('０１２３４５６７８９','0123456789'))
            if not '2014-01-01'<=when<='2021-05-31':continue
            year=int(y)-(mo<=5)
            digits=title.translate(str.maketrans('〇零○一二三四五六七八九','000123456789'))
            if not str(year) in digits:continue
            if re.search('半年度报告|半年报|中期报告',title):period=str(year)+'-06-30'; q=0
            elif '年度报告' in title or '年报' in title:period=str(year)+'-12-31'; q=0
            elif re.search(r'第?[四4]季',title):period=str(year)+'-12-31'; q=1
            elif re.search(r'第?[二2]季',title):period=str(year)+'-06-30'; q=1
            else:continue
            if not '2013-12-31'<=period<='2020-12-31':continue
            info.append((code,period,when,title,a['ID'],q*2+int('摘要' in title)))
    tab=pd.DataFrame(info,columns=['fund','period','release','title','notice','priority'])
    return tab.sort_values(['fund','period','priority','release']).drop_duplicates(['period','fund'])
def classify(partial=False):
    d=base()
    a=d.merge(titles(d),how='left',on=['fund','period'],validate='one_to_one')
    a['title_link']=a.title.str.contains('联接|联结|连接|連接',na=False)
    a['split']=a.title.str.contains('分级',na=False)
    a['title_enhanced']=a.title.str.contains('增强',na=False)
    a['title_index']=a.title.str.contains('指数|ETF|交易型开放式',na=False)
    a['feeder']=a.title_link.where(a.title.notna(),a.link)
    a['status_source']=np.select([a.priority<2,a.priority>=2],['report','quarter'],default='name')
    # Do not use publication-day renamings as if already in force at the holdings date.
    # 270010: resolution became effective on 2016-01-18, annual report 2016 §11.1.
    # https://www.gffunds.com.cn/jjgg/dqgg/201703/P020170328351139254117.pdf#page=61
    # 320022 is the feeder and 159921 the target, see the fund's interim report.
    # https://static.cninfo.com.cn/finalpage/2014-08-26/1200171486.PDF#page=5
    for mask,is_link,source in [
        ((a.fund=='270010') & (a.period<'2016-01-18'),False,'resolution'),
        ((a.fund=='320022') & (a.period=='2014-06-30'),True,'contract'),
        ((a.fund=='159921') & (a.period=='2014-06-30'),False,'contract')]:
        a.loc[mask,'feeder']=is_link
        a.loc[mask,'status_source']=source
    # Some newly established funds do not have a first interim report. The
    # following period's same-code title is retained only as an audit clue.
    a=a.sort_values(['fund','period']).reset_index(drop=True)
    a['adjacent_title']=a.groupby('fund').title.shift(-1).where(a.title.isna())
    a['split_hint']=a.split|a.adjacent_title.str.contains('分级',na=False)
    print(pd.crosstab([a.kind,a.link],a.status_source),flush=True)
    print('reclassified',len(a[a.link!=a.feeder]),'unique funds',a.loc[a.link!=a.feeder,'fund'].nunique(),
          'structured',a.split.sum(),flush=True)
    if not partial:
        a.to_parquet(SRC/'fund_status.parquet',index=False)
        a.to_csv(DIAG/'fund_status.csv',index=False,encoding='utf-8-sig')
    return a
if __name__=='__main__':
    fetch()
    classify()
