"""Create a compact non-adjusted daily close panel from Hikyuu. Price unit: RMB."""
import json, hashlib
import numpy as np
import pandas as pd
import h5py
from pathlib import Path
from fetch_market import MKT
from prepare import SRC,DIAG,ROOT

def from_h5(exchange):
    name=exchange.lower()+'_day.h5'
    f=MKT/name
    manifest=json.loads((SRC/'hikyuu_manifest.json').read_text())
    expected=next(d['sha256'] for d in manifest['files'] if d['path']==name)
    assert hashlib.file_digest(f.open('rb'),'sha256').hexdigest()==expected
    sym=pd.read_parquet(SRC/'members.parquet').symbol.unique()
    codes=sorted({i[:6] for i in sym if i.endswith('.'+exchange)})
    print(name,len(codes),flush=True)
    rows=[]
    with h5py.File(f,'r') as h:
        for code in codes:
            key=exchange+code
            if key not in h['data']:
                print('not found',key,flush=True)
                continue
            v=h['data'][key][:]
            date=v['datetime'].astype('int64')//10000
            sel=(date>=20110101)&(date<=20201231)&(v['closePrice']>0)&(v['transCount']>0)
            if not sel.any():
                print('no trades',key,flush=True)
                continue
            rows.append(pd.DataFrame(dict(code=code,date=date[sel],close=np.round(v['closePrice'][sel].astype(float)/1000,2),
                                           volume_raw=v['transCount'][sel].astype('int64'))))
    d=pd.concat(rows,ignore_index=True)
    d['date']=pd.to_datetime(d.date.astype(str),format='%Y%m%d')
    print('rows',len(d),'securities',d.code.nunique(),'duplicates',d.duplicated(['date','code']).sum())
    print(d[d.code.eq('600000' if exchange=='SH' else '000001') & d.date.between('2013-12-26','2013-12-31')])
    assert d.close.median()>1 and d.close.median()<100
    assert not d.duplicated(['date','code']).any()
    d[['date','code','close']].to_parquet(MKT/f'{exchange}.parquet',index=False)
    return d
def assemble():
    m=pd.read_parquet(SRC/'members.parquet')
    tables=[pd.read_parquet(MKT/f'{i}.parquet') for i in ['SH','SZ']]
    if (SRC/'supplement.parquet').exists():
        tables.append(pd.read_parquet(SRC/'supplement.parquet'))
    d=pd.concat(tables,ignore_index=True).sort_values(['code','date'])
    assert not d.duplicated(['date','code']).any()
    assert set(m.code)==set(d.code), set(m.code)-set(d.code)
    assert d.loc[(d.code=='600000')&(d.date=='2013-12-31'),'close'].item()==9.43
    d.to_parquet(SRC/'daily.parquet',index=False,compression='zstd')
    print('daily panel',d.shape,flush=True)
if __name__=='__main__':
    import sys
    for arg in sys.argv[1:] or ['SH','SZ','assemble']:
        if arg=='assemble': assemble()
        else: from_h5(arg)
