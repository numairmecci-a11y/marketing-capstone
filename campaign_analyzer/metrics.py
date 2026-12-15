"""Marketing performance metrics.

All ratio metrics return NaN (not an error) when the denominator is zero,
so a campaign with no clicks simply has no CPC instead of crashing the tool.
"""

from __future__ import annotations

import math

import pandas as pd


def safe_divide(numerator, denominator):
    """Divide, returning NaN (not an error) wherever the denominator is 0.

    Works on single numbers or on pandas columns (uses only pandas + the standard library).
    """
    if not isinstance(numerator, pd.Series) and not isinstance(denominator, pd.Series):
        den = float(denominator)
        return math.nan if den == 0 else float(numerator) / den
    num = pd.Series(numerator, dtype="float64")
    den = pd.Series(denominator, dtype="float64")
    return num / den.where(den != 0)


def add_metrics(df: pd.DataFrame) -> pd.DataFrame:
    """Add CTR, CPC, conversion rate, CPA, ROAS, ROI and profit columns."""
    out = df.copy()
    out["ctr"] = safe_divide(out["clicks"], out["impressions"])          # click-through rate
    out["cpc"] = safe_divide(out["spend"], out["clicks"])                # cost per click
    out["cpm"] = safe_divide(out["spend"] * 1000, out["impressions"])    # cost per 1,000 impressions
    out["conv_rate"] = safe_divide(out["conversions"], out["clicks"])    # conversion rate
    out["cpa"] = safe_divide(out["spend"], out["conversions"])           # cost per acquisition
    out["roas"] = safe_divide(out["revenue"], out["spend"])              # return on ad spend
    # "profit" here is revenue minus ad spend only (product costs are not in the data),
    # so ROI is a return on ad spend, not true business profit.
    out["profit"] = out["revenue"] - out["spend"]
    out["roi"] = safe_divide(out["profit"], out["spend"])                # return on ad investment
    return out


def summarize_by(df: pd.DataFrame, key: str) -> pd.DataFrame:
    """Total the raw numbers per group, then recompute ratios.

    Ratios must be recomputed from totals (not averaged), otherwise small
    campaigns would distort the result.
    """
    totals = (
        df.groupby(key, as_index=False)[
            ["spend", "impressions", "clicks", "conversions", "revenue"]
        ].sum()
    )
    return add_metrics(totals).sort_values("roas", ascending=False, na_position="last")


def overall_totals(df: pd.DataFrame) -> dict:
    t = df[["spend", "impressions", "clicks", "conversions", "revenue"]].sum()
    row = add_metrics(pd.DataFrame([t])).iloc[0]
    return {k: (None if pd.isna(v) else float(v)) for k, v in row.items()}
