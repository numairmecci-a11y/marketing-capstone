# Development process: working with a coding agent

This log records how we built the tool with an AI coding agent (Claude Code), the decisions we made, and how we checked the results. Fill in or edit anything that differs from your own experience.

## 1. Defining the problem
- We chose a marketing problem that fits our capstone: teams waste ad budget because results from different channels are hard to compare and are often summarized incorrectly in spreadsheets.
- User: a marketing coordinator or small-business owner. Task: decide every week which campaigns to scale, fix or pause, and where to move budget.
- Success criteria: correct metrics, consistent rules a human can adjust, and a report a manager can read without explanation.

## 2. Planning with the agent
We asked the agent to propose a design and agreed on a simple pipeline:
`load/clean → metrics → rules → budget plan → report`. Each step is its own module so it can be tested separately.

## 3. Building
| Step | What we asked for | What we reviewed / changed |
|---|---|---|
| Loader | Read CSV, validate columns, clean `$` and `,` | Added plain-English warnings instead of silent fixes |
| Metrics | CTR, CPC, CPA, ROAS, ROI | Made division by zero return "no value" instead of crashing; recomputed group ratios from totals |
| Rules | Scale / Keep / Fix / Pause | Kept thresholds as command-line options so the business decides, not the code |
| Budget shift | Move money from losers to winners | Kept total budget constant; added a warning that the projection is an upper bound |
| Report | HTML with charts | Embedded charts so the report is a single file you can email |

## 3b. Aligning with our project plan
After the first version was pushed, we compared it with Numair's PROJECT_PLAN.md ("CampaignDoctor"). The plan called for a Streamlit app, CPM, explainable diagnostics with suggested experiments, SQLite history, and care not to treat ROAS as profit. We kept the tested core and added:
- `app.py` (Streamlit) on top of the same `analyze()` pipeline, so the CLI and web app always agree
- `diagnostics.py`: rule-based hypotheses with evidence and an experiment for each
- `storage.py`: SQLite run history
- Clearer wording that "profit" means revenue minus ad spend only

## 4. Problems found during testing and fixed
1. **Unrealistic sample data.** The first generated dataset produced 15x+ ROAS, which no real campaign would show. We regenerated it around realistic ROAS targets (0.5x–8x).
2. **Brand names mangled.** Automatic title-casing turned "TikTok" into "Tiktok". Changed so only all-lowercase names are title-cased, and added a test.
3. **Negative money formatting.** The report showed `$-1,972`; fixed to `-$1,972`.
4. **Averaging trap.** Added a test proving channel ROAS is computed from totals (1.09x) rather than by averaging campaign ROAS (5.5x).
5. **Skewed benchmarks.** The first diagnostic benchmarks used portfolio totals. Email's very cheap clicks ($0.04) pulled the CPC benchmark down to $0.37, so almost every campaign was flagged "high CPC". We switched to the median campaign and added a test that an outlier can't move the benchmark.
6. **Modules outside the approved list.** The course allows only the standard library, pandas and seaborn without approval, but the AI had reached for NumPy, matplotlib and pytest in the core. We replaced NumPy with `math` and pandas, redrew the report charts with seaborn, and moved the core tests to the built-in `unittest`. A new test fails if the core ever imports anything else. The Streamlit dashboard stays as an optional extra with its own requirements file while we ask for approval.

## 5. Verification
- 25 core tests with the built-in `unittest` (`python -m unittest discover -s tests -p "test_analyzer.py" -v`), all passing in a clean environment that has only pandas and seaborn installed.
- 4 dashboard tests (`python -m pytest -q`, 29 tests total), all passing, including a headless run of the Streamlit app.
- Metric values checked by hand for a simple example (e.g. $200 spend, 400 clicks → $0.50 CPC).
- Ran the tool on the sample data and reviewed every section of the HTML report visually.

## 6. What we learned about working with AI
- The agent was fast at scaffolding and boilerplate, but **we had to check the business logic**. For example, it initially produced unrealistic data, and only a human sanity check caught that.
- Writing tests for the rules forced us to decide exactly what "underperforming" means.
- Keeping humans in control of thresholds is important: the tool recommends, and the marketer decides.

## 7. Contributions
- Qazi Habibullah: I built the Python analyzer behind CampaignDoctor using Claude as my coding agent. I designed the CSV loading and validation, the KPI calculations (CTR, CPC, CPM, CPA, ROAS, ROI), the Scale/Keep/Fix/Pause rules, the explainable diagnostics, the budget scenario, SQLite run history, the HTML report and the command-line tool, along with the sample data, the automated tests and the README. While testing, I caught and fixed problems the AI introduced, like unrealistic sample data, a benchmark skewed by cheap email clicks, and ratios that were averaged instead of recalculated from totals. I then aligned the analyzer with Numair's project plan so his dashboard could build on it.
- Numair Mecci: I coordinated the project on GitHub and used Codex to build the Streamlit dashboard around Qazi's Python analyzer. I focused on making campaign decisions easy to compare, from weekly KPI trends and interactive Plotly charts to a filter for campaigns that need attention. I also used automated tests to check all five tabs and fixed a problem where downloading the CSV could interrupt the HTML report download.
