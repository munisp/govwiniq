"""Evaluate historical readiness against delayed outcomes. Never send proposals to a model."""

import datetime as dt, json, math, csv, sys
from collections import defaultdict


def summarize(rows):
    total = len(rows)
    wins = sum(x["outcome"] == "Won" for x in rows)
    if not total:
        return dict(awards=0, wins=0, rate=None, wilson95=None)
    p = wins / total
    z = 1.95996398454
    center = p + z * z / (2 * total)
    radius = z * math.sqrt((p * (1 - p) + z * z / (4 * total)) / total)
    return dict(
        awards=total,
        wins=wins,
        rate=round(p, 4),
        wilson95=[
            round((center + sign * radius) / (1 + z * z / total), 4) for sign in (-1, 1)
        ],
    )


def evaluate(records):
    by_group = defaultdict(list)
    seen = set()
    rows = []
    for r in records:
        r = {**r, "id": r["id"].strip()}
        if not r["id"] or r["id"] in seen:
            raise ValueError("Missing or duplicate submission")
        seen.add(r["id"])
        if r["outcome"] not in ("Won", "Lost", "Submitted", "No bid"):
            raise ValueError("Unknown outcome")
        if r["outcome"] not in ("Won", "Lost"):
            continue
        signed, submitted, decided = [
            dt.datetime.fromisoformat(r[k]) for k in ("scored", "submitted", "decided")
        ]
        if (
            not all(v.tzinfo for v in (signed, submitted, decided))
            or not signed <= submitted < decided
        ):
            raise ValueError(
                "Require time-stamped pre-submission scores and later outcomes"
            )
        score = float(r["readiness"])
        if not 0 <= score <= 100:
            raise ValueError("Invalid readiness")
        row = dict(outcome=r["outcome"], score=score)
        rows.append(row)
        for k in ("agency", "set_aside", "value_band", "incumbent"):
            if not r[k].strip():
                raise ValueError("Missing comparison group")
        by_group[
            tuple(
                r[k].strip().casefold()
                for k in ("agency", "set_aside", "value_band", "incumbent")
            )
        ].append(row)
    matched = 0
    delta = 0
    for items in by_group.values():
        high = summarize([r for r in items if r["score"] >= 80])
        low = summarize([r for r in items if r["score"] < 80])
        weight = min(high["awards"], low["awards"])
        if weight:
            matched += weight
            delta += weight * (high["rate"] - low["rate"])
    return dict(
        overall=summarize(rows),
        excluded=len(seen) - len(rows),
        groups=len(by_group),
        below_80=summarize([r for r in rows if r["score"] < 80]),
        at_least_80=summarize([r for r in rows if r["score"] >= 80]),
        matched_pairs=matched,
        matched_rate_difference=round(delta / matched, 4) if matched else None,
        interpretation="Retrospective association only. Readiness is not an award probability.",
    )


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8-sig", newline="") as f:
        print(json.dumps(evaluate(csv.DictReader(f)), indent=2))
