"""Explainable diagnostic rules.

Each diagnosis is a *hypothesis*, not a proven cause: it names the symptom,
shows the evidence (the campaign's number vs. a benchmark) and suggests an
experiment to confirm or fix it.

Benchmarks are the *median campaign* in the user's own data, so the tool works
without industry data and one unusual channel (e.g. very cheap email clicks)
cannot skew every comparison. Users can override any benchmark with their own target.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass
class Diagnosis:
    issue: str
    evidence: str
    experiment: str
    severity: int  # 3 = high, 2 = medium, 1 = low


@dataclass
class Benchmarks:
    ctr: float
    cpc: float
    conv_rate: float
    cpa: float

    @classmethod
    def from_campaigns(cls, campaigns: pd.DataFrame, **overrides) -> "Benchmarks":
        values = {k: campaigns[k].median(skipna=True) for k in ("ctr", "cpc", "conv_rate", "cpa")}
        values.update({k: v for k, v in overrides.items() if v is not None})
        return cls(**{k: (np.nan if v is None else float(v)) for k, v in values.items()})


HIGH_COST = 1.5     # 50% worse than benchmark counts as "high"
LOW_RATE = 0.5      # half the benchmark counts as "low"
MIN_CLICKS = 30     # too few clicks to judge conversion rate


def _ok(x) -> bool:
    return x is not None and not (isinstance(x, float) and np.isnan(x))


def diagnose(row: pd.Series, bm: Benchmarks) -> list[Diagnosis]:
    out: list[Diagnosis] = []
    ctr, cpc, cr, cpa = row["ctr"], row["cpc"], row["conv_rate"], row["cpa"]

    if _ok(ctr) and _ok(bm.ctr) and ctr < bm.ctr * LOW_RATE:
        out.append(Diagnosis(
            "Low click-through rate",
            f"CTR {ctr:.2%} vs. {bm.ctr:.2%} benchmark.",
            "A/B test new headlines, images and offers; check the audience matches the ad.", 2))

    if _ok(cpc) and _ok(bm.cpc) and cpc > bm.cpc * HIGH_COST:
        out.append(Diagnosis(
            "High cost per click",
            f"CPC ${cpc:,.2f} vs. ${bm.cpc:,.2f} benchmark.",
            "Review targeting and bids; narrow the audience or add negative keywords.", 2))

    if (row["clicks"] >= MIN_CLICKS and _ok(ctr) and _ok(bm.ctr) and ctr >= bm.ctr
            and _ok(cr) and _ok(bm.conv_rate) and cr < bm.conv_rate * LOW_RATE):
        out.append(Diagnosis(
            "People click but don't convert",
            f"CTR {ctr:.2%} is at or above benchmark, but conversion rate {cr:.2%} vs. {bm.conv_rate:.2%}.",
            "Check the landing page (speed, message match with the ad, the offer) and confirm conversion tracking works.", 3))

    if row["clicks"] >= MIN_CLICKS and row["conversions"] == 0 and row["spend"] > 0:
        out.append(Diagnosis(
            "No conversions recorded",
            f"{int(row['clicks']):,} clicks and ${row['spend']:,.0f} spent with 0 conversions.",
            "First verify the conversion tracking pixel/tag fires; then test the landing page and offer.", 3))

    if _ok(cpa) and _ok(bm.cpa) and cpa > bm.cpa * HIGH_COST:
        out.append(Diagnosis(
            "High cost per acquisition",
            f"CPA ${cpa:,.2f} vs. ${bm.cpa:,.2f} benchmark.",
            "Work through the funnel: is the cost in clicks (CPC) or in conversion (conversion rate)? Fix the weaker step.", 2))

    if _ok(row["roas"]) and row["roas"] < 1 and row["spend"] > 0:
        out.append(Diagnosis(
            "Revenue below ad spend",
            f"ROAS {row['roas']:.2f}x: ${row['revenue']:,.0f} revenue on ${row['spend']:,.0f} spend.",
            "Check revenue attribution and product margins before scaling; reduce spend while testing fixes.", 3))

    return sorted(out, key=lambda d: -d.severity)


def diagnose_all(campaigns: pd.DataFrame, bm: Benchmarks) -> dict[str, list[Diagnosis]]:
    return {row["campaign"]: diagnose(row, bm) for _, row in campaigns.iterrows()}
