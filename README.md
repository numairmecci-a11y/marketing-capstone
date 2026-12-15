# CampaignDoctor: Campaign Performance Analyzer

A Python tool, with a **Streamlit web app** and a **command-line interface**, that turns a marketing team's ad campaign export into clear decisions: **which campaigns to scale, keep, fix or pause, and where to move the budget.**

## The problem

Small marketing teams run campaigns across many channels (Google Ads, Facebook, Instagram, email, LinkedIn, TikTok). Each platform reports results differently, and comparing them means copying numbers into spreadsheets by hand. That's slow and easy to get wrong. A common mistake is averaging percentages across campaigns of different sizes, which makes a tiny campaign look as important as a big one. Because of this, money keeps flowing to campaigns that lose it.

**Who it helps:** a marketing coordinator or small-business owner who has to report weekly on ad spend and decide where next week's budget goes.

**The task it completes:** combine the campaign data → calculate the standard metrics correctly → apply consistent business rules → recommend actions and a budget shift → produce a report they can send to a manager.

## What it does

1. **Loads and cleans** a CSV export. It handles `$1,200` and `1,000` formatting, mixed-case headers, blank or negative values, and missing columns, and explains any problem in plain English.
2. **Calculates metrics** per campaign, per channel and overall:
   CTR, CPC, CPM, conversion rate, CPA, ROAS, ROI and profit. Ratios are recomputed from totals, not averaged, and undefined ratios (e.g. CPA with 0 conversions) show as missing, not 0.
3. **Classifies every campaign** using adjustable rules:
   | Status | Rule (defaults) |
   |---|---|
   | **Scale** | ROAS ≥ 3.0x |
   | **Keep** | Profitable (ROAS ≥ 1.0x) but under target |
   | **Fix** | Would be "Keep" but CTR < 1% (weak ad creative or targeting) |
   | **Pause** | ROAS < 1.0x, or money spent with zero conversions |
   | **Not enough data** | Less than $100 spent |
4. **Diagnoses likely causes** with explainable rules. Each one is a *hypothesis* with evidence and an experiment to try:
   | Diagnosis | Rule | Suggested experiment |
   |---|---|---|
   | Low click-through rate | CTR < ½ benchmark | Test new creative and messaging; check audience fit |
   | High cost per click | CPC > 1.5× benchmark | Review targeting and bids; use negative keywords |
   | People click but don't convert | CTR ≥ benchmark but conversion rate < ½ benchmark (30+ clicks) | Check landing page, offer and tracking |
   | No conversions recorded | 30+ clicks, 0 conversions | Verify the tracking pixel, then the landing page |
   | High cost per acquisition | CPA > 1.5× benchmark | Find whether CPC or conversion rate is the weak step |
   | Revenue below ad spend | ROAS < 1 | Check attribution and margins; reduce spend while testing |

   Benchmarks are the **median campaign** in your own data, so one unusual channel can't skew every comparison. You can override them with your own targets.
5. **Suggests a budget shift**: it moves half of each paused campaign's budget to the scale campaigns, weighted by ROAS. The total budget stays the same, and the report shows the estimated revenue gain.
6. **Writes a self-contained HTML report** (charts drawn with seaborn) with KPI cards, key findings, an action list, charts (spend vs. revenue by channel, ROAS by campaign, weekly trend) and full tables. It can also export the metrics to CSV.

## Approved modules

The course allows the **Python standard library, pandas and seaborn** without extra approval. The project is split so the required tool stays inside that list:

| Part | Modules it imports | Install |
|---|---|---|
| **Core tool**: command line + HTML report (`campaign_analyzer/`), core tests | standard library, **pandas**, **seaborn** only | `requirements.txt` |
| **Optional dashboard** (`app.py`, `dashboard.py`) | adds streamlit, plotly, numpy; tests use pytest and playwright | `requirements-dashboard.txt` (we have asked the instructor to approve these) |

The core tests use the built-in `unittest`, and one test (`TestApprovedModulesOnly`) reads every file in `campaign_analyzer/` and fails if it imports anything outside the approved list. pip also installs numpy and matplotlib because pandas and seaborn need them, but our code never imports them.

## Quick start

```bash
# Core tool (approved modules only): writes reports/report.html
pip install -r requirements.txt
python -m campaign_analyzer data/sample_campaigns.csv

# Optional web app: upload a CSV, use the sample data, or type campaigns in
pip install -r requirements-dashboard.txt
streamlit run app.py
```

### Web app (CampaignDoctor)

| Tab | What it shows |
|---|---|
| **Overview** | KPI cards, key findings, spend vs. revenue by channel, ROAS by campaign, weekly trend |
| **Diagnosis & actions** | Each campaign's status plus diagnosed issues, with evidence and a suggested experiment |
| **Budget scenario** | A slider for how much paused budget to move; shows the new spend per campaign and the estimated revenue change |
| **Data & export** | Download the metrics CSV or HTML report with the selected budget scenario |
| **History** | Past runs saved in SQLite (`data/history.db`), with ROAS over time |

The sidebar sets the targets (break-even ROAS, target ROAS, low-CTR flag, minimum spend) and optional custom CPC and CPA benchmarks.

Options:

```bash
python -m campaign_analyzer my_export.csv \
    --out reports/q4.html \
    --csv-out reports/q4_metrics.csv \
    --target-roas 4 --min-roas 1.2 --low-ctr 0.015 --min-spend 200 --shift 0.3
```

| Option | Meaning | Default |
|---|---|---|
| `--out` | HTML report path | `reports/report.html` |
| `--csv-out` | Also save per-campaign metrics + recommendation | off |
| `--min-roas` | Break-even ROAS | 1.0 |
| `--target-roas` | ROAS needed to "Scale" | 3.0 |
| `--low-ctr` | CTR below this is flagged | 0.01 |
| `--min-spend` | Spend needed before judging a campaign | 100 |
| `--shift` | Share of a paused campaign's budget to move (0–1) | 0.5 |
| `--save-history` | Save a summary of the run to `data/history.db` | off |

### Input format

| column | required | example |
|---|---|---|
| campaign | yes | Holiday Sale - Search |
| channel | yes | Google Ads |
| spend | yes | 450.25 |
| impressions | yes | 38000 |
| clicks | yes | 2100 |
| conversions | yes | 25 |
| revenue | yes | 2150.00 |
| date | optional (enables the trend chart) | 2026-10-05 |

Multiple rows per campaign (e.g. one per week) are added together automatically.

## Example output

The sample data (`data/sample_campaigns.csv`) covers 10 campaigns across 7 channels over 8 weeks. The tool finds:

- $28,735 spent → $81,929 revenue (2.85x ROAS)
- Email is the best channel (8.3x); TikTok spent $462 with zero conversions
- 3 campaigns lost a combined $4,104 and are marked **Pause**
- Moving half their budget to the 4 **Scale** campaigns has an estimated upside of about $25k in revenue (an upper bound; see Limitations)

See `reports/sample_report.html` for the full report.

## Project structure

```
app.py                    Streamlit web app (CampaignDoctor)
campaign_analyzer/
  loader.py       load + validate + clean the CSV            (ingestion)
  metrics.py      CTR, CPC, CPM, CPA, ROAS, ROI; group totals (analytics)
  insights.py     Scale/Keep/Fix/Pause rules, budget scenario (recommendations)
  diagnostics.py  explainable diagnostic rules + benchmarks   (diagnostics)
  storage.py      SQLite run history                         (storage)
  report.py       HTML report with charts
  cli.py          command line; analyze() runs the whole pipeline
data/sample_campaigns.csv   synthetic demo data
tests/test_analyzer.py      core tests (stdlib unittest)
tests/test_dashboard.py     Dashboard interactions and weekly aggregation
tests/browser_smoke.py      End-to-end browser checks
reports/                    sample outputs
PROJECT_PLAN.md, AGENTS.md, PROGRESS.md, PROCESS.md   planning and process docs
```

## Testing

```bash
# Core tests: standard library unittest, approved modules only
python -m unittest discover -s tests -p "test_analyzer.py" -v

# Everything, including the dashboard (needs requirements-dashboard.txt)
python -m pytest -q
```

The 25 core tests cover the following features.
- **Metric math** checked against hand-calculated values
- **Edge cases**: divide-by-zero (no clicks or no conversions) returns "—" instead of crashing
- **Correct aggregation**: totals are recomputed, not averaged (this catches the most common spreadsheet error)
- **Data cleaning**: currency symbols, commas, header case, negative and non-numeric values, empty or missing files
- **Each business rule** (Scale / Keep / Fix / Pause / Not enough data)
- **Budget shift** keeps total spend constant
- **Diagnostics**: each rule fires on the right data and stays quiet on a healthy campaign; median benchmarks resist outliers
- **SQLite history**: save and load round trip
- **Approved modules**: the core package imports only the standard library, pandas and seaborn
- **End to end**: the CLI writes the HTML (with its 3 charts) and CSV outputs and gives clear errors for bad input or invalid options

`tests/test_dashboard.py` (pytest) checks the dashboard: it loads `app.py` on the sample data, then exercises the controls, budget scenario, saved history and data sources.

## Limitations and next steps

- The budget projection assumes ROAS stays the same as spend changes. In practice returns shrink as spend grows, so the report labels the estimate as an upper bound.
- "Profit" and ROI count **ad spend only**, not product cost or margin. ROAS above 1.0x does not guarantee real business profit, and the report says so.
- Diagnoses are hypotheses based on benchmarks from your own data, not proven causes.
- Attribution is taken from the platform export as-is. Different platforms count conversions differently.
- Ideas for later: a gross-margin input for true profit, pull data directly from ad platform APIs, compare against the previous period, and email the report on a schedule.

## Team

- Qazi Habibullah
- Numair Mecci

## Dashboard verification and delivery

Use Python 3.12. Run `python -m pip install -r requirements-dashboard.txt` and `python -m streamlit run app.py` from the project directory. Select **Save run** above the tabs to store a summary. SQLite history is shared by everyone using the same server. Keep the app local for private data.

The dashboard requires complete nonnegative numeric inputs. Weekly charts use dated rows only. The headline cards include all valid rows. The analyzer and CLI keep their original cleaning rules.

Run `python -m pytest -q` from the repository. For browser checks, install Playwright with `python -m pip install playwright` and `python -m playwright install chromium`. With the app running on port 8501, run `python tests/browser_smoke.py`. Set PREVIEW_URL for a different local address.

GitHub Actions first runs a **core** job that installs only `requirements.txt` and runs the unittest suite and the CLI, proving the core needs nothing beyond the approved modules. It then tests pull requests to main and builds a ZIP containing the application and sample data. Successful pushes to main also deliver the ZIP through GitHub Releases. The archive excludes the SQLite database. Hosting is separate.
