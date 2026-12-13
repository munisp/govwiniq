"""Tenant-scoped CRM and service desk. Mutations and audit entries commit together."""

import datetime as dt, hashlib, json, re, time, uuid
from collections import Counter, defaultdict
from flask import request, abort
import advisor, ops, capture
from common import CURRENCIES
from common import text, require, cents, date

SLA = {"Critical": (1, 8), "High": (4, 24), "Normal": (12, 72), "Low": (24, 168)}
FLOW = {
    "New": ["Working"],
    "Working": ["Waiting", "Resolved"],
    "Waiting": ["Working", "Resolved"],
    "Resolved": ["Closed", "Working"],
    "Closed": ["Working"],
}
STAGES = {
    "Lead": 10,
    "Qualified": 30,
    "Capture": 50,
    "Proposal": 70,
    "Submitted": 85,
    "Won": 100,
    "Lost": 0,
}
TYPES = {
    "account": ["Buyer", "Partner", "Prospect", "Customer", "Donor"],
    "case": [
        "Registration",
        "Proposal",
        "Partner",
        "Delivery",
        "Billing",
        "Support",
        "Compliance",
    ],
}
ACTIVITIES = ["Note", "Call", "Meeting", "Email", "Evidence", "Decision"]


def init(q):
    q("""CREATE TABLE IF NOT EXISTS crm_records(
    tenant TEXT,id TEXT,kind TEXT,account TEXT,parent TEXT,subject TEXT,owner TEXT,
    status TEXT,due BIGINT,version BIGINT,updated BIGINT,body TEXT,unique_key TEXT,
    PRIMARY KEY(tenant,id),UNIQUE(tenant,kind,unique_key))""")
    q("CREATE INDEX IF NOT EXISTS crm_queue ON crm_records(tenant,kind,due)")
    q("CREATE INDEX IF NOT EXISTS crm_parent ON crm_records(tenant,parent,status)")
    q("CREATE INDEX IF NOT EXISTS crm_account ON crm_records(tenant,account,updated)")
    q(
        """CREATE TABLE IF NOT EXISTS crm_history(tenant TEXT,id TEXT,version BIGINT,actor TEXT,at BIGINT,action TEXT,note TEXT,changes TEXT,PRIMARY KEY(tenant,id,version))"""
    )
    q(
        "CREATE TABLE IF NOT EXISTS crm_requests(tenant TEXT,actor TEXT,request_id TEXT,digest TEXT,record TEXT,PRIMARY KEY(tenant,actor,request_id))"
    )


def read(q, t, key, kind=None):
    require(isinstance(key, str) and bool(key), "Select a record")
    row = q("SELECT body FROM crm_records WHERE tenant=? AND id=?", (t, key)).fetchone()
    if not row:
        abort(404)
    rec = json.loads(row[0])
    require(not kind or rec["kind"] == kind, "Wrong record type")
    return rec


def optional(p, key, n=250):
    return text(p, key, n) if p.get(key) else ""


def unique(q, t, kind, key):
    row = q(
        "SELECT id FROM crm_records WHERE tenant=? AND kind=? AND unique_key=?",
        (t, kind, key),
    ).fetchone()
    return row[0] if row else None


def save(q, t, actor, r, op, now, note="", before=None):
    before = before or {}
    version = before.get("version", 0)
    r.update(version=version + 1, updated=now)
    kind = r["kind"]
    key = None
    if kind == "account":
        key = " ".join(r["name"].casefold().split())
    if kind == "contact":
        key = r["email"].casefold()
    if kind == "deal" and r["subject"]:
        key = r["subject"]
    if r.get("origin"):
        key = r["origin"]
    if key:
        require(
            unique(q, t, kind, key) in (None, r["id"]),
            "Duplicate account, email, pursuit or external reference",
        )
    values = (
        r["account"],
        r["parent"],
        r["subject"],
        r["owner"],
        r["status"],
        next_due(r),
        version + 1,
        now,
        json.dumps(r),
        key,
    )
    if version:
        if not q(
            "UPDATE crm_records SET account=?,parent=?,subject=?,owner=?,status=?,due=?,version=?,updated=?,body=?,unique_key=? WHERE tenant=? AND id=? AND version=?",
            (*values, t, r["id"], version),
        ).rowcount:
            abort(409)
    else:
        q(
            "INSERT INTO crm_records VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (t, r["id"], kind, *values),
        )
    changes = {
        k: v
        for k, v in r.items()
        if k not in ("updated", "version", "id") and before.get(k) != v
    }
    q(
        "INSERT INTO crm_history VALUES(?,?,?,?,?,?,?,?)",
        (t, r["id"], version + 1, actor, now, op, note, json.dumps(changes)),
    )
    if op in ("Escalated", "Assigned", "Reopened", "Deadline case"):
        ops.notify(
            q,
            dict(
                id=uuid.uuid4().hex,
                action="crm." + op.lower().replace(" ", "_"),
                at=dt.datetime.fromtimestamp(now, dt.timezone.utc).isoformat(),
            ),
        )
    return r


def next_due(r):
    if r["kind"] == "case" and r["status"] in ("New", "Working", "Waiting"):
        return r["resolve_by"] if r.get("responded") else r["respond_by"]
    if r["kind"] == "task" and r["status"] == "Open":
        return r["deadline"]
    return None


def expiry(p):
    when = dt.datetime.fromisoformat(text(p, "deadline"))
    require(when.tzinfo is not None, "Include a timezone")
    return int(when.timestamp())


def start_clock(r, now):
    first, last = SLA[r["priority"]]
    r.update(
        opened=now,
        respond_by=now + first * 3600,
        resolve_by=now + last * 3600,
        responded=None,
        resolved=None,
        escalation=0,
        resolution="",
    )


def stage(r, p):
    status = text(p, "stage")
    require(status in STAGES, "Choose a pipeline stage")
    r.update(
        status=status,
        reason=text(p, "reason", 2000) if status in ("Won", "Lost") else "",
    )


def fields(r, p):
    kind = r["kind"]
    r["name"] = text(p, "name")
    if kind in TYPES:
        r["category"] = text(p, "category")
        require(r["category"] in TYPES[kind])
    if kind == "account":
        r.update(region=text(p, "region"), website=optional(p, "website"))
    if kind == "contact":
        email = text(p, "email").lower()
        require(re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email), "Check email address")
        r.update(
            email=email,
            role=optional(p, "role"),
            phone=optional(p, "phone"),
            status="Do not contact" if p.get("blocked") is True else "Active",
        )
    if kind == "deal":
        currency = text(p, "currency")
        require(currency in CURRENCIES)
        r.update(
            amount=cents(p, "amount"),
            currency=currency,
            expected=str(date(p, "expected")),
        )
    if kind == "case":
        r.update(description=text(p, "description", 8000), queue=text(p, "queue", 80))
    if kind == "task":
        r["deadline"] = expiry(p)


def create(q, t, actor, p, now, subjects, origin=None):
    kind = text(p, "kind")
    require(kind in ("account", "contact", "deal", "case", "task"))
    key = uuid.uuid4().hex
    parent = optional(p, "parent")
    subject = optional(p, "subject")
    contact = optional(p, "contact")
    account = key if kind == "account" else text(p, "account")
    if kind != "account":
        read(q, t, account, "account")
    if parent:
        base = read(q, t, parent)
        require(
            kind == "task"
            and base["kind"] in ("case", "deal", "account", "contact")
            and base["account"] == account,
            "Invalid task parent",
        )
        require(base["status"] not in ("Closed", "Resolved"), "Reopen the case first")
        subject = base["subject"]
    if contact:
        require(
            read(q, t, contact, "contact")["account"] == account
            and kind in ("case", "deal", "task"),
            "Contact belongs to a different account",
        )
    if subject:
        require(
            subject in subjects and kind in ("case", "deal", "task"), "Unknown pursuit"
        )
    r = dict(
        id=key,
        kind=kind,
        account=account,
        contact=contact,
        owner=optional(p, "owner") or actor,
        subject=subject,
        parent=parent,
        status="Active",
        created=now,
    )
    fields(r, p)
    if kind == "case":
        r.update(status="New", priority=text(p, "priority"))
        require(r["priority"] in SLA)
        start_clock(r, now)
    if kind == "task":
        r["status"] = "Open"
    if kind == "deal":
        stage(r, p)
    if origin:
        r["origin"] = origin
    return save(q, t, actor, r, "Deadline case" if origin else "Created", now)


def mutate(q, t, actor, p, now, subjects, admin):
    op = text(p, "op")
    if op == "create":
        return create(q, t, actor, p, now, subjects)
    r = read(q, t, text(p, "id"))
    if p.get("version") != r["version"]:
        abort(409)
    before = r.copy()
    note = optional(p, "note", 6000)
    kind = r["kind"]
    if op == "activity":
        op = text(p, "activity")
        require(op in ACTIVITIES and note, "Choose activity and enter a note")
    elif op == "edit":
        require(
            r["status"] not in ("Closed", "Done", "Resolved"), "Reopen before editing"
        )
        fields(r, p)
    elif op == "link":
        require(kind in ("case", "deal") and r["status"] != "Closed")
        require(
            not r["subject"] and p.get("subject") in subjects,
            "Select an unlinked pursuit",
        )
        r["subject"] = text(p, "subject")
    elif op == "priority" and kind == "case":
        if not admin:
            abort(403)
        priority = text(p, "priority")
        require(
            r["status"] in ("New", "Working", "Waiting")
            and priority in SLA
            and priority != r["priority"]
            and note,
            "Choose a new priority and explain why",
        )
        first, last = SLA[priority]
        r.update(
            priority=priority,
            respond_by=(
                r["opened"] + first * 3600 if not r["responded"] else r["respond_by"]
            ),
            resolve_by=r["opened"] + last * 3600,
        )
    elif op == "assign":
        require(r["status"] not in ("Closed", "Done"))
        r["owner"] = text(p, "owner")
        if kind == "case":
            r["queue"] = text(p, "queue")
        op = "Assigned"
    elif op == "stage" and kind == "deal":
        if r["status"] in ("Won", "Lost") and not admin:
            abort(403)
        stage(r, p)
    elif op == "complete" and kind == "task":
        require(r["status"] == "Open" and note, "Enter a completion note")
        r.update(status="Done", completed=now)
    elif op == "transition" and kind == "case":
        target = text(p, "target")
        old = r["status"]
        require(
            target in FLOW[old] and note,
            "Choose a valid transition and document the decision",
        )
        if target == "Closed" and not admin:
            abort(403)
        if target in ("Resolved", "Closed"):
            require(
                not q(
                    "SELECT 1 FROM crm_records WHERE tenant=? AND parent=? AND kind='task' AND status='Open' LIMIT 1",
                    (t, r["id"]),
                ).fetchone(),
                "Complete open tasks first",
            )
        if old in ("Closed", "Resolved") and target == "Working":
            op = "Reopened"
            start_clock(r, now)
        if target == "Resolved":
            r.update(resolved=now, resolution=note)
        if target == "Working" and not r["responded"]:
            r["responded"] = now
        r["status"] = target
    else:
        raise ValueError("Action unavailable for this record")
    return save(q, t, actor, r, op, now, note, before)


def sweep(db, t, dsn, now=None):
    now = int(time.time()) if now is None else now
    with db() as q:
        if not advisor.limit(q, t):
            return
        row = q(
            "SELECT body FROM spaces WHERE tenant=?" + (" FOR UPDATE" if dsn else ""),
            (t,),
        ).fetchone()
        if not row:
            return
        # Only linked active deals opt into deadline monitoring.
        items = {x["id"]: x for x in json.loads(row[0])["items"]}
        for (raw,) in q(
            "SELECT body FROM crm_records WHERE tenant=? AND kind='deal' AND subject<>'' AND status NOT IN ('Won','Lost')",
            (t,),
        ).fetchall():
            deal = json.loads(raw)
            r = items.get(deal["subject"])
            if not r or r["state"] in capture.CLOSED:
                continue
            when = capture.cutoff(r)
            stamp = (
                int(when.timestamp())
                if when
                else int(
                    dt.datetime.fromisoformat(r["due"] + "T00:00:00+00:00").timestamp()
                )
            )
            origin = "deadline:" + r["id"] + ":" + str(stamp)
            if -86400 <= stamp - now <= 259200 and not unique(q, t, "case", origin):
                create(
                    q,
                    t,
                    "scheduler",
                    dict(
                        kind="case",
                        account=deal["account"],
                        contact=deal["contact"],
                        owner=deal["owner"],
                        subject=r["id"],
                        name=("Check deadline • " + r["name"])[:250],
                        queue="Capture",
                        priority="High",
                        category="Proposal",
                        description="Verify exact cutoff, amendments, unresolved requirements and submission access.",
                    ),
                    now,
                    items,
                    origin,
                )
        for (raw,) in q(
            "SELECT body FROM crm_records WHERE tenant=? AND due<=? ORDER BY due",
            (t, now),
        ).fetchall():
            r = json.loads(raw)
            level = 2 if r["kind"] == "case" and now >= r["resolve_by"] else 1
            if r.get("escalation", 0) >= level:
                continue
            old = r.copy()
            r["escalation"] = level
            save(
                q,
                t,
                "scheduler",
                r,
                "Escalated",
                now,
                (
                    "Resolution overdue"
                    if level == 2
                    else (
                        "First response overdue"
                        if r["kind"] == "case"
                        else "Task overdue"
                    )
                ),
                old,
            )


def overview(q, t, actor, now):
    counts = Counter()
    totals = defaultdict(lambda: dict(open=0, weighted=0, won=0))
    records = []
    queues = defaultdict(Counter)
    for (raw,) in q(
        "SELECT body FROM crm_records WHERE tenant=? ORDER BY updated DESC,id", (t,)
    ).fetchall():
        r = json.loads(raw)
        k = r["kind"]
        due = next_due(r)
        overdue = due is not None and due <= now
        counts[k] += 1
        counts["overdue"] += overdue
        counts["mine"] += r["owner"] == actor and due is not None
        if k == "case":
            counts["open"] += due is not None
            stats = queues[r["queue"]]
            stats["active"] += int(due is not None)
            stats["overdue"] += int(overdue)
            stats["resolved"] += int(bool(r["resolved"]))
            stats["on_time"] += int(
                bool(r["resolved"] and r["resolved"] <= r["resolve_by"])
            )
            counts["late_response"] += (r["responded"] or now) > r["respond_by"]
            counts["late_resolution"] += (r["resolved"] or now) > r["resolve_by"]
        if k == "deal":
            cur = totals[r["currency"]]
            if r["status"] == "Won":
                cur["won"] += r["amount"]
            elif r["status"] != "Lost":
                cur["open"] += r["amount"]
                cur["weighted"] += (r["amount"] * STAGES[r["status"]] + 50) // 100
        records.append(dict(**r, due=due, overdue=overdue))
    return dict(
        actor=actor,
        records=records,
        counts=dict(counts),
        queues=dict(queues),
        totals=dict(totals),
        stages=STAGES,
        flow=FLOW,
        types=TYPES,
        sla=SLA,
        activities=ACTIVITIES,
    )


def install(app, db, identity, dsn):
    @app.route("/crm", methods=["GET", "POST"])
    def crm():
        t, actor, roles = identity()
        post = request.method == "POST"
        if not {"admin", "operator"} & set(roles):
            abort(403)
        now = int(time.time())
        try:
            with db() as q:
                if not advisor.limit(q, t):
                    abort(app.response_class("Payment required", status=402))
                if post:
                    p = request.get_json()
                    if not isinstance(p, dict):
                        abort(400)
                    rid = text(request.headers, "Idempotency-Key", 120)
                    digest = hashlib.sha256(
                        json.dumps(p, sort_keys=True).encode()
                    ).hexdigest()
                    row = q(
                        "SELECT body FROM spaces WHERE tenant=?"
                        + (" FOR UPDATE" if dsn else ""),
                        (t,),
                    ).fetchone()
                    if not row:
                        abort(404)
                    seen = q(
                        "SELECT digest,record FROM crm_requests WHERE tenant=? AND actor=? AND request_id=?",
                        (t, actor, rid),
                    ).fetchone()
                    if seen:
                        if seen[0] != digest:
                            abort(409)
                        return dict(id=seen[1], replay=True)
                    subjects = {x["id"] for x in json.loads(row[0])["items"]}
                    result = mutate(q, t, actor, p, now, subjects, "admin" in roles)
                    q(
                        "INSERT INTO crm_requests VALUES(?,?,?,?,?)",
                        (t, actor, rid, digest, result["id"]),
                    )
                    return dict(id=result["id"], version=result["version"])
                key = request.args.get("id")
                if not key:
                    return overview(q, t, actor, now)
                r = read(q, t, key)
                timeline = [
                    dict(
                        id=i,
                        version=v,
                        actor=a,
                        at=at,
                        action=op,
                        note=n,
                        changes=json.loads(c),
                    )
                    for i, v, a, at, op, n, c in q(
                        "SELECT h.id,h.version,h.actor,h.at,h.action,h.note,h.changes FROM crm_history h JOIN crm_records r ON r.id=h.id AND r.tenant=h.tenant WHERE h.tenant=? AND (h.id=? OR r.parent=? OR r.account=?) ORDER BY h.at DESC,h.id,h.version DESC",
                        (t, key, key, key),
                    ).fetchall()
                ]
                return dict(record=r, timeline=timeline)
        except (TypeError, ValueError, KeyError, OverflowError) as e:
            return (
                dict(
                    error=str(e) if type(e) == ValueError else "Check the record fields"
                ),
                422,
            )
