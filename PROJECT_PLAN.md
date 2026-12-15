# CampaignDoctor — capstone project
## Purpose
Help small businesses and marketing teams understand campaign performance and prioritize improvements using a Python application. Diagnoses are hypotheses, not proven causes.
## Stack
Python, Streamlit, pandas, Plotly, SQLite, pytest. No paid APIs.
## MVP
1. Import CSV or manually enter campaign data; validate inputs.
2. Dashboard with CTR, CPC, CPM, CPA, conversion rate, ROAS and ROI when supported.
3. Diagnostic engine with explainable rules and configurable targets.
4. Prioritized action plan with evidence and suggested experiments.
Stretch: budget scenario simulator (not a forecast), saved history and exportable reports.
## Shared interface proposal
CSV columns: campaign, impressions, clicks, spend, conversions, revenue (optional), channel (optional). Spend/revenue in one consistent currency. Numeric values nonnegative; blank optional values remain unknown. Aggregate by summing underlying counts before calculating ratios. Undefined ratios return missing values, not zero.
CTR=clicks/impressions; CPC=spend/clicks; CPM=1000*spend/impressions; CPA=spend/conversions; conversion rate=conversions/clicks; ROAS=revenue/spend. ROI requires total costs and profit basis; do not equate ROAS to profit. Keep ratios internally decimal; format percentages in UI.
Proposed modules: src/analytics.py (load/validate and KPI calculations), src/diagnostics.py (rules), src/recommendations.py (action plan), src/storage.py (SQLite), app.py (UI), tests/, data/. Habib should propose exact function signatures in the coordination issue before integration.
## Responsibilities
Numair: Streamlit UI, diagnostic rules, recommendations, budget scenarios and business testing.
Habib (@qhabibullah-ai): CSV validation, KPI calculations, SQLite history and automated backend tests.
Both: integration, testing, documentation and presentation; both students contribute and understand the code.
## Diagnostic examples
Low CTR: test creative and messaging; high CPC: examine targeting/auction costs; strong CTR but weak conversion rate: investigate landing page, offer and tracking; high CPA: inspect funnel economics; low ROAS: review spend, revenue attribution and margins. Compare against user targets or clearly labeled sample thresholds; account for sample sizes and missing data.
## Acceptance
Run locally with Streamlit, use sample data, handle invalid files and zero denominators, show meaningful diagnostics, test formulas and edge cases, document setup and limitations. Prioritize MVP before stretch features.
