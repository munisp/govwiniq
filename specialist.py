import requests
from domain import apply


def tasks(s, t):
    for r in s["items"]:
        if r["state"] in ("Won", "Lost", "No bid", "Submitted"):
            continue
        gaps = [x["body"][:300] for x in r["req"] if not x.get("approved")]
        action = (
            "Resolve eligibility and check the set-aside."
            if r["eligibility"] != "Eligible"
            else (
                "Assign evidence owners for outstanding requirements."
                if gaps
                else "Check complete price volume, signed amendments and submission time."
            )
        )
        yield r["id"], "Capture review", dict(
            eligibility=r["eligibility"],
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
            fields=["Award ID", "Recipient Name", "End Date", "Award Amount"],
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
        seen.add(x["Award ID"])
