"""Point-in-time prices, share counts, historical ST flags, and post-rebalance volatility."""

import numpy as np
import pandas as pd

from .inputs import SOURCES, ST, require


def review_dates(period):
    report = pd.Timestamp(period)
    end = report - pd.offsets.MonthEnd(2)
    start = end - pd.offsets.MonthEnd(12) + pd.Timedelta(days=1)
    return start, end.replace(day=30), end, report - pd.offsets.MonthEnd(1)


def post_window(period):
    report = pd.Timestamp(period)
    if report.month == 6:
        return pd.Timestamp(f"{report.year}-07-01"), pd.Timestamp(f"{report.year}-11-30")
    return pd.Timestamp(f"{report.year + 1}-01-01"), pd.Timestamp(f"{report.year + 1}-05-31")


def asof(table, dates):
    """Carry only information already observed. Never backfill pre-IPO values."""
    return table.reindex(table.index.union(dates)).sort_index().ffill().loc[dates]


def market_panel(u, cs):
    daily = pd.read_parquet(SOURCES / "daily.parquet")
    events = pd.read_parquet(SOURCES / "share_events.parquet")
    # Stock codes in other pools must never affect a given period's ranks.
    close = daily.pivot(index="date", columns="code", values="close").sort_index()
    days = close.index
    traded_dates = cs.loc[cs.Dnshrtrd.gt(0) & cs.date.le("2020-12-31"), "date"].unique()
    require(set(days[days >= "2012-11-01"]) == set(traded_dates), "两个来源的交易日历不一致")

    def shares(field):
        counts = events.pivot(index="date", columns="code", values=field)
        return asof(counts, days)

    ashare = shares("ashares")
    cap = close * ashare
    carried = cap.ffill()
    listed = shares("tradable")
    lag_float = (close * listed).ffill()

    # CSMAR includes weekday holiday rows with zero volume. Restrict to open market dates.
    open_all = cs.groupby("date").Dnshrtrd.sum()
    open_all = open_all[open_all.gt(0)].index.sort_values()

    def observed(field, idx):
        return cs.pivot(index="date", columns="code", values=field).sort_index().reindex(idx)

    sessions = days[days >= "2012-11-01"]
    status = observed("Trdsta", sessions).ffill()
    floating = observed("Dsmvosd", sessions) * 1000
    volume = observed("Dnshrtrd", sessions)
    # Alternative point-in-time A-share capitalization implied by CSMAR floating MV.
    implied_a = floating * (ashare / listed.where(listed.gt(0))).loc[sessions]
    implied_a = implied_a.where(volume.gt(0)).ffill()

    # Post-rebalance 5-month daily return volatility from CSMAR open sessions (2014-01 to 2021-05).
    cs_float_all = observed("Dsmvosd", open_all)
    cs_vol_all = observed("Dnshrtrd", open_all)
    cs_ret = cs_float_all.pct_change(fill_method=None)
    cs_clean_ret = cs_ret.where(cs_vol_all.gt(0) & cs_ret.abs().lt(0.22))

    valid_ff_events = events[events.freefloat.gt(0) & events.freefloat.le(events.tradable)].sort_values("date")

    output = []
    for t, group in u.groupby("period", sort=True):
        start, end, full, prev = review_dates(t)
        p_start, p_end = post_window(t)
        eff = group.effective.iloc[0]
        g = group.copy()
        g["start"], g["end"] = start, end
        g["sessions"] = len(cap.loc[start:end])
        g["n_traded"] = g.review_code.map(cap.loc[start:end].count())
        for col, values in {
            "mv_base": carried.loc[start:end].mean(),
            "mv_monthend": carried.loc[start:full].mean(),
            "cs_a": implied_a.loc[start:end].mean(),
            "float_lag": lag_float.loc[:prev].iloc[-1],
            "cs_lag": floating.loc[:prev].iloc[-1],
        }.items():
            g[col] = g.review_code.map(values)
        for label, date, codes in [
            ("cutoff", end, g.review_code),
            ("effective", eff, g.review_code),
            ("report", pd.Timestamp(t), g.code),
        ]:
            flags = codes.map(status.loc[:date].iloc[-1])
            require(flags[g.post.gt(0)].notna().all(), f"{t} 当期成分缺少历史 ST 身份 {label}")
            g["st_" + label] = flags.isin(ST)
        g["st_year"] = g.review_code.map(status.loc[start:end].isin(ST).any())

        # Post-rebalance 5-month trading day count and daily return SD (population ddof=0 per Appendix 1).
        w_trd = cs_vol_all.loc[p_start:p_end].gt(0).sum()
        w_vol = cs_clean_ret.loc[p_start:p_end].std(ddof=0)
        g["post_traded"] = g.code.map(w_trd).fillna(0).astype(int)
        g["post_vol"] = g.code.map(w_vol)

        at_report = events[events.date.le(t)].sort_values("date").drop_duplicates("code", keep="last")
        at_report = at_report.set_index("code")
        at_ff = valid_ff_events[valid_ff_events.date.le(t)].drop_duplicates("code", keep="last").set_index("code")
        # Both Wind files use 10,000 shares. Convert public events (shares) once on import.
        g["public_a"] = g.code.map(at_report.tradable) / 1e4
        g["public_free_raw"] = g.code.map(at_report.freefloat) / 1e4
        # Strict point-in-time free-float fallback: last valid positive freefloat <= tradable on/before report date,
        # or IPO initial public float when within first year prior to any lockup release.
        ff_prior = g.code.map(at_ff.freefloat) / 1e4
        g["public_free"] = ff_prior.where(ff_prior.gt(0) & ff_prior.le(g["public_a"]), g["public_a"])
        output.append(g)

    d = pd.concat(output, ignore_index=True)
    # 600074's 2017-139 announcement makes ST effective on 2017-12-29.
    d["st_report_raw"] = d.st_report
    d.loc[d.period.eq("2017-12-31") & d.code.eq("600074"), "st_report"] = True
    d["fallback"] = ~d.wind_a.gt(0)
    d["listed_a"] = d.wind_a.where(~d.fallback, d.public_a)

    raw_ff = d.wind_free.where(d.wind_free.gt(0), d.public_free_raw)
    d["free_backfilled"] = ~(raw_ff.gt(0) & raw_ff.le(d.listed_a))
    d["free_raw"] = d.wind_free.where(d.wind_free.gt(0) & d.wind_free.le(d.listed_a), d.public_free)
    d["wind_free_gt_listed_a"] = d.wind_free.gt(d.listed_a)
    d["holding"] = 100 * d.passive / d.listed_a
    d["broad"] = d.passive + d.enhanced.fillna(0)
    require(d[["mv_base", "float_lag", "listed_a"]].gt(0).all().all(), "主方案存在非正市值或股数")
    post = d[d.post.gt(0)]
    require(post.holding.between(0, 100).all(), "主样本持股比超界")
    d["free"] = d.free_raw.where(d.free_raw.gt(0) & d.free_raw.le(d.listed_a))
    d["free_over_100_all"] = d.free.gt(0) & (
        (100 * d.passive / d.free > 100) | (100 * d.em_broad / d.free > 100)
    )
    require(np.isfinite(d.loc[d.post.gt(0), "free"]).all(), "当期成分存在缺失自由流通股本")
    return d
