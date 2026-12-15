"""Explainable campaign diagnostics. Targets are illustrative, not industry benchmarks."""
from math import isfinite

DEFAULT_TARGETS = {"ctr": .02, "cpc": 2.0, "conversion_rate": .03, "cpa": 40.0, "roas": 2.0}

def _number(row, key):
    try:
        value = float(row.get(key))
        return value if isfinite(value) and value >= 0 else None
    except (ValueError, TypeError):
        return None

def diagnose(row, targets=None):
    t = {**DEFAULT_TARGETS, **(targets or {})}
    findings = []
    def add(metric, severity, reason):
        findings.append({"metric": metric, "severity": severity, "reason": reason,
                         "value": _number(row, metric), "target": t.get(metric)})
    impressions, clicks, conversions = (_number(row, k) for k in ("impressions", "clicks", "conversions"))
    ctr, cpc, cvr, cpa, roas = (_number(row, k) for k in ("ctr", "cpc", "conversion_rate", "cpa", "roas"))
    if impressions is None or impressions < 1000:
        add("sample", "info", "Fewer than 1,000 impressions or unknown volume: treat findings cautiously.")
    elif ctr is not None and ctr < t["ctr"]:
        add("ctr", "medium", "CTR is below your target; creative or audience fit may need attention.")
    if clicks is not None and clicks >= 30:
        if cpc is not None and cpc > t["cpc"]:
            add("cpc", "medium", "Cost per click is above your target.")
        if cvr is not None and cvr < t["conversion_rate"]:
            add("conversion_rate", "high", "Conversion rate is below target; investigate the offer, landing page and tracking.")
    else:
        add("sample", "info", "Fewer than 30 clicks or unknown volume: conversion conclusions are premature.")
    if conversions is not None and conversions >= 5 and cpa is not None and cpa > t["cpa"]:
        add("cpa", "high", "Acquisition cost exceeds your target.")
    if roas is not None and conversions is not None and conversions >= 5 and roas < t["roas"]:
        add("roas", "high", "Revenue per unit of ad spend is below target; this is not a profit measure.")
    return sorted(findings, key=lambda f: {"high": 0, "medium": 1, "info": 2}[f["severity"]])
