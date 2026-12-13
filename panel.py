"""Two independent scoring passes on the same approved source selections."""

import json, time, uuid
from flask import request, abort
from common import require
import advisor, models

LENSES = {
    "Independent evaluator": "Compare every promise with the requirement and identify unsupported claims.",
    "Capture director": "Test differentiation and whether proposed benefits answer this buyer's priorities.",
    "Procurement specialist": "Check mandatory instructions, missing artifacts and submission dependencies.",
    "Customer analyst": "Distinguish explicit mission needs from unsubstantiated assumptions about the buyer.",
    "Competition analyst": "Challenge generic differentiators. Do not invent competitors or claim their pricing.",
    "Solution architect": "Test feasibility, interfaces, dependencies and failure recovery.",
    "Health specialist": "Check exchange specifications, clinical workflow, reconciliation and evidence.",
    "Data architect": "Trace data lineage, exception handling and measurable quality controls.",
    "Program manager": "Check dependencies, staffing, schedule, milestones and accountability.",
    "Development specialist": "Test localization, local capacity, donor conditions and sustainability.",
    "Partnership manager": "Identify unsupported partner commitments, gaps and handover dependencies.",
    "Pricing director": "Check consistency of pricing assumptions and deliverables without inventing amounts.",
    "Proposal writer": "Check clarity, directness, response structure and verifiable proof.",
    "Graphics specialist": "Review the text for missing interface and process explanations that a diagram should clarify. Do not claim to see images.",
    "Compliance director": "Identify mandatory conditions without supporting evidence or a test.",
    "Executive reviewer": "Identify the strongest credible objection and how to address it.",
}


def init(q):
    q(
        "CREATE TABLE IF NOT EXISTS review_panels (tenant TEXT, actor TEXT, subject TEXT, revision BIGINT, created BIGINT, body TEXT, PRIMARY KEY(tenant,actor,subject,revision))"
    )


def result(data, ctx):
    if (
        not isinstance(data, dict)
        or set(data) != {"score", "answer", "citations"}
        or type(data["score"]) != int
        or not 1 <= data["score"] <= 5
    ):
        raise models.Invalid()
    out = models.validate({k: data[k] for k in ("answer", "citations")}, ctx)
    if "D" not in {c["source"] for c in out["citations"]}:
        raise models.Invalid()
    return {**out, "score": data["score"]}


def aggregate(rows):
    totals = {p: 0 for p in models.NAMES}
    total = done = 0
    flags = []
    for row in rows:
        w = row["weight"]
        total += w
        entries = row["reviews"]
        if any(entries.get(p, {}).get("state") != "review" for p in totals):
            continue
        done += 1
        scores = []
        for key in totals:
            score = entries[key]["result"]["score"]
            scores.append(score)
            totals[key] += w * score
        row["spread"] = max(scores) - min(scores)
        row["priority"] = w * (5 - min(scores))
        if row["spread"] or min(scores) < 4:
            flags.append(row)
    complete = bool(rows) and done == len(rows)
    return dict(
        rows=rows,
        complete=complete,
        paired=done,
        weighted=(
            {p: round(20 * totals[p] / total, 1) for p in totals} if complete else None
        ),
        revisit=[
            r["number"]
            for r in sorted(flags, key=lambda v: (-v["priority"], -v["spread"]))
        ],
    )


def install(app, db, identity, dsn):
    @app.route("/panel", methods=["GET", "POST"])
    def panel_access():
        t, actor, roles = identity()
        if not set(roles) & {"operator", "admin"}:
            abort(403)
        post = request.method == "POST"
        data = request.get_json() if post else request.args
        if not hasattr(data, "get") or not isinstance(data.get("subject"), str):
            abort(400)
        subject = data["subject"]
        with db() as q:
            row = q(
                "SELECT rev,body FROM spaces WHERE tenant=?"
                + (" FOR UPDATE" if dsn and post else ""),
                (t,),
            ).fetchone()
            if not row:
                abort(404)
            rev, raw = row
            s = json.loads(raw)
            item = next((r for r in s["items"] if r["id"] == subject), None)
            if not item:
                abort(404)
            quota = advisor.limit(q, t)
            if not quota:
                abort(app.response_class("Payment required", status=402))
            now = int(time.time())
            remain = max(
                0,
                quota
                - q(
                    "SELECT count(*) FROM assistance WHERE tenant=? AND created>=?",
                    (t, now - now % 86400),
                ).fetchone()[0],
            )
            links = {p: models.name(p) for p in models.allowed(t)}
            enabled = (
                len(set(links.values())) == 2
                and len({models.endpoint(p) for p in links}) == 2
            )
            args = (t, actor, subject, rev)
            saved = q(
                "SELECT body FROM review_panels WHERE tenant=? AND actor=? AND subject=? AND revision=?",
                args,
            ).fetchone()
            rows = json.loads(saved[0]) if saved else []
            if post:
                if rev != data.get("rev"):
                    abort(409)
                if not enabled or data.get("consent") is not True:
                    abort(403)
                lens = data.get("lens", "Independent evaluator")
                if not isinstance(lens, str) or lens not in LENSES:
                    abort(400)
                nums = data.get("numbers")
                if (
                    not isinstance(nums, list)
                    or not 1 <= len(nums) <= 100
                    or any(
                        type(n) != int or not 1 <= n <= len(item["req"]) for n in nums
                    )
                    or len(set(nums)) != len(nums)
                ):
                    abort(400)
                proof = data.get("proof") is True
                remaining = []
                for n in nums:
                    x = item["req"][n - 1]
                    try:
                        sources = advisor.options(s, subject, n)
                    except ValueError:
                        abort(422)
                    if "D" not in sources:
                        abort(422)
                    selected = (
                        ["R", "D"]
                        + (["P"] if proof and "P" in sources else [])
                        + (["F"] if "F" in sources else [])
                    )
                    existing = next((a for a in rows if a["number"] == n), None)
                    if existing:
                        if existing["sources"] != selected or existing["lens"] != lens:
                            abort(409)
                        continue
                    e = x.get("evaluation", {})
                    remaining.append(
                        dict(
                            number=n,
                            lens=lens,
                            weight=e.get("weight", 1),
                            factor=e.get("factor", "Equal weight fallback"),
                            sources=selected,
                            jobs={},
                        )
                    )
                if 2 * len(remaining) > remain:
                    abort(429)
                for a in remaining:
                    for p, model in links.items():
                        jid = uuid.uuid4().hex
                        q(
                            "INSERT INTO assistance VALUES(?,?,?,?,?,?,?,?,?,?,'queued',0,?,'',?,'',?)",
                            (
                                jid,
                                t,
                                subject,
                                a["number"],
                                rev,
                                actor,
                                p,
                                model,
                                "panel",
                                json.dumps({"keys": a["sources"], "lens": a["lens"]}),
                                now,
                                now,
                                advisor.route(p),
                            ),
                        )
                        a["jobs"][p] = jid
                if remaining:
                    rows.extend(remaining)
                    q(
                        "INSERT INTO review_panels VALUES(?,?,?,?,?,?) ON CONFLICT(tenant,actor,subject,revision) DO UPDATE SET body=excluded.body,created=excluded.created",
                        (*args, now, json.dumps(rows)),
                    )
                return dict(queued=2 * len(remaining), rev=rev), 202
            if rows:
                jobs = {
                    j[0]: j[1:]
                    for j in q(
                        "SELECT id,state,model,result,route,provider,created FROM assistance WHERE tenant=? AND actor=? AND subject=? AND revision=? AND mode='panel'",
                        args,
                    ).fetchall()
                }
                for a in rows:
                    a["reviews"] = {}
                    for p, key in a.pop("jobs").items():
                        state, model, raw, expected, provider, created = jobs.get(
                            key, ("expired", "", "", "", p, 0)
                        )
                        if not enabled or p != provider or expected != advisor.route(p):
                            state = "stale"
                        elif now - created >= 604800:
                            state = "expired"
                        a["reviews"][p] = dict(
                            state=state,
                            model=model,
                            result=json.loads(raw) if state == "review" else None,
                        )
            return dict(
                **aggregate(rows),
                lenses=LENSES,
                models=links,
                enabled=enabled,
                remaining=remain,
                rev=rev,
                total=len(item["req"])
            )
