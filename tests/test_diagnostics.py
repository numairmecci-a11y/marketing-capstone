from src.diagnostics import diagnose
from src.recommendations import action_plan

def test_low_ctr_and_conversion_rate():
    row = dict(impressions=10000, clicks=100, conversions=5, ctr=.01,
               cpc=3, conversion_rate=.01, cpa=60, roas=1)
    findings = diagnose(row)
    assert {"ctr","cpc","conversion_rate","cpa","roas"} <= {f["metric"] for f in findings}
    assert findings[0]["severity"] == "high"
    assert len(action_plan(findings)) == 5

def test_missing_values_and_small_sample():
    findings = diagnose(dict(impressions=10, clicks=0, ctr=float("nan")))
    assert all(f["severity"] == "info" for f in findings)
    assert len(action_plan(findings)) == 1

def test_custom_target():
    row = dict(impressions=2000, clicks=100, conversions=10, ctr=.05)
    assert not any(f["metric"] == "ctr" for f in diagnose(row))
    assert any(f["metric"] == "ctr" for f in diagnose(row, {"ctr": .1}))
