"""Tests for the Campaign Performance Analyzer. Run with: pytest -q"""

import math
from pathlib import Path

import pandas as pd
import pytest

from campaign_analyzer.cli import analyze, main
from campaign_analyzer.insights import Thresholds, classify, reallocate_budget, Finding
from campaign_analyzer.loader import DataValidationError, load_csv, validate
from campaign_analyzer.metrics import add_metrics, overall_totals, safe_divide, summarize_by

SAMPLE = Path(__file__).resolve().parent.parent / "data" / "sample_campaigns.csv"


def make_df(rows):
    cols = ["campaign", "channel", "spend", "impressions", "clicks", "conversions", "revenue"]
    return pd.DataFrame(rows, columns=cols)


# ---------- metrics ----------

def test_metrics_hand_calculated():
    df = add_metrics(make_df([["A", "Search", 200, 10000, 400, 20, 800]]))
    r = df.iloc[0]
    assert r["ctr"] == pytest.approx(0.04)      # 400 / 10000
    assert r["cpc"] == pytest.approx(0.50)      # 200 / 400
    assert r["conv_rate"] == pytest.approx(0.05)  # 20 / 400
    assert r["cpa"] == pytest.approx(10.0)      # 200 / 20
    assert r["roas"] == pytest.approx(4.0)      # 800 / 200
    assert r["profit"] == pytest.approx(600)
    assert r["roi"] == pytest.approx(3.0)       # 600 / 200


def test_divide_by_zero_gives_nan_not_crash():
    df = add_metrics(make_df([["A", "Search", 50, 0, 0, 0, 0]]))
    r = df.iloc[0]
    assert math.isnan(r["ctr"]) and math.isnan(r["cpc"]) and math.isnan(r["cpa"])
    assert safe_divide(5, 0) != safe_divide(5, 0)  # NaN


def test_summary_recomputes_ratios_from_totals():
    # Averaging the two ROAS values (10x and 1x) would give 5.5x; the true total is 1.82x.
    df = add_metrics(make_df([
        ["Small", "Search", 10, 1000, 10, 1, 100],
        ["Big", "Search", 1000, 100000, 1000, 50, 1000],
    ]))
    ch = summarize_by(df, "channel").iloc[0]
    assert ch["roas"] == pytest.approx(1100 / 1010)
    assert overall_totals(df)["roas"] == pytest.approx(1100 / 1010)


# ---------- loader / validation ----------

def test_cleans_currency_and_header_formatting():
    raw = pd.DataFrame({
        "Campaign": ["A"], "Channel": ["google ads"], "Spend": ["$1,200.50"],
        "Impressions": ["10,000"], "Clicks": ["300"], "Conversions": ["12"], "Revenue": ["$3,000"],
    })
    df, warnings = validate(raw)
    assert df.loc[0, "spend"] == pytest.approx(1200.50)
    assert df.loc[0, "impressions"] == 10000
    assert df.loc[0, "channel"] == "Google Ads"
    assert warnings == []


def test_keeps_brand_capitalization():
    df, _ = validate(make_df([["A", "TikTok", 1, 1, 1, 1, 1]]))
    assert df.loc[0, "channel"] == "TikTok"


def test_missing_column_raises_clear_error():
    with pytest.raises(DataValidationError, match="revenue"):
        validate(make_df([["A", "x", 1, 1, 1, 1, 1]]).drop(columns=["revenue"]))


def test_negative_and_bad_values_reported():
    df, warnings = validate(make_df([
        ["Good", "Search", 100, 1000, 10, 1, 50],
        ["Neg", "Search", -5, 1000, 10, 1, 50],
        ["Text", "Search", "abc", 1000, 10, 1, 50],
    ]))
    assert "Neg" not in set(df["campaign"])
    assert any("negative" in w for w in warnings)
    assert any("non-numeric" in w for w in warnings)


def test_empty_and_missing_files(tmp_path):
    empty = tmp_path / "empty.csv"
    empty.write_text("")
    with pytest.raises(DataValidationError):
        load_csv(empty)
    with pytest.raises(DataValidationError, match="not found"):
        load_csv(tmp_path / "nope.csv")


# ---------- business rules ----------

TH = Thresholds()


def row(spend, conversions, revenue, clicks=100, impressions=5000, name="X"):
    return add_metrics(make_df([[name, "Search", spend, impressions, clicks, conversions, revenue]])).iloc[0]


@pytest.mark.parametrize("spend,conv,rev,expected", [
    (500, 10, 2000, "Scale"),          # 4.0x
    (500, 10, 1000, "Keep"),           # 2.0x
    (500, 10, 300, "Pause"),           # 0.6x, losing money
    (500, 0, 0, "Pause"),              # no conversions
    (50, 5, 500, "Not enough data"),   # under $100 spend
])
def test_classification(spend, conv, rev, expected):
    assert classify(row(spend, conv, rev), TH).status == expected


def test_low_ctr_turns_keep_into_fix():
    r = row(500, 10, 1000, clicks=20, impressions=10000)  # 0.2% CTR
    f = classify(r, TH)
    assert f.status == "Fix"
    assert any("CTR" in reason for reason in f.reasons)


def test_budget_reallocation_keeps_total_constant():
    camps = add_metrics(make_df([
        ["Winner", "S", 1000, 1, 1, 1, 5000],
        ["Loser", "S", 1000, 1, 1, 1, 200],
    ]))
    findings = [Finding("Winner", "Scale"), Finding("Loser", "Pause")]
    plan = reallocate_budget(camps, findings, shift_share=0.5).set_index("campaign")
    assert plan["new_spend"].sum() == pytest.approx(2000)
    assert plan.loc["Loser", "new_spend"] == pytest.approx(500)
    assert plan.loc["Winner", "new_spend"] == pytest.approx(1500)
    assert plan["projected_revenue"].sum() > plan["current_revenue"].sum()


def test_no_reallocation_without_winners():
    camps = add_metrics(make_df([["Loser", "S", 1000, 1, 1, 1, 200]]))
    plan = reallocate_budget(camps, [Finding("Loser", "Pause")])
    assert plan["change"].abs().sum() == 0


# ---------- end to end ----------

def test_sample_data_end_to_end():
    r = analyze(str(SAMPLE), Thresholds())
    statuses = {f.campaign: f.status for f in r["findings"]}
    assert statuses["TikTok Test"] == "Pause"       # spent money, zero conversions
    assert statuses["Brand Keywords"] == "Scale"
    assert r["totals"]["spend"] == pytest.approx(r["df"]["spend"].sum())


def test_cli_writes_report(tmp_path, capsys):
    out = tmp_path / "r.html"
    csv_out = tmp_path / "m.csv"
    assert main([str(SAMPLE), "--out", str(out), "--csv-out", str(csv_out)]) == 0
    html = out.read_text()
    assert "Campaign Performance Report" in html and "data:image/png;base64" in html
    assert "recommendation" in pd.read_csv(csv_out).columns
    assert "Report saved" in capsys.readouterr().out


def test_cli_bad_input_returns_error(tmp_path, capsys):
    bad = tmp_path / "bad.csv"
    bad.write_text("name,cost\nA,5\n")
    assert main([str(bad), "--out", str(tmp_path / "x.html")]) == 1
    assert "Missing required column" in capsys.readouterr().err


def test_cli_rejects_bad_options(capsys):
    assert main([str(SAMPLE), "--shift", "2"]) == 2
    assert main([str(SAMPLE), "--min-roas", "5", "--target-roas", "2"]) == 2


# ---------- CPM, diagnostics, storage, web-app entry point (added for CampaignDoctor plan) ----------

from campaign_analyzer.diagnostics import Benchmarks, diagnose
from campaign_analyzer.storage import load_runs, save_run


def test_cpm():
    r = add_metrics(make_df([["A", "S", 50, 10000, 100, 5, 200]])).iloc[0]
    assert r["cpm"] == pytest.approx(5.0)  # $50 / 10,000 impressions * 1000


BM = Benchmarks(ctr=0.02, cpc=1.0, conv_rate=0.05, cpa=20.0)


def issues(spend, imps, clicks, conv, rev):
    r = add_metrics(make_df([["X", "S", spend, imps, clicks, conv, rev]])).iloc[0]
    return {d.issue for d in diagnose(r, BM)}


def test_diagnose_healthy_campaign_has_no_issues():
    # CTR 2%, CPC $1, conv rate 5%, CPA $20, ROAS 4x: exactly on benchmark
    assert issues(200, 10000, 200, 10, 800) == set()


def test_diagnose_clicks_but_no_conversions_points_to_landing_page():
    # CTR 3% (good) but conversion rate 1% (under half of 5%)
    found = issues(300, 10000, 300, 3, 600)
    assert "People click but don't convert" in found


def test_diagnose_zero_conversions_and_low_ctr_and_high_cpc():
    found = issues(500, 50000, 200, 0, 0)  # CTR 0.4%, CPC $2.50, 0 conversions
    assert {"Low click-through rate", "High cost per click", "No conversions recorded",
            "Revenue below ad spend"} <= found


def test_diagnose_ignores_conversion_rate_with_too_few_clicks():
    assert "People click but don't convert" not in issues(10, 400, 10, 0, 0)


def test_benchmarks_use_median_and_overrides():
    camps = add_metrics(make_df([
        ["A", "S", 100, 10000, 100, 5, 300],   # CPC $1
        ["B", "S", 100, 10000, 50, 5, 300],    # CPC $2
        ["C", "S", 100, 10000, 10, 5, 300],    # CPC $10 (outlier)
    ]))
    bm = Benchmarks.from_campaigns(camps)
    assert bm.cpc == pytest.approx(2.0)        # median, not skewed by the $10 outlier
    assert Benchmarks.from_campaigns(camps, cpc=0.5).cpc == pytest.approx(0.5)


def test_history_roundtrip(tmp_path):
    db = tmp_path / "h.db"
    r = analyze(str(SAMPLE), Thresholds())
    first = save_run(r, "sample.csv", db)
    second = save_run(r, "sample.csv", db)
    runs = load_runs(db)
    assert [x["id"] for x in runs] == [second, first]   # newest first
    assert runs[0]["roas"] == pytest.approx(r["totals"]["roas"])
    assert sum(runs[0]["statuses"].values()) == len(r["findings"])
    assert load_runs(tmp_path / "missing.db") == []


def test_analyze_accepts_dataframe():
    r = analyze(pd.read_csv(SAMPLE), Thresholds())
    assert r["totals"]["spend"] == pytest.approx(analyze(str(SAMPLE), Thresholds())["totals"]["spend"])
    assert "TikTok Test" in r["diagnoses"]


def test_web_app_runs_without_errors():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(SAMPLE.parent.parent / "app.py"), default_timeout=60).run()
    assert not at.exception
    assert any("ROAS" in m.label for m in at.metric)
