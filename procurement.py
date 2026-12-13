"""Import operator-supplied OCDS tender releases with explicit currency and dates."""

import json, datetime as dt, hashlib
from common import CURRENCIES
from common import require, text
import capture


def ingest(s, p, t):
    from domain import apply

    data = json.loads(text(p, "package", 1500000))
    require(isinstance(data, dict), "Expected an OCDS release package")
    rows = data.get("releases")
    require(
        isinstance(rows, list) and 0 < len(rows) <= 100,
        "Use a release package of 1–100 records",
    )
    count = 0
    latest = {}
    for rel in rows:
        require(isinstance(rel, dict), "Invalid release")
        if not rel.get("tender"):
            continue
        key = text(rel, "ocid", 180)
        stamp = dt.datetime.fromisoformat(text(rel, "date"))
        require(stamp.tzinfo is not None, "Include the release timezone")
        if key not in latest or stamp > latest[key][0]:
            latest[key] = (stamp, rel)
    for key, (stamp, rel) in latest.items():
        tender = rel["tender"]
        require(isinstance(tender, dict), "Invalid tender")
        status = text(tender, "status")
        ref = "ocds-" + key
        previous = next((x for x in s["items"] if x.get("notice") == ref), None)
        if previous and (
            previous["state"] in capture.CLOSED
            or stamp <= dt.datetime.fromisoformat(previous["notice_info"]["published"])
        ):
            continue
        if not previous and status != "active":
            continue
        name = (
            text(tender, "title")
            if not previous or tender.get("title")
            else previous["name"]
        )
        buyer = rel.get("buyer") or tender.get("procuringEntity") or {}
        period = tender.get("tenderPeriod") or {}
        value = tender.get("value") or {}
        require(
            all(isinstance(x, dict) for x in [buyer, period, value]),
            "Invalid buyer, tender period or value",
        )
        currency = value.get("currency") or (previous and previous.get("currency"))
        require(
            currency in CURRENCIES,
            "An explicit supported two-decimal currency is required",
        )
        end = period.get("endDate")
        if status == "active":
            require(isinstance(end, str), "Tender cutoff required")
            cutoff = dt.datetime.fromisoformat(end)
            require(cutoff.tzinfo is not None, "Include the tender cutoff timezone")
            if not previous and cutoff <= capture.instant(t):
                continue
        info = dict(
            ocid=key,
            release=text(rel, "id"),
            published=stamp.isoformat(),
            deadline=end,
            status=status,
            title=name,
            currency=currency,
        )
        if previous:
            require(
                currency == previous.get("currency"),
                "A currency change needs a separate pursuit",
            )
            previous.update(
                pending=True,
                eligibility="Unknown",
                state="Assess",
                notice_info=info,
                name=name,
            )
            previous.pop("digest", None)
        else:
            apply(
                s,
                "new",
                dict(
                    name=name,
                    agency=text(buyer, "name"),
                    due=cutoff.date().isoformat(),
                    currency=currency,
                    source=ref,
                    scope="Verify the source and load all requirements",
                ),
                t,
            )
            s["items"][-1].update(notice=ref, pending=True, notice_info=info)
        count += 1
    require(count, "No new or updated tenders in this package")
