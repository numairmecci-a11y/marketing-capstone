"""Turn metrics into plain-English findings and budget recommendations."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd


@dataclass
class Thresholds:
    """Business rules. Adjustable from the command line."""

    min_roas: float = 1.0        # below this, the campaign loses money on ad spend
    target_roas: float = 3.0     # at or above this, the campaign is a strong performer
    low_ctr: float = 0.01        # under 1% CTR suggests weak creative or targeting
    min_spend_to_judge: float = 100.0  # too little spend to judge fairly


@dataclass
class Finding:
    campaign: str
    status: str          # "Scale", "Keep", "Fix", "Pause", "Not enough data"
    reasons: list[str] = field(default_factory=list)


def classify(row: pd.Series, th: Thresholds) -> Finding:
    reasons: list[str] = []
    roas = row["roas"]
    ctr = row["ctr"]

    if row["spend"] < th.min_spend_to_judge:
        return Finding(row["campaign"], "Not enough data",
                       [f"Only ${row['spend']:,.0f} spent; need ${th.min_spend_to_judge:,.0f}+ to judge."])

    if row["conversions"] == 0:
        reasons.append(f"Spent ${row['spend']:,.0f} with zero conversions.")
        status = "Pause"
    elif np.isnan(roas) or roas < th.min_roas:
        reasons.append(f"ROAS {roas:.2f}x is below break-even ({th.min_roas:.1f}x); losing ${-row['profit']:,.0f}.")
        status = "Pause"
    elif roas >= th.target_roas:
        reasons.append(f"ROAS {roas:.2f}x beats the {th.target_roas:.1f}x target.")
        status = "Scale"
    else:
        reasons.append(f"ROAS {roas:.2f}x is profitable but under the {th.target_roas:.1f}x target.")
        status = "Keep"

    if not np.isnan(ctr) and ctr < th.low_ctr:
        reasons.append(f"Low CTR ({ctr:.2%}); test new ad creative or targeting.")
        if status == "Keep":
            status = "Fix"

    return Finding(row["campaign"], status, reasons)


def classify_all(campaigns: pd.DataFrame, th: Thresholds) -> list[Finding]:
    return [classify(row, th) for _, row in campaigns.iterrows()]


def reallocate_budget(campaigns: pd.DataFrame, findings: list[Finding],
                      shift_share: float = 0.5) -> pd.DataFrame:
    """Suggest moving budget from 'Pause' campaigns to 'Scale' campaigns.

    `shift_share` of each paused campaign's spend is freed and split among
    scale campaigns in proportion to their ROAS. Total budget stays the same.
    Projected revenue assumes each campaign keeps its current ROAS, which is an
    optimistic simplification and is labelled as such in the report.
    """
    status = {f.campaign: f.status for f in findings}
    plan = campaigns[["campaign", "spend", "roas"]].copy()
    plan["status"] = plan["campaign"].map(status)
    plan["new_spend"] = plan["spend"].astype(float)

    paused = plan["status"] == "Pause"
    scale = plan["status"] == "Scale"

    freed = float((plan.loc[paused, "spend"] * shift_share).sum())
    if freed > 0 and scale.any():
        plan.loc[paused, "new_spend"] = plan.loc[paused, "spend"] * (1 - shift_share)
        weights = plan.loc[scale, "roas"].fillna(0)
        weights = weights / weights.sum() if weights.sum() > 0 else 1 / scale.sum()
        plan.loc[scale, "new_spend"] = plan.loc[scale, "spend"] + freed * weights

    plan["change"] = plan["new_spend"] - plan["spend"]
    roas = plan["roas"].fillna(0)
    plan["current_revenue"] = plan["spend"] * roas
    plan["projected_revenue"] = plan["new_spend"] * roas
    return plan


def headline_insights(campaigns: pd.DataFrame, channels: pd.DataFrame,
                      totals: dict, findings: list[Finding]) -> list[str]:
    lines: list[str] = []
    roas = totals.get("roas")
    if roas is not None:
        lines.append(
            f"Overall: ${totals['spend']:,.0f} spent produced ${totals['revenue']:,.0f} "
            f"in revenue ({roas:.2f}x ROAS, ${totals['profit']:,.0f} profit)."
        )

    judged = channels.dropna(subset=["roas"])
    if len(judged) >= 2:
        best, worst = judged.iloc[0], judged.iloc[-1]
        lines.append(
            f"Best channel: {best['channel']} at {best['roas']:.2f}x ROAS. "
            f"Weakest: {worst['channel']} at {worst['roas']:.2f}x."
        )

    losing = campaigns[campaigns["profit"] < 0]
    if not losing.empty:
        lines.append(
            f"{len(losing)} campaign(s) lost money, ${-losing['profit'].sum():,.0f} in total."
        )

    counts: dict[str, int] = {}
    for f in findings:
        counts[f.status] = counts.get(f.status, 0) + 1
    if counts:
        lines.append("Recommendations: " + ", ".join(f"{v} {k}" for k, v in counts.items()) + ".")
    return lines
