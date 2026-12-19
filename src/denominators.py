"""Audit dated share counts, cross-check sources and compare ownership denominators.

Positions stay de-duplicated. The free-float experiment separately flags missing or
inconsistent shares and any use of listed tradable shares as a fallback.
"""
import numpy as np
import pandas as pd
from model import H, ARTICLE, rank_panel, outcome, rd, compare
from prepare import DIAG, SRC


def assess(u, cases):
    rows, missing, amounts = [], [], []
    for key in ['base', 'end31', 'alt_market', 'business', 'shares_live', 'near_passive', 'cal_unique']:
        metric, boundary, _, _ = cases[key]
        a = rank_panel(u, metric)
        if key == 'alt_market':
            a['float_lag'] = a.ts_float_lag
        ok = a.freefloat.gt(0) & a.freefloat.le(a.tradable)
        a['free_or_tradable'] = a.freefloat.where(ok, a.tradable)
        a['reason'] = np.select([a.freefloat.isna(), a.freefloat.le(0), a.freefloat.gt(a.tradable)],
                                ['missing', 'nonpositive', 'above_tradable'], default='ok')
        fields = ['period', 'symbol', 'rank', 'total', 'tradable', 'freefloat', 'free_or_tradable', 'reason']
        missing.append(a.loc[~ok, fields].assign(case=key))
        if key in ['base', 'near_passive', 'cal_unique']:
            amounts.append(a[fields+['csi300','mv','float_lag','unique_passive','unique_broad']].assign(case=key))
        for complete, den in [(False, 'total'), (False, 'tradable'), (False, 'free_or_tradable'),
                              (True, 'total'), (True, 'tradable'), (True, 'freefloat')]:
            for num in ['unique_passive', 'unique_broad']:
                subset = a.loc[ok] if complete else a
                t = outcome(subset, num, den)
                assert t.holding.between(0, 100).all()
                # Bins for the diagnostic keep the same rank limits as in the primary figure.
                stats = compare(t)
                tags = dict(case=key, metric=metric, boundary=boundary, num=num, den=den,
                            complete_only=complete, n_invalid=int((~ok).sum()),
                            n_fallback=int((~ok).sum()) if den=='free_or_tradable' else 0,
                            n44=int(t['rank'].between(257,344).sum()))
                for j, h in H.items():
                    fit = rd(t, j, h, boundary=boundary)
                    assert max(abs(fit[q]) for q in ('A_diff_check','RF_diff_check')) < 1e-7
                    rows.append({**tags, **stats, **fit,
                                 'paper_A':ARTICLE.loc[j,'A'], 'paper_B':ARTICLE.loc[j,'B']})
    out = pd.DataFrame(rows)
    # A is a function only of ranking, controls, missingness rule and bandwidth.
    for _, z in out.groupby(['case','complete_only','col']):
        assert z.A.max()-z.A.min() < 1e-8
    for name, df in [('denominator_check',out), ('denominator_exceptions',pd.concat(missing)),
                     ('denominator_inputs',pd.concat(amounts))]:
        df.to_csv(DIAG / (name+'.csv'), encoding='utf-8-sig', index=False, float_format='%.12g')
    return out


def audit_reported_fields(a):
    """Verify the as-of share record and cross-check positions and share denominators."""
    from model import plot_stats
    fields = ['period','symbol','code','rank','total','ashares','tradable','unique_passive',
              'holding','p_em_float','p_historical_em','p_value','report_price']
    q = a[fields].copy()
    # Second lookup independent of panel.at_date. Never use a future share observation,
    # a current share count, a free-float factor or the lagged market-cap control.
    e = pd.read_parquet(SRC/'share_events.parquet').sort_values(['code','date'])
    assert not e.duplicated(['code','date']).any()
    q['share_event_date'] = pd.NaT
    events = {code: g for code, g in e.groupby('code')}
    for code, group in q.groupby('code'):
        g = events[code]
        t = pd.to_datetime(group.period)
        pos = g.date.searchsorted(t, side='right') - 1
        assert (pos >= 0).all(), code
        actual = g.iloc[pos]
        for k in ('tradable','ashares','total'):
            assert np.array_equal(group[k].to_numpy(),actual[k].to_numpy()), (code,k)
        q.loc[group.index,'share_event_date'] = actual.date.to_numpy()
    assert q.share_event_date.le(pd.to_datetime(q.period)).all()
    assert (q.tradable.gt(0) & q.tradable.le(q.ashares) & q.ashares.le(q.total)).all()
    assert np.isfinite(q.p_em_float).all()
    assert np.allclose(q.holding, 100*q.unique_passive/q.tradable, atol=1e-11, rtol=0)
    q['holding_total'] = 100*q.unique_passive/q.total
    q['pct_gap'] = q.holding-q.p_em_float
    q['pct_total_gap'] = q.holding_total-q.p_historical_em
    q['implied_price'] = q.p_value/q.unique_passive
    q['price_gap'] = q.implied_price-q.report_price
    q['valuation'] = 100*q.p_value/(q.report_price*q.tradable)
    q['ratio_flag'] = q.pct_gap.abs().gt(.001)
    q['price_flag'] = q.price_gap.abs().gt(.005)
    q[q.price_flag|q.ratio_flag].to_csv(DIAG/'reported_field_exceptions.csv',index=False,encoding='utf-8-sig',float_format='%.12g')
    # The secondary archive reports circulating market value and price, not
    # registered share counts. Retain raw differences (including rounding and
    # stale observations) as sensitivity diagnostics, never to replace the base.
    audit = q[['period','symbol','rank','share_event_date','ashares','tradable','unique_passive','holding']].copy()
    audit['ts_float'] = a.ts_float
    assert np.isfinite(audit.ts_float).all() and audit.ts_float.gt(0).all()
    audit['gap_pct'] = 100*(audit.ts_float/audit.tradable-1)
    audit['over_1pct'] = audit.gap_pct.abs().gt(1)
    audit['over_issued_1bp'] = audit.ts_float.gt(audit.ashares*1.0001)
    audit['holding_implied'] = 100*audit.unique_passive/audit.ts_float
    audit.to_csv(DIAG/'tradable_source.csv',index=False,encoding='utf-8-sig',float_format='%.12g')
    q['holding_implied'] = audit.holding_implied
    estimates = []
    for field in ['holding','p_em_float','valuation','holding_implied']:
        t = a.assign(holding=q[field])
        _, _, figure = plot_stats(t)
        for j, bandwidth in H.items():
            den = 'ts_float' if field == 'holding_implied' else 'tradable'
            estimates.append(dict(field=field,den=den,ratio_flags=int(q.ratio_flag.sum()),
                                  share_flags=int(audit.over_1pct.sum()),
                                  price_flags=int(q.price_flag.sum()),**figure,**rd(t,j,h=bandwidth)))
    pd.DataFrame(estimates).to_csv(DIAG/'reported_field_check.csv',index=False,encoding='utf-8-sig',float_format='%.12g')
    return q.share_event_date


def paired_check(samples, estimates):
    """Holding ratios on the same observations. Estimate differences, preserving covariance."""
    labels = {'total':'total', 'a_shares':'ashares', 'base':'tradable'}
    keys = ['period','symbol','rank','T','csi300','mv','float_lag','unique_passive']
    a = samples['base']
    rows = []
    fixed = estimates.query('rule=="fixed"').set_index(['case','col'])
    for name in labels:
        assert a[keys].equals(samples[name][keys])
    for before, after in [('total','base'), ('total','a_shares'), ('a_shares','base')]:
        y0, y1 = samples[before].holding, samples[after].holding
        diff = a.assign(holding=y1-y0)
        assert (diff.holding>=0).all()
        for j,h in H.items():
            change = rd(diff, col=j, h=h, boundary='rank')
            old, new = fixed.loc[(before,j)], fixed.loc[(after,j)]
            assert abs(new.A-old.A)<1e-8 and abs(change['A']-old.A)<1e-8
            assert abs(change['B']-(new.B-old.B))<1e-8
            assert change['n']==old.n==new.n and change['eff_n']==old.eff_n==new.eff_n
            rows.append(dict(baseline=labels[before],alternative=labels[after],col=j,h=h,n=len(diff),
                             n_changed=int(diff.holding.gt(0).sum()),eff_n=change['eff_n'],
                             A=old.A,B_before=old.B,B_after=new.B,delta_B=change['B'],
                             delta_se=change['B_se'],delta_p=change['B_p'],
                             delta_lo=change['B_lo'],delta_hi=change['B_hi']))
    pd.DataFrame(rows).to_csv(DIAG/'denominator_paired.csv',index=False,encoding='utf-8-sig',float_format='%.12g')


if __name__ == '__main__':
    from analysis import CASES
    from explore import load_panel
    d = assess(load_panel(), CASES)
    print(d.query('case=="near_passive" and num=="unique_broad" and den.str.startswith("free")',engine='python')
          [['den','n','n44','mean44','col','A','A_z','B','B_z','B_p','bin_mae']].round(5).to_string(index=False))
