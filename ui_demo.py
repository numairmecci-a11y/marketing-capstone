"""Temporary standalone UI adapter. Replace with Habib's analytics API after integration."""
import pandas as pd

REQUIRED = ["campaign", "impressions", "clicks", "spend", "conversions"]

def prepare(frame):
    frame = frame.copy()
    frame.columns = frame.columns.str.strip().str.lower()
    missing = set(REQUIRED) - set(frame.columns)
    if missing:
        raise ValueError("Missing columns: " + ", ".join(sorted(missing)))
    if frame.empty:
        raise ValueError("Add at least one campaign.")
    if frame["campaign"].isna().any() or frame["campaign"].astype(str).str.strip().eq("").any():
        raise ValueError("Every row needs a campaign name.")
    for col in REQUIRED[1:] + ["revenue"]:
        if col not in frame:
            frame[col] = float("nan")
        original = frame[col]
        numeric = pd.to_numeric(original, errors="coerce")
        if (original.notna() & numeric.isna()).any() or numeric.isin([float("inf"), -float("inf")]).any() or (numeric < 0).any():
            raise ValueError(f"{col} must contain finite nonnegative numbers.")
        if col != "revenue" and numeric.isna().any():
            raise ValueError(f"{col} cannot be blank.")
        frame[col] = numeric
    if (frame["clicks"] > frame["impressions"]).any():
        raise ValueError("Clicks cannot exceed impressions for this demo schema.")
    for col in ("clicks", "impressions", "conversions"):
        if (frame[col] % 1 != 0).any():
            raise ValueError(f"{col} must be whole numbers.")
    def ratio(a,b):
        return frame[a].div(frame[b].where(frame[b] > 0))
    frame["ctr"] = ratio("clicks","impressions")
    frame["cpc"] = ratio("spend","clicks")
    frame["cpm"] = 1000 * ratio("spend","impressions")
    frame["cpa"] = ratio("spend","conversions")
    frame["conversion_rate"] = ratio("conversions","clicks")
    frame["roas"] = ratio("revenue","spend")
    return frame
