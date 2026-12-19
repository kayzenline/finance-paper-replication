"""Specification comparisons. Published coefficients enter only the comparison score.

All choices share the same outcomes when changing rank or bandwidth.
The zero of x lies at the rank specified in model.running. No search over
individual observations, coefficients, significance cutoffs or funds.
"""
from itertools import product
import numpy as np
import pandas as pd
from model import PRIMARY, rank_panel, outcome, wald, compare, H, APP, ARTICLE, DIAG, DER
from prepare import SRC
from ownership import universe


CORE=['mv30','mv31','mvA30','mvA31','mv30_carry','mv31_carry','mvA30_carry',
      'mvA31_carry','mv31_ipo6','mvA31_ipo6','mv30_month','mv31_month','mv31_monthavg',
      'mv31_fixed','mv30_fixed','mv_review','mv_oct30','mv_pre12','mv_lag','mv_report','mv_float']
# Notice-shared positions are purposely repeated only in dedicated audits.
FUNDS=['unique_passive','unique_broad','incl_feeder','title_non_enh','title_broad','p_etf',
       'passive','codes_structured','codes_all','codes_broad']
DENOMS=['total','ashares','tradable']
BOUNDS=['rank','mid','gap','flip']
ALTERNATIVE=['tcf30','tcf31','ttr30','ttr31','ttotal30','ttotal31','tttr30','tttr31',
             'tprice30','tprice31','tprtr30','tprtr31']

def load_panel(u=None):
    if u is None:u=universe()
    k=['period','review_code']
    u=u.merge(pd.read_parquet(DER/'rank_metrics.parquet'),on=k,validate='one_to_one')
    if (SRC/'market_alternative.parquet').is_file():
        u=u.merge(pd.read_parquet(SRC/'market_alternative.parquet'),on=k,validate='one_to_one')
    for name in ['mvA30_carry','mvA31_carry']:
        for digits in (7,8):
            u[f'{name}_rnd{digits}']=u[name].round(-digits)
    return u

def inputs(u):
    metrics=CORE+[v for v in u if v.startswith('a_') or '_rnd' in v or v in ALTERNATIVE]
    return [(m,'pool') for m in metrics]+[(m,'tails') for m in CORE]

def grid(u):
    first=[];full=[];summary=[]
    base=rank_panel(u,PRIMARY)
    base_r=base.set_index(['period','code'])['rank']
    for idx,(m,sel) in enumerate(inputs(u)):
        if idx%25==0:print('rank and sample choice',idx,m,sel,flush=True)
        r=rank_panel(u,m,sel)
        a=outcome(r,'unique_passive')
        pairs=r.set_index(['period','code'])['rank'].to_frame().join(base_r.rename('orig'))
        same=(pairs.orig==pairs['rank']).sum()
        diff=((pairs.orig<=300)!=(pairs['rank']<=300))&pairs.orig.notna()
        common=dict(metric=m,selection=sel,overlap=int(pairs.orig.notna().sum()),
                    same_rank=int(same),cutoff_switch=int(diff.sum()))
        float_col='ts_float_lag' if m in ALTERNATIVE else 'float_lag'
        # All outcomes before performing any regressions for this ranking.
        choices=list(product(FUNDS,DENOMS))
        Y=np.column_stack([100*r[f].to_numpy()/r[d].to_numpy() for f,d in choices])
        assert np.isfinite(Y).all()
        graph={}
        for j,(f,d) in enumerate(choices):
            b=a.copy(deep=False)
            b['holding']=Y[:,j]
            cm=compare(b)
            graph[(f,d)]=cm
            full.append(dict(**common,num=f,den=d,diagnostic=f.startswith('codes_'),**cm))
        for bd in BOUNDS+(['shift','minus'] if m in CORE else []):
            row=dict(**common,boundary=bd,float_col=float_col)
            V={}
            for col,h in H.items():
                est=wald(a,h,col,boundary=bd,float_col=float_col,weights=True)
                row[f'A{col}']=est['A']
                row[f'n{col}']=est['eff_n']
                V[f'RF{col}']=est['weights']@Y
                V[f'B{col}']=V[f'RF{col}']/est['A']
            for p,ref in APP.iterrows():
                est=wald(a,ref.h,3,p=p,boundary=bd,float_col=float_col,weights=True)
                row[f'app_A{p}']=est['A']
                V[f'app_B{p}']=est['weights']@Y/est['A']
            row['A_mae']=np.mean([abs(row[f'A{i}']-ARTICLE.loc[i,'A']) for i in H])
            row['A_mape']=np.mean([abs(row[f'A{i}']/ARTICLE.loc[i,'A']-1) for i in H])
            row['app_A_mae']=np.mean([abs(row[f'app_A{i}']-APP.loc[i,'A']) for i in APP.index])
            first.append(row)
            # Displaced cutoffs are checks for a one-rank indexing error only.
            if bd in ['shift','minus']:continue
            for j,(f,d) in enumerate(choices):
                c=graph[(f,d)]
                v=dict(metric=m,selection=sel,boundary=bd,num=f,den=d,
                       diagnostic=f.startswith('codes_'),float_col=float_col)
                v.update({k:row[k] for k in ['A1','A2','A3','A_mae','A_mape','app_A_mae']})
                v.update({k:vec[j] for k,vec in V.items()})
                v.update({k:c[k] for k in ['mean44','sd44','min44','max44','dif','bin_mae','bin_rmse','bin_corr','jump']})
                v['B_mae']=np.mean([abs(v[f'B{i}']-ARTICLE.loc[i,'B']) for i in H])
                v['B_mape']=np.mean([abs(v[f'B{i}']/ARTICLE.loc[i,'B']-1) for i in H])
                v['app_B_mae']=np.mean([abs(v[f'app_B{i}']-APP.loc[i,'B']) for i in APP.index])
                v['six_mape']=(v['A_mape']+v['B_mape'])/2
                summary.append(v)
    output=pd.DataFrame(summary)
    pd.DataFrame(first).to_csv(DIAG/'ranking_grid.csv',index=False,float_format='%.10g')
    pd.DataFrame(full).to_csv(DIAG/'holding_grid.csv',index=False,float_format='%.10g')
    output.to_csv(DIAG/'specification_grid.csv.gz',index=False,float_format='%.10g',
                  compression={'method':'gzip','compresslevel':5,'mtime':0})
    d=output[(output.selection=='pool')&output.boundary.isin(['rank','mid','gap'])]
    # Clearly labelled, post-hoc comparisons. No alteration of PRIMARY.
    rows=[]
    for label,subset in [('passive_tradable',d[(d.num=='unique_passive')&(d.den=='tradable')]),
            ('passive_total',d[(d.num=='unique_passive')&(d.den=='total')]),
            ('physical_total',d[d.num.isin(['unique_passive','unique_broad'])&(d.den=='total')]),
            ('physical_alternatives',d[d.num.isin(['unique_passive','unique_broad'])]),
            ('diagnostic_only',d[d.diagnostic & (d.den=='total') & d.num.ne('codes_broad')])]:
        rows.append(subset.nsmallest(5,'six_mape').assign(search_set=label))
    top=pd.concat(rows,ignore_index=True)
    top.to_csv(DIAG/'exploratory_matches.csv',index=False,float_format='%.10g')
    print('Rows: ',len(first),len(full),len(summary),flush=True)
    print(top.groupby('search_set').head(1)[['search_set','metric','boundary','num','den',
          'A1','A2','A3','B1','B2','B3','six_mape']].round(4).to_string(index=False))
    return output

if __name__=='__main__':grid(load_panel())
