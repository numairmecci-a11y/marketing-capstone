"""Map diagnostic evidence to actionable experiments."""
ACTIONS = {
    "ctr": ("Test creative", "A/B test one headline or visual at a time; compare CTR."),
    "cpc": ("Review targeting", "Test audience segments and placements; compare CPC and downstream CPA."),
    "conversion_rate": ("Audit conversion funnel", "Verify tracking, mobile landing page speed, offer clarity and checkout; test one change."),
    "cpa": ("Improve acquisition efficiency", "Compare segments by CPA and conversion quality before shifting budget."),
    "roas": ("Review return on spend", "Check revenue attribution, margins and campaign mix before reallocating spend."),
    "sample": ("Gather more evidence", "Collect more observations before making major changes."),
}

def action_plan(findings):
    result = []
    seen = set()
    for finding in findings:
        metric = finding["metric"]
        if metric in seen or metric not in ACTIONS:
            continue
        seen.add(metric)
        title, action = ACTIONS[metric]
        result.append({**finding, "title": title, "action": action})
    return result
