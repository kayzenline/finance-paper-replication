"""Offline and optional raw-archive tests for the cleaned Figure 1 & Table 1 replication."""

import json
from unittest import TestCase, skipUnless

import numpy as np
import pandas as pd
import pymupdf

from src.analysis import LOCAL, SPECS
from src.inputs import DATA, EVENTS, read_ifind
from src.replay import CASES, TABLES, verify
from src.report import PDF

PRUNED_HIGH_BIAS = {
    "joint",
    "last_joint",
    "before_joint",
    "joint_free",
    "em_joint_free",
    "joint_rank",
    "gap",
    "mid",
    "cs_total",
    "cs_weekday",
    "cs_trade",
    "cs_carried",
    "cs_float",
    "raw_only",
    "complete",
    "trade",
    "live",
    "weekday",
    "mixed",
    "new",
    "up",
    "last_up",
}


class PublicResults(TestCase):
    def test_public_replay(self):
        verify()

    def test_pruned_and_headline_specifications(self):
        defined = {s.case for s in SPECS}
        self.assertTrue(defined.isdisjoint(PRUNED_HIGH_BIAS))
        specs = pd.read_csv(TABLES / "cleaning.csv").set_index("case")
        self.assertTrue(set(specs.index).isdisjoint(PRUNED_HIGH_BIAS))
        # All 6 headline schemes must preserve exact N = 3,000 and N44 = 1,320
        for case in CASES:
            self.assertEqual(specs.loc[case, "n"], 3000)
            self.assertEqual(specs.loc[case, "n44"], 1320)
            self.assertGreater(specs.loc[case, "jump"], 0)
        # All free-float deduplicated schemes support positive 5% significance on Table 1 Col (3)
        for case in ("em_free", "broad_free", "em_broad_free", "free"):
            self.assertLess(specs.loc[case, "B3_p"], 0.05)
        self.assertLess(specs.loc["broad_free", "bin_mae"], 0.13)
        for old in ("last", "before"):
            self.assertLess(specs.loc[old, "jump_max"], 0)
        self.assertEqual(specs.loc["st_cutoff", "new_in_window"], 0)
        self.assertAlmostEqual(specs.loc["em_free", "B3"], specs.loc["tails", "B3"], places=10)

    def test_diagnostics_and_defects(self):
        pl = pd.read_csv(TABLES / "placebo_cutoffs.csv")
        self.assertEqual(set(pl.case), {"em_free", "broad_free", "em_listed"})
        tr = pd.read_csv(TABLES / "transition_rdd.csv")
        r250 = tr.query("risk_set == 'before_eq_500' and cutoff == 250 and h == 30").iloc[0]
        self.assertGreater(r250.A, 0.25)
        self.assertLess(r250.A_p, 0.01)
        ab = pd.read_csv(TABLES / "all_ashare_buffer.csv")
        self.assertTrue({"buffer_prob", "rd_check", "uncond_prob"} <= set(ab.section))
        vol = pd.read_csv(TABLES / "post_stability_vol.csv").set_index("case")
        self.assertTrue((vol.n_vol == 1272).all())
        self.assertTrue((vol.col1_no_ctrl_2SLS < 0).all())
        self.assertTrue((vol.col2_ctrl_2SLS < 0).all())

    def test_membership_and_forensic_summary(self):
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
        self.assertEqual((total.fallback, total.window_fallback), (740, 175))
        self.assertEqual(total.window_free_backfilled, 2)

        summary = json.loads((TABLES / "summary.json").read_text(encoding="utf-8"))
        self.assertEqual(summary["free_missing_window"], 0)
        self.assertEqual(summary["free_backfilled_window"], 2)
        self.assertEqual(summary["enhanced"]["feeder"], 735)
        bw = summary["post_vol_bandwidth_counts"]
        self.assertEqual((bw["bw25"], bw["bw44"], bw["bw100"]), (726, 1272, 2882))
        self.assertGreater(summary["forensic"]["A3_pre_incumbent_share"], 0.88)
        self.assertGreater(summary["forensic"]["lnMV_cubic_vif_bw44"], 1e8)
        self.assertLess(summary["forensic"]["p0_h_masspoints_off"], 10.0)

    def test_four_page_pdf_integrity(self):
        with pymupdf.open(PDF) as doc:
            self.assertEqual(len(doc), 4)
            expected_tokens = [
                ["2.5804", "1.9610", "4.9596"],
                ["五步数据清洗", "直接剔除的五类高偏差方法"],
                ["1,272", "22.3128%", "masspoints"],
                ["90.8%", "四大核心缺陷", "-0.00195"],
            ]
            for page, words in zip(doc, expected_tokens):
                txt = page.get_text()
                for word in words:
                    self.assertIn(word, txt)
                self.assertNotIn("\ufffd", txt)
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
        self.assertEqual((len(p), p.passive.isna().sum(), p.free.isna().sum()), (12000, 0, 0))
        self.assertEqual(
            p.loc[p.code.ne(p.review_code), ["review_code", "code"]].values.tolist(), [["000024", "001979"]]
        )
        self.assertEqual((p.window.sum(), (p.window & p.before.eq(500) & p.post.eq(300)).sum()), (3000, 92))
