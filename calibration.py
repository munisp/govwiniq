"""Evaluate one authorized workspace export without printing names or bid text."""

import datetime as dt
import json
from pathlib import Path
import sys
from collections import defaultdict
import strategy, growth


def evaluate(path):
    file = Path(path)
    if file.stat().st_size > 8_000_000:
        raise ValueError("Export too large")
    rows = strategy.archive(file.read_text(encoding="utf-8"))
    groups = defaultdict(list)
    for r in rows:
        groups[strategy.norm(r["agency"]), float(r["readiness"]) >= 80].append(r)
    results = []
    for (agency, high), cohort in sorted(groups.items()):
        score = growth.probability(
            cohort,
            dict(agency=agency, eligibility="Eligible", req=[1]),
            dict(rated=1, quality=80 if high else 79),
        )
        if "brier" in score:
            cohort.sort(key=lambda x: dt.datetime.fromisoformat(x["submitted"]))
            cutoff = dt.datetime.fromisoformat(cohort[-30]["submitted"])
            known = [
                x for x in rows if dt.datetime.fromisoformat(x["decided"]) < cutoff
            ]
            baseline = sum(x["outcome"] == "Won" for x in known) / len(known)
            score["portfolio_brier"] = round(
                sum((int(x["outcome"] == "Won") - baseline) ** 2 for x in cohort[-30:])
                / 30,
                4,
            )
            score["improvement"] = round(score["portfolio_brier"] - score["brier"], 4)
        results.append(dict(high_band=high, **score))
    return dict(
        decisions=len(rows),
        cohorts=results,
        eligible=sum(s["estimate"] is not None for s in results),
    )


if __name__ == "__main__":
    report = evaluate(sys.argv[1])
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["eligible"] else 2)
