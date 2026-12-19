"""Format the verified estimates as typed inputs to the optional Excel exhibit."""
from pathlib import Path
import csv,json
base=Path(__file__).resolve().parent.parent
def read(rel):
    with (base/rel).open(encoding='utf-8-sig') as fp:
        data=list(csv.DictReader(fp))
    for r in data:
        for k,v in r.items():
            try: r[k]=float(v)
            except (ValueError,TypeError):pass
    return data
def make():
    t=base/'tmp/excel'
    t.mkdir(parents=True,exist_ok=True)
    observations=read('output/tables/sample_3000.csv')
    keys=['period','symbol','rank','csi300','bin','unique_passive','tradable','holding','weight1','weight2','weight3']
    assert all(0 < r['tradable'] <= r['ashares'] <= r['total'] and
               abs(100*r['unique_passive']/r['tradable']-r['holding']) < 1e-8 for r in observations)
    d=dict(data=[[r[k] for k in keys] for r in observations],
           figure=read('output/tables/figure1_points.csv'),ref=read('data/reference/table1.csv'),
           table=read('output/tables/table1.csv'),tests=read('output/diagnostics/cases.csv'),
           denominators=read('output/diagnostics/denominator_check.csv'),
           summary=json.loads((base/'output/tables/summary.json').read_text()))
    (t/'inputs.json').write_text(json.dumps(d,ensure_ascii=False,allow_nan=False))
if __name__=='__main__':make()
