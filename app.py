"""CampaignDoctor: web interface for the Campaign Performance Analyzer.

Run with:  streamlit run app.py
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import streamlit as st

from campaign_analyzer.cli import analyze
from campaign_analyzer.insights import Thresholds
from campaign_analyzer.loader import (
    NUMERIC_COLUMNS,
    REQUIRED_COLUMNS,
    DataValidationError,
)
from campaign_analyzer.report import build_html
from campaign_analyzer.storage import load_runs, save_run
from dashboard import overview, plot

SAMPLE = Path(__file__).parent / "data" / "sample_campaigns.csv"

st.set_page_config(page_title="CampaignDoctor", page_icon="📈", layout="wide")
st.html(Path(__file__).with_name("dashboard.css"))
with st.sidebar:
    st.html(
        """<div class="brand"><i class="pulse"></i><div>Campaign<span>Doctor</span></div></div><div class="eyebrow">Data source</div>"""
    )
    mode = st.radio(
        "Source",
        ["Use sample data", "Upload CSV", "Enter manually"],
        label_visibility="collapsed",
    )
    raw: pd.DataFrame | None = None
    source_name = "sample_campaigns.csv"

    if mode == "Use sample data":
        raw = pd.read_csv(SAMPLE)
    elif mode == "Upload CSV":
        up = st.file_uploader("CSV file", type="csv")
        st.caption(
            "Required columns: " + ", ".join(REQUIRED_COLUMNS) + ". Optional: date."
        )
        if up is not None:
            try:
                raw = pd.read_csv(up)
                source_name = up.name
            except (ValueError, OSError) as exc:  # unreadable file
                st.error(f"Could not read that file: {exc}")
    else:
        template = pd.DataFrame(
            [
                {
                    "campaign": "My campaign",
                    "channel": "Google Ads",
                    "spend": 500.0,
                    "impressions": 40000,
                    "clicks": 900,
                    "conversions": 20,
                    "revenue": 1800.0,
                }
            ]
        )
        raw = template
        source_name = "manual entry"

    st.html('<div class="eyebrow">Decision rules</div>')
    min_roas = st.number_input(
        "Break-even ROAS",
        0.0,
        20.0,
        1.0,
        0.1,
        help="Below this, a campaign returns less revenue than it costs.",
    )
    target_roas = st.number_input("Target ROAS (scale above)", 0.0, 50.0, 3.0, 0.5)
    low_ctr = st.number_input("Low CTR flag (%)", 0.0, 100.0, 1.0, 0.1) / 100
    min_spend = st.number_input("Min. spend to judge ($)", 0.0, 1e7, 100.0, 50.0)

    with st.expander("Custom benchmarks (optional)"):
        st.caption("Leave at 0 to use the median campaign in your data.")
        bm_cpc = st.number_input("Benchmark CPC ($)", 0.0, 1000.0, 0.0, 0.1)
        bm_cpa = st.number_input("Benchmark CPA ($)", 0.0, 100000.0, 0.0, 1.0)

if mode == "Enter manually":
    st.subheader("Campaign input")
    raw = st.data_editor(raw, num_rows="dynamic", width="stretch", key="manual")

if raw is None:
    st.info("Upload a CSV, or pick **Use sample data** in the sidebar to try it out.")
    st.stop()

if min_roas > target_roas:
    st.error("Break-even ROAS can't be higher than the target ROAS.")
    st.stop()

th = Thresholds(
    min_roas=min_roas,
    target_roas=target_roas,
    low_ctr=low_ctr,
    min_spend_to_judge=min_spend,
)
overrides = {"cpc": bm_cpc or None, "cpa": bm_cpa or None}

try:
    raw.columns = [str(c).strip().lower().replace(" ", "_") for c in raw.columns]
    if raw.columns.duplicated().any():
        raise DataValidationError("Use unique column names.")
    for name in ("campaign", "channel"):
        if (
            name in raw
            and raw[name].astype("string").fillna("").str.strip().eq("").any()
        ):
            raise DataValidationError(f"Every row needs a {name}.")
    for name in NUMERIC_COLUMNS:
        if name in raw:
            values = pd.to_numeric(
                raw[name].astype(str).str.replace(r"[$,\s]", "", regex=True),
                errors="coerce",
            )
            if (
                values.isna().any()
                or not np.isfinite(values).all()
                or (values < 0).any()
            ):
                raise DataValidationError(
                    f"Use finite, nonnegative numbers for {name} in every row."
                )
    r = analyze(raw, th, st.session_state.get("share", 50) / 100, overrides)
except DataValidationError as exc:
    st.error(f"Problem with the data: {exc}")
    st.stop()

for w in r["warnings"]:
    st.warning(w)


def money(v):
    return (
        "—"
        if v is None or pd.isna(v)
        else (f"-${abs(v):,.0f}" if v < 0 else f"${v:,.0f}")
    )


title, actions = st.columns([4, 1], vertical_alignment="center")
with title:
    dates = r["df"].get("date", pd.Series(dtype="datetime64[ns]")).dropna()
    period = (
        f"{dates.min():%b %d} – {dates.max():%b %d, %Y}" if len(dates) else "All rows"
    )
    st.html('<div class="eyebrow">Marketing analytics</div>')
    st.title("Campaign performance")
    st.caption(
        f"{'Sample data' if mode == 'Use sample data' else source_name}  ·  {period}  ·  {len(r['channels'])} channels"
    )
with actions:
    if st.button(
        "Save run", icon=":material/bookmark_add:", type="primary", width="stretch"
    ):
        run_id = save_run(r, source_name)
        st.toast(f"Run #{run_id} saved to History.")
tab_overview, tab_actions, tab_budget, tab_data, tab_history = st.tabs(
    ["Overview", "Diagnosis & actions", "Budget scenario", "Data & export", "History"]
)

with tab_overview:
    overview(r, target_roas, min_roas)

with tab_actions:
    st.caption(
        "Diagnoses are **hypotheses to test**, not proven causes. "
        f"Benchmarks: CTR {r['benchmarks'].ctr:.2%}, CPC ${r['benchmarks'].cpc:,.2f}, "
        f"conversion rate {r['benchmarks'].conv_rate:.2%}, CPA ${r['benchmarks'].cpa:,.2f}."
    )
    order = {"Pause": 0, "Fix": 1, "Scale": 2, "Keep": 3, "Not enough data": 4}
    selected = st.multiselect("Filter by recommendation", list(order))
    for f in sorted(r["findings"], key=lambda f: order.get(f.status, 9)):
        if selected and f.status not in selected:
            continue
        diags = r["diagnoses"].get(f.campaign, [])
        with st.expander(
            f"**{f.status}** · {f.campaign}"
            + (f" · {len(diags)} issue(s)" if diags else ""),
            expanded=f.status in ("Pause", "Fix"),
        ):
            st.write(" ".join(f.reasons))
            for d in diags:
                st.markdown(f"**{d.issue}**: {d.evidence}  \n➜ *Try:* {d.experiment}")

# ---------------- budget ----------------
with tab_budget:
    st.write(
        "Move part of the budget from **Pause** campaigns to **Scale** campaigns. Total spend stays the same."
    )
    shift = (
        st.slider(
            "Share of paused budget to move", 0, 100, 50, 5, key="share", format="%d%%"
        )
        / 100
    )
    plan = r["plan"]
    moved = plan[plan["change"].abs() > 0.5][
        ["campaign", "status", "spend", "new_spend", "change"]
    ]
    if moved.empty:
        st.info(
            "Increase the share to model a shift."
            if shift == 0
            else "No transfers above $0.50 at this setting. Check the Pause and Scale groups."
        )
    else:
        plot(
            px.bar(
                moved,
                x="change",
                y="campaign",
                orientation="h",
                color="status",
                color_discrete_map={"Scale": "#079d8a", "Pause": "#e56472"},
                labels={"change": "Budget change ($)", "campaign": ""},
            ),
            "shift_chart",
        )
        st.dataframe(
            moved.style.format(
                {"spend": "${:,.0f}", "new_spend": "${:,.0f}", "change": "{:+,.0f}"}
            ),
            width="stretch",
            hide_index=True,
        )
        gain = plan["projected_revenue"].sum() - plan["current_revenue"].sum()
        st.metric("Estimated revenue change (upper bound)", money(gain))
        st.caption(
            "Scenario, not a forecast: assumes each campaign keeps its current ROAS. "
            "Real returns usually shrink as spend grows, so test changes gradually."
        )

# ---------------- data / export ----------------
with tab_data:
    status = {f.campaign: f.status for f in r["findings"]}
    table = r["campaigns"].assign(recommendation=r["campaigns"]["campaign"].map(status))
    st.dataframe(
        table.style.format(
            {
                "spend": "${:,.0f}",
                "revenue": "${:,.0f}",
                "profit": "${:,.0f}",
                "ctr": "{:.2%}",
                "cpc": "${:,.2f}",
                "cpm": "${:,.2f}",
                "conv_rate": "{:.2%}",
                "cpa": "${:,.2f}",
                "roas": "{:.2f}x",
                "roi": "{:.1%}",
                "impressions": "{:,.0f}",
                "clicks": "{:,.0f}",
                "conversions": "{:,.0f}",
            },
            na_rep="—",
        ),
        width="stretch",
        hide_index=True,
    )
    c1, c2 = st.columns(2)
    c1.download_button(
        "Metrics CSV",
        table.round(4).to_csv(index=False),
        "campaign_metrics.csv",
        "text/csv",
        icon=":material/download:",
        on_click="ignore",
    )

    def report():
        return build_html(source=source_name, thresholds=th, **r)

    c2.download_button(
        "HTML report",
        report,
        "campaign_report.html",
        "text/html",
        icon=":material/download:",
        on_click="ignore",
    )
    st.caption(
        f"The report uses the current budget shift of {shift:.0%}. ROI excludes non-ad costs."
    )

with tab_history:
    runs = load_runs()
    if not runs:
        st.info("No saved runs yet. Use **Save run** above to store a summary locally.")
    else:
        hist = pd.DataFrame(runs)
        st.dataframe(
            hist[
                [
                    "id",
                    "run_at",
                    "source",
                    "spend",
                    "revenue",
                    "roas",
                    "cpa",
                    "campaigns",
                ]
            ],
            width="stretch",
            hide_index=True,
        )
        if len(hist) > 1:
            st.plotly_chart(
                px.line(
                    hist.sort_values("id"),
                    x="id",
                    y="roas",
                    hover_data=["run_at"],
                    labels={"id": "Run", "roas": "ROAS"},
                    markers=True,
                    title="ROAS across saved runs",
                ),
                width="stretch",
            )
