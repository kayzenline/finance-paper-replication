"""Fetch publicly reported shareholder and share-capital data. Cached by query and page."""
import argparse, concurrent.futures as futures, gzip, time, json, threading
from pathlib import Path
import requests

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT/'cache'/'eastmoney'
PERIODS = [f'{y}-{m}' for y in range(2013,2021) for m in ['06-30','12-31']][1:]
API = 'https://datacenter-web.eastmoney.com/api/data/v1/get'
EQUITY = 'SECURITY_CODE,END_DATE,TOTAL_SHARES,LISTED_A_SHARES,TOTAL_A_SHARES,FREE_SHARES,FREELIQCI_SHARES,SECUCODE,IS_USE'
HOLD = 'SECURITY_CODE,REPORT_DATE,ORG_TYPE,HOLDER_CODE,HOLDER_NAME,TOTAL_SHARES,HOLD_VALUE,TOTALSHARES_RATIO,FREESHARES_RATIO,NETVALUE_RATIO,FUND_TYPE,FSR_CONTAIN_LOCK,FUND_CODE'
local = threading.local()
def session():
    if not hasattr(local,'s'):
        local.s = requests.Session()
    return local.s

def params(key,page):
    if key=='equity':
        args = ('RPT_F10_EH_EQUITY',EQUITY,"(END_DATE<'2021-01-01')",'END_DATE,SECUCODE')
    else:
        args = ('RPT_MAIN_ORGHOLDDETAIL',HOLD,f"""(REPORT_DATE='{key}')(ORG_TYPE="01")""",'SECURITY_CODE,HOLDER_CODE')
    rpt,cols,fltr,sort=args
    return dict(reportName=rpt,columns=cols,pageSize=5000,pageNumber=page,source='WEB',
                client='WEB',filter=fltr,sortColumns=sort,sortTypes='1,1')

def getpage(key,page):
    folder=CACHE/key
    folder.mkdir(parents=True,exist_ok=True)
    path=folder/f'{page:03}.json.gz'
    if path.exists():
        with gzip.open(path,'rt') as f: d=json.load(f)
        return d['pages'],d['count'],len(d['data'])
    for attempt in range(7):
        try:
            time.sleep(0.5)
            r=session().get(API,params=params(key,page),timeout=(12,72))
            r.raise_for_status()
            raw=r.json()
            if not raw.get('success'): raise ValueError(str(raw)[:160])
            d=raw['result']
            if not d['data'] or len(d['data'])!=min(5000,d['count']-5000*(page-1)):
                raise ValueError('page size error')
            if key!='equity' and any(i['REPORT_DATE'][:10]!=key or i['ORG_TYPE']!='01' for i in d['data']):
                raise ValueError('wrong date or institution')
            temp=path.with_suffix('.tmp')
            with gzip.open(temp,'wt',encoding='utf8',compresslevel=3) as f:
                json.dump(d,f,ensure_ascii=False,separators=(',',':'))
            temp.replace(path)
            return d['pages'],d['count'],len(d['data'])
        except Exception as e:
            print(key,page,attempt,str(e)[:155],flush=True)
            if attempt==6: raise
            time.sleep(min(3*2**attempt,70))
def download(key):
    n,count,actual=getpage(key,1)
    print('start',key,n,count,flush=True)
    for p in range(2,n+1):
        pages,c,total=getpage(key,p)
        assert pages==n and c==count, (key,p,c,count)
        actual+=total
    assert actual==count
    print('complete',key,actual,flush=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('keys',nargs='*',default=['equity']+PERIODS)
    parser.add_argument('--workers',type=int,default=3)
    args=parser.parse_args()
    with futures.ThreadPoolExecutor(args.workers) as pool:
        list(pool.map(download,args.keys))
