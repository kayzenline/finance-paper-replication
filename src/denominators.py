"""Separate sensitivity to a different estimand: shares held / free-float shares.

Every position stays de-duplicated. Keep an explicit missingness audit. Full-sample
variants use a clearly labelled tradable-share fallback, not an unobserved free float.
"""
import numpy as np
import pandas as pd
from model import H, ARTICLE, rank_panel, outcome, rd, compare
from prepare import DIAG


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
    """Measure inconsistencies between vendor shares, individual ratios and carrying values."""
    from model import plot_stats
    q = a[['period','symbol','rank','total','unique_passive','holding','p_historical_em','p_value','report_price']].copy()
    q['pct_gap'] = q.holding-q.p_historical_em
    q['implied_price'] = q.p_value/q.unique_passive
    q['price_gap'] = q.implied_price-q.report_price
    q['valuation'] = 100*q.p_value/(q.report_price*q.total)
    q['ratio_flag'] = q.pct_gap.abs().gt(.001)
    q['price_flag'] = q.price_gap.abs().gt(.005)
    q[q.price_flag|q.ratio_flag].to_csv(DIAG/'reported_field_exceptions.csv',index=False,encoding='utf-8-sig',float_format='%.12g')
    estimates = []
    for field in ['holding','p_historical_em','valuation']:
        t = a.assign(holding=q[field])
        _, _, figure = plot_stats(t)
        for j, bandwidth in H.items():
            estimates.append(dict(field=field,ratio_flags=int(q.ratio_flag.sum()),price_flags=int(q.price_flag.sum()),
                                  **figure,**rd(t,j,h=bandwidth)))
    pd.DataFrame(estimates).to_csv(DIAG/'reported_field_check.csv',index=False,encoding='utf-8-sig',float_format='%.12g')


if __name__ == '__main__':
    from analysis import CASES
    from explore import load_panel
    d = assess(load_panel(), CASES)
    print(d.query('case=="near_passive" and num=="unique_broad" and den.str.startswith("free")',engine='python')
          [['den','n','n44','mean44','col','A','A_z','B','B_z','B_p','bin_mae']].round(5).to_string(index=False))
