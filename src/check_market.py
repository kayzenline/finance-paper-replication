"""Independent daily market cap observations from a second, pinned data vendor.

Download only ZIP intervals containing selected assets, verify CRC for each file.
"""
from concurrent.futures import ThreadPoolExecutor
import time
import zipfile
import numpy as np
import pandas as pd
from prepare import ROOT, SRC, DER, DIAG
from fetch_em import session

BASE='https://huggingface.co/datasets/joshuaxql/qlib_data/resolve/ee0fa6b2299cb5e927d2df491888c84f6c9c027a/'
FOLDER=ROOT/'cache/verify'
ZIP=FOLDER/'market.zip'
TOTAL=883089271
DIRECTORY=876925534
STEP=4*1024*1024

def part(interval):
    left,stop=interval
    path=FOLDER/f'{left:09}_{stop:09}.chunk'
    for attempt in range(10):
        start=left+(path.stat().st_size if path.is_file() else 0)
        if start==stop: return path
        try:
            with session().get(BASE+'cn_data.zip',headers={'Range':f'bytes={start}-{stop-1}'},
                               stream=True,timeout=(12,75)) as r:
                r.raise_for_status()
                assert r.headers['Content-Range']==f'bytes {start}-{stop-1}/{TOTAL}'
                with path.open('ab') as w:
                    for b in r.iter_content(65536): w.write(b)
            assert path.stat().st_size==stop-left
            return path
        except Exception as ex:
            print('Retry',start,stop,attempt,type(ex).__name__,flush=True)
            if attempt==9:raise
            time.sleep(min(attempt*2+1,12))

def intervals(ranges):
    jobs=[(k,min(k+STEP,end)) for start,end in ranges for k in range(start,end,STEP)]
    with ThreadPoolExecutor(3) as pool,ZIP.open('r+b' if ZIP.exists() else 'wb') as z:
        for j,(item,p) in enumerate(zip(jobs,pool.map(part,jobs))):
            z.seek(item[0])
            z.write(p.read_bytes())
            if j%5==0: print(j+1,'of',len(jobs),'blocks read',flush=True)

def fetch():
    FOLDER.mkdir(exist_ok=True,parents=True)
    intervals([(DIRECTORY,TOTAL)])
    syms=set(pd.read_parquet(SRC/'members.parquet').symbol)
    with zipfile.ZipFile(ZIP) as z:
        entries=z.infolist()
        starts=[i.header_offset for i in entries]+[DIRECTORY]
        files=[]
        for i,entry in enumerate(entries):
            p=entry.filename
            if ('calendars/' in p or ('features/' in p and p.split('/')[-2] in syms
                     and p.endswith(('total_mv.day.bin','circ_mv.day.bin','close.day.bin')))):
                files.append((starts[i],starts[i+1]))
        ranges=[]
        for a,b in files:
            if ranges and a-ranges[-1][1]<600000:ranges[-1][1]=b
            else:ranges.append([a,b])
        print(len(files),'files',len(ranges),'intervals, MB',sum(b-a for a,b in ranges)/1e6,flush=True)
        print([i.filename for i in entries if 'calendars/' in i.filename],flush=True)
    intervals(ranges)
    print('Finished requested ranges',flush=True)

def read_archive():
    syms=sorted(set(pd.read_parquet(SRC/'members.parquet').symbol))
    with zipfile.ZipFile(ZIP) as z:
        dates=pd.to_datetime(z.read('cn_data/calendars/day.txt').decode().splitlines())
        times=dates[dates.year<=2020]
        assert dates.is_monotonic_increasing and dates.is_unique
        frames={}
        for field in ['close','total_mv','circ_mv']:
            values=np.full((len(times),len(syms)),np.nan,dtype='float64')
            for j,s in enumerate(syms):
                b=z.read(f'cn_data/features/{s}/{field}.day.bin')
                vec=np.frombuffer(b,dtype='<f4')
                k=int(vec[0]); n=min(len(times)-k,len(vec)-1)
                if n>0:values[k:k+n,j]=vec[1:1+n]
            x=pd.DataFrame(values,index=times,columns=[s[:6] for s in syms])
            x.index.name='date';x.columns.name='code'
            frames[field]=x.where(x>0)
    # Tushare market values are reported in 10,000 yuan.
    assert abs(frames['total_mv'].loc['2013-12-31','000001']*10000/100417713146.25-1)<1e-5
    return frames['close'].round(2),frames['total_mv']*1e4,frames['circ_mv']*1e4

def validate():
    px,mv,fl=read_archive()
    e=pd.read_parquet(SRC/'share_events.parquet')
    daily=pd.read_parquet(SRC/'daily.parquet')
    hq=daily.pivot(index='date',columns='code',values='close').reindex_like(px)
    def wide(field):
        w=e.pivot(index='date',columns='code',values=field)
        return w.reindex(w.index.union(px.index)).ffill().reindex_like(px)
    shares=wide('total')
    ash=wide('ashares')
    cir=wide('tradable')
    look=px.index>='2012-11-01'
    log=[]
    for col,y,x in [('price',px,hq),('total_mv',mv,hq*shares),('circ_mv',fl,hq*cir)]:
        x=x.loc[look]; y=y.loc[look]
        diff=abs(y/x-1).to_numpy().ravel()
        a=x.to_numpy().ravel();b=y.to_numpy().ravel()
        ok=np.isfinite(a)&np.isfinite(b)&(a>0)&(b>0)
        gap=diff[ok]
        log.append(dict(field=col,joint=int(ok.sum()),only_base=int((np.isfinite(a)&~np.isfinite(b)).sum()),
                        only_check=int((~np.isfinite(a)&np.isfinite(b)).sum()),
                        over_tolerance=int((gap>0.00001).sum()),over_1pct=int((gap>0.01).sum()),
                        median_abs_pct=100*np.median(gap),p99_abs_pct=100*np.quantile(gap,.99)))
    diag=pd.DataFrame(log)
    print(diag.to_string(index=False),flush=True)
    diag.to_csv(SRC/'market_crosscheck.csv',index=False)
    # Subtract non-A capital using the parallel share register. If the
    # secondary data omit a delisted security, retain the original quotation.
    px0=px.fillna(hq)
    all_mv=mv.fillna(px0*shares)
    a_mv=all_mv-px0*(shares-ash)
    a_mv=a_mv.where(a_mv>0,px0*ash)
    cf=a_mv.ffill()
    circ=fl.fillna(px0*cir).ffill()
    rawA=px0*ash
    caps=pd.read_parquet(DER/'caps.parquet')
    output=[]
    for t,g in caps.groupby('period'):
        frame=g[['period','review_code']].set_index('review_code')
        lo=g.start.iloc[0]; end=g.review_end.iloc[0]
        previous=pd.Timestamp(t)-pd.offsets.MonthEnd()
        frame['ts_float_lag']=circ.loc[:previous].iloc[-1]
        frame['ts_mv_report']=all_mv.ffill().loc[:pd.Timestamp(t)].iloc[-1]
        frame['ts_a_report']=cf.loc[:pd.Timestamp(t)].iloc[-1]
        frame['ts_px_report']=px0.ffill().loc[:pd.Timestamp(t)].iloc[-1]
        frame['ts_total']=frame.ts_mv_report/frame.ts_px_report
        frame['ts_ashares']=frame.ts_a_report/frame.ts_px_report
        frame['ts_float']=circ.loc[:pd.Timestamp(t)].iloc[-1]/frame.ts_px_report
        for k,ed in [('30',g.paper_end.iloc[0]),('31',end)]:
            for n,v in [('tcf',cf),('ttr',a_mv),('ttotal',all_mv.ffill()),('tttr',all_mv),
                        ('tprice',rawA.ffill()),('tprtr',rawA)]:
                frame[n+k]=v.loc[lo:ed].mean()
        if t=='2015-12-31':
            # Use successor for report-date values only.
            for n,v in [('ts_mv_report',all_mv),('ts_a_report',a_mv),('ts_px_report',px0)]:
                frame.loc['000024',n]=v.loc[:t,'001979'].dropna().iloc[-1]
            for n,v in [('ts_total',all_mv),('ts_ashares',a_mv),('ts_float',circ)]:
                frame.loc['000024',n]=v.loc[:t,'001979'].dropna().iloc[-1]/frame.loc['000024','ts_px_report']
        output.append(frame.reset_index())
    x=pd.concat(output,ignore_index=True)
    assert x.iloc[:,2:].gt(0).all().all(),x.isna().sum()
    assert len(x)==12000
    x.to_parquet(SRC/'market_alternative.parquet',index=False)

if __name__=='__main__':
    import sys
    if '--read' not in sys.argv:fetch()
    validate()
