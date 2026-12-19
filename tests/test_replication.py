"""Offline tests for the archived input and the full reproduction. Standard library only."""
import contextlib
import csv
import gzip
import io
import json
import math
import sys
import unittest
from collections import Counter
from itertools import product
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import verify
from run import verify_sources

OUT = ROOT / "output"
D = OUT / "diagnostics"


def read_diag(name):
    opener = gzip.open if name.endswith(".gz") else open
    with opener(D / name, "rt", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


class Reproduction(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows, cls.periods = verify.observations()
        cls.estimates = verify.read("table1.csv")

    def test_sources(self):
        self.assertEqual(len((ROOT / "data/SHA256SUMS").read_text().splitlines()), 19)
        verify_sources()
        d = read_diag("data_coverage.csv")
        self.assertEqual(len(d), 15)
        self.assertTrue(all(int(r["csi300"]) == 300 and int(r["csi500"]) == 500 for r in d))
        self.assertTrue(all(int(r["n_passive"]) == 800 for r in d))
        self.assertEqual(sum(int(r["n_rows"]) for r in d), 1700632)
        self.assertEqual(sum(int(r["coverage_159919"]) for r in d), 4500)
        self.assertEqual(sum(int(r["coverage_510500"]) for r in d), 7498)

    def test_assignment(self):
        self.assertEqual(len({r["symbol"] for r in self.rows}), 730)
        self.assertEqual(Counter((r["T"], r["D"]) for r in self.rows),
                         {(0, 0):1256, (0, 1):244, (1, 0):244, (1, 1):1256})
        self.assertEqual(sum(int(r["post44"]) for r in self.rows), 1320)
        self.assertTrue(all(int(r["post44"]) == (257 <= int(r["rank"]) <= 344) for r in self.rows))
        self.assertTrue(all(r["lag_trade_date"] < r["period"][:7] + "-01" for r in self.rows))

    def test_figure_from_shares(self):
        with contextlib.redirect_stdout(io.StringIO()):
            verify.figure(self.rows)
        pts = verify.read("figure1_points.csv")
        err = [abs(float(p["base"]) - float(p["paper_y"])) for p in pts]
        summary = json.loads((OUT / "tables/summary.json").read_text())
        self.assertAlmostEqual(sum(err) / 20, summary["bin_mae"], places=9)
        self.assertAlmostEqual(summary["left"]-summary["right"], summary["jump"], places=10)
        self.assertAlmostEqual(summary["jump"], .231995313887, places=8)

    def test_tradable_denominator(self):
        self.assertEqual(sum(float(r["tradable"]) < float(r["total"]) for r in self.rows), 2309)
        for r in self.rows:
            traded = float(r["tradable"])
            self.assertTrue(0 < traded <= float(r["ashares"]) <= float(r["total"]))
            self.assertLessEqual(r["share_event_date"], r["period"])
            self.assertAlmostEqual(100 * float(r["unique_passive"]) / traded, float(r["holding"]), places=8)
        self.assertEqual({(r["num"],r["den"]) for r in self.estimates}, {("unique_passive","tradable")})
        fixed = {r["col"]: round(float(r["B"]),4) for r in self.estimates if r["rule"]=="fixed"}
        self.assertEqual(fixed, {"1":1.5019, "2":1.3975, "3":1.4831})

    def test_paired_denominators(self):
        with contextlib.redirect_stdout(io.StringIO()):
            verify.check_paired(self.rows, self.periods, self.estimates)
        pairs = read_diag("denominator_paired.csv")
        self.assertEqual(len(pairs), 9)
        for col in ("1","2","3"):
            full, first, second = (next(r for r in pairs if (r["col"],r["baseline"],r["alternative"]) ==
                                         (col,old,new)) for old,new in
                                   (("total","tradable"),("total","ashares"),("ashares","tradable")))
            self.assertAlmostEqual(float(full["delta_B"]), float(first["delta_B"])+float(second["delta_B"]), places=9)
            self.assertLess(float(full["delta_lo"]), 0)
            self.assertGreater(float(full["delta_hi"]), 0)
        main = next(r for r in pairs if r["col"]=="3" and r["baseline"]=="total" and r["alternative"]=="tradable")
        self.assertAlmostEqual(float(main["B_before"]), .9855, places=4)
        self.assertAlmostEqual(float(main["delta_B"]), .4975, places=4)
        self.assertAlmostEqual(float(main["delta_p"]), .1646, places=4)

    def test_reject_total_as_main(self):
        rows = verify.read("sample_3000.csv")
        example = next(r for r in rows if float(r["holding"])-float(r["holding_total"]) > .1)
        example["holding"] = example["holding_total"]
        with patch.object(verify, "read", return_value=rows), self.assertRaisesRegex(ValueError, "持股比例"):
            verify.observations()

    def test_tradable_source_crosscheck(self):
        audit = read_diag("tradable_source.csv")
        self.assertEqual(len(audit), len(self.rows))
        self.assertEqual(sum(r["over_1pct"]=="True" for r in audit), 194)
        self.assertEqual(sum(r["over_issued_1bp"]=="True" for r in audit), 1)
        alt = []
        for obs, r in zip(self.rows, audit):
            for name in ("period","symbol","rank","share_event_date","tradable","unique_passive"):
                self.assertEqual(r[name], obs[name])
            implied = float(r["ts_float"])
            self.assertGreater(implied, 0)
            gap = 100*(implied/float(obs["tradable"])-1)
            self.assertAlmostEqual(gap, float(r["gap_pct"]), places=8)
            self.assertEqual(abs(gap)>1, r["over_1pct"]=="True")
            self.assertEqual(implied>float(obs["ashares"])*1.0001, r["over_issued_1bp"]=="True")
            y = 100*float(obs["unique_passive"])/implied
            self.assertAlmostEqual(y, float(r["holding_implied"]), places=8)
            alt.append(dict(obs,Y=y))
        fits = [r for r in read_diag("reported_field_check.csv") if r["field"]=="holding_implied"]
        self.assertEqual([r["col"] for r in fits], ["1","2","3"])
        for fit in fits:
            self.assertEqual(fit["den"],"ts_float")
            with contextlib.redirect_stdout(io.StringIO()):
                verify.table(alt, self.periods, fit, verbose=False)
        self.assertAlmostEqual(float(fits[-1]["B"]), 1.4874, places=4)

    def test_table_from_shares(self):
        self.assertEqual({(r["rule"], r["col"]) for r in self.estimates},
                         set(product(["fixed", "mserd"], ["1", "2", "3"])))
        fixed = sorted((r for r in self.estimates if r["rule"] == "fixed"), key=lambda r:r["col"])
        self.assertEqual([int(r["eff_n"]) for r in fixed], [1215, 1485, 1335])
        for row in self.estimates:
            with self.subTest(rule=row["rule"], col=row["col"]), contextlib.redirect_stdout(io.StringIO()):
                verify.table(self.rows, self.periods, row)
                self.assertAlmostEqual(float(row["A"])*float(row["B"]), float(row["RF"]), places=9)
        for j, row in enumerate(fixed, 1):
            for obs in self.rows:
                w = max(0., 1.-abs(obs["x"])/float(row["h"]))
                self.assertAlmostEqual(w, float(obs[f"tri{j}"]), places=10)
                if w == 0:
                    self.assertEqual(float(obs[f"weight{j}"]), 0.)
        for row in read_diag("direct_2sls.csv"):
            for tag in ("A", "RF", "B"):
                self.assertLess(float(row[tag + "_abs_diff"]), 1e-8)

    def test_reject_perturbed_coefficient(self):
        row = dict(self.estimates[0])
        row["B"] = str(float(row["B"]) + .1)
        with self.assertRaises(ValueError):
            verify.table(self.rows, self.periods, row)

    def test_grid_and_diagnostics(self):
        rows = read_diag("specification_grid.csv.gz")
        self.assertEqual(len(rows), 18240)
        self.assertTrue(all((r["diagnostic"]=="True") == r["num"].startswith("codes_") for r in rows))
        self.assertEqual(len(read_diag("denominator_check.csv")), 252)
        loo = read_diag("omit_one_period.csv")
        self.assertEqual({r["omitted"] for r in loo}, set(self.periods))
        self.assertTrue(all(float(r["B"]) > 0 for r in loo))
        self.assertEqual(sum(float(r["B_p"]) < .05 for r in loo), 2)
        dup = read_diag("shared_position.csv")
        self.assertEqual({r["fund"] for r in dup}, {"160806","150098"})
        self.assertEqual(len({(r["period"],r["code"],r["portfolio"],r["held"]) for r in dup}), 1)

    def test_offline_comparison(self):
        page = (OUT / "图1与表1_参数对照.html").read_text(encoding="utf-8")
        data = json.loads(page.split('id="trial-data">',1)[1].split('</script>',1)[0])
        dims = [list(dict(items)) for items in data["choices"].values()]
        self.assertEqual([len(x) for x in dims], [8,2,4,3,2])
        default = "|".join(d[0] for d in dims)
        self.assertEqual(default,"mvA30_carry|unique_passive|tradable|rank|fixed")
        self.assertAlmostEqual(data["windows"][default][2]["B"], 1.4831, places=4)
        self.assertEqual(set(data["windows"]), {"|".join(key) for key in product(*dims)})
        self.assertEqual(set(data["graphs"]), {"|".join(key) for key in product(*dims[:3])})
        results = read_diag("explorer_regressions.csv.gz")
        self.assertEqual(len(results), 1152)
        self.assertNotIn("codes_all", page)
        for key, graph in data["graphs"].items():
            self.assertEqual(sum(graph["counts"]), graph["n"])
            self.assertEqual(len(graph["y"]), 20)
            self.assertTrue(all(n>0 for n in graph["counts"]))
            self.assertAlmostEqual(graph["knots"][0][-1]-graph["knots"][1][0], graph["jump"], places=8)
        for r in results:
            key = "|".join(r[k] for k in data["choices"])
            entry = data["windows"][key][int(r["col"])-1]
            for name, value in entry.items():
                self.assertTrue(math.isfinite(value))
                self.assertAlmostEqual(value, float(r[name]), places=7)
        models = read_diag("explorer_comparison.csv")
        self.assertEqual(len(models),384)
        base = [r for r in models if r["num"]=="unique_passive" and r["den"]=="tradable"]
        self.assertEqual(len(base),48)
        self.assertAlmostEqual(min(float(r["B3_p"]) for r in base),.0508, places=4)
        best = min(models,key=lambda r:float(r["six_mape"]))
        self.assertEqual(int(best["n"]),2940)
        self.assertAlmostEqual(float(best["B3"]),4.9632,places=4)

    def test_outputs(self):
        for name in ["figure1", "figure1_comparison", "figure1_denominators", "table1"]:
            self.assertTrue((OUT / "figures" / (name+".png")).read_bytes().startswith(b"\x89PNG"))
            self.assertIn("<svg", (OUT / "figures" / (name+".svg")).read_text(encoding="utf-8")[:1200])
        self.assertTrue((OUT / "pdf/图1与表1_复现报告.pdf").read_bytes().startswith(b"%PDF"))
        self.assertIn("1.4831", (OUT / "tables/table1.tex").read_text(encoding="utf-8"))

    @unittest.skipUnless((D / "table1_R.csv").is_file(), "R exports not included in this run")
    def test_r(self):
        with contextlib.redirect_stdout(io.StringIO()):
            verify.check_r_exports()


if __name__ == "__main__":
    unittest.main()
