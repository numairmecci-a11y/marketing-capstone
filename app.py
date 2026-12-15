"""CampaignDoctor: web interface for the Campaign Performance Analyzer.

Run with:  streamlit run app.py
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

from campaign_analyzer.cli import analyze
from campaign_analyzer.insights import Thresholds, reallocate_budget
from campaign_analyzer.loader import REQUIRED_COLUMNS, DataValidationError
from campaign_analyzer.report import STATUS_COLORS, build_html
from campaign_analyzer.storage import load_runs, save_run

SAMPLE = Path(__file__).parent / "data" / "sample_campaigns.csv"

st.set_page_config(page_title="CampaignDoctor", page_icon="📈", layout="wide")
st.title("📈 CampaignDoctor")
st.caption("Upload your ad campaign results and get a diagnosis, an action plan and a budget scenario.")

# ---------------- sidebar: data + settings ----------------
with st.sidebar:
    st.header("1. Data")
    mode = st.radio("Source", ["Use sample data", "Upload CSV", "Enter manually"], label_visibility="collapsed")
    raw: pd.DataFrame | None = None
    source_name = "sample_campaigns.csv"

    if mode == "Use sample data":
        raw = pd.read_csv(SAMPLE)
    elif mode == "Upload CSV":
        up = st.file_uploader("CSV file", type="csv")
        st.caption("Required columns: " + ", ".join(REQUIRED_COLUMNS) + ". Optional: date.")
        if up is not None:
            try:
                raw = pd.read_csv(up)
                source_name = up.name
            except Exception as exc:  # unreadable file
                st.error(f"Could not read that file: {exc}")
    else:
        template = pd.DataFrame([{"campaign": "My campaign", "channel": "Google Ads", "spend": 500.0,
                                  "impressions": 40000, "clicks": 900, "conversions": 20, "revenue": 1800.0}])
        raw = st.data_editor(template, num_rows="dynamic", width="stretch")
        source_name = "manual entry"

    st.header("2. Targets")
    min_roas = st.number_input("Break-even ROAS", 0.0, 20.0, 1.0, 0.1,
                               help="Below this, a campaign returns less revenue than it costs.")
    target_roas = st.number_input("Target ROAS (scale above)", 0.0, 50.0, 3.0, 0.5)
    low_ctr = st.number_input("Low CTR flag (%)", 0.0, 100.0, 1.0, 0.1) / 100
    min_spend = st.number_input("Min. spend to judge ($)", 0.0, 1e7, 100.0, 50.0)

    with st.expander("Custom benchmarks (optional)"):
        st.caption("Leave at 0 to use the median campaign in your data.")
        bm_cpc = st.number_input("Benchmark CPC ($)", 0.0, 1000.0, 0.0, 0.1)
        bm_cpa = st.number_input("Benchmark CPA ($)", 0.0, 100000.0, 0.0, 1.0)

if raw is None:
    st.info("Upload a CSV, or pick **Use sample data** in the sidebar to try it out.")
    st.stop()

if min_roas > target_roas:
    st.error("Break-even ROAS can't be higher than the target ROAS.")
    st.stop()

th = Thresholds(min_roas=min_roas, target_roas=target_roas, low_ctr=low_ctr, min_spend_to_judge=min_spend)
overrides = {"cpc": bm_cpc or None, "cpa": bm_cpa or None}

try:
    r = analyze(raw, th, 0.5, overrides)
except DataValidationError as exc:
    st.error(f"Problem with the data: {exc}")
    st.stop()

for w in r["warnings"]:
    st.warning(w)

t = r["totals"]


def money(v):
    return "—" if v is None or pd.isna(v) else (f"-${abs(v):,.0f}" if v < 0 else f"${v:,.0f}")


tab_overview, tab_actions, tab_budget, tab_data, tab_history = st.tabs(
    ["Overview", "Diagnosis & actions", "Budget scenario", "Data & export", "History"])

# ---------------- overview ----------------
with tab_overview:
    c = st.columns(6)
    c[0].metric("Spend", money(t["spend"]))
    c[1].metric("Revenue", money(t["revenue"]))
    c[2].metric("Revenue − ad spend", money(t["profit"]))
    c[3].metric("ROAS", f"{t['roas']:.2f}x" if t["roas"] is not None else "—")
    c[4].metric("CPA", f"${t['cpa']:,.2f}" if t["cpa"] is not None else "—")
    c[5].metric("CTR", f"{t['ctr']:.2%}" if t["ctr"] is not None else "—")

    for line in r["headlines"]:
        st.markdown(f"- {line}")

    left, right = st.columns(2)
    ch = r["channels"].melt(id_vars="channel", value_vars=["spend", "revenue"], var_name="metric", value_name="amount")
    left.plotly_chart(px.bar(ch, x="channel", y="amount", color="metric", barmode="group",
                             title="Spend vs. revenue by channel",
                             color_discrete_map={"spend": "#9ca3af", "revenue": "#2f6db5"}),
                      width="stretch")

    status = {f.campaign: f.status for f in r["findings"]}
    camp = r["campaigns"].dropna(subset=["roas"]).assign(status=lambda d: d["campaign"].map(status)).sort_values("roas")
    fig = px.bar(camp, x="roas", y="campaign", color="status", orientation="h",
                 title="ROAS by campaign", color_discrete_map=STATUS_COLORS)
    fig.add_vline(x=min_roas, line_dash="dash", line_color="#c0392b")
    fig.add_vline(x=target_roas, line_dash="dash", line_color="#1b7f3b")
    right.plotly_chart(fig, width="stretch")

    if "date" in r["df"].columns and r["df"]["date"].notna().any():
        wk = (r["df"].dropna(subset=["date"]).groupby(r["df"]["date"].dt.to_period("W"))[["spend", "revenue"]]
              .sum().reset_index())
        wk["date"] = wk["date"].dt.to_timestamp()
        st.plotly_chart(px.line(wk, x="date", y=["spend", "revenue"], markers=True, title="Weekly trend"),
                        width="stretch")

# ---------------- diagnosis ----------------
with tab_actions:
    st.caption("Diagnoses are **hypotheses to test**, not proven causes. "
               f"Benchmarks: CTR {r['benchmarks'].ctr:.2%}, CPC ${r['benchmarks'].cpc:,.2f}, "
               f"conversion rate {r['benchmarks'].conv_rate:.2%}, CPA ${r['benchmarks'].cpa:,.2f}.")
    order = {"Pause": 0, "Fix": 1, "Scale": 2, "Keep": 3, "Not enough data": 4}
    for f in sorted(r["findings"], key=lambda f: order.get(f.status, 9)):
        diags = r["diagnoses"].get(f.campaign, [])
        with st.expander(f"**{f.status}** · {f.campaign}" + (f" · {len(diags)} issue(s)" if diags else ""),
                         expanded=f.status in ("Pause", "Fix")):
            st.write(" ".join(f.reasons))
            for d in diags:
                st.markdown(f"**{d.issue}**: {d.evidence}  \n➜ *Try:* {d.experiment}")

# ---------------- budget ----------------
with tab_budget:
    st.write("Move part of the budget from **Pause** campaigns to **Scale** campaigns. Total spend stays the same.")
    shift = st.slider("Share of paused budget to move", 0, 100, 50, 5) / 100
    plan = reallocate_budget(r["campaigns"], r["findings"], shift)
    moved = plan[plan["change"].abs() > 0.5][["campaign", "status", "spend", "new_spend", "change"]]
    if moved.empty:
        st.info("No changes suggested: there are no campaigns to both pause and scale.")
    else:
        st.dataframe(moved.style.format({"spend": "${:,.0f}", "new_spend": "${:,.0f}", "change": "{:+,.0f}"}),
                     width="stretch", hide_index=True)
        gain = plan["projected_revenue"].sum() - plan["current_revenue"].sum()
        st.metric("Estimated revenue change (upper bound)", money(gain))
        st.caption("Scenario, not a forecast: assumes each campaign keeps its current ROAS. "
                   "Real returns usually shrink as spend grows, so test changes gradually.")

# ---------------- data / export ----------------
with tab_data:
    status = {f.campaign: f.status for f in r["findings"]}
    table = r["campaigns"].assign(recommendation=r["campaigns"]["campaign"].map(status))
    st.dataframe(table.style.format({
        "spend": "${:,.0f}", "revenue": "${:,.0f}", "profit": "${:,.0f}", "ctr": "{:.2%}", "cpc": "${:,.2f}",
        "cpm": "${:,.2f}", "conv_rate": "{:.2%}", "cpa": "${:,.2f}", "roas": "{:.2f}x", "roi": "{:.1%}",
        "impressions": "{:,.0f}", "clicks": "{:,.0f}", "conversions": "{:,.0f}"}, na_rep="—"),
        width="stretch", hide_index=True)
    c1, c2, c3 = st.columns(3)
    c1.download_button("⬇️ Metrics CSV", table.round(4).to_csv(index=False), "campaign_metrics.csv", "text/csv")
    c2.download_button("⬇️ HTML report", build_html(source=source_name, thresholds=th, **r),
                       "campaign_report.html", "text/html")
    if c3.button("💾 Save this run to history"):
        run_id = save_run(r, source_name)
        st.success(f"Saved run #{run_id}.")

# ---------------- history ----------------
with tab_history:
    runs = load_runs()
    if not runs:
        st.info("No saved runs yet. Use **Save this run to history** on the Data & export tab.")
    else:
        hist = pd.DataFrame(runs)
        st.dataframe(hist[["id", "run_at", "source", "spend", "revenue", "roas", "cpa", "campaigns"]],
                     width="stretch", hide_index=True)
        if len(hist) > 1:
            st.plotly_chart(px.line(hist.sort_values("id"), x="run_at", y="roas", markers=True,
                                    title="ROAS across saved runs"), width="stretch")
