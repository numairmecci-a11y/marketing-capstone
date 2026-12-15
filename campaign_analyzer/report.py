"""Build a single self-contained HTML report (charts embedded as images)."""

from __future__ import annotations

import base64
import html
import io
from datetime import datetime

import pandas as pd
import seaborn.objects as so

from .insights import Finding

STATUS_COLORS = {
    "Scale": "#1b7f3b",
    "Keep": "#2f6db5",
    "Fix": "#b7791f",
    "Pause": "#c0392b",
    "Not enough data": "#6b7280",
}

# Charts use seaborn only (one of the course's approved libraries).
THEME = {
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.facecolor": "white", "figure.facecolor": "white",
    "axes.grid": True, "grid.color": "#e5e7eb", "axes.edgecolor": "#9ca3af",
    "font.size": 10,
}
MONEY = so.Continuous().label(like="${x:,.0f}")


def _plot_to_img(plot: so.Plot, alt: str) -> str:
    buf = io.BytesIO()
    plot.theme(THEME).save(buf, format="png", dpi=110, bbox_inches="tight")
    data = base64.b64encode(buf.getvalue()).decode("ascii")
    return f'<img alt="{html.escape(alt)}" src="data:image/png;base64,{data}">'


def chart_spend_vs_revenue(channels: pd.DataFrame) -> str:
    long = channels.melt(id_vars="channel", value_vars=["spend", "revenue"],
                         var_name="metric", value_name="amount")
    long["metric"] = long["metric"].str.title()
    plot = (
        so.Plot(long, x="channel", y="amount", color="metric")
        .add(so.Bar(), so.Dodge())
        .scale(y=MONEY, color=so.Nominal({"Spend": "#9ca3af", "Revenue": "#2f6db5"}))
        .layout(size=(7, 3.6))
        .label(title="Spend vs. revenue by channel", x="", y="", color="")
    )
    return _plot_to_img(plot, "Spend vs. revenue by channel")


def chart_roas(campaigns: pd.DataFrame, findings: list[Finding], target: float, minimum: float) -> str:
    status = {f.campaign: f.status for f in findings}
    data = campaigns.dropna(subset=["roas"]).sort_values("roas", ascending=False).copy()
    data["recommendation"] = data["campaign"].map(status).fillna("Not enough data")
    plot = (
        so.Plot(data, x="roas", y="campaign", color="recommendation")
        .add(so.Bar(), orient="y")
        .scale(color=so.Nominal(STATUS_COLORS), x=so.Continuous().label(like="{x:.0f}x"))
        .layout(size=(7, max(2.5, 0.38 * len(data) + 1)))
        .label(title=f"ROAS by campaign (break-even {minimum:.1f}x, target {target:.1f}x)",
               x="Revenue per $1 spent", y="", color="")
    )
    return _plot_to_img(plot, "ROAS by campaign")


def chart_trend(df: pd.DataFrame) -> str | None:
    if "date" not in df.columns or df["date"].isna().all():
        return None
    dated = df.dropna(subset=["date"])
    weekly = dated.groupby(dated["date"].dt.to_period("W"))[["spend", "revenue"]].sum()
    if len(weekly) < 2:
        return None
    weekly.index = weekly.index.to_timestamp()
    long = weekly.rename(columns=str.title).reset_index().melt(
        id_vars="date", var_name="metric", value_name="amount")
    plot = (
        so.Plot(long, x="date", y="amount", color="metric")
        .add(so.Line(marker="o"))
        .scale(y=MONEY, color=so.Nominal({"Spend": "#9ca3af", "Revenue": "#2f6db5"}))
        .layout(size=(7, 3.2))
        .label(title="Weekly spend and revenue", x="", y="", color="")
    )
    return _plot_to_img(plot, "Weekly spend and revenue")


def _fmt(value, kind: str) -> str:
    if value is None or pd.isna(value):
        return "—"
    if kind == "money":
        sign = "-" if value < 0 else ""
        v = abs(value)
        return f"{sign}${v:,.2f}" if v < 100 else f"{sign}${v:,.0f}"
    if kind == "pct":
        return f"{value:.2%}"
    if kind == "x":
        return f"{value:.2f}x"
    return f"{value:,.0f}"


COLUMNS = [
    ("spend", "Spend", "money"), ("revenue", "Revenue", "money"), ("profit", "Profit", "money"),
    ("clicks", "Clicks", "int"), ("conversions", "Conv.", "int"), ("ctr", "CTR", "pct"),
    ("cpc", "CPC", "money"), ("cpm", "CPM", "money"), ("cpa", "CPA", "money"), ("roas", "ROAS", "x"), ("roi", "ROI", "pct"),
]


def _table(df: pd.DataFrame, label_col: str, extra: dict | None = None) -> str:
    head = f"<th>{label_col.title()}</th>" + "".join(f"<th>{t}</th>" for _, t, _ in COLUMNS)
    if extra:
        head += "<th>Recommendation</th>"
    rows = []
    for _, r in df.iterrows():
        cells = f"<td>{html.escape(str(r[label_col]))}</td>"
        cells += "".join(f"<td>{_fmt(r[c], k)}</td>" for c, _, k in COLUMNS)
        if extra:
            s = extra.get(r[label_col], "")
            cells += f'<td><span class="pill" style="background:{STATUS_COLORS.get(s, "#6b7280")}">{html.escape(s)}</span></td>'
        rows.append(f"<tr>{cells}</tr>")
    return f"<table><thead><tr>{head}</tr></thead><tbody>{''.join(rows)}</tbody></table>"


def build_html(*, source: str, df: pd.DataFrame, campaigns: pd.DataFrame, channels: pd.DataFrame,
               totals: dict, findings: list[Finding], plan: pd.DataFrame, headlines: list[str],
               warnings: list[str], thresholds, diagnoses: dict | None = None, **_ignored) -> str:
    status = {f.campaign: f.status for f in findings}
    order = {"Pause": 0, "Fix": 1, "Scale": 2, "Keep": 3, "Not enough data": 4}

    diagnoses = diagnoses or {}

    def _diag_html(name: str) -> str:
        items = diagnoses.get(name, [])
        if not items:
            return ""
        return '<ul class="diag">' + "".join(
            f"<li><b>{html.escape(d.issue)}</b>: {html.escape(d.evidence)} "
            f"<i>Try: {html.escape(d.experiment)}</i></li>" for d in items) + "</ul>"

    actions = "".join(
        f'<li><span class="pill" style="background:{STATUS_COLORS[f.status]}">{f.status}</span> '
        f"<b>{html.escape(f.campaign)}</b>: {html.escape(' '.join(f.reasons))}{_diag_html(f.campaign)}</li>"
        for f in sorted(findings, key=lambda f: order.get(f.status, 9))
    )

    moved = plan[plan["change"].abs() > 0.5]
    if moved.empty:
        plan_html = "<p>No budget changes suggested: there are no campaigns to both pause and scale.</p>"
    else:
        rows = "".join(
            f"<tr><td>{html.escape(r.campaign)}</td><td>{r.status}</td><td>{_fmt(r.spend, 'money')}</td>"
            f"<td>{_fmt(r.new_spend, 'money')}</td><td>{'+' if r.change > 0 else ''}{_fmt(r.change, 'money')}</td></tr>"
            for r in moved.itertuples()
        )
        gain = plan["projected_revenue"].sum() - plan["current_revenue"].sum()
        plan_html = (
            "<table><thead><tr><th>Campaign</th><th>Status</th><th>Current spend</th><th>Suggested spend</th>"
            f"<th>Change</th></tr></thead><tbody>{rows}</tbody></table>"
            f"<p>Same total budget. Estimated revenue change: <b>{'+' if gain >= 0 else ''}{_fmt(gain, 'money')}</b>. "
            "<i>This estimate assumes each campaign keeps its current ROAS when its budget changes; "
            "real returns usually shrink as spend grows, so treat it as an upper bound and test changes gradually.</i></p>"
        )

    trend = chart_trend(df)
    warn_html = ""
    if warnings:
        warn_html = '<div class="warn"><b>Data notes:</b><ul>' + "".join(
            f"<li>{html.escape(w)}</li>" for w in warnings) + "</ul></div>"

    kpis = "".join(
        f'<div class="kpi"><div class="label">{label}</div><div class="value">{_fmt(totals.get(key), kind)}</div></div>'
        for key, label, kind in [("spend", "Spend", "money"), ("revenue", "Revenue", "money"),
                                 ("profit", "Profit", "money"), ("roas", "ROAS", "x"),
                                 ("cpa", "Cost per conversion", "money"), ("ctr", "CTR", "pct")]
    )

    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Campaign Performance Report</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
body {{ font-family: -apple-system, Segoe UI, Roboto, sans-serif; max-width: 1000px; margin: 2rem auto; padding: 0 1rem; color: #1f2937; }}
h1 {{ margin-bottom: .2rem; }} .sub {{ color: #6b7280; margin-top: 0; }}
h2 {{ border-bottom: 2px solid #e5e7eb; padding-bottom: .3rem; margin-top: 2.2rem; }}
.kpis {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: .8rem; }}
.kpi {{ background: #f3f4f6; border-radius: 8px; padding: .8rem; }}
.kpi .label {{ font-size: .8rem; color: #6b7280; }} .kpi .value {{ font-size: 1.4rem; font-weight: 600; }}
table {{ border-collapse: collapse; width: 100%; font-size: .85rem; margin: .5rem 0; }}
th, td {{ padding: .4rem .5rem; border-bottom: 1px solid #e5e7eb; text-align: right; }}
th:first-child, td:first-child {{ text-align: left; }} th {{ background: #f9fafb; }}
.pill {{ color: white; border-radius: 999px; padding: .1rem .55rem; font-size: .75rem; white-space: nowrap; }}
ul.actions li {{ margin: .45rem 0; }} ul.diag {{ font-size: .85rem; color: #4b5563; margin: .2rem 0 .6rem; }} img {{ max-width: 100%; }}
.warn {{ background: #fff7ed; border-left: 4px solid #f59e0b; padding: .5rem 1rem; margin: 1rem 0; }}
footer {{ color: #9ca3af; font-size: .8rem; margin: 3rem 0 1rem; }}
</style></head><body>
<h1>Campaign Performance Report</h1>
<p class="sub">Source: {html.escape(source)} · {len(df)} rows · {campaigns.shape[0]} campaigns · generated {datetime.now():%B %d, %Y %H:%M}</p>
{warn_html}
<div class="kpis">{kpis}</div>
<h2>Key findings</h2><ul>{''.join(f'<li>{html.escape(h)}</li>' for h in headlines)}</ul>
<h2>What to do next</h2><p class="sub">Diagnoses are hypotheses to test, not proven causes. Benchmarks are your own portfolio averages.</p><ul class="actions">{actions}</ul>
<h2>Suggested budget shift</h2>{plan_html}
<h2>Channels</h2>{chart_spend_vs_revenue(channels)}{_table(channels, 'channel')}
<h2>Campaigns</h2>{chart_roas(campaigns, findings, thresholds.target_roas, thresholds.min_roas)}
{_table(campaigns.sort_values('roas', ascending=False, na_position='last'), 'campaign', status)}
{('<h2>Trend</h2>' + trend) if trend else ''}
<h2>How to read this</h2>
<ul>
<li><b>CTR</b> (click-through rate) = clicks ÷ impressions. <b>CPC</b> = spend ÷ clicks. <b>CPM</b> = cost per 1,000 impressions. <b>CPA</b> = spend ÷ conversions.</li>
<li><b>ROAS</b> (return on ad spend) = revenue ÷ spend. 3.0x means $3 back for every $1 spent.</li>
<li><b>Profit</b> and <b>ROI</b> here count ad spend only: (revenue − ad spend) ÷ ad spend. Product costs and margins are not in the data, so a ROAS above 1.0x does not guarantee real business profit.</li>
<li>Rules used: break-even ROAS {thresholds.min_roas:.1f}x, target ROAS {thresholds.target_roas:.1f}x,
low CTR under {thresholds.low_ctr:.1%}, at least ${thresholds.min_spend_to_judge:,.0f} spend before judging a campaign.</li>
</ul>
<footer>Generated by Campaign Performance Analyzer.</footer>
</body></html>"""
