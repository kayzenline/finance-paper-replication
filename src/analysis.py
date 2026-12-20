"""Clean, validated specifications for Figure 1 & Table 1 plus identification and post-rebalance audits."""

from contextlib import redirect_stdout
from dataclasses import asdict, dataclass
from io import StringIO
import json

import numpy as np
import pandas as pd
from rdrobust import rdrobust
from scipy.stats import t as student_t

from .inputs import KEY, REF, ROOT, require
from .model import controls, estimate, figure, jump_bounds, rank_pool, running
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
    screen: str = ""
    tails: bool = False


# Pruned specification list: retains only validated N=3,000 deduplicated schemes and clean robustness checks.
# High-bias / invalid methods (Dsmvtl3 multi-market cap, float-cap ranking, un-backfilled survivorship drops,
# trading-only non-carried MV, and placebo-failing gap/joint encodings) have been removed.
SPECS = [
    Spec("em_free", "主方案 A：完整去重被动持仓 / 自由流通股本", number="em_passive", denominator="free"),
    Spec("broad_free", "主方案 B：Wind 宽口径指数持仓 / 自由流通股本", number="broad", denominator="free"),
    Spec("em_broad_free", "完整去重宽口径持仓 / 自由流通股本", number="em_broad", denominator="free"),
    Spec("free", "Wind 被动持仓 / 自由流通股本", number="passive", denominator="free"),
    Spec("em_listed", "流通 A 股基准：完整去重被动持仓 / 流通 A 股", number="em_passive", denominator="listed_a"),
    Spec("base", "Wind 现存基金导出对照：Wind 被动 / 流通 A 股", number="passive", denominator="listed_a"),
    Spec("broad", "Wind 宽口径指数持仓 / 流通 A 股", number="broad", denominator="listed_a"),
    Spec("tails", "沪深 300 末 100 只与中证 500 前 100 只混排", number="em_passive", denominator="free", tails=True),
    Spec("monthend", "考察期截至 10 月 31 日完整月末", metric="mv_monthend", number="em_passive", denominator="free"),
    Spec("cs_lag", "上月末改用 CSMAR 流通市值控制项", number="em_passive", denominator="free", lag="cs_lag"),
    Spec("cs_a", "CSMAR 流通市值反推 A 股总市值排序", metric="cs_a", number="em_passive", denominator="free", lag="cs_lag"),
    Spec("st_cutoff", "剔除考察截止日 ST 后重排", number="em_passive", denominator="free", screen="st_cutoff"),
    Spec("st_effective", "剔除调样生效日 ST 后重排", number="em_passive", denominator="free", screen="st_effective"),
    Spec("st_report", "剔除报告期末 ST 后重排", number="em_passive", denominator="free", screen="st_report"),
    Spec("last", "时点反证：上一轮调样后 800 只名单", stage="last", number="passive", denominator="listed_a"),
    Spec("before", "时点反证：本次调样前 800 只名单", stage="before", number="passive", denominator="listed_a"),
]

HEADLINE = ("em_free", "broad_free", "em_broad_free", "free", "em_listed", "base")


def sample(u, spec):
    a = rank_pool(u, spec.stage, spec.metric, spec.screen, spec.tails)
    a["holding"] = 100 * a[spec.number] / a[spec.denominator]
    a["float_lag"] = a[spec.lag]
    a["treatment"] = a.csi300.eq(1).astype(int)
    a["x_model"] = running(a, spec.boundary)
    window = a[a.window].copy()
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
            "free_backfilled": int(pool.free_backfilled.sum()),
            "window_free_backfilled": int(w.free_backfilled.sum()),
            "no_passive": int(pool.passive.isna().sum()),
            "window_mean_em_free": float((100 * w.em_passive / w.free).mean()),
            "window_mean_broad_free": float((100 * w.broad / w.free).mean()),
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


def summaries(spec, window, valid, points, values, results, ref_window):
    y = points.holding.to_numpy()
    ref = DOTS.paper_y.to_numpy()
    keys = set(zip(window.period, window.code))
    pairs = set(zip(ref_window.period, ref_window.code))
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


def placebo_scan(u):
    spec_map = {s.case: s for s in SPECS}
    rows = []
    for case in ("em_free", "broad_free", "em_listed"):
        sp = spec_map[case]
        pool, _, _ = sample(u, sp)
        pool = pool.dropna(subset=["holding", "float_lag"]).copy()
        for c in (200, 250, 270, 300, 350, 400):
            sub = pool[pool["rank"].between(c - 100, c + 100)].copy()
            sub["x"] = c - sub["rank"]
            sub["T"] = sub.x.ge(0).astype(int)
            # Sharp reduced-form RD at placebo cutoffs (matching Official Appendix Table 3, where P(CSI300)=1 at 200 and 0 at 400)
            z = controls(sub, 3)
            cl = pd.factorize(sub.code)[0]
            for p_ord, h_val in ((1, 40.0), (3, float(ARTICLE.loc[3, "h"]))):
                with redirect_stdout(StringIO()):
                    r = rdrobust(
                        sub.holding.to_numpy(float),
                        sub.x.to_numpy(float),
                        p=p_ord,
                        q=p_ord + 1,
                        h=h_val,
                        covs=z,
                        kernel="tri",
                        vce="cr1",
                        cluster=cl,
                        masspoints="adjust",
                    )
                rf = float(r.coef.iloc[0, 0])
                se = float(r.se.iloc[0, 0])
                rows.append(
                    dict(
                        case=case,
                        cutoff=c,
                        p=p_ord,
                        h=h_val,
                        eff_n=int(sum(r.N_h)),
                        RF=rf,
                        RF_z=rf / se,
                        RF_p=float(r.pv.iloc[0, 0]),
                    )
                )
    return pd.DataFrame(rows)


def transition_risk_set(pool):
    rows = []
    for label, mask in [
        ("before_eq_500", pool.before.eq(500)),
        ("last_eq_500", pool["last"].eq(500)),
        ("before_ne_300", pool.before.ne(300)),
    ]:
        sub = pool[mask].copy()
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


def post_stability_audit(pool):
    """Verify 4-bandwidth post-rebalance continuous trading sample sizes (726, 1272, 2882, 4322)
    and run Equation (1)-(2) 2SLS on daily return volatility Vol (Table 4 Cols 1-2, N=1,272).
    """
    ok_trd = pool.post_traded >= 63
    bw_counts = {
        "bw25": int(ok_trd[pool["rank"].between(276, 325)].sum()),
        "bw44": int(ok_trd[pool["rank"].between(257, 344)].sum()),
        "bw100": int(ok_trd[pool["rank"].between(201, 400)].sum()),
        "bw150": int(ok_trd[pool["rank"].between(151, 450)].sum()),
    }
    w44 = pool[pool["rank"].between(257, 344) & ok_trd].copy().reset_index(drop=True)
    require(len(w44) == 1272, f"调样后满 3 个月波动率样本数异常 {len(w44)}")

    y_vol = w44.post_vol.to_numpy(float)
    z_ins = w44.csi300.to_numpy(float)
    fe = pd.get_dummies(w44.period, drop_first=True, dtype=float).to_numpy()
    v = np.log(w44.mv.to_numpy(float))
    v = (v - v.mean()) / v.std()
    f = np.log(w44.float_lag.to_numpy(float))
    f = (f - f.mean()) / f.std()
    W_no = np.column_stack([np.ones(len(w44)), fe])
    W_ct = np.column_stack([np.ones(len(w44)), v, v**2, f, fe])
    groups = w44.groupby("code").groups
    G = len(groups)

    rows = []
    for case, num, den in [
        ("em_free", "em_passive", "free"),
        ("broad_free", "broad", "free"),
        ("em_listed", "em_passive", "listed_a"),
    ]:
        x_end = (100.0 * w44[num] / w44[den]).to_numpy(float)
        rec = dict(
            case=case,
            n_vol=len(w44),
            vol_mean=float(y_vol.mean()),
            vol_sd=float(y_vol.std(ddof=1)),
            vol_min=float(y_vol.min()),
            vol_max=float(y_vol.max()),
        )
        for tag, W in [("col1_no_ctrl", W_no), ("col2_ctrl", W_ct)]:
            Z = np.column_stack([z_ins, W])
            X = np.column_stack([x_end, W])
            pi = np.linalg.lstsq(Z, x_end, rcond=None)[0]
            Xh = np.column_stack([Z @ pi, W])
            beta = np.linalg.lstsq(Xh, y_vol, rcond=None)[0]
            u = y_vol - X @ beta
            N, K = X.shape
            A_inv = np.linalg.inv(Xh.T @ X)
            meat = np.zeros((K, K))
            for idx in groups.values():
                sc = Xh[idx].T @ u[idx]
                meat += np.outer(sc, sc)
            V = (G / (G - 1)) * ((N - 1) / (N - K)) * (A_inv @ meat @ A_inv.T)
            t_stat = float(beta[0] / np.sqrt(V[0, 0]))
            p_val = float(2 * student_t.sf(abs(t_stat), G - 1))
            rec[f"{tag}_FS"] = float(pi[0])
            rec[f"{tag}_2SLS"] = float(beta[0])
            rec[f"{tag}_t"] = t_stat
            rec[f"{tag}_p"] = p_val
            rec[f"{tag}_RF_vol"] = float(pi[0] * beta[0])
        rows.append(rec)
    return bw_counts, pd.DataFrame(rows)


def forensic_diagnostics(pool):
    """Quantify software & identification diagnostics:
    1) Incumbent vs fresh-switching decomposition of First-Stage A(3) at rank 300;
    2) Unstandardized ln(MV)^3 VIF (> 10^8) in ±44 explaining Stata collinearity omission;
    3) masspoints='off' vs 'adjust' bandwidths for p=0 explaining Appendix Table 9 h=5.667.
    """
    w = pool[pool.window].copy().reset_index(drop=True)
    z3 = controls(w, 3)
    cl = pd.factorize(w.code)[0]
    x = running(w, "rank")
    y = (100 * w.em_passive / w.free).to_numpy(float)

    # Decompose A(3) = pre-existing CSI300 status jump + fresh net entry
    d_post = w.csi300.to_numpy(float)
    d_pre = w.before.eq(300).astype(float).to_numpy()
    d_up500 = (w.csi300.eq(1) & w.before.eq(500)).astype(float).to_numpy()
    with redirect_stdout(StringIO()):
        r_post = rdrobust(y, x, fuzzy=d_post, p=3, q=4, h=ARTICLE.loc[3, "h"], covs=z3, kernel="tri", vce="cr1", cluster=cl)
        r_pre = rdrobust(d_pre, x, p=3, q=4, h=ARTICLE.loc[3, "h"], covs=z3, kernel="tri", vce="cr1", cluster=cl)
        r_up = rdrobust(d_up500, x, p=3, q=4, h=ARTICLE.loc[3, "h"], covs=z3, kernel="tri", vce="cr1", cluster=cl)
        r_p0_adj = rdrobust(y, x, fuzzy=d_post, p=0, q=1, covs=z3, kernel="tri", vce="cr1", cluster=cl, masspoints="adjust")
        r_p0_off = rdrobust(y, x, fuzzy=d_post, p=0, q=1, covs=z3, kernel="tri", vce="cr1", cluster=cl, masspoints="off")

    a_post = float(r_post.tau_T.iloc[0, 0])
    a_pre = float(r_pre.coef.iloc[0, 0])
    a_up = float(r_up.coef.iloc[0, 0])

    w44 = w[w["rank"].between(257, 344)]
    lnmv = np.log(w44.mv.to_numpy(float))
    X2 = np.column_stack([np.ones(len(lnmv)), lnmv, lnmv**2])
    r2_cubic = 1.0 - np.sum((lnmv**3 - X2 @ np.linalg.lstsq(X2, lnmv**3, rcond=None)[0]) ** 2) / np.sum(
        (lnmv**3 - (lnmv**3).mean()) ** 2
    )
    return dict(
        A3_total=a_post,
        A3_pre_incumbent=a_pre,
        A3_pre_incumbent_share=a_pre / a_post,
        A3_fresh_500_to_300=a_up,
        lnMV_cubic_vif_bw44=float(1.0 / (1.0 - r2_cubic)),
        p0_h_masspoints_adjust=float(r_p0_adj.bws.iloc[0, 0]),
        p0_h_masspoints_off=float(r_p0_off.bws.iloc[0, 0]),
    )


def checks(u, pool, audit, t2, bw_counts, vol_df, foren):
    w = pool[pool.window]
    mid = w[w["rank"].between(257, 344)]
    ok_f = pool.free.gt(0) & ~pool.free_over_100_all
    em_ratio = w.passive / w.em_passive
    v0 = vol_df.iloc[0]
    return dict(
        **audit,
        current_n=len(pool),
        firms=int(w.code.nunique()),
        passive_max=float((100 * pool.passive / pool.listed_a).max()),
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
        free_backfilled_window=int(w.free_backfilled.sum()),
        free_missing_window=int(w.free.isna().sum()),
        wind_vs_em_mean_ratio=float(em_ratio.mean()),
        wind_vs_em_median_ratio=float(em_ratio.median()),
        wind_below_em_99pct=int((em_ratio < 0.99).sum()),
        wind_above_em_101pct=int((em_ratio > 1.01).sum()),
        paper_bin_mean=float(DOTS.paper_y.mean()),
        paper_jump=PAPER_JUMP,
        mean44=float((100 * mid.em_passive / mid.free).mean()),
        sd44=float((100 * mid.em_passive / mid.free).std()),
        min44=float((100 * mid.em_passive / mid.free).min()),
        max44=float((100 * mid.em_passive / mid.free).max()),
        n44=len(mid),
        table2_moments=t2,
        post_vol_bandwidth_counts=bw_counts,
        post_vol_moments=dict(
            n=int(v0.n_vol),
            mean=float(v0.vol_mean),
            sd=float(v0.vol_sd),
            min=float(v0.vol_min),
            max=float(v0.vol_max),
        ),
        forensic=foren,
        hold_missing_old=int(u[u.post.eq(0)].passive.isna().sum()),
        changed_codes=int(pool.code.ne(pool.review_code).sum()),
        discrepancy_over_1pct=int((w.wind_a / w.public_a - 1).abs().gt(0.01).sum()),
    )


def save(frame, name, directory=TABLES):
    directory.mkdir(parents=True, exist_ok=True)
    frame.to_csv(directory / (name + ".csv"), index=False, float_format="%.13g", encoding="utf-8-sig")


def run_analysis(u, audit):
    rows, fits, points, curves, extra = [], [], [], [], []
    release, t2 = {}, {}
    primary_pool, primary_win, primary_valid = sample(u, SPECS[0])
    require(len(primary_win) == len(primary_valid) == 3000, "主样本持仓或控制项不完整")
    require(primary_pool.pool_n.eq(800).all(), "本期名单不足 800 只")
    for spec in SPECS:
        pool, full, good = sample(u, spec)
        dots, line, fig = figure(good)
        results = [estimate(good, j, ARTICLE.loc[j, "h"], spec.boundary) for j in (1, 2, 3)]
        summary_row = summaries(spec, full, good, dots, fig, results, primary_valid)
        rows.append(summary_row)
        fits.extend(dict(case=spec.case, rule="published_h", **r) for r in results)
        if spec.case in HEADLINE:
            require(len(good) == 3000, f"{spec.case} 样本不足 3,000")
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
        if spec.case in ("last", "before"):
            lookup = pool.set_index(KEY)["rank"].rename("rank_" + spec.case)
            primary_pool = primary_pool.join(lookup, on=KEY, validate="1:1")
            save(
                full[KEY + ["rank", "post", "last", "before", "holding", "float_lag", "mv"]],
                spec.case + "_window",
                LOCAL,
            )
    primary_pool["pool_in_h3"] = primary_pool.x.abs().lt(ARTICLE.loc[3, "h"])
    bw_counts, vol_df = post_stability_audit(primary_pool)
    foren = forensic_diagnostics(primary_pool)
    save(primary_pool, "current_800", LOCAL)
    save(primary_pool[primary_pool.window], "main_3000", LOCAL)
    save(primary_pool[primary_pool.before.ne(primary_pool.post) & primary_pool.before.gt(0)], "switches", LOCAL)
    save(pd.DataFrame(rows), "cleaning")
    public_moments(release)
    save(pd.DataFrame(fits), "table1")
    save(pd.DataFrame(extra), "appendix9")
    save(placebo_scan(u), "placebo_cutoffs")
    save(transition_risk_set(primary_pool), "transition_rdd")
    save(vol_df, "post_stability_vol")
    save(
        pd.concat(points).merge(DOTS[["bin", "paper_x", "paper_y"]], on="bin", validate="m:1"), "figure1_points"
    )
    save(pd.concat(curves), "figure1_curves")
    save(period_checks(u, primary_pool), "periods")
    save(flow_counts(u, primary_pool), "flows")
    summary = checks(u, primary_pool, audit, t2, bw_counts, vol_df, foren)
    (TABLES / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    print(
        f"{len(rows)} 组方案，{len(fits) + len(extra)} 次估计，最大独立复核差 "
        f"{max(r['check_error'] for r in fits + extra):.2e}",
        flush=True,
    )
