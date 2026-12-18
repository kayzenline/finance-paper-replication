"""Pin the daily quote snapshot and retrieve month-end Tushare index weights."""
from concurrent.futures import ThreadPoolExecutor
import requests, hashlib, json, time, shutil, argparse
from pathlib import Path
from fetch_em import PERIODS, ROOT, session

MKT=ROOT/'cache'/'prices'
IDX=ROOT/'cache'/'index'
COMMIT='b6743cfbd45a92fa17c55e542c9a028688d4ecd1'
# Hikyuu snapshot ashare-shsz-20261024-r3.
DOLT='https://www.dolthub.com/api/v1alpha1/chenditc/investment_data/master'
TRADES=['2013-12-31','2014-06-30','2014-12-31','2015-06-30','2015-12-31','2016-06-30','2016-12-30','2017-06-30','2017-12-29','2018-06-29','2018-12-28','2019-06-28','2019-12-31','2020-06-30','2020-12-31']
SIZES={'399300.SZ':300,'000905.SH':500}

def get_index(key):
    idx,dt=key
    IDX.mkdir(exist_ok=True,parents=True)
    dest=IDX/f'{idx}_{dt}.json'
    sql=f"select stock_code, trade_date, weight from ts_index_weight where index_code='{idx}' and trade_date='{dt}'"
    for k in range(5):
        try:
            if dest.exists():
                data=json.loads(dest.read_text())
            else:
                r=session().get(DOLT,params={'q':sql},timeout=(10,75))
                r.raise_for_status()
                data=r.json()
            rows=data['rows']
            assert len(rows)==len(set(i['stock_code'] for i in rows))==SIZES[idx],(len(rows),data.get('query_execution_message'))
            assert all(i['trade_date']==dt for i in rows)
            assert abs(sum(float(i['weight']) for i in rows)-100)<1
            dest.write_text(json.dumps(data))
            print(idx,dt,len(rows),flush=True)
            return
        except Exception as e:
            print(idx,dt,k,repr(e)[:185],flush=True)
            if k==4:raise
            time.sleep(4*(k+1))
def prices():
    MKT.mkdir(exist_ok=True,parents=True)
    base='https://huggingface.co/datasets/kinokokkaa/ashare-shsz-market-data/resolve/'+COMMIT+'/data/sources/hikyuu_live/'
    manifest=json.loads((ROOT/'data/sources/hikyuu_manifest.json').read_text())
    for f in manifest['files']:
        name,size,sha=f['path'],f['byte_size'],f['sha256']
        if not name.endswith('.h5'):continue
        dest=MKT/name
        if dest.is_file() and hashlib.file_digest(dest.open('rb'),'sha256').hexdigest()==sha:continue
        def get_part(i):
            end=min(i+step,size)-1
            filename=dest.with_suffix(f'.part{i:010}')
            if filename.is_file() and filename.stat().st_size==end+1-i:return filename
            for k in range(6):
                try:
                    r=session().get(base+name,headers={'Range':f'bytes={i}-{end}'},timeout=(15,130))
                    r.raise_for_status()
                    assert r.headers.get('Content-Range')==f'bytes {i}-{end}/{size}',(r.status_code,r.headers.get('Content-Range'))
                    assert len(r.content)==end+1-i
                    filename.write_bytes(r.content)
                    print(name,i,end,flush=True)
                    return filename
                except Exception as e:
                    print(name,i,k,str(e).split('?')[0][:130],flush=True)
                    if k==5: raise
                    time.sleep(4*(k+1))
        step=8*1024*1024
        with ThreadPoolExecutor(3) as pool:
            parts=list(pool.map(get_part,range(0,size,step)))
        with dest.open('wb') as out:
            for part in parts:
                with part.open('rb') as src:shutil.copyfileobj(src,out)
        assert hashlib.file_digest(dest.open('rb'),'sha256').hexdigest()==sha, name
        print('verified',name,sha,flush=True)
        for part in parts: part.unlink()
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('target',choices=['index','prices'])
    if parser.parse_args().target=='index':
        with ThreadPoolExecutor(3) as pool:
            list(pool.map(get_index,[(i,t) for t in TRADES for i in SIZES]))
    else: prices()
