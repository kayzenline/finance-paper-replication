"""Research-only audit: find distinct security codes pointing to the SAME portfolio notice.
Class counts support a sensitivity exercise, never the unique portfolio numerator.
"""
from fund_reports import API,CACHED,base,classify,catalogue
from prepare import ROOT,DIAG,SRC
import gzip,json,re,pandas as pd,numpy as np,requests
from concurrent.futures import ThreadPoolExecutor

def candidates(d):
    p=ROOT/'cache/funds.js'
    if not p.is_file():
        r=requests.get('https://fund.eastmoney.com/js/fundcode_search.js',timeout=45)
        r.raise_for_status()
        p.write_bytes(r.content)
    names=json.JSONDecoder().raw_decode(p.read_text(encoding='utf-8-sig').split('=',1)[1].lstrip())[0]
    parents=set(d.fund)
    def prefix(s):return re.sub(r'[ACEIHYB]$','',s)
    pool=set(prefix(i[2]) for i in names if i[0] in parents)
    extra={i[0] for i in names if prefix(i[2]) in pool and (i[0]<'013000' or i[0]>='100000')}
    legacy={str(i) for i in list(range(150001,150361))+list(range(502000,502061))}
    return sorted((legacy|extra)-parents)
def collect(d):
    todo=candidates(d)
    print('candidates',len(todo),flush=True)
    with ThreadPoolExecutor(3) as pool:
        for i,res in enumerate(pool.map(catalogue,todo)):
            if i%50==0:print(i,todo[i],len(res),flush=True)

def links(d):
    records=[]
    for file in sorted(CACHED.glob('*.json.gz')):
        code=file.name[:6]
        for r in json.load(gzip.open(file)):
            if '2014-01-01'<=r['PUBLISHDATEDesc']<='2021-05-31':
                records.append((code,r['ID'],r.get('ShortTitle'),r['TITLE']))
    entries=pd.DataFrame(records,columns=['class_code','notice','short_name','class_title']).drop_duplicates(['class_code','notice'])
    multi=d.loc[d.notice.notna()].merge(entries,on='notice')
    multi['match_split']=multi.class_code.str.startswith(('150','502')) & (multi.class_code!=multi.fund)
    multi['is_primary']=multi.class_code==multi.fund
    multi['same_title']=multi.class_title.str.replace(r'\s+','',regex=True).eq(multi.title)
    multi.to_parquet(SRC/'linked_codes.parquet',index=False)
    print('linked codes',len(multi),'of which split',multi.match_split.sum(),flush=True)
    print(multi.groupby(['period','fund','split']).match_split.sum().reset_index().groupby(['split','match_split']).size())
    return multi
if __name__=='__main__':
    d=pd.read_parquet(SRC/'fund_status.parquet')
    collect(d)
    links(d)
