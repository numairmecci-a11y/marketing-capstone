from pathlib import Path
from streamlit.testing.v1 import AppTest

def test_all_pages():
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=30).run()
    assert not app.exception
    for page in ["Import campaign", "Diagnosis", "Action plan", "Budget scenario", "Export report", "Dashboard"]:
        app.sidebar.radio[0].set_value(page).run()
        assert not app.exception, page
