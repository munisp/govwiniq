"""Daily title searches, durable work leases and bounded retry."""

import os, uuid, time, hashlib
import domain, billing
from common import require


def queries(value):
    result = list(
        dict.fromkeys(
            s.strip()
            for s in value.splitlines()
            if s.strip() and s.strip().lower() != "off"
        )
    )
    require(
        len(result) <= 5 and all(len(x) <= 150 for x in result),
        "Use at most five searches of 150 characters each",
    )
    return result


def init(q):
    q(
        "CREATE TABLE IF NOT EXISTS searches (tenant TEXT,keyword TEXT,day TEXT,attempts INTEGER,state TEXT,due BIGINT,lease TEXT,updated BIGINT,hits INTEGER,PRIMARY KEY(tenant,keyword,day))"
    )


def history(q, tenant):
    return [
        dict(keyword=k, day=d, attempts=n, state=state, updated=u, hits=h)
        for k, d, n, state, u, h in q(
            "SELECT keyword,day,attempts,state,updated,hits FROM searches WHERE tenant=? ORDER BY updated DESC LIMIT 20",
            (tenant,),
        ).fetchall()
    ]


def run(db, tenant, state, t, change, paid):
    if not os.getenv("SAM_API_KEY"):
        return
    for keyword in queries(state.get("saved_query", "")):
        now = int(time.time())
        lease = uuid.uuid4().hex
        row = (tenant, keyword, str(t))
        with db() as q:
            if paid and not billing.valid(q, tenant):
                return
            q(
                "INSERT INTO searches VALUES(?,?,?,0,'waiting',0,'',?,0) ON CONFLICT DO NOTHING",
                (*row, now),
            )
            if not q(
                "UPDATE searches SET lease=?,state='running',attempts=attempts+1,due=?,updated=? WHERE tenant=? AND keyword=? AND day=? AND state IN ('waiting','running') AND due<=?",
                (lease, now + 180, now, *row, now),
            ).rowcount:
                continue
            n = q(
                "SELECT attempts FROM searches WHERE tenant=? AND keyword=? AND day=?",
                row,
            ).fetchone()[0]
        hits = 0
        status = "complete"
        try:
            notices = domain.sam(dict(query=keyword), t)
            hits = len(notices)
            if notices:
                change(
                    tenant,
                    "scheduler",
                    "sam",
                    dict(_notices=notices, _keyword=keyword),
                    key="watch-"
                    + hashlib.sha256((str(t) + keyword).encode()).hexdigest(),
                )
        except ValueError as e:
            if str(e) != "No new dated notices found":
                status = "failed" if n >= 4 else "waiting"
        with db() as q:
            q(
                "UPDATE searches SET state=?,updated=?,hits=?,due=? WHERE tenant=? AND keyword=? AND day=? AND lease=?",
                (
                    status,
                    int(time.time()),
                    hits,
                    now + 300 * 2 ** min(n, 5),
                    *row,
                    lease,
                ),
            )
