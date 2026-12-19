"""Recalculate the two headline specifications without publishing individual records."""

import json

import numpy as np
import pandas as pd

from .inputs import REF, ROOT, require
from .model import controls, running

TABLES = ROOT / "output/tables"
CASES = {
    "base": "rank",
    "free": "rank",
    "broad_free": "rank",
    "em_listed": "rank",
    "em_free": "rank",
    "em_broad_free": "rank",
    "joint": "gap",
}


def basis(x, width):
    u = x / width
    t = (u >= 0).astype(float)
    return np.column_stack([np.ones(len(u)), t, u, u**2, u**3, t * u, t * u**2, t * u**3])


def public_moments(samples):
    """Each row of the public curve input pools the same rank across 15 periods.
    For adjusted estimates release only the aggregate weighted cross-products.
    """
    means, moments = [], {}
    article = pd.read_csv(REF / "table1.csv").set_index("col")
    for case, a in samples.items():
        group = a.groupby("rank", as_index=False).agg(
            n=("code", "size"), D=("treatment", "mean"), holding=("holding", "mean")
        )
        require(len(group) == 200, "名次应覆盖第 201 至 400 名")
        require(group.n.between(14, 15).all(), "单一名次样本数异常")
        means.append(group.assign(case=case))
        x = running(a, CASES[case])
        for j in (2, 3):
            h = article.loc[j, "h"]
            w = np.clip(1 - abs(x / h), 0, None)
            design = np.column_stack([basis(x, h), controls(a, j)])
            augmented = np.column_stack([design, a.treatment, a.holding])
            moments[f"{case}_{j}"] = design.T @ (w[:, None] * augmented)
    pd.concat(means).to_csv(TABLES / "rank_means.csv", index=False, float_format="%.16g")
    np.savez_compressed(TABLES / "controls.npz", **moments)


def recalculate(data, boundary, h, key, stored):
    x = 300 - data["rank"].to_numpy(float)
    if boundary == "gap":
        x += x >= 0
    if key.endswith("_1"):
        w = data.n.to_numpy() * np.clip(1 - abs(x / h), 0, None)
        design = basis(x, h)
        y = data[["D", "holding"]].to_numpy()
        b = np.linalg.lstsq(design * np.sqrt(w[:, None]), y * np.sqrt(w[:, None]), rcond=None)[0]
    else:
        gram = stored[key]
        size = 12 if key.endswith("_2") else 26
        require(gram.shape == (size, size + 2), "交叉乘积矩阵维度异常")
        b = np.linalg.solve(gram[:, :-2], gram[:, -2:])
    return b[1, 0], b[1, 1] / b[1, 0]


def plot_from_means(data):
    # Use a plain weighted polynomial in ascending powers, separate from the microdata fit.
    z = data["rank"].to_numpy() - 300
    n = data["n"].to_numpy(float)
    y = data["holding"].to_numpy(float)
    g = (data["rank"] - 201) // 10
    dots = np.array([(n[g == i] @ y[g == i]) / n[g == i].sum() for i in range(20)])
    values = []
    for mask, start, end in [(z <= 0, -99, 0), (z > 0, 0, 100)]:
        x = z[mask] / 100
        w = np.sqrt((1 - abs(x)) * data.n.to_numpy()[mask])
        fit = np.polyfit(x, data.holding.to_numpy()[mask], 3, w=w)
        values.extend(np.polyval(fit, np.linspace(start, end, 301) / 100))
    return dots, np.array(values)


def verify(tables=TABLES):
    rank = pd.read_csv(tables / "rank_means.csv")
    coeffs = pd.read_csv(tables / "table1.csv")
    pts = pd.read_csv(tables / "figure1_points.csv")
    lines = pd.read_csv(tables / "figure1_curves.csv")
    alternatives = pd.read_csv(tables / "cleaning.csv").set_index("case")
    application = pd.read_csv(tables / "appendix9.csv")
    reference = pd.read_csv(REF / "table1.csv").set_index("col")
    summary = json.loads((tables / "summary.json").read_text(encoding="utf-8"))
    require(set(coeffs.case) == set(alternatives.index), "方案清单与回归表不一致")
    n_head = len(CASES)
    require(len(coeffs) == 3 * len(alternatives) + 3 * n_head and len(application) == 3 * n_head, "估计未完成")
    require((coeffs.n_neg + coeffs.n_pos == coeffs.eff_n).all(), "带宽两侧样本数不一致")
    np.testing.assert_allclose(coeffs.A * coeffs.B, coeffs.RF, atol=1e-8, rtol=0)
    for tag in ("A", "B"):
        np.testing.assert_allclose(coeffs[tag] / coeffs[tag + "_se"], coeffs[tag + "_z"], atol=1e-9)
    errors = []
    with np.load(tables / "controls.npz", allow_pickle=False) as stored:
        for case, boundary in CASES.items():
            q = rank[rank.case.eq(case)].sort_values("rank")
            np.testing.assert_array_equal(q["rank"], np.arange(201, 401))
            require(q.n.between(14, 15).all(), "名次频数异常")
            dots, curve = plot_from_means(q)
            np.testing.assert_allclose(dots, pts[pts.case.eq(case)].holding, atol=1e-10, rtol=0)
            np.testing.assert_allclose(curve, lines[lines.case.eq(case)].holding, atol=1e-10, rtol=0)
            np.testing.assert_allclose(curve[300] - curve[301], alternatives.loc[case, "jump"], atol=1e-10)
            fits = coeffs[coeffs.case.eq(case) & coeffs.rule.eq("published_h")].set_index("col")
            for col in (1, 2, 3):
                h = reference.loc[col, "h"]
                require(fits.loc[col, "h"] == h, "原文带宽不一致")
                a, b = recalculate(q, boundary, h, f"{case}_{col}", stored)
                errors.extend([abs(a - fits.loc[col, "A"]), abs(b - fits.loc[col, "B"])])
            print(f"{case:14s} 图 1 左右差 {curve[300] - curve[301]:.4f}，表 1 第三列 A={a:.4f}，B={b:.4f}")
    require(max(errors) < 1e-8, f"汇总复算差异 {max(errors)}")
    require(summary["current_n"] == 12_000, "名单总数异常")
    print(f"汇总复算通过，{6 * n_head} 个系数的最大绝对差为 {max(errors):.2e}", flush=True)
