"""Load and validate campaign data from a CSV export."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

REQUIRED_COLUMNS = [
    "campaign",
    "channel",
    "spend",
    "impressions",
    "clicks",
    "conversions",
    "revenue",
]
NUMERIC_COLUMNS = ["spend", "impressions", "clicks", "conversions", "revenue"]
OPTIONAL_COLUMNS = ["date"]


class DataValidationError(ValueError):
    """Raised when the input file cannot be analyzed."""


def _normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df.columns = [str(c).strip().lower().replace(" ", "_") for c in df.columns]
    return df


def _to_number(series: pd.Series) -> pd.Series:
    """Convert values like '$1,200.50' or '1,000' to numbers."""
    cleaned = (
        series.astype(str)
        .str.replace(r"[\$,\s]", "", regex=True)
        .replace({"": None, "nan": None, "None": None})
    )
    return pd.to_numeric(cleaned, errors="coerce")


def validate(df: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """Clean a raw DataFrame and return (clean_df, warnings).

    Raises DataValidationError if the data cannot be used at all.
    """
    warnings: list[str] = []
    df = _normalize_columns(df)

    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise DataValidationError(
            "Missing required column(s): " + ", ".join(missing)
            + ". Expected: " + ", ".join(REQUIRED_COLUMNS)
        )

    if df.empty:
        raise DataValidationError("The file has no data rows.")

    keep = REQUIRED_COLUMNS + [c for c in OPTIONAL_COLUMNS if c in df.columns]
    df = df[keep].copy()

    df["campaign"] = df["campaign"].astype(str).str.strip()
    # Title-case only all-lowercase names so brands like "TikTok" keep their spelling
    df["channel"] = df["channel"].astype(str).str.strip().map(
        lambda c: c.title() if c.islower() else c
    )

    for col in NUMERIC_COLUMNS:
        original = df[col]
        df[col] = _to_number(original)
        bad = df[col].isna() & original.notna() & (original.astype(str).str.strip() != "")
        if bad.any():
            warnings.append(
                f"{int(bad.sum())} row(s) had non-numeric '{col}' values; treated as 0."
            )
        df[col] = df[col].fillna(0)

    negative = (df[NUMERIC_COLUMNS] < 0).any(axis=1)
    if negative.any():
        warnings.append(f"Dropped {int(negative.sum())} row(s) with negative numbers.")
        df = df[~negative]

    impossible = df["clicks"] > df["impressions"]
    if impossible.any():
        warnings.append(
            f"{int(impossible.sum())} row(s) have more clicks than impressions; check the export."
        )

    blank_name = df["campaign"].isin(["", "nan", "None"])
    if blank_name.any():
        warnings.append(f"Dropped {int(blank_name.sum())} row(s) with no campaign name.")
        df = df[~blank_name]

    if df.empty:
        raise DataValidationError("No valid rows left after cleaning.")

    if "date" in df.columns:
        df["date"] = pd.to_datetime(df["date"], errors="coerce")

    return df.reset_index(drop=True), warnings


def load_csv(path: str | Path) -> tuple[pd.DataFrame, list[str]]:
    path = Path(path)
    if not path.exists():
        raise DataValidationError(f"File not found: {path}")
    try:
        raw = pd.read_csv(path)
    except pd.errors.EmptyDataError as exc:
        raise DataValidationError("The file is empty.") from exc
    return validate(raw)
