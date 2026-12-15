from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from campaign_analyzer.storage import load_runs
from dashboard import weekly

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    page = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60).run()
    assert not page.exception
    return page


def test_controls(app):
    assert [m.value for m in app.metric[:4]] == ["$81,929", "$28,735", "2.85×", "1,091"]
    app.sidebar.number_input[0].set_value(4.0).run()
    assert "higher" in app.error[0].value
    app.sidebar.number_input[0].set_value(1.0)
    app.sidebar.number_input[4].set_value(0.2)
    app.sidebar.number_input[5].set_value(5.0).run()
    assert any("$0.20" in c.value and "$5.00" in c.value for c in app.caption)
    app.multiselect[0].select("Pause").run()
    assert len([x for x in app.expander if "Pause" in x.label]) == 3
    assert not any("Scale" in x.label for x in app.expander)
    assert not app.exception


def test_scenario_and_history(app):
    app.slider[0].set_value(0).run()
    assert any("Increase" in i.value for i in app.info)
    app.slider[0].set_value(100).run()
    assert any("100%" in c.value for c in app.caption)
    for _ in range(2):
        app.button[0].click().run()
        assert not app.exception
    assert [r["id"] for r in load_runs()] == [2, 1]
    assert len(app.get("plotly_chart")) == 5


def test_sources(app):
    app.sidebar.radio[0].set_value("Upload CSV").run()
    assert app.info and not app.metric
    app.sidebar.radio[0].set_value("Enter manually").run()
    assert app.metric[2].value == "3.60×"
    assert not app.exception


def test_weekly_weighted_ratios():
    df = pd.DataFrame(
        dict(
            date=pd.to_datetime(["2026-10-05", "2026-10-06", None]),
            spend=[10, 90, 400],
            revenue=[50, 90, 0],
            impressions=[100] * 3,
            clicks=[10] * 3,
            conversions=[2] * 3,
        )
    )
    assert weekly(df).iloc[0].roas == pytest.approx(1.4)
    assert weekly(df.drop(columns="date")).empty
