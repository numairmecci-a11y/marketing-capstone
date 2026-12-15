from pathlib import Path
import pandas as pd
import streamlit as st
import plotly.express as px
from src.diagnostics import diagnose, DEFAULT_TARGETS
from src.recommendations import action_plan
from ui_demo import prepare

st.set_page_config(page_title="CampaignDoctor", page_icon="📊", layout="wide")
st.title("CampaignDoctor")
st.caption("Marketing intelligence • Diagnose smarter. Market better.")
st.sidebar.header("Workspace")
page = st.sidebar.radio("Navigate", ["Dashboard", "Import campaign", "Diagnosis", "Action plan", "Budget scenario", "Export report"])
st.sidebar.caption("Illustrative targets — adjust to your business goals.")
targets = {
    "ctr": st.sidebar.number_input("Target CTR (%)", min_value=0.0, value=2.0)/100,
    "cpc": st.sidebar.number_input("Maximum CPC", min_value=0.0, value=2.0),
    "conversion_rate": st.sidebar.number_input("Target conversion rate (%)", min_value=0.0, value=3.0)/100,
    "cpa": st.sidebar.number_input("Maximum CPA", min_value=0.0, value=40.0),
    "roas": st.sidebar.number_input("Target ROAS", min_value=0.0, value=2.0),
}
if "raw" not in st.session_state:
    st.session_state.raw = pd.read_csv(Path(__file__).parent / "data/demo_campaigns.csv")
if page == "Import campaign":
    st.header("Import campaign data")
    st.caption("Use one currency throughout. Revenue is optional. Each row represents a campaign.")
    upload = st.file_uploader("Upload CSV", type="csv")
    if upload is not None and st.button("Load CSV"):
        try:
            raw = pd.read_csv(upload)
            prepare(raw)
            st.session_state.raw = raw
            st.success("Campaign data loaded.")
        except (ValueError, UnicodeError, pd.errors.ParserError, pd.errors.EmptyDataError) as error:
            st.error(str(error))
    edited = st.data_editor(st.session_state.raw, num_rows="dynamic", key="manual_editor")
    if st.button("Apply manual edits"):
        try:
            prepare(edited)
            st.session_state.raw = edited
            st.success("Campaign data updated.")
        except ValueError as error:
            st.error(str(error))
    st.download_button("Download sample CSV", (Path(__file__).parent / "data/demo_campaigns.csv").read_bytes(), "sample.csv")
try:
    data = prepare(st.session_state.raw)
except ValueError as error:
    st.error(str(error))
    st.stop()

def fmt(value, spec):
    return "—" if pd.isna(value) else format(value, spec)
def total_ratio(a,b):
    if data[a].isna().any() or data[b].isna().any() or data[b].sum() == 0:
        return float("nan")
    return data[a].sum()/data[b].sum()

if page == "Dashboard":
    st.header("Campaign performance")
    cols = st.columns(4)
    cols[0].metric("Total spend", fmt(data.spend.sum(), ",.2f"))
    cols[1].metric("CTR", fmt(total_ratio("clicks","impressions"), ".2%"))
    cols[2].metric("CPA", fmt(total_ratio("spend","conversions"), ",.2f"))
    cols[3].metric("ROAS", fmt(total_ratio("revenue","spend"), ".2f"))
    st.caption("ROAS is unavailable when any campaign revenue is missing. ROI requires additional cost information.")
    st.plotly_chart(px.bar(data, x="campaign", y="spend", color="campaign", title="Campaign spend"), use_container_width=True)
    st.dataframe(data, hide_index=True, use_container_width=True, column_config={
        "ctr": st.column_config.NumberColumn("CTR (decimal)", format="%.4f"),
        "conversion_rate": st.column_config.NumberColumn("Conversion rate (decimal)", format="%.4f")})
elif page in ("Diagnosis", "Action plan"):
    st.header("Campaign diagnosis" if page == "Diagnosis" else "Prioritized action plan")
    st.caption("Rules indicate potential problems, not proven causes. Volume thresholds are illustrative.")
    index = st.selectbox("Campaign", range(len(data)), format_func=lambda i: str(data.iloc[i]["campaign"]))
    row = data.iloc[index]
    findings = diagnose(row, targets)
    if not findings:
        st.info("No configured rules triggered; this does not prove the campaign is healthy.")
    for finding in (findings if page == "Diagnosis" else action_plan(findings)):
        heading = finding.get("title", finding["metric"].replace("_"," ").title())
        with st.container(border=True):
            st.markdown(f"**{heading} — {finding['severity'].upper()}**")
            st.write(finding["reason"])
            if finding["value"] is not None and finding["target"] is not None:
                spec = ".2%" if finding["metric"] in ("ctr", "conversion_rate") else ".2f"
                st.caption(f"Observed: {fmt(finding['value'], spec)} | Target: {fmt(finding['target'], spec)}")
            if "action" in finding:
                st.write(finding["action"])
elif page == "Budget scenario":
    st.header("Budget scenario")
    st.warning("Illustrative scenario only: assumes constant historical CPA, which may not persist at different budgets.")
    index = st.selectbox("Campaign", range(len(data)), format_func=lambda i: str(data.iloc[i]["campaign"]))
    row = data.iloc[index]
    budget = st.number_input("Scenario spend", min_value=0.0, value=float(row["spend"]))
    if pd.isna(row["cpa"]) or row["cpa"] <= 0 or row["conversions"] < 5:
        st.info("Not enough usable acquisition data for a scenario.")
    else:
        st.metric("Illustrative conversions", f"{budget/row['cpa']:.1f}")

elif page == "Export report":
    st.header("Export campaign report")
    st.caption("Download the calculated metrics and an evidence-based action plan. No customer data is sent to external services.")
    st.download_button("Download campaign metrics (CSV)", data.to_csv(index=False), "campaign_metrics.csv", "text/csv")
    report = []
    for _, row in data.iterrows():
        for item in action_plan(diagnose(row, targets)):
            report.append({"campaign": row["campaign"], **item})
    report_df = pd.DataFrame(report, columns=["campaign","metric","severity","reason","value","target","title","action"])
    st.dataframe(report_df, hide_index=True)
    st.download_button("Download action plan (CSV)", report_df.to_csv(index=False), "campaign_actions.csv", "text/csv")
