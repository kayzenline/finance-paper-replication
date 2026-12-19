"""Fuzzy regression discontinuity and the separate, descriptive Figure 1 fit."""

from contextlib import redirect_stdout
from io import StringIO

import numpy as np
import pandas as pd
from rdrobust import rdrobust
from scipy.stats import norm

from .inputs import KEY, require


def rank_pool(u, stage="post", metric="mv_base", screen=None, tails=False):
    if stage == "mixed":
        member = u.post.eq(300) | u["last"].eq(500)
    else:
        member = u[stage].gt(0)
    if screen:
        member = member & ~u[screen]
    a = u.loc[member].copy()
    require(a[metric].gt(0).all(), f"排名前市值不完整 {stage} {metric}")
    a = a.sort_values(["period", metric, "review_code"], ascending=[True, False, True])
    a["mv"] = a[metric]
    a["pool_n"] = a.groupby("period").code.transform("size")
    a["rank"] = a.groupby("period").cumcount() + 1
    if tails:
        # Select within-index tails, then sort their union by the SAME metric.
        within = a.groupby(["period", "post"]).cumcount() + 1
        keep = (a.post.eq(300) & within.gt(200)) | (a.post.eq(500) & within.le(100))
        a = a[keep].copy()
        a["rank"] = a.groupby("period").cumcount() + 201
    a["x"] = 300 - a["rank"]
    a["T"] = a.x.ge(0).astype(int)
    a["window"] = a["rank"].between(201, 400)
    require(not a.duplicated(KEY).any(), "重复证券")
    require(a.window.sum() == 200 * u.period.nunique(), "取样窗口不完整")
    return a.reset_index(drop=True)


def running(a, boundary):
    x = a.x.to_numpy(float)
    if boundary == "rank":
        return x
    if boundary == "gap":  # ranks 300 and 301 at +1 and -1
        return x + (x >= 0)
    if boundary == "mid":
        return x + 0.5
    raise ValueError(boundary)


def controls(a, col):
    if col == 1:
        return None
    v, f = np.log(a[["mv", "float_lag"]].to_numpy(float)).T
    # Standardization preserves the span of the cubic terms and intercept.
    v = (v - v.mean()) / v.std()
    z = np.column_stack([v, v**2, v**3, (f - f.mean()) / f.std()])
    if col == 3:
        z = np.column_stack([z, pd.get_dummies(a.period, drop_first=True, dtype=float)])
    return z


def wald(x, d, y, z, h, p):
    """Two independent WLS jumps. Their ratio checks the fuzzy RD point estimate."""
    q = x / h
    t = (q >= 0).astype(float)
    keep = np.abs(q) < 1
    poly = [q**j for j in range(1, p + 1)]
    design = np.column_stack([np.ones(len(q)), t, *poly, *[t * v for v in poly]])
    if z is not None:
        design = np.column_stack([design, z])
    root = np.sqrt(1 - np.abs(q[keep]))[:, None]
    b, _, rank, _ = np.linalg.lstsq(design[keep] * root, np.column_stack([d, y])[keep] * root, rcond=None)
    require(rank == design.shape[1], "局部设计矩阵秩不足")
    return b[1, 0], b[1, 1]


def estimate(a, col, h=None, boundary="rank", p=3):
    x = running(a, boundary)
    z = controls(a, col)
    y = a.holding.to_numpy(float)
    d = a.treatment.to_numpy(float)
    require(np.isfinite(y).all() and (z is None or np.isfinite(z).all()), "估计中存在缺失")
    with redirect_stdout(StringIO()):
        r = rdrobust(
            y,
            x,
            fuzzy=d,
            p=p,
            q=p + 1,
            h=h,
            covs=z,
            kernel="tri",
            vce="cr1",
            cluster=pd.factorize(a.code)[0],
            bwselect="mserd",
            all=True,
            masspoints="adjust",
        )
    width = float(r.bws.iloc[0, 0])
    positive = abs(x) < width
    require(sum(r.N) == len(a) and sum(r.N_h) == positive.sum(), "带宽观测数不一致")
    result = {
        "col": col,
        "p": p,
        "h": width,
        "n": len(a),
        "eff_n": int(positive.sum()),
        "n_neg": int(r.N_h[0]),
        "n_pos": int(r.N_h[1]),
        "firms": a.loc[positive, "code"].nunique(),
    }
    for tag, vals, ses in [("A", r.tau_T, r.se_T), ("B", r.coef, r.se)]:
        value, se = float(vals.iloc[0, 0]), float(ses.iloc[0, 0])
        result.update(
            {
                tag: value,
                tag + "_se": se,
                tag + "_z": value / se,
                tag + "_p": float(2 * norm.sf(abs(value / se))),
                tag + "_lo": value - norm.ppf(0.975) * se,
                tag + "_hi": value + norm.ppf(0.975) * se,
            }
        )
    first, reduced = wald(x, d, y, z, width, p)
    result["RF"] = reduced
    error = max(abs(first - result["A"]), abs(reduced / first - result["B"]))
    require(error < 1e-8, f"rdrobust 与独立 WLS 复核差 {error}")
    result["check_error"] = error
    return result


def figure(a):
    """Mirror the horizontal axis for display. Rank 300 belongs to the high-MV side."""
    x, y = -a.x.to_numpy(float), a.holding.to_numpy(float)
    groups = (a["rank"].to_numpy() - 201) // 10
    points, curves, intercepts = [], [], {}
    for side, use, start, end in [("left", x <= 0, -99, 0), ("right", x > 0, 0, 100)]:
        t = x[use] / 100
        weights = np.sqrt(np.clip(1 - np.abs(t), 0, 1))
        fit = np.polynomial.Polynomial.fit(t, y[use], 3, w=weights)
        grid = np.linspace(start, end, 301)
        intercepts[side] = fit(0.0)
        curves.extend((side, k, v) for k, v in zip(grid, fit(grid / 100)))
    for i in range(20):
        sel = groups == i
        require(sel.sum() > 0, "图 1 存在空组")
        points.append((i + 1, 201 + i * 10, 210 + i * 10, int(sel.sum()), x[sel].mean(), y[sel].mean()))
    dots = pd.DataFrame(points, columns=["bin", "rank_min", "rank_max", "n", "x", "holding"])
    line = pd.DataFrame(curves, columns=["side", "x", "holding"])
    intercepts["jump"] = intercepts["left"] - intercepts["right"]
    return dots, line, intercepts


def jump_bounds(window):
    """Sharp Figure 1 bounds for unknown holdings in [0,100] at fixed ranks.

    With a fixed design the intercept is linear in holdings. Only positive
    (negative) missing-row influence can raise (lower) the left-minus-right jump.
    Nothing here imputes missing holdings in an estimated model.
    """
    x = window.x.to_numpy(float) / 100
    y = window.holding.to_numpy(float)
    influence = np.zeros(len(x))
    for select, sign in [(x >= 0, 1), (x < 0, -1)]:
        z = x[select]
        root = np.sqrt(1 - np.abs(z))
        poly = np.column_stack([np.ones(len(z)), z, z**2, z**3])
        influence[select] = sign * np.linalg.pinv(poly * root[:, None])[0] * root
    missing = np.isnan(y)
    known = influence[~missing] @ y[~missing]
    return (
        known + 100 * influence[missing].clip(max=0).sum(),
        known + 100 * influence[missing].clip(min=0).sum(),
    )
