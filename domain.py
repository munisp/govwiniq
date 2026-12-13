from common import *
import capture, studio, readiness_bid as rb
import re, urllib.request, urllib.parse, json

slug = "govwiniq"
admin = [
    "knowledge",
    "signals",
    "adopt_price",
    "register",
    "revoke",
    "clearance",
    "ocds",
    "evaluate",
    "sign",
    "review",
    "decision",
    "outcome",
]


def blank():
    return dict(items=[], library=[], capabilities="", partners=[], watch=[])


def seed(t):
    s = blank()
    s["capabilities"] = "FHIR, Medicaid, cloud, data quality, interoperability"
    for i, (name, agency, need) in enumerate(
        [
            (
                "Medicaid data quality",
                "State Health • Demo",
                "The vendor shall validate encounter files.\nProvide a FHIR interoperability plan.\nInclude two references and price schedule.",
            ),
            (
                "Cloud operations",
                "Agency B • Demo",
                "Vendor must support cloud migration.\nDescribe continuity and staffing.",
            ),
            (
                "Facilities maintenance",
                "County C • Demo",
                "Submit a facilities management plan.",
            ),
        ]
    ):
        apply(
            s,
            "new",
            dict(
                name=name,
                agency=agency,
                due=str(t + dt.timedelta(days=7 + i * 9)),
                scope=need,
                source="Sample L/M",
                eligibility="Unknown",
            ),
            t,
        )
    r = s["items"][0]
    apply(
        s,
        "evidence",
        dict(
            id=r["id"],
            number="1",
            owner="Capture lead",
            proof="Demo project • acceptance report §3",
            response="Reconcile encounter totals to source controls and route exceptions to the state analyst.",
        ),
        t,
    )
    return s


def lines(v):
    return [
        dict(line=i + 1, body=x.strip())
        for i, x in enumerate(v.splitlines())
        if x.strip()
    ]


def tags(v):
    return [x.strip().lower() for x in v.split(",") if x.strip()]


def tick(s, t):
    changed = False
    for r in s["items"]:
        days = (dt.date.fromisoformat(r["due"]) - t).days
        alert = (
            "Deadline passed"
            if days < 0
            else "Due within 72h • verify time" if days <= 3 else ""
        )
        if capture.cutoff(r):
            hours = capture.summary(r, t)["hours_left"]
            alert = (
                "Deadline passed"
                if hours < 0
                else f"Less than {hours+1} hours left" if hours < 72 else ""
            )
        if r["state"] in capture.CLOSED:
            alert = ""
        if r.get("alert") != alert:
            r["alert"] = alert
            changed = True
    return changed


def sam(p, t):
    key = os.getenv("SAM_API_KEY")
    require(key, "Configure SAM_API_KEY on the server first.")
    q = dict(
        api_key=key,
        postedFrom=(t - dt.timedelta(days=14)).strftime("%m/%d/%Y"),
        postedTo=t.strftime("%m/%d/%Y"),
        title=text(p, "query"),
        limit=50,
        offset=0,
    )
    try:
        rows = []
        for page in range(3):
            q["offset"] = page
            with urllib.request.urlopen(
                "https://api.sam.gov/opportunities/v2/search?"
                + urllib.parse.urlencode(q),
                timeout=8,
            ) as f:
                data = json.load(f)
            rows.extend(data["opportunitiesData"])
            if len(data["opportunitiesData"]) < q["limit"] or len(rows) >= int(
                data.get("totalRecords", len(rows))
            ):
                break
        return rows
    except Exception:
        raise ValueError(
            "SAM.gov request failed. Check credential and quota."
        ) from None


def apply(s, a, p, t):
    if a in ("knowledge", "signals"):
        import growth

        growth.ingest(s, a, p, t)
    elif a == "register":
        rb.record(s, p, t)
    elif a == "revoke":
        rb.revoke(s, p)
    elif a == "ocds":
        import procurement

        procurement.ingest(s, p, t)
    elif a == "recompete":
        s["watch"].append(
            dict(
                name=text(p, "name"),
                holder=text(p, "holder"),
                end=str(date(p, "end")),
                source=text(p, "source"),
            )
        )
    elif a == "profile":
        s["capabilities"] = text(p, "skills", 2000)
    elif a == "watch":
        import watchlist

        s["saved_query"] = "\n".join(watchlist.queries(text(p, "query", 800))) or "off"
    elif a == "sam":
        count = 0
        for v in (p["_notices"] if isinstance(p.get("_notices"), list) else sam(p, t)):
            if not isinstance(v, dict) or not v.get("noticeId") or not v.get("title"):
                continue
            deadline = v.get("responseDeadLine") or v.get("reponseDeadLine")
            info = dict(
                deadline=deadline,
                naics=v.get("naicsCode"),
                set_aside=v.get("typeOfSetAsideDescription"),
                solicitation=v.get("solicitationNumber"),
                active=v.get("active"),
                title=v["title"],
                links=v.get("resourceLinks") or [],
            )
            previous = next(
                (x for x in s["items"] if x.get("notice") == v["noticeId"]), None
            )
            if previous:
                if (
                    previous["state"] not in capture.CLOSED
                    and previous.get("notice_info") != info
                ):
                    previous.update(
                        notice_info=info,
                        pending=True,
                        state="Assess",
                        eligibility="Unknown",
                    )
                    previous.pop("digest", None)
                    count += 1
                continue
            try:
                due = dt.date.fromisoformat(str(deadline)[:10])
            except ValueError:
                continue
            if due < t or str(info["active"]).lower() == "no":
                continue
            apply(
                s,
                "new",
                dict(
                    name=v["title"][:250],
                    agency=(v.get("fullParentPathName") or "Check SAM.gov")[:250],
                    due=str(due),
                    source=v["noticeId"],
                    scope="Import solicitation and amendments before review",
                    eligibility="Unknown",
                ),
                t,
            )
            s["items"][-1].update(pending=True, notice=v["noticeId"], notice_info=info)
            count += 1
        require(count, "No new dated notices found")
    elif a in ["library", "partner"]:
        s["library" if a == "library" else "partners"].append(
            dict(
                name=text(p, "name"),
                skills=text(p, "skills"),
                proof=text(p, "proof", 3000),
            )
        )
    elif a == "new":
        require(p.get("currency", "USD") in ("USD", "NGN"))
        src = text(p, "source")
        require(
            not any(x["source"] == src and x["name"] == p["name"] for x in s["items"]),
            "Duplicate solicitation",
        )
        r = dict(
            id=uid(),
            name=text(p, "name"),
            agency=text(p, "agency"),
            source=src,
            currency=p.get("currency", "USD"),
            req=lines(text(p, "scope", 180000)),
            due=str(date(p, "due")),
            eligibility="Unknown",
            state="Assess",
            rates=[],
            versions=[],
            pending=False,
        )
        require(len(r["req"]) <= 1500, "Split the requirements into smaller sections")
        if p.get("_docs"):
            r["documents"] = p["_docs"]
            if p.get("_market"):
                r["market_source"] = p["_market"]
                r["publisher"] = p.get("_publisher", "other")
        s["items"].append(r)
    else:
        r = find(s["items"], p)
        require(r["state"] not in ["Won", "Lost", "No bid"], "Closed pursuit")
        if a == "outcome":
            require(r["state"] == "Submitted" and p["result"] in ["Won", "Lost"])
            r["decided_at"] = dt.datetime.now(dt.timezone.utc).isoformat()
            r.update(state=p["result"], lessons=text(p, "lessons", 4000))
            return
        require(r["state"] != "Submitted")
        if a == "decision":
            if p["choice"] == "No bid":
                r.update(state="No bid", reason=text(p, "reason"))
                return
            require(
                p["choice"] == "Submitted"
                and ready(r, t)
                and not rb.issues(s, r, t)
                and (not r.get("publication") or r.get("release") == r.get("digest")),
                "Resolve all gates and review before recording submission",
            )
            import strategy

            r["submitted_snapshot"] = strategy.snapshot(r, t)
            r.update(state="Submitted", confirmation=text(p, "reason"))
            return
        if a not in ("sign", "clearance"):
            r.pop("clearance", None)
        r.pop("release", None)
        if a in ("rate", "clear", "plan", "amend"):
            r.pop("price_decision", None)
        if a == "adopt_price":
            commercial = r.get("publication", {}).get("volumes", [])
        if a in ("rate", "clear", "plan", "amend", "evidence", "adopt_price"):
            r.pop("publication", None)
        if a == "amend":
            if r.get("market_source"):
                require(
                    p.get("_market") and p["_market"][0] == r["market_source"][0],
                    "Use Get documents on the updated search result to replace a linked version",
                )
                require(
                    p["currency"] == r["currency"],
                    "Use a new pursuit for a currency change",
                )
                r["market_source"] = p["_market"]
                r["publisher"] = p.get("_publisher", "other")
            r.pop("documents", None)
            if p.get("_docs"):
                r["documents"] = p["_docs"]
        if a not in ("sign",):
            for field in ("review", "digest", "signer"):
                r.pop(field, None)
        if a == "clearance":
            require(
                gates(r, t),
                "Resolve eligibility, plan, pricing and row reviews before clearance",
            )
            rb.authorize(s, r, p, t)
            r["state"] = "Assess"
        elif a == "publication":
            studio.prepare(r, p)
            r["state"] = "Assess"
        elif a == "adopt_price":
            r["price_decision"] = {
                **p["_price"],
                "actor": p["_actor"],
                "previous": r["plan"]["offer"],
            }
            r["plan"]["offer"] = p["_price"]["price"]
            for i, x in enumerate(r["req"]):
                if (
                    commercial[i : i + 1] == ["Commercial"]
                    or studio.expert(x["body"])["volume"] == "Commercial"
                ):
                    x.update(approved=False)
                    x.pop("evaluation", None)
            r["state"] = "Assess"
        elif a == "plan":
            capture.plan(r, p, t)
        elif a == "evaluate":
            capture.evaluate(r, p)
            r["req"][int(p["number"]) - 1]["evaluator"] = p.get("_actor", "local")
        elif a == "amend":
            info = r.get("notice_info", {})
            require(
                info.get("status", "active") == "active"
                and str(info.get("active", "yes")).lower() != "no",
                "Notice inactive. Verify a newer release first.",
            )
            scope = lines(text(p, "scope", 180000))
            require(len(scope) <= 1500)
            r["versions"].append(
                dict(
                    req=r["req"],
                    due=r["due"],
                    source=r["source"],
                    plan=r.pop("plan", {}),
                    rates=r["rates"],
                )
            )
            r["changes"] = capture.compare(r["req"], scope)
            r.update(authors=[], rates=[], basis="")
            r.update(
                req=scope,
                due=str(date(p, "due")),
                source=text(p, "source"),
                pending=False,
                eligibility="Unknown",
                state="Assess",
            )
        elif a == "qualify":
            require(p["eligibility"] in ["Eligible", "Ineligible", "Unknown"])
            r.update(
                eligibility=p["eligibility"], basis=text(p, "basis"), state="Assess"
            )
        elif a == "rate":
            hours = int(text(p, "hours"))
            require(0 < hours <= 1000000)
            r["rates"].append(
                dict(role=text(p, "role"), hours=hours, rate=cents(p, "rate"))
            )
            r["state"] = "Assess"
        elif a == "clear":
            r["rates"] = []
            r["state"] = "Assess"
        elif a in ["evidence", "review"]:
            i = int(text(p, "number"))
            require(1 <= i <= len(r["req"]) and not r["pending"])
            x = r["req"][i - 1]
            x.pop("evaluation", None)
            x.pop("evaluator", None)
            if a == "evidence":
                for field in ("feedback", "reviewer"):
                    x.pop(field, None)
                x.update(
                    assistance=p.get("_origin"),
                    author=p.get("_actor", "local"),
                    owner=text(p, "owner"),
                    proof=text(p, "proof", 3000),
                    response=text(p, "response", 6000),
                    approved=False,
                )
            else:
                require("response" in x and p["verdict"] in ("Accept", "Revise"))
                x.update(
                    reviewer=p.get("_actor", "local"),
                    approved=p["verdict"] == "Accept",
                    feedback=text(p, "feedback", 2000),
                )
            r["state"] = "Assess"
        elif a == "sign":
            require(
                gates(r, t),
                " • ".join(capture.summary(r, t)["issues"]),
            )
            if p.get("release") == "yes":
                gaps = rb.issues(s, r, t)
                require(not gaps, " • ".join(gaps))
            r.update(
                state="Reviewed",
                review=text(p, "review", 2000),
                signer=p.get("_actor", "local"),
            )
            r["digest"] = capture.fingerprint(r)
            if p.get("release") == "yes":
                gaps = studio.issues(r)
                require(not gaps, " • ".join(gaps))
                r["release"] = r["digest"]
        else:
            raise ValueError("Unknown action")
    tick(s, t)


def gates(r, t):
    return not capture.summary(r, t)["issues"]


def ready(r, t):
    return (
        gates(r, t)
        and r["state"] == "Reviewed"
        and r.get("digest") == capture.fingerprint(r)
    )


def view(s, t):
    rows = []
    won = lost = 0
    prior = {}
    for past in s["items"]:
        if past.get("lessons") and past["state"] in ("Won", "Lost"):
            prior.setdefault(rb.norm(past["agency"]), []).append(
                dict(name=past["name"], outcome=past["state"], lesson=past["lessons"])
            )
    for r in s["items"]:
        scope = r["name"] + " " + " ".join(x["body"] for x in r["req"])
        matches = lambda v: [k for k in tags(v) if k in scope.lower()]
        skills = matches(s["capabilities"])
        den = max(len(tags(s["capabilities"])), 1)
        ok = sum(bool(x.get("approved")) for x in r["req"])
        n = len(r["req"])
        score = engine(
            [ok, n, len(skills), den], 80 * ok // n + 20 * len(skills) // den
        )
        currency = r.get("currency", "USD")
        price = sum(x["rate"] * x["hours"] for x in r["rates"])
        state = r["state"]
        won += state == "Won"
        lost += state == "Lost"
        actions = (
            []
            if state in ["Won", "Lost", "No bid"]
            else (
                ["outcome"]
                if state == "Submitted"
                else [
                    "qualify",
                    "plan",
                    "evaluate",
                    "amend",
                    "evidence",
                    "review",
                    "rate",
                    "clear",
                    "sign",
                    "decision",
                ]
            )
        )
        status = (
            state
            if state != "Assess"
            else (
                "Blocked"
                if r["eligibility"] == "Ineligible"
                else (
                    "Check eligibility"
                    if r["eligibility"] == "Unknown"
                    else "In review"
                )
            )
        )
        summary = f"{ok}/{n} reviewed • {r['eligibility']} • {r.get('basis','Check set-aside, vehicle and certifications')}\nMatched capabilities: {', '.join(skills) or 'None'}\nLabor subtotal {money(price,currency)} • {len(r['versions'])} prior versions\n{r['alert']}"
        stats = capture.summary(r, t)
        report = [
            r["name"],
            r["agency"],
            r["source"] + " • " + r["due"],
            summary,
            "Internal evaluation • "
            + str(stats["quality"] if stats["quality"] != None else "Pending")
            + " • rated "
            + str(stats["rated"])
            + "/"
            + str(n),
            "Cutoff • " + stats["plan"].get("cutoff", "Verify time and timezone"),
            (
                "Internal blockers • " + (" / ".join(stats["issues"]) or "None")
                if state not in capture.CLOSED
                else "Disposition • " + state
            ),
            "RESPONSE WORKSHEET • verify against original including amendments",
        ]
        for i, x in enumerate(r["req"], 1):
            report.extend(
                [
                    f"\n{i}. L{x['line']} | {x['body']}",
                    x.get("owner", "Unassigned")
                    + " • "
                    + ("Accepted" if x.get("approved") else "Review needed"),
                    x.get(
                        "response",
                        "[Describe method, measurable outcome and accountable lead]",
                    ),
                    "Evidence: " + x.get("proof", "Missing"),
                    x.get("feedback", ""),
                ]
            )
        from intelligence import guidance

        report += [
            "REVIEW COACH • suggestions only",
            *guidance(r["req"], s["library"] + s["partners"]),
        ]
        report += ["LABOR"] + [
            f"{x['role']} • {x['hours']} hours × {money(x['rate'],currency)}"
            for x in r["rates"]
        ]
        for key in ["library", "partners"]:
            report += [key.upper()] + [
                x["name"] + " • " + x["proof"] for x in s[key] if matches(x["skills"])
            ]
        report.extend(
            [r.get(k, "") for k in ["review", "confirmation", "lessons", "reason"]]
        )
        rows.append(
            dict(
                id=r["id"],
                title=r["name"],
                subtitle=r["agency"],
                status=status,
                value=str(score) + "/100",
                meta=r["due"],
                urgent=bool(r["alert"]) and "decision" in actions,
                actions=actions,
                score=score,
                detail=summary,
                report="\n".join(report),
                matrix=r["req"],
                currency=currency,
                capture=capture.summary(r, t),
                changes=r.get("changes"),
                notice_info=r.get("notice_info"),
                digest=r.get("digest"),
                experts=[studio.expert(x["body"]) for x in r["req"]],
                documents=r.get("documents", []),
                market_source=r.get("market_source"),
                publication=r.get("publication"),
                registration_gaps=rb.issues(s, r, t),
                issuer_type=rb.source(r),
                debriefs=(
                    prior.get(rb.norm(r["agency"]), [])[-3:]
                    if r["state"] not in capture.CLOSED
                    else []
                ),
                improvements=rb.priorities(r),
                external_ready=bool(
                    not rb.issues(s, r, t)
                    and ready(r, t)
                    and r.get("release")
                    and r["release"] == r["digest"]
                ),
                schedule=studio.allocate(r) if r.get("rates") and r.get("plan") else [],
            )
        )
    return dict(
        portfolio=capture.dashboard(s, t),
        metrics=[
            ["Pursuits", len(rows)],
            ["Reviewed", sum(r["state"] == "Reviewed" for r in s["items"])],
            ["Outcomes", won + lost],
            ["Win rate", f"{100*won/(won+lost):.0f}%" if won + lost else "—"],
        ],
        rows=sorted(rows, key=lambda r: -r["score"]),
        watch_query=s.get("saved_query", "off"),
        capabilities=s["capabilities"],
        profile=s["capabilities"] + " • Daily search: " + s.get("saved_query", "off"),
        directory=s["library"]
        + s["partners"]
        + [
            dict(
                name=x["name"],
                skills=x["holder"],
                proof=("Plan date" if x.get("signal") else "Award end")
                + f" {x['end']} • {(dt.date.fromisoformat(x['end'])-t).days} days • verify follow-on • {x['source']}",
            )
            for x in s["watch"]
        ],
    )
