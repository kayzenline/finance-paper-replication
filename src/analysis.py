"""Predefined comparisons using the same market windows and published bandwidths."""

import json
from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd

from .inputs import EVENTS, KEY, REF, ROOT, require
from .model import estimate, figure, jump_bounds, rank_pool, running
from .replay import TABLES, public_moments

LOCAL = ROOT / "outputs/成分股复算"
ARTICLE = pd.read_csv(REF / "table1.csv").set_index("col")
DOTS = pd.read_csv(REF / "figure1_points.csv")
RAW_LINES = pd.read_csv(REF / "figure1_line_order.csv").query("degree == 3").set_index("side")
PAPER_JUMP = float(RAW_LINES.loc["left", "intercept"] - RAW_LINES.loc["right", "intercept"])


@dataclass(frozen=True)
class Spec:
    case: str
    name: str
    stage: str = "post"
    metric: str = "mv_base"
    boundary: str = "rank"
    number: str = "passive"
    denominator: str = "listed_a"
    lag: str = "float_lag"
    treatment: str = "post"
    screen: str = ""
    tails: bool = False
    paired14: bool = False


# The primary case is specified up front, independently of the comparison errors.
SPECS = [
    Spec("base", "本期调样后 800 只"),
    Spec("joint", "自然日、更新股本、完整月末、跳过零点", metric="mv_joint", boundary="gap"),
    Spec("last", "上一轮调样后 800 只", stage="last"),
    Spec("before", "本次调样前 800 只", stage="before"),
    Spec("last_joint", "上一轮名单和组合设定", stage="last", metric="mv_joint", boundary="gap"),
    Spec("before_joint", "调样前名单和组合设定", stage="before", metric="mv_joint", boundary="gap"),
    Spec("post14", "本期名单，仅后 14 期", paired14=True),
    Spec("last14", "上一轮名单，仅后 14 期", stage="last", paired14=True),
    Spec("tails", "两指数各取 100 只后重排", tails=True),
    Spec("mixed", "本期 300 与上轮 500 去重", stage="mixed"),
    Spec("new", "只把新入沪深 300 记为 1（全池含留任，对照组混入老成分）", treatment="new"),
    Spec("up", "只把调样前 500 转入 300 记为 1（全池含留任，对照组混入老成分）", treatment="up"),
    Spec("last_up", "只把上轮 500 转入本期 300 记为 1（全池含留任，对照组混入老成分）", treatment="last_up"),
    Spec("st_cutoff", "剔除考察截止日 ST 后重排", screen="st_cutoff"),
    Spec("st_year", "剔除考察期曾 ST 后重排", screen="st_year"),
    Spec("st_effective", "剔除生效日 ST 后重排", screen="st_effective"),
    Spec("st_report", "剔除报告期末 ST 后重排", screen="st_report"),
    Spec("trade", "仅有成交日", metric="mv_trade"),
    Spec("monthend", "考察期延至完整月末", metric="mv_monthend"),
    Spec("live", "停牌沿用价格、更新股本", metric="mv_live"),
    Spec("weekday", "周一至周五含休市日", metric="mv_weekday"),
    Spec("calendar", "自然日均值", metric="mv_calendar"),
    Spec("calendar_live", "自然日并更新股本", metric="mv_live_calendar"),
    Spec("joint_rank", "组合设定保留零点", metric="mv_joint"),
    Spec("gap", "仅将第 300 和 301 名置于正负 1", boundary="gap"),
    Spec("mid", "仅以 300.5 为断点", boundary="mid"),
    Spec("cs_lag", "上月末改用 CSMAR 流通市值", lag="cs_lag"),
    Spec("cs_a", "CSMAR 流通市值推算 A 股市值", metric="cs_a", lag="cs_lag"),
    Spec("cs_total", "CSMAR 总市值 3，交易所开市日", metric="cs_total", lag="cs_lag"),
    Spec("cs_weekday", "CSMAR 总市值 3，原表全部日期", metric="cs_weekday", lag="cs_lag"),
    Spec("cs_trade", "CSMAR 总市值 3，仅成交日", metric="cs_trade", lag="cs_lag"),
    Spec("cs_carried", "CSMAR 总市值 3，停牌沿用市值", metric="cs_carried", lag="cs_lag"),
    Spec("cs_float", "CSMAR 流通市值排名", metric="cs_float", lag="cs_lag"),
    Spec("complete", "原名次仅保留 Wind 分母完整记录", denominator="wind_a"),
    Spec(
        "raw_only",
        "两份压缩包，CSMAR 总市值 3，Wind 完整记录",
        metric="cs_total",
        lag="cs_lag",
        denominator="wind_a",
    ),
    Spec("broad", "纳入指数增强基金", number="broad"),
    Spec("free", "自由流通股分母", denominator="free"),
    Spec("broad_free", "增强基金和自由流通股分母", number="broad", denominator="free"),
    Spec("joint_free", "组合设定和自由流通股分母", metric="mv_joint", boundary="gap", denominator="free"),
    Spec("em_listed", "东财去重被动持仓（补回 Wind 缺失基金）", number="em_passive"),
    Spec("em_free", "东财去重被动持仓 + 自由流通股分母", number="em_passive", denominator="free"),
    Spec("em_broad_free", "东财去重宽口径 + 自由流通股分母", number="em_broad", denominator="free"),
    Spec("em_joint_free", "探索：东财去重被动 + 自由流通 + 组合设定", metric="mv_joint", boundary="gap", number="em_passive", denominator="free"),
]

HEADLINE = ("base", "free", "broad_free", "em_listed", "em_free", "em_broad_free", "joint")


def sample(u, spec):
    source = u[u.period.ne(min(EVENTS.values()))] if spec.paired14 else u
    a = rank_pool(source, spec.stage, spec.metric, spec.screen, spec.tails)
    a["holding"] = 100 * a[spec.number] / a[spec.denominator]
    a["float_lag"] = a[spec.lag]
    d = a.csi300.eq(1)
    treatments = {
        "post": d,
        "new": d & a.before.ne(300),
        "up": d & a.before.eq(500),
        "last_up": d & a["last"].eq(500),
    }
    a["treatment"] = treatments[spec.treatment].astype(int)
    a["x_model"] = running(a, spec.boundary)
    window = a[a.window].copy()
    # Keep the original rank. Missing positions in alternative lists never become zero.
    valid = window.dropna(subset=["holding", "float_lag"])
    require(valid.holding.between(0, 100).all(), f"持仓比例异常 {spec.case}")
    require(valid.float_lag.gt(0).all(), "非正流通市值")
    return a, window, valid


def period_checks(u, base):
    rows = []
    for t, g in u.groupby("period"):
        pool = base[base.period.eq(t)]
        w = pool[pool.window]
        row = {
            "period": t,
            "effective": str(g.effective.iloc[0].date()),
            "start": str(pool.start.iloc[0].date()),
            "end": str(pool.end.iloc[0].date()),
            "sessions": int(pool.sessions.iloc[0]),
            "n300": int(pool.csi300.sum()),
            "n500": int(pool.post.eq(500).sum()),
            "window_n": len(w),
            "window_300": int(w.csi300.sum()),
            "mismatch": int((w.csi300 != w["T"]).sum()),
            "fallback": int(pool.fallback.sum()),
            "window_fallback": int(w.fallback.sum()),
            "no_passive": int(pool.passive.isna().sum()),
            "window_mean": w.holding.mean(),
        }
        for flag in ["st_cutoff", "st_year", "st_effective", "st_report_raw", "st_report"]:
            row[flag] = int(pool[flag].sum())
            row["window_" + flag] = int(w[flag].sum())
        for timing in ["last", "before"]:
            for src, dst, code in [
                (500, 300, "up"),
                (300, 500, "down"),
                (0, 300, "external_in"),
                (300, 0, "external_out"),
                (300, 300, "stay"),
            ]:
                row[timing + "_" + code] = int((g[timing].eq(src) & g.post.eq(dst)).sum())
                row["window_" + timing + "_" + code] = int((w[timing].eq(src) & w.post.eq(dst)).sum())
        rows.append(row)
    return pd.DataFrame(rows)


def flow_counts(u, base):
    parts = []
    for timing in ["last", "before"]:
        for scope, g in [("all", u), ("window", base[base.window])]:
            g = g[g[timing].ne(0) | g.post.ne(0)]
            records = g.groupby([timing, "post"]).size().rename("n").reset_index()
            records = records.rename(columns={timing: "origin"})
            parts.append(records.assign(timing=timing, scope=scope))
    return pd.concat(parts)[["timing", "scope", "origin", "post", "n"]]


def summaries(spec, window, valid, points, values, results, base):
    y = points.holding.to_numpy()
    ref = DOTS.paper_y.to_numpy()
    keys = set(zip(window.period, window.code))
    pairs = set(zip(base.period, base.code))
    r = results[-1]
    lower, upper = jump_bounds(window)
    mid = valid[valid["rank"].between(257, 344)].holding
    return dict(
        **asdict(spec),
        periods=window.period.nunique(),
        pool_min=window.pool_n.min(),
        pool_max=window.pool_n.max(),
        selected=len(window),
        n=len(valid),
        missing=len(window) - len(valid),
        out_of_post=int(window.post.eq(0).sum()),
        new_in_window=len(keys - pairs),
        treatment_n=int(valid.treatment.sum()),
        mismatch=int((valid.treatment != valid["T"]).sum()),
        firms=valid.code.nunique(),
        mean=valid.holding.mean(),
        n44=len(mid),
        mean44=float(mid.mean()),
        sd44=float(mid.std()),
        min44=float(mid.min()),
        max44=float(mid.max()),
        **values,
        jump_min=lower,
        jump_max=upper,
        jump_error=values["jump"] - PAPER_JUMP,
        bin_mae=np.abs(y - ref).mean(),
        bin_corr=np.corrcoef(y, ref)[0, 1],
        eff_n=r["eff_n"],
        A3=r["A"],
        B3=r["B"],
        B3_p=r["B_p"],
        RF3=r["RF"],
        A_mae=np.mean([abs(t["A"] - ARTICLE.loc[t["col"], "A"]) for t in results]),
        B_mae=np.mean([abs(t["B"] - ARTICLE.loc[t["col"], "B"]) for t in results]),
    )


def checks(u, pool, audit, t2):
    w = pool[pool.window]
    mid = w[w["rank"].between(257, 344)]
    ok_f = pool.free.gt(0) & ~pool.free_over_100_all
    em_ratio = w.passive / w.em_passive
    return dict(
        **audit,
        current_n=len(pool),
        firms=int(w.code.nunique()),
        passive_max=float(pool.holding.max()),
        broad_max=float((100 * pool.broad / pool.listed_a).max()),
        em_listed_max=float((100 * pool.em_passive / pool.listed_a).max()),
        free_max_window=float((100 * w.passive / w.free).max()),
        broad_free_max_window=float((100 * w.broad / w.free).max()),
        em_free_max_window=float((100 * w.em_passive / w.free).max()),
        em_broad_free_max_window=float((100 * w.em_broad / w.free).max()),
        free_max_valid_all=float((100 * pool.loc[ok_f, "passive"] / pool.loc[ok_f, "free"]).max()),
        em_free_max_valid_all=float((100 * pool.loc[ok_f, "em_passive"] / pool.loc[ok_f, "free"]).max()),
        wind_free_gt_listed_a=int(pool.wind_free_gt_listed_a.sum()),
        free_over_100_all=int(pool.free_over_100_all.sum()),
        free_missing_window=int(w.free.isna().sum()),
        wind_vs_em_mean_ratio=float(em_ratio.mean()),
        wind_vs_em_median_ratio=float(em_ratio.median()),
        wind_below_em_99pct=int((em_ratio < 0.99).sum()),
        wind_above_em_101pct=int((em_ratio > 1.01).sum()),
        balanced_upper=float(pool.groupby(["period", "post"]).holding.nlargest(100).mean()),
        paper_bin_mean=float(DOTS.paper_y.mean()),
        paper_jump=PAPER_JUMP,
        mean44=float(mid.holding.mean()),
        sd44=float(mid.holding.std()),
        min44=float(mid.holding.min()),
        max44=float(mid.holding.max()),
        n44=len(mid),
        table2_moments=t2,
        hold_missing_old=int(u[u.post.eq(0)].passive.isna().sum()),
        changed_codes=int(pool.code.ne(pool.review_code).sum()),
        discrepancy_over_1pct=int((w.wind_a / w.public_a - 1).abs().gt(0.01).sum()),
    )


def placebo_scan(u):
    spec_map = {s.case: s for s in SPECS}
    rows = []
    for case in ("base", "joint", "last_joint", "before_joint"):
        sp = spec_map[case]
        pool, _, _ = sample(u, sp)
        pool = pool.dropna(subset=["holding", "float_lag"]).copy()
        for c in (250, 260, 270, 280, 290, 295, 298, 300, 302, 305, 310, 320, 330):
            sub = pool[pool["rank"].between(c - 100, c + 100)].copy()
            sub["x"] = c - sub["rank"]
            sub["T"] = sub.x.ge(0).astype(int)
            for p_ord, h_val in ((1, 40.0), (3, float(ARTICLE.loc[3, "h"]))):
                r = estimate(sub, 3, h_val, sp.boundary, p_ord)
                rows.append(
                    dict(
                        case=case,
                        cutoff=c,
                        p=p_ord,
                        h=h_val,
                        eff_n=r["eff_n"],
                        A=r["A"],
                        A_z=r["A_z"],
                        A_p=r["A_p"],
                        RF=r["RF"],
                        B=r["B"],
                        B_p=r["B_p"],
                    )
                )
    return pd.DataFrame(rows)


def transition_risk_set(base):
    rows = []
    for label, mask in [
        ("before_eq_500", base.before.eq(500)),
        ("last_eq_500", base["last"].eq(500)),
        ("before_ne_300", base.before.ne(300)),
    ]:
        sub = base[mask].copy()
        sub["treatment"] = sub.post.eq(300).astype(int)
        for c in (240, 250, 260, 270, 280, 300):
            g = sub[sub["rank"].between(c - 100, c + 100)].copy()
            g["x"] = c - g["rank"]
            g["T"] = g.x.ge(0).astype(int)
            left_n = int(g["x"].between(0, 19).sum())
            right_n = int(g["x"].between(-20, -1).sum())
            left_p = float(g.loc[g["x"].between(0, 19), "treatment"].mean()) if left_n else np.nan
            right_p = float(g.loc[g["x"].between(-20, -1), "treatment"].mean()) if right_n else np.nan
            for h_val in (30.0, 40.0):
                rec = dict(
                    risk_set=label,
                    cutoff=c,
                    p=1,
                    h=h_val,
                    n=len(g),
                    n_treated=int(g["treatment"].sum()),
                    left_20_rate=left_p,
                    right_20_rate=right_p,
                    A=np.nan,
                    A_z=np.nan,
                    A_p=np.nan,
                    RF=np.nan,
                    status="ok",
                )
                try:
                    r = estimate(g, 3, h_val, "rank", 1)
                    rec.update(eff_n=r["eff_n"], A=r["A"], A_z=r["A_z"], A_p=r["A_p"], RF=r["RF"])
                except Exception as exc:
                    rec.update(eff_n=0, status=f"skip:{type(exc).__name__}")
                rows.append(rec)
    return pd.DataFrame(rows)


def save(frame, name, directory=TABLES):
    directory.mkdir(parents=True, exist_ok=True)
    frame.to_csv(directory / (name + ".csv"), index=False, float_format="%.13g", encoding="utf-8-sig")


def run_analysis(u, audit):
    rows, fits, points, curves, extra = [], [], [], [], []
    release, t2 = {}, {}
    base, window, valid = sample(u, SPECS[0])
    require(len(window) == len(valid) == 3000, "主样本持仓或控制项不完整")
    require(base.pool_n.eq(800).all(), "本期名单不足 800 只")
    for spec in SPECS:
        pool, full, good = sample(u, spec)
        dots, line, fig = figure(good)
        results = [estimate(good, j, ARTICLE.loc[j, "h"], spec.boundary) for j in (1, 2, 3)]
        summary_row = summaries(spec, full, good, dots, fig, results, valid)
        rows.append(summary_row)
        fits.extend(dict(case=spec.case, rule="published_h", **r) for r in results)
        if spec.case in HEADLINE:
            release[spec.case] = good
            t2[spec.case] = {
                k: float(summary_row[k]) if k != "n44" else int(summary_row[k])
                for k in ("n44", "mean44", "sd44", "min44", "max44")
            }
            points.append(dots.assign(case=spec.case))
            curves.append(line.assign(case=spec.case))
            for j in (1, 2, 3):
                automatic = estimate(good, j, boundary=spec.boundary)
                fits.append(dict(case=spec.case, rule="mserd", **automatic))
            for row in pd.read_csv(REF / "appendix9.csv").itertuples():
                alt = estimate(good, 3, row.h, spec.boundary, row.p)
                extra.append(dict(case=spec.case, paper_A=row.A, paper_B=row.B, **alt))
        if spec.case in ("last", "before", "joint"):
            lookup = pool.set_index(KEY)["rank"].rename("rank_" + spec.case)
            base = base.join(lookup, on=KEY, validate="1:1")
        if spec.case in ("last", "before"):
            save(
                full[KEY + ["rank", "post", "last", "before", "holding", "float_lag", "mv"]],
                spec.case + "_window",
                LOCAL,
            )
    base["pool_in_h3"] = base.x.abs().lt(ARTICLE.loc[3, "h"])
    save(base, "current_800", LOCAL)
    save(base[base.window], "main_3000", LOCAL)
    save(base[base.before.ne(base.post) & base.before.gt(0)], "switches", LOCAL)
    save(pd.DataFrame(rows), "cleaning")
    public_moments(release)
    save(pd.DataFrame(fits), "table1")
    save(pd.DataFrame(extra), "appendix9")
    save(placebo_scan(u), "placebo_cutoffs")
    save(transition_risk_set(base), "transition_rdd")
    save(
        pd.concat(points).merge(DOTS[["bin", "paper_x", "paper_y"]], on="bin", validate="m:1"), "figure1_points"
    )
    save(pd.concat(curves), "figure1_curves")
    save(period_checks(u, base), "periods")
    save(flow_counts(u, base), "flows")
    summary = checks(u, base, audit, t2)
    (TABLES / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    print(
        f"{len(rows)} 组方案，{len(fits) + len(extra)} 次估计，最大独立复核差 "
        f"{max(r['check_error'] for r in fits + extra):.2e}",
        flush=True,
    )
