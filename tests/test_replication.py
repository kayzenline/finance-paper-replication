"""Offline tests, including data-independent checks of the rank and timing rules."""

import json
from itertools import product
from unittest import TestCase, skipUnless

import numpy as np
import pandas as pd
import pymupdf

from run import check_public_inputs
from src.analysis import LOCAL, SPECS, TABLES
from src.inputs import DATA, EVENTS, ST, read_ifind
from src.market import asof, review_dates
from src.model import figure, jump_bounds, rank_pool, running
from src.replay import verify
from src.report import PDF


class Rules(TestCase):
    def test_review_periods(self):
        self.assertEqual(
            tuple(map(str, [d.date() for d in review_dates("2013-12-31")])),
            ("2012-11-01", "2013-10-30", "2013-10-31", "2013-11-30"),
        )
        self.assertEqual(
            tuple(map(str, [d.date() for d in review_dates("2020-06-30")])),
            ("2019-05-01", "2020-04-30", "2020-04-30", "2020-05-31"),
        )
        self.assertTrue(2 in ST and 3 in ST and 4 not in ST and 13 not in ST)

    def test_asof_no_future_observation(self):
        days = pd.date_range("2013-11-01", periods=5)
        obs = pd.DataFrame({"value": [10.0, 15.0]}, index=days[[1, 4]])
        np.testing.assert_allclose(asof(obs, days).value, [np.nan, 10, 10, 10, 15])

    def test_actual_identity_not_mechanical_rank(self):
        k = np.arange(1, 801)
        code = [f"{v:06d}" for v in k]
        idx = np.where((k <= 299) | (k == 301), 300, 500)
        u = pd.DataFrame(
            {
                "period": "2013-12-31",
                "code": code,
                "review_code": code,
                "post": idx,
                "mv_base": 801 - k,
                "csi300": (idx == 300).astype(int),
                "st_cutoff": k == 300,
            }
        )
        u.loc[u.index[300], "mv_base"] = u.loc[u.index[299], "mv_base"]
        a = rank_pool(u.sample(frac=1, random_state=7))
        q = a[a["rank"].isin([300, 301])]
        self.assertEqual(a.window.sum(), 200)
        self.assertEqual(list(q.code), ["000300", "000301"])
        self.assertEqual(list(q["T"]), [1, 0])
        self.assertEqual(list(q.csi300), [0, 1])
        self.assertEqual(list(running(q, "rank")), [0, -1])
        self.assertEqual(list(running(q, "gap")), [1, -1])
        b = rank_pool(u, screen="st_cutoff")
        self.assertEqual(b.loc[b["rank"] == 300, "code"].item(), "000301")

    def test_jump_bounds_against_exhaustive_corners(self):
        r = np.arange(201, 401)
        a = pd.DataFrame({"rank": r, "x": 300 - r, "holding": (r / 100) ** 2})
        a.loc[[4, 108, 181], "holding"] = np.nan
        lo, hi = jump_bounds(a)
        corners = []
        for vals in product([0, 100], repeat=3):
            g = a.copy()
            g.loc[[4, 108, 181], "holding"] = vals
            corners.append(figure(g)[2]["jump"])
        np.testing.assert_allclose([lo, hi], [min(corners), max(corners)], atol=1e-10)


class ReleasedResults(TestCase):
    def test_public_estimates(self):
        check_public_inputs()
        verify()
        specs = pd.read_csv(TABLES / "cleaning.csv").set_index("case")
        self.assertEqual(set(specs.index), {s.case for s in SPECS})
        self.assertEqual(specs.loc["base", "n"], 3000)
        self.assertEqual(specs.loc["base", "eff_n"], 1335)
        self.assertEqual(specs.loc["joint", "eff_n"], 1320)
        self.assertEqual(specs.loc["tails", "new_in_window"], 2)
        for k in ("last", "before", "last_joint", "before_joint"):
            self.assertLess(specs.loc[k, "jump_max"], 0)
        for k in ("base", "joint"):
            self.assertGreater(specs.loc[k, "jump"], 0)
        self.assertEqual(specs.loc["st_cutoff", "new_in_window"], 0)
        self.assertEqual(specs.loc["base", "B3"], specs.loc["st_cutoff", "B3"])
        self.assertLess(specs.loc["broad_free", "B3_p"], 0.05)
        self.assertLess(specs.loc["em_free", "B3_p"], 0.05)
        self.assertEqual(specs.loc["free", "n44"], 1320)
        self.assertEqual(specs.loc["em_free", "n44"], 1320)
        # Verify placebo & risk-set diagnostic tables exist and have expected structure
        pl = pd.read_csv(TABLES / "placebo_cutoffs.csv")
        self.assertTrue({"base", "joint", "last_joint", "before_joint"} <= set(pl.case))
        tr = pd.read_csv(TABLES / "transition_rdd.csv")
        self.assertTrue({"before_eq_500", "last_eq_500", "before_ne_300"} <= set(tr.risk_set))
        ab = pd.read_csv(TABLES / "all_ashare_buffer.csv")
        self.assertTrue({"buffer_prob", "rd_check", "uncond_prob"} <= set(ab.section))

    def test_membership_and_coverage(self):
        p = pd.read_csv(TABLES / "periods.csv")
        self.assertEqual(p.period.tolist(), list(EVENTS.values()))
        for col, count in {
            "n300": 300,
            "n500": 500,
            "window_n": 200,
            "window_300": 100,
            "st_cutoff": 0,
            "no_passive": 0,
        }.items():
            self.assertTrue(p[col].eq(count).all())
        total = p.select_dtypes("number").sum()
        self.assertEqual((total.before_up, total.before_down, total.before_external_in), (115, 219, 233))
        self.assertEqual((p.last_up.iloc[1:].sum(), p.last_down.iloc[1:].sum()), (107, 210))
        self.assertEqual((total.last_up, total.last_down), (116, 219))
        self.assertEqual((total.fallback, total.window_fallback), (740, 175))
        self.assertEqual((total.st_effective, total.st_report_raw, total.st_report), (1, 3, 4))
        self.assertEqual(total.window_st_report, 2)
        f = pd.read_csv(TABLES / "flows.csv")
        for stage in ("last", "before"):
            flows = f[f.scope.eq("all") & f.timing.eq(stage)]
            for idx in (300, 500):
                self.assertEqual(flows[flows.origin.eq(idx)].n.sum(), idx * 15)
                self.assertEqual(flows[flows.post.eq(idx)].n.sum(), idx * 15)

    def test_limits(self):
        summary = json.loads((TABLES / "summary.json").read_text(encoding="utf-8"))
        self.assertLess(summary["passive_max"], summary["broad_max"])
        self.assertLess(summary["broad_max"], 22.3128)
        self.assertGreater(summary["free_max_valid_all"], 22.3128)
        self.assertEqual(summary["enhanced"]["feeder"], 735)
        self.assertEqual(summary["enhanced"]["feeder_funds"], ["003876.OF"])
        self.assertEqual(summary["wind_free_gt_listed_a"], 1)
        self.assertEqual(summary["free_over_100_all"], 1)
        self.assertEqual(summary["free_missing_window"], 2)
        self.assertLess(summary["wind_vs_em_mean_ratio"], 0.8)
        self.assertLess(summary["balanced_upper"], summary["paper_bin_mean"])
        self.assertEqual(summary["changed_codes"], 1)

    def test_pdf(self):
        with pymupdf.open(PDF) as doc:
            self.assertEqual(len(doc), 3)
            for page, words in zip(doc, [["1.1825", "2.0006"], ["115", "219"], ["12.0304", "22.3128"]]):
                for word in words:
                    self.assertIn(word, page.get_text())
                self.assertNotIn("\ufffd", page.get_text())
                for block in page.get_text("blocks"):
                    self.assertTrue(page.rect.contains(pymupdf.Rect(block[:4])))


class PrivateData(TestCase):
    @skipUnless((DATA / "指数身份.zip").exists(), "可选的本地 iFinD 名单")
    def test_ifind(self):
        post, effective, _ = read_ifind(DATA / "指数身份.zip")
        self.assertEqual((len(post), len(effective)), (12000, 15))
        self.assertEqual(post.groupby("period").symbol.nunique().min(), 800)
        self.assertEqual(effective["2015-12-31"], pd.Timestamp("2015-12-14"))

    @skipUnless((LOCAL / "current_800.csv").exists(), "可选的本地逐股表")
    def test_holdings(self):
        p = pd.read_csv(LOCAL / "current_800.csv", dtype={"code": str, "review_code": str})
        self.assertEqual((len(p), p.passive.isna().sum()), (12000, 0))
        np.testing.assert_allclose(p.holding, 100 * p.passive / p.wind_a.fillna(p.public_a))
        self.assertEqual(
            p.loc[p.code.ne(p.review_code), ["review_code", "code"]].values.tolist(), [["000024", "001979"]]
        )
        self.assertEqual((p.window.sum(), (p.window & p.before.eq(500) & p.post.eq(300)).sum()), (3000, 92))
