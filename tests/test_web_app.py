from pathlib import Path
from streamlit.testing.v1 import AppTest

def test_navigation_and_reports():
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1]/"app.py"), default_timeout=45).run()
    assert not app.exception
    assert len(app.metric) == 8
    for page in ["Import data","Campaigns","Budget planner","Reports","Overview"]:
        app.sidebar.radio[0].set_value(page).run()
        assert not app.exception, page
    app.sidebar.radio[0].set_value("Reports").run()
    app.button[0].click().run()
    assert not app.exception
    assert any("Report is ready" in s.value for s in app.success)

def test_invalid_targets():
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1]/"app.py"), default_timeout=45).run()
    app.sidebar.number_input[0].set_value(5.0).run()
    assert not app.exception
    assert any("Scale target" in e.value for e in app.error)
