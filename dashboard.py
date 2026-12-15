"""Presentation helpers. All ratios come from the analyzer."""

from base64 import b64encode

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from campaign_analyzer.metrics import summarize_by

PURPLE = "#6356df"
TEAL = "#079d8a"
COLORS = {
    "Scale": TEAL,
    "Keep": PURPLE,
    "Fix": "#ec9e38",
    "Pause": "#e56472",
    "Not enough data": "#97a4bd",
}


def fmt(value, spec):
    return "—" if pd.isna(value) else spec.format(value)


def weekly(df):
    if "date" not in df or not df.date.notna().any():
        return pd.DataFrame()
    dated = df.dropna(subset=["date"]).copy()
    dated["week"] = dated.date.dt.to_period("W").dt.start_time
    return summarize_by(dated, "week").sort_values("week")


def spark(series, color, key):
    if len(series) < 2 or series.isna().any():
        return ""
    lo, hi = series.min(), series.max()
    points = " ".join(
        f"{i * 200 / (len(series) - 1):.1f},{35 - 30 * (v - lo) / (hi - lo) if hi > lo else 20:.1f}"
        for i, v in enumerate(series)
    )
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" aria-hidden="true" viewBox="0 0 200 40" preserveAspectRatio="none">
    <defs><linearGradient id="shade{key}" x2="0" y2="1"><stop stop-color="{color}" stop-opacity=".22"/><stop offset="1" stop-color="{color}" stop-opacity=".01"/></linearGradient></defs>
    <polygon points="0,40 {points} 200,40" fill="url(#shade{key})"/>
    <polyline points="{points}" pathLength="1" stroke="{color}" stroke-width="2.4" fill="none" stroke-linejoin="round" vector-effect="non-scaling-stroke"/></svg>"""
    data = b64encode(svg.encode()).decode()
    return f'<img class="spark" alt="" src="data:image/svg+xml;base64,{data}">'


def cards(t, wk, target):
    with st.container(key="kpis"):
        items = [
            (
                "Revenue",
                "revenue",
                "${:,.0f}",
                PURPLE,
                "After ad spend",
                fmt(t["profit"], "${:,.0f}"),
            ),
            (
                "Ad spend",
                "spend",
                "${:,.0f}",
                "#3885d8",
                "Avg. CPC",
                fmt(t["cpc"], "${:,.2f}"),
            ),
            ("ROAS", "roas", "{:.2f}×", TEAL, "Scale target", f"{target:.2f}×"),
            (
                "Conversions",
                "conversions",
                "{:,.0f}",
                "#e58a36",
                "Avg. CPA",
                fmt(t["cpa"], "${:,.2f}"),
            ),
        ]
        for col, (title, key, spec, color, label, value) in zip(st.columns(4), items):
            with col.container(key="card_" + key, gap=None):
                st.metric(
                    title,
                    fmt(t[key], spec),
                    help="Weekly trend for dated rows, when available. Totals include all rows.",
                )
                line = spark(wk[key], color, key) if not wk.empty else ""
                st.html(
                    line
                    + f'<div class="detail"><span>{label}</span><b>{value}</b></div>'
                )


def plot(fig, key, height=285):
    fig.update_layout(
        height=height,
        margin=dict(l=6, r=10, b=4, t=12),
        font=dict(family="Arial", size=12, color="#52617c"),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        hoverlabel=dict(bgcolor="#19213e", font_color="white"),
        legend=dict(orientation="h", y=-0.16, x=0),
        transition_duration=350,
    )
    fig.update_yaxes(gridcolor="#edf0f6", zeroline=False, automargin=True)
    fig.update_xaxes(showgrid=False, automargin=True)
    st.plotly_chart(
        fig,
        key=key,
        width="stretch",
        theme=None,
        config={"displayModeBar": False, "scrollZoom": False},
    )


def overview(r, target, minimum):
    wk = weekly(r["df"])
    cards(r["totals"], wk, target)
    with st.container(key="charts"):
        left, right = st.columns([1.7, 1])
        with left.container(key="panel_growth"):
            dated = not wk.empty
            view = st.radio(
                "Performance",
                ["Weekly trend", "By channel"] if dated else ["By channel"],
                horizontal=True,
                label_visibility="collapsed",
            )
            trend = view == "Weekly trend"
            frame = wk if trend else r["channels"]
            fig = go.Figure()
            for metric, color, area in [
                ("revenue", PURPLE, "rgba(99,86,223,.10)"),
                ("spend", TEAL, "rgba(7,157,138,.08)"),
            ]:
                args = dict(
                    y=frame[metric],
                    name=metric.title(),
                    marker_color=color,
                    hovertemplate="$%{y:,.2f}<extra>%{fullData.name}</extra>",
                )
                if trend:
                    fig.add_scatter(
                        x=frame.week,
                        mode="lines+markers",
                        line=dict(width=3),
                        fill="tozeroy",
                        fillcolor=area,
                        **args,
                    )
                else:
                    fig.add_bar(x=frame.channel, **args)
            fig.update_layout(hovermode="x unified", barcornerradius=5)
            fig.update_yaxes(tickprefix="$", tickformat="~s")
            plot(fig, "performance")
            t = r["totals"]
            st.caption(
                f"{t['clicks']:,.0f} clicks  ·  {fmt(t['ctr'], '{:.2%}')} CTR  ·  {fmt(t['conv_rate'], '{:.2%}')} conversion rate"
            )
        with right.container(key="panel_mix"):
            st.subheader("Campaign decisions")
            counts = pd.Series([f.status for f in r["findings"]]).value_counts()
            ring = go.Figure(
                go.Pie(
                    labels=counts.index,
                    values=counts.values,
                    hole=0.76,
                    sort=False,
                    marker=dict(
                        colors=[COLORS[s] for s in counts.index],
                        line=dict(color="white", width=4),
                    ),
                    textinfo="none",
                    hovertemplate="%{label} · %{value} (%{percent})<extra></extra>",
                )
            )
            ring.add_annotation(
                text=f"<b>{counts.sum()}</b><br>campaigns",
                showarrow=False,
                font_size=16,
            )
            ring.update_layout(showlegend=False)
            plot(ring, "mix", 180)
            for status, count in counts.items():
                st.html(
                    f'<div style="display:flex;justify-content:space-between;font-size:14px"><span><b style="color:{COLORS[status]}">●</b> &nbsp;{status}</span><b>{count}</b></div>'
                )
    with st.container(key="panel_rank"):
        st.subheader("Return by campaign")
        st.caption(f"Break-even {minimum:.2f}×  ·  Scale target {target:.2f}×")
        statuses = {f.campaign: f.status for f in r["findings"]}
        camp = r["campaigns"].dropna(subset=["roas"]).sort_values("roas")
        if camp.empty:
            st.info("ROAS requires positive spend.")
        else:
            fig = go.Figure(
                go.Bar(
                    y=camp.campaign,
                    x=camp.roas,
                    orientation="h",
                    customdata=camp.campaign.map(statuses),
                    marker_color=[COLORS[statuses[c]] for c in camp.campaign],
                    hovertemplate="%{y} · %{customdata}<br>%{x:.2f}× ROAS<extra></extra>",
                )
            )
            fig.update_yaxes(type="category")
            for x, color in [(minimum, COLORS["Pause"]), (target, TEAL)]:
                fig.add_vline(x=x, line_dash="dot", line_color=color, line_width=1.5)
            plot(fig, "rank", max(240, 32 * len(camp)))
        for line in r["headlines"]:
            st.text(line)
        st.caption("Profit and ROI account for ad spend only.")
