import pandas as pd
import pytest
from ui_demo import prepare

def row(**changes):
    return pd.DataFrame([{**dict(campaign="Test", impressions=1000, clicks=100, spend=200, conversions=10, revenue=600), **changes}])

def test_kpis():
    result = prepare(row()).iloc[0]
    assert result.ctr == pytest.approx(.1)
    assert result.cpc == 2
    assert result.cpm == 200
    assert result.cpa == 20
    assert result.conversion_rate == pytest.approx(.1)
    assert result.roas == 3

def test_zero_denominators():
    result = prepare(row(impressions=0, clicks=0, conversions=0, spend=0)).iloc[0]
    assert result[["ctr","cpc","cpm","cpa","conversion_rate","roas"]].isna().all()

@pytest.mark.parametrize("changes", [{"clicks":-1},{"spend":"bad"},{"campaign":""},{"impressions":1.5}])
def test_invalid(changes):
    with pytest.raises(ValueError):
        prepare(row(**changes))
