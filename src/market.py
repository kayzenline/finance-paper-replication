"""Point-in-time prices, share counts and historical flags. No index construction."""

import pandas as pd

from .inputs import SOURCES, ST, require


def review_dates(period):
    report = pd.Timestamp(period)
    end = report - pd.offsets.MonthEnd(2)
    start = end - pd.offsets.MonthEnd(12) + pd.Timedelta(days=1)
    return start, end.replace(day=30), end, report - pd.offsets.MonthEnd(1)


def asof(table, dates):
    """Carry only information already observed. Never backfill pre-IPO values."""
    return table.reindex(table.index.union(dates)).sort_index().ffill().loc[dates]


def market_panel(u, cs):
    daily = pd.read_parquet(SOURCES / "daily.parquet")
    events = pd.read_parquet(SOURCES / "share_events.parquet")
    # Stock codes in other pools must never affect a given period's ranks.
    close = daily.pivot(index="date", columns="code", values="close").sort_index()
    days = close.index
    traded_dates = cs.loc[cs.Dnshrtrd.gt(0), "date"].unique()
    require(set(days[days >= "2012-11-01"]) == set(traded_dates), "两个来源的交易日历不一致")

    def shares(field):
        counts = events.pivot(index="date", columns="code", values=field)
        return asof(counts, days)

    ashare = shares("ashares")
    cap = close * ashare
    carried = cap.ffill()
    live = close.ffill() * ashare
    listed = shares("tradable")
    lag_float = (close * listed).ffill()

    # CSMAR includes weekday holiday rows with zero volume. Restrict to open dates.
    def observed(field):
        return cs.pivot(index="date", columns="code", values=field).sort_index()

    sessions = days[days >= "2012-11-01"]
    status = observed("Trdsta").reindex(sessions).ffill()
    weekday_total = observed("Dsmvtl3") * 1000
    total = weekday_total.reindex(sessions)
    floating = observed("Dsmvosd").reindex(sessions) * 1000
    volume = observed("Dnshrtrd").reindex(sessions)
    # An alternative estimate of A-share capitalization using CSMAR floating MV.
    implied_a = floating * (ashare / listed.where(listed.gt(0))).loc[sessions]
    implied_a = implied_a.where(volume.gt(0)).ffill()
    traded_total = total.where(volume.gt(0))
    traded_carried = traded_total.ffill()
    output = []
    for t, group in u.groupby("period", sort=True):
        start, end, full, prev = review_dates(t)
        eff = group.effective.iloc[0]
        g = group.copy()
        g["start"], g["end"] = start, end
        g["sessions"] = len(cap.loc[start:end])
        g["n_traded"] = g.review_code.map(cap.loc[start:end].count())
        for col, values in {
            "mv_base": carried.loc[start:end].mean(),
            "mv_trade": cap.loc[start:end].mean(),
            "mv_monthend": carried.loc[start:full].mean(),
            "mv_live": live.loc[start:end].mean(),
            "mv_weekday": carried.reindex(pd.bdate_range(start, end), method="ffill").mean(),
            "mv_calendar": carried.reindex(pd.date_range(start, end), method="ffill").mean(),
            "mv_live_calendar": live.reindex(pd.date_range(start, end), method="ffill").mean(),
            "mv_joint": live.reindex(pd.date_range(start, full), method="ffill").mean(),
            "cs_a": implied_a.loc[start:end].mean(),
            "cs_weekday": weekday_total.loc[start:end].mean(),
            "cs_total": total.loc[start:end].mean(),
            "cs_trade": traded_total.loc[start:end].mean(),
            "cs_carried": traded_carried.loc[start:end].mean(),
            "cs_float": floating.loc[start:end].mean(),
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
        at_report = events[events.date.le(t)].sort_values("date").drop_duplicates("code", keep="last")
        at_report = at_report.set_index("code")
        # Both Wind files use 10,000 shares. Convert public events (shares) once on import.
        g["public_a"] = g.code.map(at_report.tradable) / 1e4
        g["public_free"] = g.code.map(at_report.freefloat) / 1e4
        output.append(g)
    d = pd.concat(output, ignore_index=True)
    # 600074's 2017-139 announcement makes ST effective on 2017-12-29.
    # CSMAR carries status 1 on that day. Keep both flags for the audit.
    d["st_report_raw"] = d.st_report
    d.loc[d.period.eq("2017-12-31") & d.code.eq("600074"), "st_report"] = True
    d["fallback"] = ~d.wind_a.gt(0)
    d["listed_a"] = d.wind_a.where(~d.fallback, d.public_a)
    d["free_raw"] = d.wind_free.where(d.wind_free.gt(0), d.public_free)
    d["wind_free_gt_listed_a"] = d.wind_free.gt(d.listed_a)
    d["holding"] = 100 * d.passive / d.listed_a
    # An absent enhanced record makes no contribution to the alternative sum.
    # The principal passive numerator is never zero-imputed.
    d["broad"] = d.passive + d.enhanced.fillna(0)
    require(d[["mv_base", "float_lag", "listed_a"]].gt(0).all().all(), "主方案存在非正市值或股数")
    post = d[d.post.gt(0)]
    require(post.holding.between(0, 100).all(), "主样本持股比超界")
    d["free"] = d.free_raw.where(d.free_raw.gt(0) & d.free_raw.le(d.listed_a))
    d["free_over_100_all"] = d.free.gt(0) & (
        (100 * d.passive / d.free > 100) | (100 * d.em_broad / d.free > 100)
    )
    return d
