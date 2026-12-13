import requests, capture
from domain import apply


def tasks(s, t):
    if s["watch"]:
        import growth

        forecast = growth.horizon(s, t)
        if forecast:
            yield "portfolio", "Business development director", dict(
                next="Review the highest-fit forecast and confirm buyer timing before assigning capture resources.",
                count=len(forecast),
                fit=forecast[0]["fit"],
                date=forecast[0]["end"],
            )
    for r in s["items"]:
        if r["state"] in ("Won", "Lost", "No bid", "Submitted"):
            continue
        gaps = [x["body"][:300] for x in r["req"] if not x.get("approved")]
        stats = capture.summary(r, t)
        action = (
            stats["issues"][0]
            if stats["issues"]
            else (
                "Record the receipt after external delivery."
                if r["state"] == "Reviewed"
                else "Request final review."
            )
        )
        if r.get("plan") and stats["hours_left"] < 72:
            yield r["id"], "Deadline", dict(
                next="Check the cutoff and alert the capture lead.",
                cutoff=r["plan"]["cutoff"],
                severity=(
                    "past"
                    if stats["hours_left"] < 0
                    else "today" if stats["hours_left"] < 24 else "soon"
                ),
            )
        if stats["weak"]:
            yield r["id"], "Red team", dict(
                next="Review weak factors and address the evaluator's objections.",
                rows=stats["weak"],
            )
        if r.get("changes") and not r.get("plan"):
            yield r["id"], "Amendment", dict(
                next="Check new and removed requirements before replacing the capture plan.",
                version=len(r["versions"]),
                added=len(r["changes"]["added"]),
                removed=len(r["changes"]["removed"]),
            )
        if r.get("plan"):
            for role, needed, step in [
                (
                    "Solution architect",
                    bool(gaps),
                    "Map each open requirement to sourced delivery evidence.",
                ),
                (
                    "Pricing strategist",
                    not r["rates"] or (stats["contribution"] or 0) <= 0,
                    "Review labor, rates and delivery margin.",
                ),
                (
                    "Compliance officer",
                    not r.get("clearance"),
                    "Verify registrations and portal access.",
                ),
                (
                    "Executive advisor",
                    not stats["issues"],
                    "Review release and approval evidence.",
                ),
            ]:
                if needed:
                    yield r["id"], role, dict(
                        next=step, version=len(r["versions"]), count=len(gaps)
                    )
        yield r["id"], "Capture review", dict(
            eligibility=r["eligibility"],
            version=len(r["versions"]),
            rated=stats["rated"],
            alert=r["alert"],
            gaps=gaps[:10],
            count=len(gaps),
            next=action,
        )


def fetch(p):
    res = requests.post(
        "https://api.usaspending.gov/api/v2/search/spending_by_award/",
        json=dict(
            filters=dict(keywords=[p["source"]], award_type_codes=["A", "B", "C", "D"]),
            fields=[
                "Award ID",
                "Recipient Name",
                "End Date",
                "Award Amount",
                "Awarding Agency",
                "Start Date",
                "Description",
            ],
            page=1,
            limit=25,
            sort="Award Amount",
            order="desc",
        ),
        timeout=12,
        allow_redirects=False,
    )
    res.raise_for_status()
    return res.json()["results"]


def merge(s, p, data, t):
    seen = {r["name"] for r in s["watch"]}
    for x in data:
        if not x.get("Award ID") or x["Award ID"] in seen or not x.get("End Date"):
            continue
        apply(
            s,
            "recompete",
            dict(
                name=x["Award ID"],
                holder=x.get("Recipient Name") or "Check award",
                end=x["End Date"][:10],
                source="USAspending • award end, verify options • USD "
                + str(x.get("Award Amount")),
            ),
            t,
        )
        s["watch"][-1]["description"] = str(x.get("Description") or "")[:3000]
        seen.add(x["Award ID"])
