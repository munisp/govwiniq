"""Capture planning, review gates and deterministic decision support."""

import datetime as dt, re, hashlib, json
from collections import Counter
from common import CURRENCIES
from common import text, require, cents, money

UTC = dt.timezone.utc
CLOSED = {"Won", "Lost", "No bid", "Submitted"}


def instant(t):
    now = dt.datetime.now(UTC)
    return now if now.date() == t else dt.datetime.combine(t, dt.time(), UTC)


def cutoff(r):
    value = r.get("plan", {}).get("cutoff")
    return dt.datetime.fromisoformat(value) if value else None


def dollars(p, k):
    return 0 if text(p, k) in ("0", "0.00") else cents(p, k)


def plan(r, p, t):
    require(not r["pending"], "Load the verified solicitation version first.")
    raw = text(p, "cutoff")
    require(
        re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d(?::\d\d)?(?:Z|[+-]\d\d:\d\d)", raw),
        "Include a UTC offset, e.g. 2030-05-04T16:00-04:00",
    )
    when = dt.datetime.fromisoformat(raw)
    require(
        when.date().isoformat() == r["due"] and when > instant(t),
        "Cutoff must be future and match the notice's local due date.",
    )
    notice = r.get("notice_info", {})
    if notice.get("ocid"):
        require(
            when == dt.datetime.fromisoformat(notice["deadline"]),
            "Cutoff must match the latest imported release",
        )
    r["plan"] = dict(
        cutoff=when.isoformat(),
        lead=text(p, "lead"),
        channel=text(p, "channel"),
        reference=text(p, "reference"),
        strategy=text(p, "strategy", 2000),
        offer=cents(p, "offer"),
        other=dollars(p, "other"),
        pursuit=dollars(p, "pursuit"),
    )
    r["state"] = "Assess"


def evaluate(r, p):
    require(not r["pending"], "Load the current solicitation first.")
    i = int(text(p, "number")) - 1
    require(0 <= i < len(r["req"]), "Unknown requirement")
    x = r["req"][i]
    weight = int(text(p, "weight"))
    quality = int(text(p, "quality"))
    require(
        1 <= weight <= 100 and 1 <= quality <= 5, "Use weight 1–100 and rating 1–5."
    )
    require(x.get("approved"), "Review the response before rating it.")
    x["evaluation"] = dict(
        factor=text(p, "factor"),
        weight=weight,
        quality=quality,
        rationale=text(p, "rationale", 2000),
    )
    r["state"] = "Assess"


def summary(r, t):
    plan = r.get("plan", {})
    items = r["req"]
    end = cutoff(r)
    now = instant(t)
    issues = []
    if r["pending"]:
        issues.append("Verify notice changes and load a complete version")
    if r["eligibility"] != "Eligible":
        issues.append("Resolve eligibility")
    if not end:
        issues.append("Set the exact cutoff and capture plan")
    elif now >= end:
        issues.append("Submission cutoff passed")
    if not r["rates"]:
        issues.append("Estimate labor")
    open_rows = [i for i, x in enumerate(items, 1) if not x.get("approved")]
    if open_rows:
        issues.append(f"Review {len(open_rows)} response(s)")
    scores = [x["evaluation"] for x in items if x.get("evaluation")]
    if len(scores) != len(items):
        issues.append(f"Rate {len(items)-len(scores)} remaining response(s)")
    weak = [
        i
        for i, x in enumerate(items, 1)
        if x.get("evaluation", {}).get("quality", 5) < 3
    ]
    if weak:
        issues.append("Rework low ratings on rows " + ", ".join(map(str, weak)))
    total = sum(x["weight"] for x in scores)
    grade = (
        round(20 * sum(x["weight"] * x["quality"] for x in scores) / total, 1)
        if total
        else None
    )
    labor = sum(x["rate"] * x["hours"] for x in r["rates"])
    cost = labor + plan.get("other", 0)
    margin = plan.get("offer", 0) - cost
    if plan and margin <= 0:
        issues.append("Revisit offer and delivery cost")
    return dict(
        plan=plan,
        issues=issues,
        quality=grade,
        rated=len(scores),
        labor=labor,
        delivery=cost,
        contribution=margin if plan else None,
        break_even=round(plan["pursuit"] * 100 / margin, 2) if margin > 0 else None,
        hours_left=int((end - now).total_seconds() // 3600) if end else None,
        weak=weak,
    )


def compare(old, new):
    a, b = [Counter(x["body"] for x in xs) for xs in (old, new)]
    return dict(
        added=list((b - a).elements()),
        removed=list((a - b).elements()),
        unchanged=sum((a & b).values()),
    )


def fingerprint(r):
    return hashlib.sha256(
        json.dumps(
            {
                k: r.get(k)
                for k in (
                    "source",
                    "currency",
                    "agency",
                    "name",
                    "due",
                    "eligibility",
                    "basis",
                    "plan",
                    "req",
                    "rates",
                    "review",
                    "signer",
                    "publication",
                    "documents",
                    "market_source",
                    "clearance",
                    "publisher",
                )
                if k
                not in (
                    "publication",
                    "documents",
                    "market_source",
                    "clearance",
                    "publisher",
                )
                or k in r
            },
            sort_keys=True,
        ).encode()
    ).hexdigest()


def dashboard(s, t):
    open_bids = []
    agencies = {}
    for r in s["items"]:
        if r["state"] not in CLOSED:
            x = summary(r, t)
            open_bids.append(
                dict(
                    id=r["id"],
                    currency=r.get("currency", "USD"),
                    name=r["name"],
                    agency=r["agency"],
                    due=r["due"],
                    lead=x["plan"].get("lead", "Unassigned"),
                    hours=x["hours_left"],
                    action=(
                        x["issues"][0]
                        if x["issues"]
                        else (
                            "Record external receipt"
                            if r["state"] == "Reviewed"
                            else "Final review"
                        )
                    ),
                    offer=x["plan"].get("offer", 0),
                )
            )
        if r["state"] in ("Won", "Lost", "No bid", "Submitted"):
            a = agencies.setdefault(
                r["agency"],
                {"Won": 0, "Lost": 0, "No bid": 0, "Submitted": 0, "lessons": []},
            )
            a[r["state"]] += 1
            if r.get("lessons"):
                a["lessons"].append([r["name"], r["lessons"]])
    return dict(
        queue=sorted(
            open_bids,
            key=lambda x: (x["due"], x["hours"] if x["hours"] is not None else -1),
        ),
        agencies=agencies,
        offer_total=sum(x["offer"] for x in open_bids if x["currency"] == "USD"),
        totals={
            code: sum(x["offer"] for x in open_bids if x["currency"] == code)
            for code in CURRENCIES
            if any(x["currency"] == code for x in open_bids)
        },
    )
