"""Private capture analytics and explicit opt-in partner listings."""

import csv, io, json, datetime as dt, random, re, hashlib, time, uuid
from collections import Counter, defaultdict
from flask import abort, request
import advisor, capture, strategy, history, discovery, recommendations, readiness_bid, studio
from common import text, require, date
from intelligence import tokens


def init(q):
    q(
        "CREATE TABLE IF NOT EXISTS team_directory(tenant TEXT PRIMARY KEY,listing TEXT UNIQUE,body TEXT,expires BIGINT)"
    )
    q(
        "CREATE TABLE IF NOT EXISTS growth_log(tenant TEXT,id TEXT PRIMARY KEY,actor TEXT,action TEXT,subject TEXT,created BIGINT)"
    )


def ingest(s, action, p, t):
    require(p.get("consent") == "yes", "Confirm permission to use these records")
    try:
        data = list(
            csv.DictReader(
                io.StringIO(text(p, "csv", 500000).lstrip("\ufeff")), strict=True
            )
        )
    except csv.Error:
        raise ValueError("Check CSV quoting") from None
    require(0 < len(data) <= 250, "Import 1–250 rows")
    for x in data:
        if action == "knowledge":
            kind = text(x, "kind")
            require(
                kind in ("project", "partner", "person", "certificate", "vehicle"),
                "Check record kind",
            )
            rec = dict(
                kind=kind,
                name=text(x, "name"),
                skills=text(x, "skills", 500),
                proof=text(x, "proof", 3000),
                source=text(x, "source"),
            )
            dest = (
                s["partners"]
                if kind == "partner"
                else (
                    s["library"] if kind == "project" else s.setdefault("resources", [])
                )
            )
        else:
            end = date(x, "expected")
            require(t <= end <= t + dt.timedelta(days=1826), "Check forecast horizon")
            rec = dict(
                name=text(x, "name"),
                holder=text(x, "buyer"),
                place=text(x, "country"),
                language=text(x, "language"),
                end=str(end),
                source=text(x, "source"),
                signal=True,
            )
            dest = s["watch"]
        rec["imported_by"] = p["_actor"]
        identity = (rec["name"], rec["source"])
        require(
            not any((z["name"], z.get("source")) == identity for z in dest),
            "Duplicate name and source",
        )
        dest.append(rec)


def horizon(s, t):
    skills = recommendations.index(s)
    out = []
    for x in s["watch"]:
        days = (dt.date.fromisoformat(x["end"]) - t).days
        if not 0 <= days <= 1096:
            continue
        fit = recommendations.rank(
            dict(title=x["name"], body=x.get("description", "")), skills
        )
        out.append(
            dict(
                **x,
                days=days,
                fit=fit["points"] if fit else 0,
                action=(
                    "Confirm notice and eligibility"
                    if days <= 90
                    else (
                        "Prepare partner and evidence plan"
                        if days <= 365
                        else "Validate funding and timing"
                    )
                ),
                basis=(
                    "Published plan supplied by subscriber"
                    if x.get("signal")
                    else "Award end proxy • verify options"
                ),
            )
        )
    return sorted(out, key=lambda x: (-x["fit"], x["days"]))


def learn(rows):
    groups = defaultdict(list)
    losses = Counter()
    actions = {
        "Pricing": (
            "price|pricing|expensive|cost",
            "Review comparable prices and margin floor",
        ),
        "Evidence": (
            "reference|experience|performance",
            "Add sourced past performance",
        ),
        "Staffing": (
            "staff|personnel|resume|resumé",
            "Confirm personnel and availability",
        ),
        "Compliance": ("late|missing|compliance|format", "Review submission checks"),
        "Technical": (
            "technical|solution|architecture",
            "Rehearse the weakest technical factor",
        ),
    }
    for x in rows:
        groups[strategy.norm(x["agency"])].append(x)
        if x["outcome"] == "Lost":
            for tag, (pattern, _) in actions.items():
                if re.search(pattern, x.get("lesson", ""), re.I):
                    losses[tag] += 1
    return dict(
        overall=history.summarize(rows),
        agencies=[
            dict(agency=k, **history.summarize(v)) for k, v in sorted(groups.items())
        ],
        themes=[[k, n, actions[k][1]] for k, n in losses.most_common()],
    )


def probability(rows, r, stats):
    result = dict(estimate=None, reason="Confirm eligibility and rate every response")
    if (
        r["eligibility"] != "Eligible"
        or stats["rated"] != len(r["req"])
        or stats["quality"] is None
        or r.get("pending")
    ):
        return result
    # One cohort per buyer and pre-submission quality band. Hold out the latest 30 submissions.
    cohort = [
        x
        for x in rows
        if strategy.norm(x["agency"]) == strategy.norm(r["agency"])
        and x["readiness"] is not None
        and (float(x["readiness"]) >= 80) == (stats["quality"] >= 80)
    ]
    cohort.sort(key=lambda x: dt.datetime.fromisoformat(x["submitted"]))
    result.update(
        sample=history.summarize(cohort),
        reason="Need 100 comparable decisions, including 70 known before validation",
    )
    if len(cohort) < 100:
        return result
    cutoff = dt.datetime.fromisoformat(cohort[-30]["submitted"])
    train = [
        x for x in cohort[:-30] if dt.datetime.fromisoformat(x["decided"]) < cutoff
    ]
    if len(train) < 70:
        return result
    test = cohort[-30:]
    p = history.summarize(train)["rate"]
    y = [int(x["outcome"] == "Won") for x in test]
    error = abs(sum(y) / len(y) - p)
    result.update(
        training=len(train),
        validation=len(y),
        brier=round(sum((v - p) ** 2 for v in y) / len(y), 4),
        gap=round(error, 4),
        reason="Validation gap above 10 points or insufficient outcome diversity",
    )
    if error <= 0.1 + 1e-9 and 0.05 <= p <= 0.95 and 0 < sum(y) < len(y):
        result.update(
            estimate=result["sample"]["rate"],
            reason="Historical cohort estimate • same buyer and score band",
        )
    return result


def simulate(r, lab, t, spread=15):
    base = strategy.pricing(r, lab, t)
    cfg = lab.get("settings", {})
    if not base or not cfg.get("rival_price"):
        return []
    rng = random.Random(7921)
    draws = [
        (
            rng.triangular(1 - spread / 100, 1 + spread / 100, 1) * cfg["rival_price"],
            rng.uniform(base["cost"], base["stressed"]),
        )
        for _ in range(2000)
    ]
    rows = []
    for row in base["rows"]:
        if not row["feasible"]:
            continue
        price = row["price"]
        gains = []
        for other, cost in draws:
            lead = (cfg["ours"] - cfg["rival"]) * (
                10000 - cfg["price_weight"]
            ) + 10000 * cfg["price_weight"] * (other - price) / max(price, other)
            if lead > 0:
                gains.append(price - cost)
        rows.append(
            dict(
                name=row["name"],
                price=price,
                lead_pct=round(len(gains) / 20, 1),
                net=round(sum(gains) / 2000) - r["plan"]["pursuit"],
            )
        )
    return sorted(rows, key=lambda x: -x["net"])


def trace(links, req):
    # Exact skill phrases and the same aliases as the opportunity matcher.
    lookup = defaultdict(set)
    for key in links:
        norm = recommendations.normalize(key)
        if norm:
            for term in recommendations.ALIASES.get(norm, (key,)):
                tag = recommendations.normalize(term)
                if tag != "it":
                    lookup[tag].add(key)
    rows = []
    for i, criterion in enumerate(req, 1):
        body = " " + recommendations.normalize(criterion["body"]) + " "
        keys = sorted(
            {k for term in lookup if " " + term + " " in body for k in lookup[term]}
        )

        def refs(kind):
            return sorted(
                {rec["name"] for k in keys for rec in links[k] if rec["kind"] == kind}
            )

        rows.append(
            dict(
                number=i,
                skills=keys,
                projects=refs("project"),
                people=refs("person"),
                partners=refs("partner"),
                credentials=refs("certificate") + refs("vehicle"),
            )
        )
    return rows


def room(s, r, t, stats):
    req = r["req"]
    results = {
        "Blue • capture": [
            msg
            for ok, msg in [
                (r["eligibility"] == "Eligible", "Confirm eligibility"),
                (r.get("plan"), "Record capture strategy and cutoff"),
            ]
            if not ok
        ],
        "Pink • coverage": [
            f"R{i} needs owner and response"
            for i, x in enumerate(req, 1)
            if not x.get("owner") or not x.get("response")
        ],
        "Red • evaluation": [
            f"R{i} needs independent review or stronger evidence"
            for i, x in enumerate(req, 1)
            if not x.get("approved")
            or not x.get("proof")
            or x.get("evaluation", {}).get("quality", 0) < 3
        ],
        "Green • cost": [
            m
            for ok, m in [
                (r["rates"], "Add labor estimate"),
                ((stats["contribution"] or 0) > 0, "Confirm positive contribution"),
            ]
            if not ok
        ],
        "Compliance": readiness_bid.issues(s, r, t) + studio.issues(r),
        "Gold • release": stats["issues"]
        + ([] if r.get("release") else ["Obtain signed release"]),
    }
    return results


def rehearsal(x, answer):
    topic = tokens(x["body"] + " " + x.get("evaluation", {}).get("factor", ""))
    covered = tokens(answer)
    missing = sorted(topic.keys() - covered.keys())[:8]
    checks = dict(
        relevance=bool(topic.keys() & covered.keys()),
        specificity=bool(re.search(r"\d", answer)),
        evidence=bool(tokens(x.get("proof", "")).keys() & covered.keys()),
    )
    return dict(
        checks=checks,
        missing=missing,
        follow=(
            "What approved evidence supports this claim?"
            if not checks["evidence"]
            else "How will you independently verify delivery and manage delays?"
        ),
    )


def directory(q, t, p, actor, now):
    op = p.get("op")
    if op == "publish":
        require(
            p.get("consent") is True,
            "Confirm public listing within the subscriber network",
        )
        card = {k: text(p, k) for k in ("company", "country", "skills", "contact")}
        q(
            "INSERT INTO team_directory VALUES(?,?,?,?) ON CONFLICT(tenant) DO UPDATE SET listing=excluded.listing,body=excluded.body,expires=excluded.expires",
            (t, uuid.uuid4().hex, json.dumps(card), now + 90 * 86400),
        )
    elif op == "withdraw":
        q("DELETE FROM team_directory WHERE tenant=?", (t,))
    if op in ("publish", "withdraw"):
        q(
            "INSERT INTO growth_log VALUES(?,?,?,?,?,?)",
            (t, uuid.uuid4().hex, actor, op, "listing", now),
        )


def briefing(q, t, s, day):
    work = []
    for r in s["items"]:
        if r["state"] in capture.CLOSED:
            continue
        a = capture.summary(r, day)
        work.append(
            dict(
                id=r["id"],
                name=r["name"],
                due=r["due"],
                owner=a["plan"].get("lead", "Unassigned"),
                next=(
                    "Review new version"
                    if not discovery.current(q, t, r)
                    else (
                        "No bid • ineligible"
                        if r["eligibility"] == "Ineligible"
                        else (
                            a["issues"]
                            + readiness_bid.issues(s, r, day)
                            + studio.issues(r)
                            + ["Check release and delivery"]
                        )[0]
                    )
                ),
            )
        )
    return dict(
        day=str(day),
        work=sorted(work, key=lambda x: x["due"]),
        forecast=horizon(s, day)[:10],
    )


def daily(db, t, day):
    with db() as q:
        if not advisor.limit(q, t):
            return
        key = "director"
        v, last = strategy.load(q, t, key)
        if last.get("day") == str(day):
            return
        row = q("SELECT body FROM spaces WHERE tenant=?", (t,)).fetchone()
        if row:
            s = json.loads(row[0])
            report = briefing(q, t, s, day)
            report["lessons"] = learn(
                strategy.corpus(s, strategy.load(q, t, "portfolio")[1].get("rows", []))
            )["themes"][:3]
            feed = recommendations.feed(q, t, day, discovery.revision)
            report["recommendations"] = [
                {
                    k: x[k]
                    for k in ("title", "due", "points", "source", "url", "checked")
                }
                for x in feed["results"][:5]
            ]
            strategy.save(q, t, key, v, report)


def install(app, db, identity, dsn, today):
    @app.route("/growth", methods=["GET", "POST"])
    def desk():
        t, actor, roles = identity()
        if not set(roles) & {"operator", "admin"}:
            abort(403)
        post = request.method == "POST"
        p = request.get_json() if post else request.args
        if not hasattr(p, "get"):
            abort(400)
        op = p.get("op") if post else None
        if post and op not in ("publish", "withdraw", "practice", "assign"):
            abort(400)
        if post and op != "practice" and "admin" not in roles:
            abort(403)
        day = today()
        now = int(time.time())
        try:
            with db() as q:
                if not advisor.limit(q, t):
                    abort(app.response_class("Payment required", status=402))
                row = q(
                    "SELECT rev,body FROM spaces WHERE tenant=?"
                    + (" FOR UPDATE" if post and dsn else ""),
                    (t,),
                ).fetchone()
                if not row:
                    abort(404)
                rev, raw = row
                if post and rev != p.get("rev"):
                    abort(409)
                s = json.loads(raw)
                subject = p.get("subject", "")
                item = next((x for x in s["items"] if x["id"] == subject), None)
                if subject and not item:
                    abort(404)
                if op in ("publish", "withdraw"):
                    directory(q, t, p, actor, now)
                archive = strategy.load(q, t, "portfolio")[1].get("rows", [])
                rows = strategy.corpus(s, archive)
                links = defaultdict(list)
                for kind, key in (
                    ("project", "library"),
                    ("partner", "partners"),
                    ("resource", "resources"),
                ):
                    for rec in s.get(key, []):
                        for tag in rec["skills"].split(","):
                            if tag.strip():
                                links[tag.strip().casefold()].append(
                                    dict(
                                        kind=rec.get("kind", kind),
                                        name=rec["name"],
                                        source=rec.get("source") or rec["proof"][:160],
                                    )
                                )
                context = (
                    " ".join([x["body"] for x in item["req"]])
                    if item
                    else s["capabilities"]
                )
                normalized_scope = " " + recommendations.normalize(context) + " "
                matches = []
                own = None
                for org, body, exp in q(
                    "SELECT tenant,body,expires FROM team_directory WHERE expires>?",
                    (now,),
                ).fetchall():
                    card = json.loads(body)
                    card["expires"] = str(
                        dt.datetime.fromtimestamp(exp, dt.timezone.utc).date()
                    )
                    if org == t:
                        own = card
                        continue
                    tags = [
                        tag.strip()
                        for tag in card["skills"].split(",")
                        if recommendations.normalize(tag)
                        and " " + recommendations.normalize(tag) + " "
                        in normalized_scope
                    ]
                    matches.append(dict(**card, overlap=tags))
                result = dict(
                    rev=rev,
                    brief=briefing(q, t, s, day),
                    daily=strategy.load(q, t, "director")[1],
                    signals=horizon(s, day),
                    knowledge=links,
                    learning=learn(rows),
                    partners=sorted(matches, key=lambda x: -len(x["overlap"]))[:100],
                    own=own,
                )
                if item:
                    r = item
                    stats = capture.summary(r, day)
                    current = (
                        discovery.current(q, t, r) and r["state"] not in capture.CLOSED
                    )
                    if post and op in ("assign", "practice") and not current:
                        abort(409)
                    lab = strategy.load(q, t, subject)[1]
                    if lab.get("version_ref") != strategy.revision(r):
                        lab = {}
                    spread = int(p.get("spread", 15))
                    require(0 <= spread <= 80)
                    checks = room(s, r, day, stats)
                    result["trace"] = trace(links, r["req"])
                    result["lessons"] = learn(
                        [
                            x
                            for x in rows
                            if strategy.norm(r["agency"]) == strategy.norm(x["agency"])
                        ]
                    )["themes"]
                    for tag, count, step in result["lessons"]:
                        checks["Blue • capture"].append(
                            f"{step} ({count} prior loss notes mentioning {tag.lower()})"
                        )
                    if not current:
                        checks["Compliance"].append("Closed or superseded notice")
                    key = "room/" + subject
                    version, notes = strategy.load(q, t, key)
                    fingerprint = strategy.revision(r)
                    if notes.get("fingerprint") != fingerprint:
                        notes = dict(fingerprint=fingerprint, owners={}, sessions=[])
                    if op in ("assign", "practice"):
                        if p.get("version") != version:
                            abort(409)
                        if op == "assign":
                            team = text(p, "team")
                            require(team in checks)
                            notes["owners"][team] = dict(
                                owner=text(p, "owner"), due=str(date(p, "due"))
                            )
                            require(
                                str(day) <= notes["owners"][team]["due"] <= r["due"],
                                "Set a date before the submission deadline",
                            )
                        else:
                            n = int(text(p, "number"))
                            require(1 <= n <= len(r["req"]))
                            score = rehearsal(r["req"][n - 1], text(p, "answer", 5000))
                            notes["sessions"] = [
                                dict(actor=actor, number=n, at=now, **score)
                            ] + notes["sessions"][:29]
                        strategy.save(q, t, key, version, notes)
                        version += 1
                        q(
                            "INSERT INTO growth_log VALUES(?,?,?,?,?,?)",
                            (t, uuid.uuid4().hex, actor, op, subject, now),
                        )
                    result.update(
                        current=current,
                        version=version,
                        checks=checks,
                        owners=notes["owners"],
                        sessions=notes["sessions"],
                        spread=spread,
                        sim=simulate(r, lab, day, spread) if current else [],
                        probability=(
                            probability(rows, r, stats)
                            if current
                            else dict(
                                estimate=None, reason="Closed or superseded notice"
                            )
                        ),
                    )
                elif op in ("practice", "assign"):
                    abort(400)
                return result
        except (ValueError, TypeError, KeyError, OverflowError) as e:
            return (
                dict(error=str(e) if type(e) == ValueError else "Check request fields"),
                422,
            )
