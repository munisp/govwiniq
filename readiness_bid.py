"""Tenant registration evidence, event-specific authority and independent proposal review."""

import datetime as dt, os, re, requests
from common import text, require, uid
import capture

GUIDES = {
    "sam": (
        "US federal · SAM.gov",
        "https://sam.gov/entity-registration",
        "Check the exact bidding entity, active All Awards registration, representations, set-aside status, exclusions and the specified submission system. A UEI alone is insufficient.",
    ),
    "state": (
        "State · Maryland example",
        "https://procurement.maryland.gov/",
        "Use the issuing state's portal. Maryland eMMA has two registration steps. Confirm the right vendor profile, invitation and submitter permissions.",
    ),
    "local": (
        "Local · NYC example",
        "https://www.nyc.gov/site/mocs/passport/passport-faqs.page",
        "Check the issuing jurisdiction. NYC PASSPort RFx responses require active vendor access and the appropriate role. Full enrollment can be a separate milestone.",
    ),
    "wb": (
        "World Bank projects",
        "https://projects.worldbank.org/en/projects-operations/opportunities",
        "Identify the implementing agency. Follow the specific notice for prequalification, document purchase, borrower registration, eligibility, delivery address and envelope rules.",
    ),
    "imf": (
        "IMF · PRISM / Coupa",
        "https://www.imf.org/en/about/procurement/guide-for-suppliers",
        "Follow the IMF invitation, complete the Coupa steps and verify access to the exact event. A general supplier profile does not prove invitation.",
    ),
    "gates": (
        "Gates Foundation",
        "https://www.gatesfoundation.org/about/how-we-work/grant-applicant-faq",
        "Distinguish grants from contracts. Confirm the open call or invitation, eligible entity, geography, funding limits and application account.",
    ),
    "adb": (
        "Asian Development Bank",
        "https://www.adb.org/business/how-to/how-to-submit-eoi",
        "Check consulting CMS registration and mandatory EOI questions for ADB-administered consulting. Follow executing agency instructions for other routes.",
    ),
    "afdb": (
        "African Development Bank",
        "https://www.afdb.org/en/about-us/corporate-procurement/vendor-kiosk",
        "The corporate vendor kiosk covers internal procurement. For consulting and borrower projects follow the dedicated notice and executing agency process.",
    ),
    "un": (
        "United Nations · UNGM",
        "https://www.ungm.org/",
        "Confirm the agency, registration level required at this stage, tender access, eligibility and any separate e-sourcing system.",
    ),
    "undp": (
        "UNDP · Quantum",
        "https://www.undp.org/procurement",
        "Confirm the existing supplier profile, correct contact, negotiation access and ability to submit in the specified system.",
    ),
    "ng": (
        "Nigeria · BPP",
        "https://bpp.gov.ng/",
        "Check the issuing jurisdiction, BPP database evidence where required, current statutory and tax documents, local requirements and submission location.",
    ),
    "other": (
        "Other issuing authority",
        "",
        "Identify the actual contracting authority, applicable vendor system, event, mandatory pre-bid steps, signatory rights and submission instructions in the latest notice.",
    ),
}
for key, name in {
    "uk": "UK Find a Tender",
    "global_ocds": "International OCDS publisher",
    "plans": "Development finance forecasts",
    "early": "US procurement forecasts",
    "regional": "African national portals",
    "sl": "US bid networks",
    "health": "Health and development organizations",
    "au": "African Union and regional bodies",
    "donors": "Multilateral and bilateral donors",
    "intl": "Other international organizations",
}.items():
    GUIDES[key] = (
        name,
        "",
        GUIDES["other"][2] + " Register separately with each issuing institution.",
    )


def norm(x):
    return " ".join(x.casefold().split())


def sam_result(p, t):
    key = os.getenv("SAM_ENTITY_API_KEY")
    require(key, "Configure SAM_ENTITY_API_KEY or use documented independent review")
    uei = text(p, "reference").upper()
    require(re.fullmatch("[A-Z0-9]{12}", uei), "Enter a 12-character UEI")
    try:
        response = requests.get(
            "https://api.sam.gov/entity-information/v3/entities",
            params={"ueiSAM": uei, "includeSections": "entityRegistration"},
            headers={"X-Api-Key": key, "Accept": "application/json"},
            timeout=(4, 12),
            allow_redirects=False,
        )
        if response.status_code != 200:
            raise ValueError()
        rows = [
            v["entityRegistration"]
            for v in response.json()["entityData"]
            if v["entityRegistration"].get("ueiSAM") == uei
        ]
        if len(rows) != 1:
            raise ValueError()
        x = rows[0]
        if not (
            norm(x["legalBusinessName"]) == norm(p["company"])
            and x["registrationStatus"] == "Active"
            and x["purposeOfRegistrationCode"] == "Z2"
            and x["exclusionStatusFlag"] == "N"
            and dt.date.fromisoformat(x["registrationExpirationDate"]) >= t
        ):
            raise ValueError()
        return x["registrationExpirationDate"]
    except (requests.RequestException, ValueError, TypeError, KeyError, AttributeError):
        raise ValueError(
            "SAM did not confirm a single active matching All Awards record without an exclusion flag. Check the official record and API access."
        ) from None


def record(s, p, t):
    kind = text(p, "kind")
    require(kind in GUIDES)
    mode = text(p, "mode")
    require(mode in ("manual", "sam", "pending"))
    if mode == "sam":
        require(kind == "sam" and p.get("_expiry"), "Verified SAM response required")
    expiry = p["_expiry"] if mode == "sam" else text(p, "expiry")
    require(
        dt.date.fromisoformat(expiry) >= t, "Update the expiration or next review date"
    )
    rec = dict(
        id=uid(),
        kind=kind,
        mode=mode,
        company=text(p, "company"),
        authority=text(p, "authority"),
        reference=text(p, "reference"),
        evidence=text(p, "evidence", 600),
        owner=text(p, "owner"),
        checked=str(t),
        expiry=expiry,
        reviewer=p.get("_actor", "local"),
    )
    s.setdefault("credentials_register", []).append(rec)


def revoke(s, p):
    rec = next(
        (x for x in s.get("credentials_register", []) if x["id"] == p.get("record")),
        None,
    )
    require(rec and not rec.get("revoked"), "Choose an active record")
    rec.update(revoked=text(p, "reason"), revoker=p.get("_actor", "local"))
    for r in s["items"]:
        if (
            rec["id"] in r.get("clearance", {}).get("records", [])
            and r["state"] not in capture.CLOSED
        ):
            r.pop("release", None)
            r.pop("digest", None)
            r["state"] = "Assess"


def source(r):
    if r.get("publisher"):
        return r["publisher"]
    if r.get("notice_info", {}).get("ocid"):
        return "ng"
    if r.get("notice") and "solicitation" in r.get("notice_info", {}):
        return "sam"
    return "other"


def authorize(s, r, p, t):
    require(
        r.get("plan") and not r.get("pending"),
        "Set a plan and check the current notice first",
    )
    kind = text(p, "kind")
    require(kind in GUIDES)
    if source(r) in GUIDES and source(r) != "other":
        require(
            kind == source(r) or (source(r) == "un" and kind == "undp"),
            "Use the originating source",
        )
    ids = list(dict.fromkeys(x for x in p.get("records", "").split(",") if x))
    exemption = p.get("exception", "").strip()
    require(len(exemption) <= 600)
    require(
        ids or len(exemption) >= 15,
        "Select active evidence or cite the exact no-registration instruction",
    )
    require(not ids or not exemption, "Choose evidence or an explicit exception")
    require(
        p.get("confirmed") == "yes", "Verify the event and authorized submitter first"
    )
    check = dict(
        kind=kind,
        company=text(p, "company"),
        authority=text(p, "primary"),
        records=ids,
        exception=exemption,
        checked=str(t),
        reviewer=p.get("_actor", "local"),
        **{
            k: text(p, k, 800)
            for k in (
                "submitter",
                "route",
                "reference",
                "access",
                "eligibility",
                "challenge",
                "resolution",
            )
        }
    )
    gaps = issues(s, {**r, "clearance": check}, t)
    require(not gaps, " • ".join(gaps))
    r["clearance"] = check


def issues(s, r, t):
    c = r.get("clearance")
    if not c:
        return [
            "Confirm vendor registration, submission access and independent challenge review"
        ]
    result = []
    company = r.get("publication", {}).get("company", c["company"])
    if norm(company) != norm(c["company"]):
        result.append("Bidder differs from authorized entity")
    if (t - dt.date.fromisoformat(c["checked"])).days > 7:
        result.append("Refresh submission access and challenge review")
    by_id = {x["id"]: x for x in s.get("credentials_register", [])}
    records = [by_id.get(k, {}) for k in c["records"]]
    if not c["exception"] and not any(
        x.get("kind") == c["kind"]
        and norm(x.get("authority", "")) == norm(c["authority"])
        for x in records
    ):
        result.append(
            "Missing registration for this publisher and named agency or portal"
        )
    cutoff = capture.cutoff(r)
    needed = max(
        str(t),
        r["due"],
        str(cutoff.astimezone(dt.timezone.utc).date()) if cutoff else r["due"],
    )
    for x in records:
        if (
            not x
            or x.get("revoked")
            or x.get("mode") not in ("sam", "manual")
            or norm(x["company"]) != norm(company)
        ):
            result.append("Registration missing, pending, revoked or wrong bidder")
        elif x["expiry"] < needed:
            result.append(x["authority"] + " expires before cutoff")
        elif x["mode"] == "sam" and (t - dt.date.fromisoformat(x["checked"])).days > 7:
            result.append("Recheck SAM status")
    return list(dict.fromkeys(result))


def priorities(r):
    rows = []
    for n, x in enumerate(r["req"], 1):
        e = x.get("evaluation", {})
        missing = []
        if not x.get("approved"):
            missing.append("Get acceptance")
        if not e:
            missing.append("Score against buyer rubric")
        if e.get("quality", 5) < 4:
            missing.append("Address evaluator concerns")
        if not x.get("proof"):
            missing.append("Add evidence")
        if x.get("response") and not re.search(
            r"accept|verif|measur|test|reconcil|demonstrat|deliverable|sign.off|inspect",
            x["response"],
            re.I,
        ):
            missing.append("Check for a measurable result")
        if missing:
            rows.append(
                dict(
                    row=n,
                    factor=e.get("factor", "Unrated"),
                    weight=e.get("weight"),
                    quality=e.get("quality"),
                    gap=e.get("weight", 0) * (5 - e.get("quality", 5)),
                    actions=missing,
                )
            )
    return sorted(rows, key=lambda x: (x["weight"] is not None, -x["gap"], x["row"]))


def action_list(q, tenant, s, t):
    kinds = set()
    for (raw,) in q(
        "SELECT config FROM bid_watches WHERE tenant=?", (tenant,)
    ).fetchall():
        import json

        kinds.update(json.loads(raw)["sources"])
    kinds.update(source(r) for r in s["items"] if r["state"] not in capture.CLOSED)
    records = s.get("credentials_register", [])
    items = []
    for kind in sorted(kinds):
        available = [
            x
            for x in records
            if x["kind"] == kind
            and not x.get("revoked")
            and x["mode"] != "pending"
            and x["expiry"] >= str(t)
            and (
                x["mode"] != "sam"
                or (t - dt.date.fromisoformat(x["checked"])).days <= 7
            )
        ]
        status = "Confirm registration requirements"
        if available:
            status = "Review agency and event access"
        if any((dt.date.fromisoformat(x["expiry"]) - t).days <= 30 for x in available):
            status = "Review renewal within 30 days"
        items.append(dict(kind=kind, status=status))
    return items
