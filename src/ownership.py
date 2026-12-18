"""Reconstruct stock counts held on each report date. No paper targets are inputs."""
import numpy as np
import pandas as pd
from prepare import SRC, DER, DIAG

KEY = ['period', 'fund']
OBS = ['period', 'code']


def holdings_panel(write=True):
    h = pd.read_parquet(SRC / 'holdings.parquet')
    f = pd.read_parquet(SRC / 'fund_status.parquet')
    c = pd.read_parquet(SRC / 'linked_codes.parquet')
    assert not f.duplicated(KEY).any()
    assert not c.duplicated(KEY + ['class_code']).any()
    assert c.same_title.all()
    cc = c.groupby(KEY).agg(same_report_codes=('class_code','nunique'),
                            sibling_codes=('match_split','sum')).reset_index()
    f = f.merge(cc, on=KEY, how='left', validate='one_to_one')
    f['same_report_codes'] = f.same_report_codes.fillna(1).astype(int)
    f['sibling_codes'] = f.sibling_codes.fillna(0).astype(int)
    f['portfolio'] = f.notice.fillna('code-' + f.fund)
    # Keep the best-covered main product in the event of multiple abbreviations.
    f['owner'] = (f.sort_values(['stocks','fund'],ascending=[False, True])
                    .groupby(['period','portfolio']).fund.transform('first'))
    cols = KEY + ['kind','feeder','split','split_hint','title_index','title_enhanced',
                  'same_report_codes','sibling_codes','portfolio','owner','status_source']
    # This join only discards non-index products. Physical holdings are in shares.
    assert h.loc[h.kind.isin(['passive','enhanced']),'fund'].isin(f.fund).all()
    b = h[OBS+['fund','held','value','pct_total_em','pct_float_em']].merge(
        f[cols],on=KEY,how='inner',validate='many_to_one')
    # One 2014 line appears under a main and a preferred share-class code in
    # the historical extract. Only collapse *identical* stock positions.
    b['preferred'] = b.fund.eq(b.owner)
    b = b.sort_values('preferred', ascending=False, kind='stable')
    dup = b.duplicated(OBS+['portfolio'],keep=False)
    same = b[dup].groupby(OBS+['portfolio']).agg({'held':'nunique','value':'nunique'})
    assert same.le(1).all().all(), 'Different quantities on shared notice, inspect before aggregation'
    if write:
        b[dup].to_csv(DIAG/'shared_position.csv',index=False,encoding='utf-8-sig')
    b = b.drop_duplicates(OBS+['portfolio'], keep='first').copy()
    raw = b.kind.eq('passive')
    p = raw & ~b.feeder
    e = b.kind.eq('enhanced') & ~b.feeder
    broad = p | e
    # "code" variants are stress tests; multiple listings of one identical
    # portfolio must not be interpreted as multiple economic stakes.
    v = b[OBS].copy()
    v['unique_passive'] = b.held.where(p,0)
    v['unique_broad'] = b.held.where(broad,0)
    v['unique_enhanced'] = b.held.where(e,0)
    v['incl_feeder'] = b.held.where(raw,0)
    v['title_non_enh'] = b.held.where((b.title_index | p | e) & ~b.title_enhanced & ~b.feeder,0)
    v['title_broad'] = b.held.where((b.title_index | p | e) & ~b.feeder,0)
    v['p_structured'] = b.held.where(p & b.split_hint,0)
    v['p_other'] = b.held.where(p & ~b.split_hint,0)
    v['p_etf'] = b.held.where(p & b.fund.str.startswith(('159','51','58')),0)
    v['p_historical_em'] = b.pct_total_em.where(p,0)
    v['p_em_float'] = b.pct_float_em.where(p,0)
    v['p_value'] = b.value.where(p,0)
    v['codes_structured'] = v.unique_passive * (1+b.sibling_codes)
    v['codes_all'] = v.unique_passive * b.same_report_codes
    v['codes_broad'] = v.unique_broad * b.same_report_codes
    v['direct_funds'] = (p & (b.held>0)).astype(int)
    q = v.groupby(OBS,as_index=False).sum()
    assert (q.unique_passive == q.p_structured+q.p_other).all()
    assert (q.unique_passive > 0).all() and len(q)==12000
    assert (q.codes_all >= q.unique_passive).all()
    if write:
        f.to_csv(DIAG/'fund_status.csv',index=False,encoding='utf-8-sig')
        f.loc[f.kind.eq('passive') & ~f.feeder].groupby('period').agg(
            funds=('portfolio','nunique'),n_codes=('fund','nunique'),
            altered=('link','sum'), no_title=('title',lambda x:x.isna().sum()),
            no_prior_evidence=('status_source',lambda x:(x=='name').sum()),
            multiple=('same_report_codes',lambda x:(x>1).sum())).to_csv(DIAG/'fund_coverage.csv')
        q.to_parquet(DER/'direct_holdings.parquet',index=False)
    return q


def universe(rebuild=False):
    position_file = DER/'direct_holdings.parquet'
    q = holdings_panel() if rebuild or not position_file.is_file() else pd.read_parquet(position_file)
    u = pd.read_parquet(DER/'universe.parquet')
    return u.merge(q,on=OBS,how='left',validate='one_to_one')


if __name__=='__main__':
    u=universe(rebuild=True)
    print(u[['unique_passive','direct_funds','codes_all']].describe())
