"""CampaignDoctor browser interface for the original Python analyzer."""
from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np
import pandas as pd
import plotly.express as px
import streamlit as st
from campaign_analyzer.cli import analyze
from campaign_analyzer.insights import Thresholds
from campaign_analyzer.loader import DataValidationError
from campaign_analyzer.report import build_html

SAMPLE = Path(__file__).resolve().parent / "data/sample_campaigns.csv"
COLORS = {"Scale":"#16805D","Keep":"#3976B8","Fix":"#C48A20","Pause":"#C84949","Not enough data":"#788692"}
st.set_page_config(page_title="CampaignDoctor",page_icon="📈",layout="wide")

def fmt(v, spec=",.2f"):
    return "—" if v is None or pd.isna(v) else format(v,spec)

def run_analysis(raw, thresholds, shift):
    # Prevent invalid revenue from silently turning into a pause recommendation.
    normalized = raw.copy()
    normalized.columns = [str(c).strip().lower().replace(" ","_") for c in normalized.columns]
    if normalized.columns.duplicated().any():
        raise DataValidationError("Column names must be unique.")
    for col in ["spend","impressions","clicks","conversions","revenue"]:
        if col in normalized:
            clean = pd.to_numeric(normalized[col].astype(str).str.replace(r"[$,\s]","",regex=True),errors="coerce")
            if not np.isfinite(clean.to_numpy(dtype=float)).all() or (clean < 0).any():
                raise DataValidationError(f"{col}: enter finite, nonnegative numbers; missing values are not zero.")
    for col in ["campaign","channel"]:
        if col in normalized and (normalized[col].isna().any() or normalized[col].astype(str).str.strip().eq("").any()):
            raise DataValidationError(f"{col}: every row must have a value.")
    if {"clicks","impressions"} <= set(normalized):
        if (pd.to_numeric(normalized["clicks"].astype(str).str.replace(r"[$,\s]","",regex=True)) > pd.to_numeric(normalized["impressions"].astype(str).str.replace(r"[$,\s]","",regex=True))).any():
            raise DataValidationError("Clicks cannot exceed impressions in this input schema.")
    with TemporaryDirectory() as folder:
        path = Path(folder)/"campaigns.csv"
        raw.to_csv(path,index=False)
        return analyze(str(path),thresholds,shift)

st.title("CampaignDoctor")
st.caption("MARKETING INTELLIGENCE  /  Campaign performance and budget decisions")
st.sidebar.title("Workspace")
page = st.sidebar.radio("Navigation",["Overview","Import data","Campaigns","Budget planner","Reports"])
st.sidebar.subheader("Business targets")
minimum = st.sidebar.number_input("Minimum ROAS", min_value=0.01,value=1.0,step=.1)
target = st.sidebar.number_input("Scale target ROAS",min_value=0.01,value=3.0,step=.1)
low_ctr = st.sidebar.number_input("Low CTR threshold (%)", min_value=0.0,max_value=100.0,value=1.0)/100
min_spend = st.sidebar.number_input("Minimum spend to evaluate",min_value=0.01,value=100.0)
shift = st.sidebar.slider("Paused budget to redistribute (%)",0,100,50)/100
st.sidebar.caption("Illustrative targets. Adjust to your actual goals and margins.")
if "raw" not in st.session_state:
    st.session_state.raw = pd.read_csv(SAMPLE)
    st.session_state.source = "Synthetic sample data"
    st.session_state.editor_version = 0
if minimum > target:
    st.error("Scale target ROAS must be at least the minimum ROAS.")
    st.stop()
thresholds = Thresholds(min_roas=minimum,target_roas=target,low_ctr=low_ctr,min_spend_to_judge=min_spend)

if page == "Import data":
    st.header("Import campaign data")
    st.write("Upload a CSV or edit the table. Revenue is required; use one currency (USD in this interface) and comparable attribution periods.")
    st.caption("Required: campaign, channel, spend, impressions, clicks, conversions, revenue. Optional: date.")
    uploaded = st.file_uploader("Campaign CSV",type="csv")
    if uploaded and st.button("Analyze uploaded CSV"):
        try:
            raw = pd.read_csv(uploaded)
            run_analysis(raw,thresholds,shift)
            st.session_state.raw = raw
            st.session_state.source = uploaded.name
            st.session_state.editor_version += 1
            st.success("Data loaded.")
        except (ValueError,UnicodeError,pd.errors.ParserError) as exc:
            st.error(str(exc))
    if st.button("Restore synthetic sample"):
        st.session_state.raw = pd.read_csv(SAMPLE)
        st.session_state.source = "Synthetic sample data"
        st.session_state.editor_version += 1
    edited = st.data_editor(st.session_state.raw,num_rows="dynamic",key=f"edit_{st.session_state.editor_version}",hide_index=True)
    if st.button("Apply manual edits"):
        try:
            run_analysis(edited,thresholds,shift)
            st.session_state.raw = edited
            st.session_state.source = "Manual campaign data"
            st.success("Changes applied.")
        except ValueError as exc:
            st.error(str(exc))
    st.download_button("Download example CSV",SAMPLE.read_bytes(),"sample_campaigns.csv","text/csv")

try:
    result = run_analysis(st.session_state.raw,thresholds,shift)
except ValueError as exc:
    st.error(str(exc))
    st.stop()
st.caption("Dataset: "+st.session_state.source)
for warning in result["warnings"]:
    st.warning(warning)
totals = result["totals"]
campaigns = result["campaigns"].copy()
campaigns["recommendation"] = campaigns.campaign.map({f.campaign:f.status for f in result["findings"]})
channels = result["channels"]
st.caption("Financial note: ROI and revenue less ad spend exclude product and operating costs. Recommendations are hypotheses, not automatic changes.")

if page == "Overview":
    st.header("Performance overview")
    a,b,c,d=st.columns(4)
    a.metric("Ad spend","$"+fmt(totals["spend"]))
    b.metric("Revenue","$"+fmt(totals["revenue"]))
    c.metric("ROAS",fmt(totals["roas"],".2f")+"x")
    d.metric("Conversions",fmt(totals["conversions"],",.0f"))
    a,b,c,d=st.columns(4)
    a.metric("CTR",fmt(totals["ctr"],".2%"))
    b.metric("CPC","$"+fmt(totals["cpc"]))
    c.metric("CPA","$"+fmt(totals["cpa"]))
    d.metric("Ad-spend ROI",fmt(totals["roi"],".1%"))
    left,right=st.columns(2)
    with left:
        st.plotly_chart(px.bar(channels,x="channel",y=["spend","revenue"],barmode="group",title="Spend vs. revenue by channel",color_discrete_sequence=["#90A5B5","#167D79"]),use_container_width=True)
    with right:
        st.plotly_chart(px.bar(campaigns.sort_values("roas"),x="roas",y="campaign",orientation="h",color="recommendation",color_discrete_map=COLORS,title="Campaign return on ad spend"),use_container_width=True)
    st.subheader("Decision summary")
    st.dataframe(campaigns[["campaign","channel","spend","revenue","roas","recommendation"]],hide_index=True,use_container_width=True)
    if "date" in result["df"] and result["df"]["date"].notna().any():
        weekly=result["df"].dropna(subset=["date"]).set_index("date").resample("W")[["spend","revenue"]].sum().reset_index()
        st.plotly_chart(px.line(weekly,x="date",y=["spend","revenue"],title="Weekly trend"),use_container_width=True)
elif page == "Campaigns":
    st.header("Campaign decisions")
    selection=st.multiselect("Recommendation",list(COLORS),default=list(COLORS))
    view=campaigns[campaigns.recommendation.isin(selection)]
    st.dataframe(view,hide_index=True,use_container_width=True)
    for finding in result["findings"]:
        if finding.status in selection:
            with st.container(border=True):
                st.subheader(f"{finding.status} · {finding.campaign}")
                for reason in finding.reasons:
                    st.write(reason)
elif page == "Budget planner":
    st.header("Budget reallocation")
    st.warning("Scenario only. Assumes historical ROAS stays constant as spending changes; actual results may differ substantially.")
    plan=result["plan"]
    a,b,c=st.columns(3)
    a.metric("Original budget","$"+fmt(plan.spend.sum()))
    b.metric("Proposed budget","$"+fmt(plan.new_spend.sum()))
    c.metric("Scenario revenue change","$"+fmt(plan.projected_revenue.sum()-plan.current_revenue.sum()))
    st.plotly_chart(px.bar(plan,x="campaign",y=["spend","new_spend"],barmode="group",title="Current vs. suggested spend"),use_container_width=True)
    st.dataframe(plan,hide_index=True,use_container_width=True)
elif page == "Reports":
    st.header("Export analysis")
    st.download_button("Download campaign metrics",campaigns.to_csv(index=False),"campaign_metrics.csv","text/csv")
    st.download_button("Download budget plan",result["plan"].to_csv(index=False),"budget_plan.csv","text/csv")
    if st.button("Generate HTML report"):
        report=build_html(source=st.session_state.source,thresholds=thresholds,**result)
        st.session_state.report=report
        st.session_state.report_signature=(st.session_state.raw.to_csv(index=False),minimum,target,low_ctr,min_spend,shift,st.session_state.source)
    signature=(st.session_state.raw.to_csv(index=False),minimum,target,low_ctr,min_spend,shift,st.session_state.source)
    if st.session_state.get("report_signature")==signature:
        st.download_button("Download HTML report",st.session_state.report,"campaign_report.html","text/html")
        st.success("Report is ready.")
