"""Command-line entry point.

Usage:
    python -m campaign_analyzer data/sample_campaigns.csv
    python -m campaign_analyzer my_export.csv --target-roas 4 --out reports/q4.html
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .insights import Thresholds, classify_all, headline_insights, reallocate_budget
from .loader import DataValidationError, load_csv
from .metrics import add_metrics, overall_totals, summarize_by
from .report import build_html


def analyze(path: str, thresholds: Thresholds, shift_share: float = 0.5) -> dict:
    """Run the full analysis and return every intermediate result."""
    df, warnings = load_csv(path)
    df = add_metrics(df)
    campaigns = summarize_by(df, "campaign")
    # keep each campaign's channel (first one seen) for display
    channel_of = df.groupby("campaign")["channel"].first()
    campaigns.insert(1, "channel", campaigns["campaign"].map(channel_of))
    channels = summarize_by(df, "channel")
    totals = overall_totals(df)
    findings = classify_all(campaigns, thresholds)
    plan = reallocate_budget(campaigns, findings, shift_share)
    headlines = headline_insights(campaigns, channels, totals, findings)
    return dict(df=df, warnings=warnings, campaigns=campaigns, channels=channels,
                totals=totals, findings=findings, plan=plan, headlines=headlines)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="campaign_analyzer",
        description="Analyze ad campaign performance from a CSV and produce an HTML report.",
    )
    p.add_argument("csv", help="CSV with columns: campaign, channel, spend, impressions, clicks, conversions, revenue (optional: date)")
    p.add_argument("--out", default="reports/report.html", help="Where to write the HTML report")
    p.add_argument("--csv-out", help="Optional: also save per-campaign metrics as CSV")
    p.add_argument("--min-roas", type=float, default=1.0, help="Break-even ROAS (default 1.0)")
    p.add_argument("--target-roas", type=float, default=3.0, help="Target ROAS for scaling (default 3.0)")
    p.add_argument("--low-ctr", type=float, default=0.01, help="CTR below this is flagged (default 0.01 = 1%%)")
    p.add_argument("--min-spend", type=float, default=100.0, help="Minimum spend before judging a campaign (default 100)")
    p.add_argument("--shift", type=float, default=0.5, help="Share of a paused campaign's budget to move (0-1, default 0.5)")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if not 0 <= args.shift <= 1:
        print("Error: --shift must be between 0 and 1.", file=sys.stderr)
        return 2
    if args.min_roas > args.target_roas:
        print("Error: --min-roas cannot be higher than --target-roas.", file=sys.stderr)
        return 2

    th = Thresholds(min_roas=args.min_roas, target_roas=args.target_roas,
                    low_ctr=args.low_ctr, min_spend_to_judge=args.min_spend)
    try:
        r = analyze(args.csv, th, args.shift)
    except DataValidationError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(build_html(source=Path(args.csv).name, thresholds=th, **r), encoding="utf-8")

    if args.csv_out:
        Path(args.csv_out).parent.mkdir(parents=True, exist_ok=True)
        status = {f.campaign: f.status for f in r["findings"]}
        r["campaigns"].assign(recommendation=r["campaigns"]["campaign"].map(status)).round(4).to_csv(args.csv_out, index=False)

    for w in r["warnings"]:
        print(f"Note: {w}")
    print()
    for line in r["headlines"]:
        print("• " + line)
    print()
    for f in r["findings"]:
        print(f"  [{f.status:^15}] {f.campaign}: {' '.join(f.reasons)}")
    print(f"\nReport saved to {out}")
    if args.csv_out:
        print(f"Metrics saved to {args.csv_out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
