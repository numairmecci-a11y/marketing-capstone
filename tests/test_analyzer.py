"""Tests for the core Campaign Performance Analyzer.

Uses only the standard library's unittest (plus pandas), so it runs with the
course's approved modules:

    python -m unittest discover -s tests -v
"""

import contextlib
import io
import math
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from campaign_analyzer.cli import analyze, main
from campaign_analyzer.diagnostics import Benchmarks, diagnose
from campaign_analyzer.insights import Finding, Thresholds, classify, reallocate_budget
from campaign_analyzer.loader import DataValidationError, load_csv, validate
from campaign_analyzer.metrics import add_metrics, overall_totals, safe_divide, summarize_by
from campaign_analyzer.storage import load_runs, save_run

SAMPLE = Path(__file__).resolve().parent.parent / "data" / "sample_campaigns.csv"
COLS = ["campaign", "channel", "spend", "impressions", "clicks", "conversions", "revenue"]


def make_df(rows):
    return pd.DataFrame(rows, columns=COLS)


def row(spend, conversions, revenue, clicks=100, impressions=5000, name="X"):
    return add_metrics(make_df([[name, "Search", spend, impressions, clicks, conversions, revenue]])).iloc[0]


def run_cli(args):
    """Run the command-line tool and capture (exit_code, stdout, stderr)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(args)
    return code, out.getvalue(), err.getvalue()


class TestMetrics(unittest.TestCase):
    def test_metrics_hand_calculated(self):
        r = add_metrics(make_df([["A", "Search", 200, 10000, 400, 20, 800]])).iloc[0]
        self.assertAlmostEqual(r["ctr"], 0.04)        # 400 / 10000
        self.assertAlmostEqual(r["cpc"], 0.50)        # 200 / 400
        self.assertAlmostEqual(r["conv_rate"], 0.05)  # 20 / 400
        self.assertAlmostEqual(r["cpa"], 10.0)        # 200 / 20
        self.assertAlmostEqual(r["roas"], 4.0)        # 800 / 200
        self.assertAlmostEqual(r["profit"], 600)
        self.assertAlmostEqual(r["roi"], 3.0)         # 600 / 200

    def test_cpm(self):
        r = add_metrics(make_df([["A", "S", 50, 10000, 100, 5, 200]])).iloc[0]
        self.assertAlmostEqual(r["cpm"], 5.0)  # $50 / 10,000 impressions * 1000

    def test_divide_by_zero_gives_nan_not_crash(self):
        r = add_metrics(make_df([["A", "Search", 50, 0, 0, 0, 0]])).iloc[0]
        for col in ("ctr", "cpc", "cpa"):
            self.assertTrue(math.isnan(r[col]), col)
        self.assertTrue(math.isnan(safe_divide(5, 0)))
        self.assertEqual(safe_divide(6, 3), 2.0)

    def test_summary_recomputes_ratios_from_totals(self):
        # Averaging the two ROAS values (10x and 1x) would give 5.5x; the true total is 1.09x.
        df = add_metrics(make_df([
            ["Small", "Search", 10, 1000, 10, 1, 100],
            ["Big", "Search", 1000, 100000, 1000, 50, 1000],
        ]))
        self.assertAlmostEqual(summarize_by(df, "channel").iloc[0]["roas"], 1100 / 1010)
        self.assertAlmostEqual(overall_totals(df)["roas"], 1100 / 1010)


class TestLoader(unittest.TestCase):
    def test_cleans_currency_and_header_formatting(self):
        raw = pd.DataFrame({
            "Campaign": ["A"], "Channel": ["google ads"], "Spend": ["$1,200.50"],
            "Impressions": ["10,000"], "Clicks": ["300"], "Conversions": ["12"], "Revenue": ["$3,000"],
        })
        df, warnings = validate(raw)
        self.assertAlmostEqual(df.loc[0, "spend"], 1200.50)
        self.assertEqual(df.loc[0, "impressions"], 10000)
        self.assertEqual(df.loc[0, "channel"], "Google Ads")
        self.assertEqual(warnings, [])

    def test_keeps_brand_capitalization(self):
        df, _ = validate(make_df([["A", "TikTok", 1, 1, 1, 1, 1]]))
        self.assertEqual(df.loc[0, "channel"], "TikTok")

    def test_missing_column_raises_clear_error(self):
        with self.assertRaisesRegex(DataValidationError, "revenue"):
            validate(make_df([["A", "x", 1, 1, 1, 1, 1]]).drop(columns=["revenue"]))

    def test_negative_and_bad_values_reported(self):
        df, warnings = validate(make_df([
            ["Good", "Search", 100, 1000, 10, 1, 50],
            ["Neg", "Search", -5, 1000, 10, 1, 50],
            ["Text", "Search", "abc", 1000, 10, 1, 50],
        ]))
        self.assertNotIn("Neg", set(df["campaign"]))
        self.assertTrue(any("negative" in w for w in warnings))
        self.assertTrue(any("non-numeric" in w for w in warnings))

    def test_empty_and_missing_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            empty = Path(tmp) / "empty.csv"
            empty.write_text("")
            with self.assertRaises(DataValidationError):
                load_csv(empty)
            with self.assertRaisesRegex(DataValidationError, "not found"):
                load_csv(Path(tmp) / "nope.csv")


class TestBusinessRules(unittest.TestCase):
    def test_classification(self):
        cases = [
            (500, 10, 2000, "Scale"),          # 4.0x
            (500, 10, 1000, "Keep"),           # 2.0x
            (500, 10, 300, "Pause"),           # 0.6x, losing money
            (500, 0, 0, "Pause"),              # no conversions
            (50, 5, 500, "Not enough data"),   # under $100 spend
        ]
        for spend, conv, rev, expected in cases:
            with self.subTest(spend=spend, conv=conv, rev=rev):
                self.assertEqual(classify(row(spend, conv, rev), Thresholds()).status, expected)

    def test_low_ctr_turns_keep_into_fix(self):
        f = classify(row(500, 10, 1000, clicks=20, impressions=10000), Thresholds())  # 0.2% CTR
        self.assertEqual(f.status, "Fix")
        self.assertTrue(any("CTR" in reason for reason in f.reasons))

    def test_budget_reallocation_keeps_total_constant(self):
        camps = add_metrics(make_df([
            ["Winner", "S", 1000, 1, 1, 1, 5000],
            ["Loser", "S", 1000, 1, 1, 1, 200],
        ]))
        findings = [Finding("Winner", "Scale"), Finding("Loser", "Pause")]
        plan = reallocate_budget(camps, findings, shift_share=0.5).set_index("campaign")
        self.assertAlmostEqual(plan["new_spend"].sum(), 2000)
        self.assertAlmostEqual(plan.loc["Loser", "new_spend"], 500)
        self.assertAlmostEqual(plan.loc["Winner", "new_spend"], 1500)
        self.assertGreater(plan["projected_revenue"].sum(), plan["current_revenue"].sum())

    def test_no_reallocation_without_winners(self):
        camps = add_metrics(make_df([["Loser", "S", 1000, 1, 1, 1, 200]]))
        plan = reallocate_budget(camps, [Finding("Loser", "Pause")])
        self.assertEqual(plan["change"].abs().sum(), 0)


BM = Benchmarks(ctr=0.02, cpc=1.0, conv_rate=0.05, cpa=20.0)


def issues(spend, imps, clicks, conv, rev):
    r = add_metrics(make_df([["X", "S", spend, imps, clicks, conv, rev]])).iloc[0]
    return {d.issue for d in diagnose(r, BM)}


class TestDiagnostics(unittest.TestCase):
    def test_healthy_campaign_has_no_issues(self):
        # CTR 2%, CPC $1, conv rate 5%, CPA $20, ROAS 4x: exactly on benchmark
        self.assertEqual(issues(200, 10000, 200, 10, 800), set())

    def test_clicks_but_no_conversions_points_to_landing_page(self):
        # CTR 3% (good) but conversion rate 1% (under half of 5%)
        self.assertIn("People click but don't convert", issues(300, 10000, 300, 3, 600))

    def test_zero_conversions_low_ctr_high_cpc(self):
        found = issues(500, 50000, 200, 0, 0)  # CTR 0.4%, CPC $2.50, 0 conversions
        self.assertLessEqual({"Low click-through rate", "High cost per click",
                              "No conversions recorded", "Revenue below ad spend"}, found)

    def test_ignores_conversion_rate_with_too_few_clicks(self):
        self.assertNotIn("People click but don't convert", issues(10, 400, 10, 0, 0))

    def test_benchmarks_use_median_and_overrides(self):
        camps = add_metrics(make_df([
            ["A", "S", 100, 10000, 100, 5, 300],   # CPC $1
            ["B", "S", 100, 10000, 50, 5, 300],    # CPC $2
            ["C", "S", 100, 10000, 10, 5, 300],    # CPC $10 (outlier)
        ]))
        self.assertAlmostEqual(Benchmarks.from_campaigns(camps).cpc, 2.0)  # median, not skewed
        self.assertAlmostEqual(Benchmarks.from_campaigns(camps, cpc=0.5).cpc, 0.5)


class TestStorage(unittest.TestCase):
    def test_history_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "h.db"
            r = analyze(str(SAMPLE), Thresholds())
            first = save_run(r, "sample.csv", db)
            second = save_run(r, "sample.csv", db)
            runs = load_runs(db)
            self.assertEqual([x["id"] for x in runs], [second, first])  # newest first
            self.assertAlmostEqual(runs[0]["roas"], r["totals"]["roas"])
            self.assertEqual(sum(runs[0]["statuses"].values()), len(r["findings"]))
            self.assertEqual(load_runs(Path(tmp) / "missing.db"), [])


class TestEndToEnd(unittest.TestCase):
    def test_sample_data(self):
        r = analyze(str(SAMPLE), Thresholds())
        statuses = {f.campaign: f.status for f in r["findings"]}
        self.assertEqual(statuses["TikTok Test"], "Pause")     # spent money, zero conversions
        self.assertEqual(statuses["Brand Keywords"], "Scale")
        self.assertAlmostEqual(r["totals"]["spend"], r["df"]["spend"].sum())

    def test_analyze_accepts_dataframe(self):
        r = analyze(pd.read_csv(SAMPLE), Thresholds())
        self.assertAlmostEqual(r["totals"]["spend"], analyze(str(SAMPLE), Thresholds())["totals"]["spend"])
        self.assertIn("TikTok Test", r["diagnoses"])

    def test_cli_writes_report_and_csv(self):
        with tempfile.TemporaryDirectory() as tmp:
            out, csv_out = Path(tmp) / "r.html", Path(tmp) / "m.csv"
            code, stdout, _ = run_cli([str(SAMPLE), "--out", str(out), "--csv-out", str(csv_out)])
            self.assertEqual(code, 0)
            html = out.read_text()
            self.assertIn("Campaign Performance Report", html)
            self.assertEqual(html.count("data:image/png;base64"), 3)  # 3 seaborn charts
            self.assertIn("recommendation", pd.read_csv(csv_out).columns)
            self.assertIn("Report saved", stdout)

    def test_cli_bad_input_returns_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.csv"
            bad.write_text("name,cost\nA,5\n")
            code, _, stderr = run_cli([str(bad), "--out", str(Path(tmp) / "x.html")])
            self.assertEqual(code, 1)
            self.assertIn("Missing required column", stderr)

    def test_cli_rejects_bad_options(self):
        self.assertEqual(run_cli([str(SAMPLE), "--shift", "2"])[0], 2)
        self.assertEqual(run_cli([str(SAMPLE), "--min-roas", "5", "--target-roas", "2"])[0], 2)


class TestApprovedModulesOnly(unittest.TestCase):
    """The core package must import only the standard library, pandas and seaborn."""

    ALLOWED_THIRD_PARTY = {"pandas", "seaborn"}

    def test_core_imports(self):
        import ast
        import sys

        stdlib = set(sys.stdlib_module_names)
        pkg = Path(__file__).resolve().parent.parent / "campaign_analyzer"
        for py in pkg.glob("*.py"):
            for node in ast.walk(ast.parse(py.read_text())):
                if isinstance(node, ast.Import):
                    names = [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom) and node.level == 0:
                    names = [node.module]
                else:
                    continue
                for name in names:
                    top = name.split(".")[0]
                    with self.subTest(file=py.name, module=top):
                        self.assertTrue(top in stdlib or top in self.ALLOWED_THIRD_PARTY or top == "__future__",
                                        f"{py.name} imports non-approved module '{top}'")


if __name__ == "__main__":
    unittest.main()
