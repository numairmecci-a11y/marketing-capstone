# CampaignDoctor web interface
This integration uses the original campaign_analyzer.cli.analyze pipeline for all metrics, classifications, and budget scenarios. The CLI remains available unchanged.
Run: python -m pip install -r requirements-web.txt; python -m streamlit run app.py.
The UI uses synthetic data by default; CSV data is processed on the application server and session data is not intentionally persisted. Do not upload confidential customer data to a public demo.
The UI rejects invalid, missing, negative and nonfinite numeric input rather than silently treating it as zero. Revenue is required. ROI excludes non-ad costs; budget projections are illustrative scenarios. No automated advertising changes are made.
CI runs original tests, UI smoke tests, and CLI report generation. Render blueprint is supplied; activation requires an authorized Render account, and deployment must be verified separately. No persistent campaign history in this release.
