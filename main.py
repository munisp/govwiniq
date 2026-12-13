import os, sqlite3, json, uuid, time, subprocess, datetime as dt
from pathlib import Path
from contextlib import contextmanager
from flask import Flask, request, jsonify, send_from_directory, abort
import domain as d
import panel, strategy, growth, crm, crm_sync, teaming
import feeds, discovery, studio, readiness_bid as rb
import advisor, models
import ops, integrations, packet, capture, stream, watchlist
from flask import send_file
import access, billing, agents, specialist, requests

app = Flask(__name__, static_folder=None)
app.config["MAX_CONTENT_LENGTH"] = 3000000
dsn = os.getenv("DATABASE_URL")
issuer = os.getenv("OIDC_ISSUER")
if issuer:
    import jwt

    jwks = jwt.PyJWKClient(issuer + "/protocol/openid-connect/certs")
if os.getenv("MODE", "demo") != "demo" and not (issuer and dsn):
    raise RuntimeError("Set OIDC_ISSUER and DATABASE_URL")


@contextmanager
def db():
    if dsn:
        import psycopg

        c = psycopg.connect(dsn)
    else:
        c = sqlite3.connect(os.getenv("DB", "local.db"), timeout=10)
        c.execute("BEGIN IMMEDIATE")
    try:
        yield lambda q, p=(): c.execute(q.replace("?", "%s") if dsn else q, p)
        c.commit()
    except:
        c.rollback()
        raise
    finally:
        c.close()


with db() as q:
    if dsn:
        q("SELECT pg_advisory_xact_lock(487701)")
    access.init(q)
    ops.init(q)
    billing.init(q)
    agents.init(q)
    q(
        "CREATE TABLE IF NOT EXISTS spaces (tenant TEXT PRIMARY KEY, rev INTEGER, body TEXT)"
    )
    q(
        "CREATE TABLE IF NOT EXISTS events (id TEXT PRIMARY KEY, tenant TEXT, rev INTEGER, body TEXT, sent INTEGER DEFAULT 0)"
    )
    integrations.init(q)
    stream.init(q)
    watchlist.init(q)
    advisor.init(q)
    discovery.init(q)
    panel.init(q)
    strategy.init(q)
    growth.init(q)
    crm.init(q)
    crm_sync.init(q)
    teaming.init(q)


@app.before_request
def local_demo():
    if not issuer and (
        request.host.split(":")[0] not in ("localhost", "127.0.0.1")
        or request.headers.get("Sec-Fetch-Site") == "cross-site"
    ):
        abort(403)


def identity():
    if not issuer:
        return "sandbox", "operator", ["admin"]
    try:
        token = access.token(db)
        claims = jwt.decode(
            token,
            jwks.get_signing_key_from_jwt(token).key,
            algorithms=["RS256"],
            audience=d.slug,
            issuer=issuer,
            options={"require": ["exp", "sub", "tenant"]},
        )
        roles = claims["resource_access"][d.slug]["roles"]
        if (
            not isinstance(claims["tenant"], str)
            or not claims["tenant"]
            or not set(roles) & {"admin", "operator", "reader"}
        ):
            abort(403)
        return claims["tenant"], claims["sub"], roles
    except Exception:
        abort(401)


access.install(app, db, issuer)
ops.install(app, identity, db)
billing.install(app, db, identity, dsn)
agents.install(app, db, identity)
advisor.install(app, db, lambda: identity(), dsn)
if os.getenv("MODE") == "deployed" and (
    not os.getenv("STRIPE_KEY")
    or not os.getenv("PUBLIC_URL", "").startswith("https://")
):
    raise RuntimeError("Deployed mode requires billing and public HTTPS origin")
if os.getenv("MODE") == "deployed" or os.getenv("BILLING_MODE") == "live":
    import preflight

    errors = preflight.inspect(os.environ, billing.PLANS)
    if errors:
        raise RuntimeError(", ".join(errors))
if os.getenv("STRIPE_KEY"):
    live = os.getenv("BILLING_MODE") == "live"
    if (
        not issuer
        or not os.getenv("STRIPE_WEBHOOK")
        or not os.environ["STRIPE_KEY"].startswith("sk_live_" if live else "sk_test_")
    ):
        raise RuntimeError(
            "Use authenticated deployment with matching processor environment"
        )
    for plan in billing.PLANS:
        billing.price(plan)
    with db() as q:
        for (legacy,) in q(
            "SELECT DISTINCT plan FROM contracts WHERE length(ref)=32 AND status NOT IN ('cancelled','expired')"
        ).fetchall():
            if legacy in billing.LEGACY:
                old = os.getenv("PRICE_LEGACY_" + legacy.upper())
                if not old or old in {billing.price(x) for x in billing.PLANS}:
                    raise RuntimeError("Set a distinct legacy price for " + legacy)


@app.get("/ready")
def ready():
    with db() as q:
        q("SELECT 1")
    return {"ok": True}


def today():
    return dt.datetime.now(dt.timezone.utc).date()


discovery.install(
    app,
    db,
    lambda: identity(),
    today,
    lambda: os.getenv("REQUIRE_PAYMENT", "1" if issuer else "0") == "1",
)


crm.install(app, db, lambda: identity(), dsn)
teaming.install(app, db, lambda: identity(), dsn)
crm_sync.install(app, db, lambda: identity(), dsn)
growth.install(app, db, lambda: identity(), dsn, today)
panel.install(app, db, lambda: identity(), dsn)
strategy.install(app, db, lambda: identity(), dsn, today)


def change(tenant, actor, action=None, p=None, rev=None, key=None):
    with db() as q:
        q(
            "INSERT INTO spaces VALUES (?,0,?) ON CONFLICT DO NOTHING",
            (tenant, json.dumps(d.seed(today()) if not issuer else d.blank())),
        )
        n, raw = q(
            "SELECT rev,body FROM spaces WHERE tenant=?"
            + (" FOR UPDATE" if dsn else ""),
            (tenant,),
        ).fetchone()
        s = json.loads(raw)
        if action:
            if key and key in s.get("keys", []):
                return s, n
            if rev is not None and rev != n:
                raise ValueError("Another update arrived. Refresh and retry.")
            if action == "tick":
                if not d.tick(s, today()):
                    if not issuer or billing.valid(q, tenant):
                        agents.schedule(q, tenant, s, today())
                    return s, n
            else:
                if action == "connector":
                    specialist.merge(s, p, p["_external"], today())
                else:
                    if (
                        action == "sam"
                        and "_keyword" in p
                        and (
                            p["_keyword"]
                            not in watchlist.queries(s.get("saved_query", ""))
                            or (issuer and not billing.valid(q, tenant))
                        )
                    ):
                        return s, n
                    if (
                        action == "ocds"
                        and p.get("_scheduled")
                        and issuer
                        and not billing.valid(q, tenant)
                    ):
                        raise ValueError("Inactive subscription")
                    p = {**p, "_actor": actor}
                    if issuer and action in ["evaluate", "review", "sign", "clearance"]:
                        row = next(
                            (r for r in s["items"] if r["id"] == p.get("id")), {}
                        )
                        if actor in row.get("authors", []):
                            abort(403)
                    if action == "adopt_price":
                        item = next(
                            (x for x in s["items"] if x["id"] == p.get("id")), None
                        )
                        if not item or not discovery.current(q, tenant, item):
                            abort(409)
                        p["_price"] = strategy.adopt(q, tenant, item, p, today())
                    if action == "evidence" and p.get("assistance"):
                        p["_origin"] = advisor.provenance(q, tenant, actor, p, n)
                    if action in ("sign", "clearance") or (
                        action == "decision" and p.get("choice") != "No bid"
                    ):
                        item = next((x for x in s["items"] if x["id"] == p["id"]), None)
                        if item and not discovery.current(q, tenant, item):
                            raise ValueError(
                                "Notice changed. Review the latest documents and record a new version."
                            )
                    if action in ("new", "amend") and p.get("documents"):
                        if p.get("hit"):
                            hit = q(
                                "SELECT publisher FROM bid_hits WHERE tenant=? AND id=? LIMIT 1",
                                (tenant, p["hit"]),
                            ).fetchone()
                            if not hit:
                                raise ValueError("Refresh the search before linking")
                            p["_publisher"] = hit[0]
                            p["_market"] = [p["hit"], p["version"]]
                            if not discovery.current(
                                q, tenant, dict(market_source=p["_market"])
                            ):
                                raise ValueError(
                                    "Refresh the search and review the new notice"
                                )
                        refs = p["documents"].split(",")
                        if len(refs) > 20 or not all(
                            q(
                                "SELECT 1 FROM bid_docs WHERE tenant=? AND id=?",
                                (tenant, k),
                            ).fetchone()
                            for k in refs
                        ):
                            raise ValueError("Check original documents")
                        p["_docs"] = refs
                    if action == "publication":
                        import re

                        files = json.loads(p.get("attachments", "[]"))
                        if not isinstance(files, list) or len(files) > 12:
                            raise ValueError("Check PDF annexes")
                        seen = set()
                        for file in files:
                            if (
                                not isinstance(file, dict)
                                or not isinstance(file.get("name"), str)
                                or not re.fullmatch(
                                    r"[a-zA-Z0-9][a-zA-Z0-9_ .-]{0,85}\.pdf",
                                    file["name"],
                                    re.I,
                                )
                                or file["name"].lower() in seen
                            ):
                                raise ValueError("Use distinct plain PDF filenames")
                            seen.add(file["name"].lower())
                            if (
                                not isinstance(file.get("key"), str)
                                or not q(
                                    "SELECT 1 FROM bid_docs WHERE tenant=? AND id=? AND ext='pdf'",
                                    (tenant, file["key"]),
                                ).fetchone()
                            ):
                                raise ValueError("Unavailable PDF annex")
                        p["_attachments"] = files
                    if action == "compose":
                        pairs = json.loads(p["jobs"])
                        if not isinstance(pairs, dict) or not 1 <= len(pairs) <= 100:
                            raise ValueError("Select drafts")
                        item = next((x for x in s["items"] if x["id"] == p["id"]), None)
                        if not item:
                            raise ValueError("Missing pursuit")
                        for number, jid in pairs.items():
                            if not isinstance(jid, str) or not 1 <= int(number) <= len(
                                item["req"]
                            ):
                                raise ValueError("Invalid draft")
                            x = item["req"][int(number) - 1]
                            if x.get("response"):
                                raise ValueError("Existing response protected")
                            row = q(
                                "SELECT result FROM assistance WHERE tenant=? AND actor=? AND id=? AND state='review'",
                                (tenant, actor, jid),
                            ).fetchone()
                            if not row:
                                raise ValueError("Draft unavailable")
                            draft = json.loads(row[0])
                            fields = dict(
                                id=p["id"],
                                number=number,
                                assistance=jid,
                                response=draft["answer"],
                                owner=studio.expert(x["body"])["role"],
                                proof=" | ".join(
                                    c["source"] + " · " + c["quote"]
                                    for c in draft["citations"]
                                )[:3000],
                                _actor=actor,
                            )
                            fields["_origin"] = advisor.provenance(
                                q, tenant, actor, fields, n
                            )
                            d.apply(s, "evidence", fields, today())
                    else:
                        d.apply(s, action, p, today())
                    if action in ["evidence", "compose", "publication", "adopt_price"]:
                        row = next(r for r in s["items"] if r["id"] == p["id"])
                        if actor not in row.setdefault("authors", []):
                            row["authors"].append(actor)
            if not issuer or billing.valid(q, tenant):
                agents.schedule(q, tenant, s, today())
            n += 1
            event = dict(
                id=uuid.uuid4().hex,
                at=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                action=action,
                actor=actor,
                ref=(
                    s["items"][-1]["id"]
                    if action == "new"
                    else p.get("id", "") if p else ""
                ),
                rev=n,
            )
            ops.notify(q, event)
            s["history"] = ([event] + s.get("history", []))[:100]
            s["keys"] = ([key] + s.get("keys", []))[:500]
            q(
                "UPDATE spaces SET rev=?,body=? WHERE tenant=?",
                (n, json.dumps(s), tenant),
            )
            q(
                "INSERT INTO events(id,tenant,rev,body) VALUES(?,?,?,?)",
                (event["id"], tenant, n, json.dumps(event)),
            )
            integrations.stage(q, tenant, event["id"], n)
        return s, n


@app.route("/api", methods=["GET", "POST"])
def api():
    tenant, actor, roles = identity()
    try:
        args = []
        if request.method == "POST":
            if not issuer and (
                request.host.split(":")[0] not in ("127.0.0.1", "localhost")
                or request.headers.get("Sec-Fetch-Site") == "cross-site"
            ):
                abort(403)
            if not request.is_json or not request.headers.get("Idempotency-Key"):
                abort(400)
            data = request.json
            if (
                not isinstance(data, dict)
                or not isinstance(data.get("action"), str)
                or not isinstance(data.get("fields"), dict)
                or not all(isinstance(v, str) for v in data["fields"].values())
            ):
                abort(400)
            if not set(roles) & {"operator", "admin"}:
                abort(403)
            if data["action"] in d.admin and "admin" not in roles:
                abort(403)
            if (
                not isinstance(data["action"], str)
                or not data["action"]
                or data["action"] == "tick"
            ):
                abort(400)
            if (
                os.getenv("REQUIRE_PAYMENT", "1" if issuer else "0") == "1"
                and not billing.CARE
            ):
                with db() as q:
                    if not billing.valid(q, tenant):
                        abort(app.response_class("Payment required", status=402))
            if any(
                k.startswith("_") or any(ord(c) < 32 and c not in "\t\r\n" for c in v)
                for k, v in data["fields"].items()
            ):
                abort(400)
            if data["action"] == "register" and data["fields"].get("mode") == "sam":
                if data["fields"].get("kind") != "sam":
                    abort(400)
                data["fields"]["_expiry"] = rb.sam_result(data["fields"], today())
            if data["action"] == "sam":
                data["fields"]["_notices"] = d.sam(data["fields"], today())
            if data["action"] == "connector":
                if "admin" not in roles:
                    abort(403)
                try:
                    data["fields"]["_external"] = specialist.fetch(data["fields"])
                except (requests.RequestException, KeyError):
                    return {
                        "error": "Connector unavailable or incomplete configuration"
                    }, 503
            args = [
                data["action"],
                data["fields"],
                int(data["rev"]),
                request.headers["Idempotency-Key"],
            ]
        s, n = change(tenant, actor, *args)
        tasks = []
        if "admin" in roles:
            with db() as q:
                tasks = rb.action_list(q, tenant, s, today())
        return jsonify(
            brand=os.environ.get("PLATFORM_NAME") or "TenderLattice",
            registration_tasks=tasks,
            **display(s),
            registration_guides=rb.GUIDES,
            registrations=s.get("credentials_register", []) if "admin" in roles else [],
            clearances=(
                {
                    item["id"]: item["clearance"]
                    for item in s["items"]
                    if item.get("clearance")
                }
                if "admin" in roles
                else {}
            ),
            admin="admin" in roles,
            advisor_enabled=bool(
                set(roles) & {"admin", "operator"} and models.allowed(tenant)
            ),
            rev=n,
            history=s.get("history", []),
            demo=not issuer,
        )
    except (KeyError, IndexError, TypeError, ValueError, OverflowError) as e:
        return (
            jsonify(error=str(e) if isinstance(e, ValueError) else "Invalid request"),
            422,
        )


def display(s):
    out = d.view(s, today())
    return out


@app.get("/searches")
def search_activity():
    tenant, _, _ = identity()
    with db() as q:
        return dict(
            searches=watchlist.history(q, tenant),
            enabled=bool(os.getenv("SAM_API_KEY")),
        )


@app.get("/packet/<subject>")
def packet_download(subject):
    tenant, actor, roles = identity()
    if not set(roles) & {"operator", "admin"}:
        abort(403)
    with db() as q:
        if os.getenv(
            "REQUIRE_PAYMENT", "1" if issuer else "0"
        ) == "1" and not billing.valid(q, tenant):
            abort(app.response_class("Payment required", status=402))
        row = q("SELECT rev,body FROM spaces WHERE tenant=?", (tenant,)).fetchone()
    if not row:
        abort(404)
    r = next((x for x in json.loads(row[1])["items"] if x["id"] == subject), None)
    if not r:
        abort(404)
    if request.args.get("digest") != r.get("digest") or not d.ready(r, today()):
        abort(409)
    res = send_file(
        packet.build(r, today(), row[0]),
        mimetype="application/zip",
        as_attachment=True,
        download_name=f"internal-{subject}-{row[0]}.zip",
    )
    res.headers["Cache-Control"] = "private, no-store"
    return res


@app.get("/volumes/<subject>")
def external_volumes(subject):
    tenant, actor, roles = identity()
    if not set(roles) & {"operator", "admin"}:
        abort(403)
    with db() as q:
        if os.getenv(
            "REQUIRE_PAYMENT", "1" if issuer else "0"
        ) == "1" and not billing.valid(q, tenant):
            abort(app.response_class("Payment required", status=402))
        row = q("SELECT rev,body FROM spaces WHERE tenant=?", (tenant,)).fetchone()
    if not row:
        abort(404)
    workspace = json.loads(row[1])
    item = next((x for x in workspace["items"] if x["id"] == subject), None)
    if not item:
        abort(404)
    preview = request.args.get("preview") == "1"
    if not preview and rb.issues(workspace, item, today()):
        abort(409)
    if str(row[0]) != request.args.get("rev"):
        abort(409)
    annexes = []
    with db() as q:
        if not preview and not discovery.current(q, tenant, item):
            abort(409)
        for f in item.get("publication", {}).get("attachments", []):
            doc = q(
                "SELECT content FROM bid_docs WHERE tenant=? AND id=? AND ext='pdf'",
                (tenant, f["key"]),
            ).fetchone()
            if not doc:
                abort(409)
            annexes.append((f["key"], bytes(doc[0])))
    try:
        out = studio.build(item, today(), preview, annexes)
    except ValueError:
        abort(409)
    res = send_file(
        out,
        mimetype="application/zip",
        as_attachment=True,
        download_name=("review-" if preview else "submission-") + subject + ".zip",
    )
    res.headers["Cache-Control"] = "private, no-store"
    return res


@app.get("/integration-status")
def integration_status():
    tenant, actor, roles = identity()
    if "admin" not in roles:
        abort(403)
    cached = stream.cache_revision(tenant)
    with db() as q:
        return jsonify(
            **integrations.status(q, tenant),
            cached=cached,
            activity=stream.activity(q, tenant),
            can_retry=bool(issuer and "operations_reviewer" in roles),
        )


@app.post("/integration-retry")
def integration_retry():
    tenant, actor, roles = identity()
    if not issuer or not {"admin", "operations_reviewer"} <= set(roles):
        abort(403)
    p = request.get_json()
    if not isinstance(p, dict) or not all(
        isinstance(p.get(k), str) and p[k].strip() and len(p[k]) <= 150
        for k in ("destination", "source", "ticket")
    ):
        abort(400)
    with db() as q:
        if not integrations.retry(
            q, tenant, p["destination"], p["source"], actor, p["ticket"]
        ):
            abort(409)
    return {"queued": True}


@app.get("/health")
def health():
    return {"name": d.slug, "ready": True}


@app.get("/")
@app.get("/<name>")
def staticfile(name="index.html"):
    return send_from_directory("web", name)


def sweep():
    with db() as q:
        tenants = q("SELECT tenant FROM spaces").fetchall()
    for (tenant,) in tenants:
        state, _ = change(tenant, "scheduler", "tick", {})
        watchlist.run(db, tenant, state, today(), change, bool(issuer))
        feeds.run(db, tenant, today(), change, bool(issuer))
        discovery.sweep(
            db,
            tenant,
            today(),
            os.getenv("REQUIRE_PAYMENT", "1" if issuer else "0") == "1",
        )
        growth.daily(db, tenant, today())
        crm.sweep(db, tenant, dsn)
        crm_sync.daily(db, tenant, dsn)
    agents.work(db, 5)
    ops.drain(db)


if __name__ == "__main__":
    import sys, threading

    if "sweep" in sys.argv:
        sweep()
        integrations.beat(db, "cron")
        if integrations.targets() and os.getenv("OUTBOX_MODE") != "dedicated":
            from integrations import publish

            publish()
    else:

        def loop():
            while True:
                time.sleep(30)
                try:
                    sweep()
                except Exception:
                    app.logger.exception("Sweep failed")

        if not issuer and models.allowed("sandbox"):
            threading.Thread(target=advisor.serve, args=(db, dsn), daemon=True).start()
        threading.Thread(target=loop, daemon=True).start()
        app.run(host="127.0.0.1", port=int(os.getenv("PORT", "8112")), threaded=True)
