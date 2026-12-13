"""Bilateral draft rooms. Only an explicit shared passage crosses workspaces."""

import time, uuid, json, datetime as dt, hashlib
from flask import request, abort
import advisor, readiness_bid
from common import require, text, date


def init(q):
    q(
        "CREATE TABLE IF NOT EXISTS team_checks(tenant TEXT,listing TEXT,digest TEXT,expires TEXT,actor TEXT,evidence TEXT,PRIMARY KEY(tenant,listing))"
    )
    q(
        "CREATE TABLE IF NOT EXISTS team_rooms(id TEXT PRIMARY KEY,host TEXT,guest TEXT,state TEXT,version BIGINT,title TEXT,host_digest TEXT,guest_digest TEXT)"
    )
    q(
        "CREATE TABLE IF NOT EXISTS team_passages(room TEXT,version BIGINT,listing TEXT,actor TEXT,at BIGINT,body TEXT,PRIMARY KEY(room,version))"
    )


def install(app, db, identity, dsn):
    @app.route("/teaming", methods=["GET", "POST"])
    def teaming():
        tenant, actor, roles = identity()
        if "admin" not in roles:
            abort(403)
        post = request.method == "POST"
        p = request.get_json() if post else {}
        if not isinstance(p, dict):
            abort(400)
        now = int(time.time())
        today = dt.datetime.fromtimestamp(now, dt.timezone.utc).date()
        lock = " FOR UPDATE" if post and dsn else ""
        try:
            verified = None
            if p.get("op") == "verify" and p.get("uei"):
                require(p.get("consent") is True)
                listing = text(p, "listing")
                with db() as q:
                    if not advisor.limit(q, tenant):
                        abort(402)
                    row = q(
                        "SELECT body FROM team_directory WHERE listing=? AND tenant<>? AND expires>?",
                        (listing, tenant, now),
                    ).fetchone()
                    if not row:
                        abort(404)
                    body = row[0]
                    require(
                        not q(
                            "SELECT 1 FROM team_checks WHERE tenant=? AND listing=? AND digest=? AND expires>=?",
                            (
                                tenant,
                                listing,
                                hashlib.sha256(body.encode()).hexdigest(),
                                str(today),
                            ),
                        ).fetchone(),
                        "Revoke existing review before replacing it",
                    )
                uei = text(p, "uei").upper()
                expiry = readiness_bid.sam_result(
                    dict(reference=uei, company=json.loads(body)["company"]), today
                )
                verified = hashlib.sha256(body.encode()).hexdigest()
                now = int(time.time())
                require(dt.datetime.fromtimestamp(now, dt.timezone.utc).date() == today)
            with db() as q:
                if not advisor.limit(q, tenant):
                    abort(app.response_class("Payment required", status=402))
                # A consistent listing order prevents mutual invitations racing.
                cards = {}
                me = None
                for t, k, body in q(
                    "SELECT tenant,listing,body FROM team_directory WHERE expires>? ORDER BY listing"
                    + lock,
                    (now,),
                ).fetchall():
                    if t == tenant:
                        me = k
                    cards[k] = dict(
                        name=json.loads(body)["company"],
                        digest=hashlib.sha256(body.encode()).hexdigest(),
                    )
                checked = {
                    k: dict(expires=exp, evidence=ev, reviewer=a)
                    for k, d, exp, a, ev in q(
                        "SELECT listing,digest,expires,actor,evidence FROM team_checks WHERE tenant=? AND expires>=?",
                        (tenant, str(today)),
                    ).fetchall()
                    if k in cards and cards[k]["digest"] == d
                }
                rooms = []
                for key, h, g, status, v, title, hd, gd in q(
                    "SELECT id,host,guest,state,version,title,host_digest,guest_digest FROM team_rooms WHERE (host=? OR guest=?) AND state<>'Ended' ORDER BY id"
                    + lock,
                    (me, me),
                ).fetchall():
                    if (
                        h not in cards
                        or g not in cards
                        or hd != cards[h]["digest"]
                        or gd != cards[g]["digest"]
                    ):
                        continue
                    peer = h if me == g else g
                    consent = (
                        q(
                            "SELECT COUNT(*) FROM team_checks c JOIN team_directory d ON d.tenant=c.tenant WHERE c.expires>=? AND ((d.listing=? AND c.listing=? AND c.digest=?) OR (d.listing=? AND c.listing=? AND c.digest=?))",
                            (str(today), h, g, gd, g, h, hd),
                        ).fetchone()[0]
                        == 2
                    )
                    room = dict(
                        id=key,
                        peer=peer,
                        title=title,
                        state=status,
                        version=v,
                        incoming=me == g,
                        verified=consent,
                        entries=[],
                    )
                    rooms.append(room)
                    if status == "Active" and consent:
                        room["entries"] = [
                            dict(author=cards[k]["name"], at=at, body=b)
                            for k, at, b in q(
                                "SELECT listing,at,body FROM team_passages WHERE room=? ORDER BY version DESC LIMIT 50",
                                (key,),
                            ).fetchall()
                        ]
                if not post:
                    return dict(
                        listed=bool(me),
                        partners=[
                            dict(id=k, name=c["name"], check=checked.get(k))
                            for k, c in cards.items()
                            if k != me
                        ],
                        rooms=rooms,
                    )
                op = text(p, "op")
                if op in ("verify", "revoke", "invite"):
                    key = text(p, "listing")
                    if key not in cards or key == me:
                        abort(404)
                    if op == "verify":
                        until = date(p, "expires")
                        require(
                            today <= until <= today + dt.timedelta(days=365)
                            and p.get("consent") is True,
                            "Confirm credentials, exclusion and conflict checks, valid for up to one year",
                        )
                        evidence = text(p, "evidence", 1200)
                        if verified:
                            require(cards[key]["digest"] == verified)
                            until = min(
                                until,
                                dt.date.fromisoformat(expiry),
                                today + dt.timedelta(days=6),
                            )
                            require(until >= today)
                            evidence = f"SAM All Awards • {uei} • checked {today} • registration expires {expiry} • {evidence}"
                        else:
                            evidence = "Manual review • " + evidence
                        q(
                            "INSERT INTO team_checks VALUES(?,?,?,?,?,?) ON CONFLICT(tenant,listing) DO UPDATE SET digest=excluded.digest,expires=excluded.expires,actor=excluded.actor,evidence=excluded.evidence",
                            (
                                tenant,
                                key,
                                cards[key]["digest"],
                                str(until),
                                actor,
                                evidence,
                            ),
                        )
                    elif op == "revoke":
                        q(
                            "DELETE FROM team_checks WHERE tenant=? AND listing=?",
                            (tenant, key),
                        )
                    else:
                        require(
                            me and key in checked and p.get("consent") is True,
                            "Publish your listing and complete verification first",
                        )
                        require(
                            not any(x["peer"] == key for x in rooms),
                            "A collaboration already exists",
                        )
                        q(
                            "INSERT INTO team_rooms VALUES(?,?,?,'Pending',1,?,?,?)",
                            (
                                uuid.uuid4().hex,
                                me,
                                key,
                                text(p, "title"),
                                cards[me]["digest"],
                                cards[key]["digest"],
                            ),
                        )
                else:
                    key = text(p, "room")
                    room = next((r for r in rooms if r["id"] == key), None)
                    if not room:
                        abort(404)
                    if room["version"] != p.get("version"):
                        abort(409)
                    status = room["state"]
                    if op == "accept":
                        require(
                            room["incoming"]
                            and status == "Pending"
                            and room["verified"]
                            and p.get("consent") is True,
                            "Both parties must verify each other",
                        )
                        status = "Active"
                    elif op == "share":
                        require(
                            status == "Active"
                            and room["verified"]
                            and p.get("consent") is True,
                            "Check both approvals",
                        )
                        q(
                            "INSERT INTO team_passages VALUES(?,?,?,?,?,?)",
                            (
                                key,
                                room["version"] + 1,
                                me,
                                actor,
                                now,
                                text(p, "body", 8000),
                            ),
                        )
                    elif op == "end":
                        status = "Ended"
                    else:
                        abort(400)
                    q(
                        "UPDATE team_rooms SET version=version+1,state=? WHERE id=?",
                        (status, key),
                    )
                q(
                    "INSERT INTO growth_log VALUES(?,?,?,?,?,?)",
                    (tenant, uuid.uuid4().hex, actor, op, key, now),
                )
                return dict(saved=True)
        except (ValueError, TypeError, KeyError):
            return (
                dict(
                    error="Check approval, evidence, expiration, listing and room status."
                ),
                422,
            )
