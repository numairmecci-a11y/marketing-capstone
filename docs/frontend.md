# Frontend prototype
Run from repository root: python -m pip install -r requirements-frontend.txt; python -m streamlit run app.py.
Run diagnostics tests: python -m pytest tests/test_diagnostics.py.
The sample data is synthetic. The temporary ui_demo.py adapter enables independent frontend development; replace it with the agreed backend API once available. No history/database or ROI implementation in this branch. Budget scenario uses constant CPA, not a prediction. Targets and sample-volume cutoffs are illustrative and configurable targets are exposed in the sidebar.