# Campaign Performance Analyzer

A Python command-line tool that turns a marketing team's ad campaign export into clear decisions: **which campaigns to scale, keep, fix or pause, and where to move the budget.**

## The problem

Small marketing teams run campaigns across many channels (Google Ads, Facebook, Instagram, email, LinkedIn, TikTok). Each platform reports results differently, and comparing them means copying numbers into spreadsheets by hand. That's slow and easy to get wrong. A common mistake is averaging percentages across campaigns of different sizes, which makes a tiny campaign look as important as a big one. Because of this, money keeps flowing to campaigns that lose it.

**Who it helps:** a marketing coordinator or small-business owner who has to report weekly on ad spend and decide where next week's budget goes.

**The task it completes:** combine the campaign data → calculate the standard metrics correctly → apply consistent business rules → recommend actions and a budget shift → produce a report they can send to a manager.

## What it does

1. **Loads and cleans** a CSV export. It handles `$1,200` and `1,000` formatting, mixed-case headers, blank or negative values, and missing columns, and explains any problem in plain English.
2. **Calculates metrics** per campaign, per channel and overall:
   CTR, CPC, conversion rate, CPA, ROAS, ROI and profit. Ratios are recomputed from totals, not averaged.
3. **Classifies every campaign** using adjustable rules:
   | Status | Rule (defaults) |
   |---|---|
   | **Scale** | ROAS ≥ 3.0x |
   | **Keep** | Profitable (ROAS ≥ 1.0x) but under target |
   | **Fix** | Would be "Keep" but CTR < 1% (weak ad creative or targeting) |
   | **Pause** | ROAS < 1.0x, or money spent with zero conversions |
   | **Not enough data** | Less than $100 spent |
4. **Suggests a budget shift**: it moves half of each paused campaign's budget to the scale campaigns, weighted by ROAS. The total budget stays the same, and the report shows the estimated revenue gain.
5. **Writes a self-contained HTML report** with KPI cards, key findings, an action list, charts (spend vs. revenue by channel, ROAS by campaign, weekly trend) and full tables. It can also export the metrics to CSV.

## Quick start

```bash
pip install -r requirements.txt
python -m campaign_analyzer data/sample_campaigns.csv
# open reports/report.html in a browser
```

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
campaign_analyzer/
  loader.py     load + validate + clean the CSV
  metrics.py    CTR, CPC, CPA, ROAS, ROI; safe division; group totals
  insights.py   business rules, findings, budget reallocation
  report.py     HTML report and charts (matplotlib, embedded as images)
  cli.py        command-line interface; analyze() runs the whole pipeline
data/sample_campaigns.csv
tests/test_analyzer.py   20 automated tests
reports/                 generated reports
```

## Testing

```bash
python -m pytest -q
```

The 20 tests cover:
- **Metric math** checked against hand-calculated values
- **Edge cases**: divide-by-zero (no clicks or no conversions) returns "—" instead of crashing
- **Correct aggregation**: totals are recomputed, not averaged (this catches the most common spreadsheet error)
- **Data cleaning**: currency symbols, commas, header case, negative and non-numeric values, empty or missing files
- **Each business rule** (Scale / Keep / Fix / Pause / Not enough data)
- **Budget shift** keeps total spend constant
- **End to end**: the CLI writes the HTML and CSV outputs and gives clear errors for bad input or invalid options

## Limitations and next steps

- The budget projection assumes ROAS stays the same as spend changes. In practice returns shrink as spend grows, so the report labels the estimate as an upper bound.
- ROI counts ad spend only, not product cost or margin. A `--margin` option would give true profit.
- Attribution is taken from the platform export as-is. Different platforms count conversions differently.
- Ideas for later: pull data directly from ad platform APIs, compare against the previous period, and email the report on a schedule.

## Team

- Qazi Habibullah
- Numair Mecci
