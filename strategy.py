"""Tenant-private comparisons. Never feed the archive or pricing data to a model."""

import base64, csv, io, datetime as dt, hashlib, json, math, re, time
from urllib.parse import urlsplit, quote

from flask import request, abort
from common import CURRENCIES
from common import require, text, cents
from intelligence import tokens
import advisor, capture, history, specialist, discovery


def init(q):
    q(
        "CREATE TABLE IF NOT EXISTS bid_analysis(tenant TEXT, subject TEXT, version BIGINT, body TEXT, PRIMARY KEY(tenant,subject))"
    )


def load(q, t, key):
    row = q(
        "SELECT version,body FROM bid_analysis WHERE tenant=? AND subject=?", (t, key)
    ).fetchone()
    return (row[0], json.loads(row[1])) if row else (0, {})


def save(q, t, key, v, obj):
    q(
        "INSERT INTO bid_analysis VALUES(?,?,?,?) ON CONFLICT(tenant,subject) DO UPDATE SET version=excluded.version,body=excluded.body",
        (t, key, v + 1, json.dumps(obj)),
    )


def archive(value):
    rows = list(csv.DictReader(io.StringIO(value.lstrip("\ufeff"))))
    require(1 <= len(rows) <= 1500, "Supply 1–1500 historical rows")
    history.evaluate(rows)
    out = []
    for x in rows:
        if x["outcome"] not in ("Won", "Lost"):
            continue
        require(
            dt.datetime.fromisoformat(x["decided"]) <= dt.datetime.now(dt.timezone.utc),
            "Decision must be in the past",
        )
        record = {
            k: text(x, k)
            for k in (
                "id",
                "agency",
                "set_aside",
                "value_band",
                "incumbent",
                "scored",
                "submitted",
                "decided",
                "readiness",
                "outcome",
            )
        }
        require(not record["id"].startswith("local-"), "Reserved local identifier")
        for key in ("proposal", "lesson", "reference"):
            record[key] = (x.get(key) or "").strip()
            require(
                len(record[key]) <= 12000, "Limit optional fields to 12000 characters"
            )
        out.append(record)
    require(out, "Include decided pursuits")
    return out


def norm(x):
    return " ".join(x.casefold().split())


def corpus(s, external):
    out = list(external)
    for r in s["items"]:
        if (
            r["state"] not in ("Won", "Lost")
            or not r.get("submitted_snapshot")
            or not r.get("decided_at")
        ):
            continue
        x = r["submitted_snapshot"]
        out.append(
            {
                **x,
                "lesson": r["lessons"],
                "outcome": r["state"],
                "decided": r["decided_at"],
            }
        )
    return out


def snapshot(r, t):
    at = dt.datetime.now(dt.timezone.utc).isoformat()
    return dict(
        id="local-" + r["id"],
        agency=r["agency"],
        set_aside=r.get("notice_info", {}).get("set_aside") or "Unknown",
        value_band="Unknown",
        incumbent="Unknown",
        scored=at,
        submitted=at,
        readiness=capture.summary(r, t)["quality"],
        reference=r["source"],
        proposal=" ".join(x.get("response", "") for x in r["req"])[:12000],
    )


def benchmark(rows, r, t):
    features = tokens(" ".join([r["name"]] + [x["body"] for x in r["req"]]))
    matches = []
    coverage = {k: [] for k in features}

    comparable = []
    for x in rows:
        if x["id"] == "local-" + r["id"]:
            continue
        vector = tokens(x["proposal"])
        if vector:
            for term in features.keys() & vector.keys():
                coverage[term].append(x["outcome"])
        dot = sum(features[w] * n for w, n in vector.items())
        length = math.sqrt(
            sum(n * n for n in features.values()) * sum(n * n for n in vector.values())
        )
        similarity = round(dot / length, 3) if length else 0
        same = norm(x["agency"]) == norm(r["agency"])
        if same:
            comparable.append(x)
        if same or similarity >= 0.15:
            matches.append(
                dict(
                    id=x["id"],
                    agency=x["agency"],
                    same=same,
                    overlap=similarity,
                    outcome=x["outcome"],
                    score=float(x["readiness"]),
                    reference=x["reference"],
                    document_sha256=x.get("document_sha256"),
                    lesson=x["lesson"][:1000],
                    excerpt=x["proposal"][:480],
                )
            )
    matches.sort(key=lambda x: (x["same"], x["overlap"]), reverse=True)
    usable = [x for x in rows if x["id"] != "local-" + r["id"]]
    matched = [
        x
        for x in usable
        if all(
            norm(x[k]) not in ("unknown", "n/a", "unspecified")
            for k in ("agency", "incumbent", "value_band", "set_aside")
        )
    ]
    stats = history.evaluate(usable)
    controlled = history.evaluate(matched)
    for k in ("matched_pairs", "matched_rate_difference"):
        stats[k] = controlled[k]
    stats["excluded_from_matching"] = len(usable) - len(matched)
    quality = (
        capture.summary(r, t)["quality"]
        if all(x.get("evaluation") for x in r["req"])
        else None
    )
    wins = [float(x["readiness"]) for x in comparable if x["outcome"] == "Won"]
    present = tokens(" ".join(x.get("response", "") for x in r["req"]))
    gaps = [
        dict(term=w, wins=lst.count("Won"), losses=lst.count("Lost"))
        for w, lst in coverage.items()
        if w not in present and lst.count("Won") >= 1
    ]
    gaps.sort(key=lambda x: (-x["wins"], x["losses"], x["term"]))
    return dict(
        terms=gaps[:10],
        stats=stats,
        same_buyer=history.summarize(comparable),
        neighbors=matches[:6],
        quality=quality,
        mean_won=round(sum(wins) / len(wins), 1) if wins else None,
    )


def lookup(keyword):
    results = {}
    for row in specialist.fetch(dict(source=keyword)):
        ref = row.get("generated_internal_id")
        if not ref or not row.get("Recipient Name") or not row.get("Award ID"):
            continue
        try:
            amount = cents(dict(a=str(row["Award Amount"])), "a")
        except (KeyError, ValueError):
            continue
        results[ref] = dict(
            id=str(row["Award ID"]),
            firm=row["Recipient Name"],
            agency=row.get("Awarding Agency") or "Verify buyer",
            currency="USD",
            amount=amount,
            start=row.get("Start Date"),
            end=row.get("End Date"),
            scope=(row.get("Description") or "")[:900],
            url="https://www.usaspending.gov/award/" + quote(ref, safe=""),
            source="USAspending",
            observed=dt.date.today().isoformat(),
        )
    return list(results.values())


def number(p, k, low, high):
    n = int(text(p, k))
    require(low <= n <= high, "Check " + k)
    return n


def award(p, t):
    url = text(p, "url", 1500)
    parsed = urlsplit(url)
    require(
        parsed.scheme == "https"
        and parsed.hostname
        and not parsed.username
        and not parsed.password,
        "Use a public HTTPS award link",
    )
    code = text(p, "currency")
    require(code in CURRENCIES)
    start, end = (dt.date.fromisoformat(text(p, k)) for k in ("start", "end"))
    require(start <= t and end > start, "Check performance dates")
    return dict(
        id=text(p, "award"),
        firm=text(p, "firm"),
        agency=text(p, "agency"),
        scope=text(p, "scope", 900),
        url=url,
        amount=cents(p, "amount"),
        currency=code,
        start=str(start),
        end=str(end),
        source="Subscriber public record",
        observed=str(t),
    )


def revision(r):
    return hashlib.sha256(
        json.dumps(
            [r["source"], len(r["versions"]), r.get("market_source"), r["currency"]]
        ).encode()
    ).hexdigest()


def key(x):
    return hashlib.sha256(norm(x["agency"] + "|" + x["id"]).encode()).hexdigest()[:24]


def competitors(records, r, t):
    groups = {}
    for x in records.values():
        k = (norm(x["firm"]), x["currency"])
        g = groups.setdefault(
            k,
            dict(
                firm=x["firm"],
                currency=x["currency"],
                count=0,
                total=0,
                same_buyer=0,
                ending=[],
                verified=0,
            ),
        )
        g["count"] += 1
        g["total"] += x["amount"]
        g["same_buyer"] += int(norm(x["agency"]) == norm(r["agency"]))
        g["verified"] += int(bool(x.get("basis")))
        if x["end"] and str(t) <= x["end"] <= str(t + dt.timedelta(days=365)):
            g["ending"].append(x["id"])
    return sorted(
        groups.values(),
        key=lambda x: (x["currency"], -x["same_buyer"], -x["count"], -x["total"]),
    )


def percentile(values, pct):
    # Linear interpolation at (n-1)*p, rounded to nearest minor currency unit.
    i, f = divmod((len(values) - 1) * pct, 100)
    return (values[i] * (100 - f) + values[min(i + 1, len(values) - 1)] * f + 50) // 100


def threshold(cfg):
    # Scores and weights are basis points. A tie does not count as an advantage.
    weight = cfg["price_weight"] * 10000
    advantage = (10000 - cfg["price_weight"]) * (cfg["ours"] - cfg["rival"])
    if advantage >= weight:
        return None
    price = cfg["rival_price"]
    if advantage > 0:
        return (price * weight - 1) // (weight - advantage)
    return max(0, (price * (weight + advantage) - 1) // weight)


def pricing(r, lab, t):
    plan = r.get("plan", {})
    cfg = lab.get("settings")
    if not cfg or not plan or not r["rates"]:
        return None

    def ceil(n, d):
        return (n + d - 1) // d

    cost = capture.summary(r, t)["delivery"]
    stressed = ceil(cost * (10000 + cfg["risk"]), 10000)
    floor = ceil(stressed * 10000, 10000 - cfg["margin"])
    ceiling = cfg["ceiling"]
    prices = []
    for a in lab.get("awards", {}).values():
        if a.get("basis") and a["currency"] == r["currency"]:
            prices.append(
                (a["amount"] * cfg["months"] * a["scale"] + a["months"] * 5000)
                // (a["months"] * 10000)
            )
    prices.sort()
    scenarios = {"current": plan["offer"], "floor": floor}
    if len(prices) >= 3:
        for i in (25, 50, 75):
            scenarios["p" + str(i)] = percentile(prices, i)
    target = None
    if cfg.get("rival_price"):
        target = threshold(cfg)
        if target is not None:
            candidate = min(target, ceiling) if ceiling else target
            if candidate > 0:
                scenarios["modeled_limit"] = candidate
    if ceiling:
        scenarios["cap"] = ceiling
    rows = []
    for name, price in scenarios.items():
        if not price:
            continue
        margin = price - stressed
        lead = None
        if cfg.get("rival_price"):
            rival = cfg["rival_price"]
            lead = round(
                (
                    (cfg["ours"] - cfg["rival"]) * (10000 - cfg["price_weight"])
                    + 10000 * cfg["price_weight"] * (rival - price) / max(price, rival)
                )
                / 1000000,
                3,
            )
        rows.append(
            dict(
                name=name,
                lead=lead,
                price=price,
                contribution=margin,
                margin=round(100 * margin / price, 2),
                after_pursuit=margin - plan["pursuit"],
                break_even=(
                    round(100 * plan["pursuit"] / margin, 2) if margin > 0 else None
                ),
                below=sum(v < price for v in prices),
                feasible=price >= floor and (not ceiling or price <= ceiling),
            )
        )
    return dict(
        target=target,
        cost=cost,
        stressed=stressed,
        floor=floor,
        ceiling=ceiling,
        n=len(prices),
        rows=rows,
        conflict=bool(ceiling and ceiling < floor),
        market_gap=len(prices) >= 3 and floor > scenarios["p75"],
    )


def adopt(q, t, r, p, today):
    v, lab = load(q, t, r["id"])
    require(v == int(p["analysis_version"]), "Refresh price assumptions")
    require(
        not r.get("pending") and not r.get("clearance") and not r.get("release"),
        "Reopen the capture plan before repricing a cleared bid",
    )
    data = pricing(r, lab, today)
    require(data and lab["version_ref"] == revision(r), "Refresh the price analysis")
    pick = next(
        (
            x
            for x in data["rows"]
            if x["name"] == p["scenario"] and x["feasible"] and x["name"] != "current"
        ),
        None,
    )
    require(not data["conflict"], "Ceiling below floor")
    require(
        pick and pick["price"] == int(p["expected_price"]) and pick["price"] <= 10**14,
        "Refresh or choose a feasible scenario",
    )
    return dict(
        price=pick["price"],
        scenario=pick["name"],
        assumptions=lab["settings"],
        analysis=v,
        comparables=data["n"],
        rationale=text(p, "rationale", 900),
    )


def install(app, db, identity, dsn, today):
    @app.route("/strategy", methods=["POST", "GET"])
    def strategy():
        t, actor, roles = identity()
        if not set(roles) & {"admin", "operator"}:
            abort(403)
        post = request.method == "POST"
        p = request.get_json() if post else request.args
        if not hasattr(p, "get"):
            abort(400)
        try:
            subject = text(p, "subject", 40)
            op = p.get("op") if post else None
            if post and "admin" not in roles:
                abort(403)
            if op == "document":
                with db() as q:
                    if not advisor.limit(q, t):
                        abort(app.response_class("Payment required", status=402))
                require(p.get("consent") is True, "Confirm archive permission")
                ext = text(p, "ext")
                require(ext in ("docx", "txt", "pdf"), "Use PDF, DOCX or text")
                try:
                    data = base64.b64decode(p["document"], validate=True)
                    require(len(data) <= 2000000)
                    full, _ = discovery.read(data, ext)
                except Exception:
                    raise ValueError(
                        "Supply a readable document under 2 MB, up to 350,000 characters"
                    ) from None
            if op == "lookup":
                with db() as q:
                    if not advisor.limit(q, t):
                        abort(app.response_class("Payment required", status=402))
                require(p.get("consent") is True, "Confirm public query")
                try:
                    fetched = lookup(text(p, "keyword", 120))
                except Exception:
                    return (
                        dict(
                            error="USAspending unavailable. Retain previous results or enter a published award."
                        ),
                        503,
                    )
            with db() as q:
                row = q(
                    "SELECT rev,body FROM spaces WHERE tenant=?"
                    + (" FOR UPDATE" if post and dsn else ""),
                    (t,),
                ).fetchone()
                if not row:
                    abort(404)
                if not advisor.limit(q, t):
                    abort(app.response_class("Payment required", status=402))
                rev, body = row
                s = json.loads(body)
                r = next((x for x in s["items"] if x["id"] == subject), None)
                if not r:
                    abort(404)
                v, lab = load(q, t, subject)
                av, library = load(q, t, "portfolio")
                if lab.get("version_ref") != revision(r):
                    lab = dict(version_ref=revision(r))
                records = lab.setdefault("awards", {})
                if post:
                    if (
                        r["state"] in capture.CLOSED
                        or r.get("pending")
                        or p.get("rev") != rev
                        or p.get("version") != v
                        or p.get("archive_version") != av
                        or not discovery.current(q, t, r)
                    ):
                        abort(409)
                    if op == "document":
                        record = next(
                            (
                                x
                                for x in library.get("rows", [])
                                if x["id"] == text(p, "record")
                            ),
                            None,
                        )
                        require(record, "Unknown imported bid ID")
                        record.update(
                            proposal=full,
                            document_sha256=hashlib.sha256(data).hexdigest(),
                        )
                        require(
                            sum(len(x["proposal"]) for x in library["rows"]) <= 3500000,
                            "Workspace archive text limit reached",
                        )
                        library["actor"] = actor
                        save(q, t, "portfolio", av, library)
                        av += 1
                    elif op == "archive":
                        require(p.get("consent") is True, "Confirm archive replacement")
                        library = dict(
                            rows=archive(text(p, "csv", 1800000)), actor=actor
                        )
                        save(q, t, "portfolio", av, library)
                        av += 1
                    else:
                        if op in ("lookup", "award"):
                            for a in fetched if op == "lookup" else [award(p, today())]:
                                k = key(a)
                                if k in records and records[k]["source"] != a["source"]:
                                    raise ValueError(
                                        "Review the existing award before changing sources"
                                    )
                                if k in records and all(
                                    records[k].get(name) == val
                                    for name, val in a.items()
                                    if name != "observed"
                                ):
                                    continue
                                records[k] = a
                            require(
                                len(records) <= 150,
                                "Remove unused awards before importing more",
                            )
                        elif op in ("verify", "remove"):
                            k = text(p, "key")
                            require(k in records)
                            if op == "remove":
                                del records[k]
                            else:
                                require(
                                    r["currency"] == records[k]["currency"],
                                    "Mixed currencies cannot be compared",
                                )
                                require(
                                    p.get("consent") is True,
                                    "Verify price basis and scope",
                                )
                                records[k].update(
                                    months=number(p, "months", 1, 600),
                                    scale=number(p, "scale", 1, 100000),
                                    basis=text(p, "basis", 900),
                                    reviewer=actor,
                                )
                        elif op == "settings":
                            lab["settings"] = dict(
                                months=number(p, "months", 1, 600),
                                risk=number(p, "risk", 0, 10000),
                                margin=number(p, "margin", 1, 9900),
                                ceiling=cents(p, "ceiling") if p.get("ceiling") else 0,
                                reason=text(p, "reason", 900),
                            )
                            if p.get("rival_price"):
                                lab["settings"].update(
                                    rival_price=cents(p, "rival_price"),
                                    ours=number(p, "ours", 0, 10000),
                                    rival=number(p, "rival", 0, 10000),
                                    price_weight=number(p, "price_weight", 1, 10000),
                                )
                        else:
                            abort(400)
                        lab["updated_by"] = actor
                        lab["updated_at"] = int(time.time())
                        save(q, t, subject, v, lab)
                        v += 1
                result = dict(
                    archive_ids=(
                        [x["id"] for x in library.get("rows", [])]
                        if "admin" in roles
                        else []
                    ),
                    rev=rev,
                    version=v,
                    archive_version=av,
                    settings=lab.get("settings"),
                    awards=records,
                    competitors=competitors(records, r, today()),
                    price=pricing(r, lab, today()),
                    history=benchmark(corpus(s, library.get("rows", [])), r, today()),
                    imported=len(library.get("rows", [])),
                    adopted=r.get("price_decision"),
                )
                return result
        except (
            KeyError,
            TypeError,
            AttributeError,
            ValueError,
            OverflowError,
            csv.Error,
        ) as err:
            return (
                dict(
                    error=(
                        str(err)
                        if type(err) == ValueError
                        else "Invalid input or historical CSV"
                    )
                ),
                422,
            )
