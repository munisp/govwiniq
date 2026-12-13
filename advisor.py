"""Review-only proposal assistance. All sources belong to a single workspace revision."""

import hashlib, json, os, time, uuid
from flask import request, abort
import models, capture, integrations
from intelligence import tokens

from billing import LIMITS


def init(q):
    q(
        "CREATE TABLE IF NOT EXISTS assistance(id TEXT PRIMARY KEY, tenant TEXT, subject TEXT, number INTEGER, revision BIGINT, actor TEXT, provider TEXT, model TEXT, mode TEXT, selection TEXT, state TEXT, attempts INTEGER, due BIGINT, lease TEXT, created BIGINT, result TEXT, route TEXT)"
    )
    q("CREATE INDEX IF NOT EXISTS assistance_due ON assistance(state,due)")
    q("CREATE INDEX IF NOT EXISTS assistance_usage ON assistance(tenant,created)")


def limit(q, t):
    if (
        os.getenv("MODE", "demo") == "demo"
        and not os.getenv("OIDC_ISSUER")
        and os.getenv("REQUIRE_PAYMENT") != "1"
    ):
        return LIMITS["Enterprise"]
    row = q(
        "SELECT plan FROM contracts WHERE tenant=? AND subject='org' AND until_at>? AND status IN ('paid','past_due')",
        (t, int(time.time())),
    ).fetchone()
    return LIMITS.get(row[0], 0) if row else 0


def options(s, subject, number):
    r = next((r for r in s["items"] if r["id"] == subject), None)
    if (
        not r
        or r["pending"]
        or r["state"] in capture.CLOSED
        or not 1 <= number <= len(r["req"])
    ):
        raise ValueError()
    x = r["req"][number - 1]
    if len(x["body"]) > 8000:
        raise ValueError()
    criteria = set(tokens(x["body"]))
    choices = []
    for i, e in enumerate(s["library"] + s["partners"], 1):
        words = set(tokens(e["skills"] + " " + e["proof"]))
        choices.append((len(criteria & words) / max(1, len(criteria | words)), i, e))
    sources = {"R": x["body"]}
    if x.get("evaluation"):
        sources["F"] = x["evaluation"]["factor"]
    if x.get("response"):
        sources["D"] = x["response"]
    if x.get("proof"):
        sources["P"] = x["proof"]
    for _, i, e in sorted(choices, key=lambda a: -a[0])[:4]:
        sources["E" + str(i)] = e["name"] + " — " + e["proof"]
    return sources


def route(provider):
    return hashlib.sha256(
        json.dumps([models.name(provider), models.endpoint(provider)]).encode()
    ).hexdigest()


def install(app, db, identity, dsn):
    @app.post("/interview")
    def interview():
        t, actor, roles = identity()
        p = request.get_json()
        if (
            not isinstance(p, dict)
            or not {"admin", "operator"} & set(roles)
            or p.get("consent") is not True
        ):
            abort(403)
        provider = p.get("provider")
        if provider not in models.allowed(t):
            abort(403)
        lens = p.get("lens")
        if lens not in ("Technical", "Program manager", "Commercial", "Compliance"):
            abort(400)
        a = p.get("answer")
        if not isinstance(a, str) or not 8 <= len(a.strip()) <= 5000:
            abort(422)
        n = p.get("number")
        subject = p.get("subject")
        if type(n) != int or not isinstance(subject, str):
            abort(400)
        now = int(time.time())
        with db() as q:
            row = q(
                "SELECT rev,body FROM spaces WHERE tenant=?"
                + (" FOR UPDATE" if dsn else ""),
                (t,),
            ).fetchone()
            if not row or p.get("rev") != row[0]:
                abort(409)
            quota = limit(q, t)
            if not quota:
                abort(app.response_class("Payment required", status=402))
            try:
                source = options(json.loads(row[1]), subject, n)["R"]
            except ValueError:
                abort(422)
            used = q(
                "SELECT count(*) FROM assistance WHERE tenant=? AND created>=?",
                (t, now - now % 86400),
            ).fetchone()[0]
            if used >= quota:
                abort(429)
            # Only metering metadata is stored. No interview transcript or answer.
            q(
                "INSERT INTO assistance VALUES(?,?,?,?,?,?,?,?,?,?,'session',1,?,'',?,'',?)",
                (
                    uuid.uuid4().hex,
                    t,
                    subject,
                    n,
                    row[0],
                    actor,
                    provider,
                    models.name(provider),
                    "interview",
                    "[]",
                    now,
                    now,
                    route(provider),
                ),
            )
        try:
            answer = models.infer(
                provider, "interview", dict(R=source, A=a.strip(), lens=lens)
            )
        except models.Unavailable:
            abort(503)
        except models.Invalid:
            return dict(error="Evaluator output failed citation checks."), 422
        with db() as q:
            if (
                not limit(q, t)
                or provider not in models.allowed(t)
                or not q(
                    "SELECT 1 FROM spaces WHERE tenant=? AND rev=?", (t, row[0])
                ).fetchone()
            ):
                abort(409)
        return dict(model=models.name(provider), **answer)

    @app.route("/advisor", methods=["GET", "POST"])
    def access():
        t, actor, roles = identity()
        if not set(roles) & {"admin", "operator"}:
            abort(403)
        post = request.method == "POST"
        data = request.get_json() if post else request.args
        if not hasattr(data, "get"):
            abort(400)
        with db() as q:
            row = q(
                "SELECT rev,body FROM spaces WHERE tenant=?"
                + (" FOR UPDATE" if dsn and post else ""),
                (t,),
            ).fetchone()
            if not row:
                abort(404)
            rev, body = row
            available = models.allowed(t)
            quota = limit(q, t)
            if not quota:
                abort(app.response_class("Payment required", status=402))
            now = int(time.time())
            used = q(
                "SELECT count(*) FROM assistance WHERE tenant=? AND created>=?",
                (t, now - now % 86400),
            ).fetchone()[0]
            if not post and data.get("job"):
                item = q(
                    "SELECT state,revision,provider,model,result,mode,route FROM assistance WHERE id=? AND tenant=? AND actor=?",
                    (data["job"], t, actor),
                ).fetchone()
                if not item:
                    abort(404)
                state, version, provider, model, result, mode, expected = item
                if (
                    version != rev
                    or provider not in available
                    or route(provider) != expected
                ):
                    state = "stale"
                return dict(
                    state=state,
                    mode=mode,
                    model=model,
                    result=json.loads(result) if state == "review" else None,
                )
            subject = data.get("subject")
            try:
                number = int(data.get("number"))
                sources = options(json.loads(body), subject, number)
            except (TypeError, ValueError):
                abort(422)
            if not post:
                return dict(
                    rev=rev,
                    sources=sources,
                    providers={k: models.name(k) for k in available},
                    remaining=max(0, quota - used),
                    limit=quota,
                )
            provider, mode, selection = (
                data.get("provider"),
                data.get("mode"),
                data.get("sources"),
            )
            if data.get("rev") != rev:
                abort(409)
            if provider not in available or data.get("consent") is not True:
                abort(403)
            if (
                not isinstance(mode, str)
                or mode not in models.MODES
                or not isinstance(selection, list)
                or len(selection) > 7
                or not all(isinstance(k, str) and k in sources for k in selection)
                or "R" not in selection
                or (mode == "critique" and "D" not in selection)
                or (mode in models.TRANSLATIONS and selection != ["R"])
            ):
                abort(400)
            selection = json.dumps(sorted(set(selection)))
            fingerprint = route(provider)
            # Keep every attempt's audit identifier immutable, including failed jobs.
            prior = q(
                "SELECT id FROM assistance WHERE tenant=? AND actor=? AND subject=? AND number=? AND revision=? AND provider=? AND mode=? AND selection=? AND route=? AND state IN ('queued','running','review') LIMIT 1",
                (
                    t,
                    actor,
                    subject,
                    number,
                    rev,
                    provider,
                    mode,
                    selection,
                    fingerprint,
                ),
            ).fetchone()
            if prior:
                return dict(job=prior[0])
            jid = uuid.uuid4().hex
            if used >= quota:
                abort(429)
            q(
                "INSERT INTO assistance VALUES(?,?,?,?,?,?,?,?,?,?,'queued',0,?,'',?,'',?)",
                (
                    jid,
                    t,
                    subject,
                    number,
                    rev,
                    actor,
                    provider,
                    models.name(provider),
                    mode,
                    selection,
                    now,
                    now,
                    fingerprint,
                ),
            )
            return dict(job=jid), 202


def work(db, dsn):
    now = int(time.time())
    lease = uuid.uuid4().hex
    with db() as q:
        row = q(
            "SELECT id,tenant,subject,number,revision,provider,mode,selection,attempts,route FROM assistance WHERE state IN ('queued','running') AND due<=? ORDER BY due,created LIMIT 1"
            + (" FOR UPDATE SKIP LOCKED" if dsn else ""),
            (now,),
        ).fetchone()
        if not row:
            return False
        jid, t, subject, n, revision, provider, mode, selection, attempts, expected = (
            row
        )
        q(
            "UPDATE assistance SET state='running',lease=?,due=?,attempts=attempts+1 WHERE id=?",
            (lease, now + 150, jid),
        )
        workspace = q("SELECT rev,body FROM spaces WHERE tenant=?", (t,)).fetchone()
        enabled = limit(q, t)
    result = ""
    state = "stale"
    try:
        if (
            workspace
            and workspace[0] == revision
            and enabled
            and provider in models.allowed(t)
            and route(provider) == expected
        ):
            options_map = options(json.loads(workspace[1]), subject, n)
            choice = json.loads(selection)
            if mode == "panel":
                from panel import LENSES

                context = {k: options_map[k] for k in choice["keys"]}
                context["lens"] = LENSES[choice["lens"]]
            else:
                context = {k: options_map[k] for k in choice}
            result = json.dumps(models.infer(provider, mode, context))
            state = "review"
    except models.Unavailable:
        state = "queued" if attempts < 2 else "unavailable"
    except (models.Invalid, ValueError, KeyError):
        state = "withheld"
    with db() as q:
        if not q(
            "SELECT 1 FROM spaces WHERE tenant=? AND rev=?", (t, revision)
        ).fetchone() or not limit(q, t):
            state, result = "stale", ""
        q(
            "UPDATE assistance SET state=?,result=?,lease='',due=? WHERE id=? AND lease=?",
            (state, result, int(time.time()) + 15 * (attempts + 1), jid, lease),
        )
    return True


def serve(db, dsn):
    last = 0
    while True:
        if time.monotonic() - last > 20:
            integrations.beat(db, "advisor")
            with db() as q:
                q(
                    "UPDATE assistance SET result='',state='expired' WHERE created<? AND state!='expired'",
                    (int(time.time()) - 86400 * 7,),
                )
            last = time.monotonic()
        if not work(db, dsn):
            time.sleep(1)


if __name__ == "__main__":
    from main import db, dsn

    serve(db, dsn)


def provenance(q, tenant, actor, fields, rev):
    row = q(
        "SELECT model,provider,result,route FROM assistance WHERE id=? AND tenant=? AND actor=? AND subject=? AND number=? AND revision=? AND state='review' AND mode='draft' AND created>?",
        (
            fields["assistance"],
            tenant,
            actor,
            fields["id"],
            int(fields["number"]),
            rev,
            int(time.time()) - 604800,
        ),
    ).fetchone()
    if (
        not row
        or row[1] not in models.allowed(tenant)
        or route(row[1]) != row[3]
        or not limit(q, tenant)
    ):
        raise ValueError("Draft no longer valid for this response")
    data = json.loads(row[2])
    return dict(
        job=fields["assistance"],
        model=row[0],
        provider=row[1],
        edited=fields["response"].strip() != data["answer"].strip(),
        sources=sorted(set(r["source"] for r in data["citations"])),
    )
