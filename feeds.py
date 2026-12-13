"""Scheduled pull of one approved Nigerian OCDS release package per configured organization."""

import os, datetime as dt, json, requests, hashlib, time, uuid
from urllib.parse import urlsplit
import billing, domain


def url():
    value = os.getenv("NG_OCDS_URL", "")
    u = urlsplit(value)
    if u.scheme != "https" or not u.hostname or u.username or u.password or u.fragment:
        raise ValueError("Set an HTTPS release package URL")
    return value


def fetch():
    with requests.get(url(), stream=True, timeout=(4, 15), allow_redirects=False) as r:
        if r.status_code != 200:
            raise ValueError("Publisher unavailable")
        b = bytearray()
        for chunk in r.iter_content(32768):
            b.extend(chunk)
            if len(b) > 1500000:
                raise ValueError("Oversize feed")
    data = json.loads(b)
    if (
        not isinstance(data, dict)
        or not isinstance(data.get("releases"), list)
        or not 1 <= len(data["releases"]) <= 100
    ):
        raise ValueError("Invalid OCDS package")
    return data


def run(db, tenant, t, change, paid):
    if not os.getenv("NG_OCDS_URL") or tenant != os.getenv("NG_OCDS_TENANT"):
        return
    now = int(time.time())
    lease = uuid.uuid4().hex
    row = (tenant, "OCDS · Nigeria", str(t))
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
            return
        n = q(
            "SELECT attempts FROM searches WHERE tenant=? AND keyword=? AND day=?", row
        ).fetchone()[0]
    status = "complete"
    hits = 0
    try:
        data = fetch()
        hits = len(data["releases"])
        package = json.dumps(data, ensure_ascii=False)
        change(
            tenant,
            "scheduler",
            "ocds",
            dict(package=package, _scheduled=True),
            key="feed-" + hashlib.sha256(package.encode()).hexdigest(),
        )
    except (
        requests.RequestException,
        ValueError,
        TypeError,
        KeyError,
        OverflowError,
        RecursionError,
    ) as exc:
        if str(exc) != "No new or updated tenders in this package":
            status = "failed" if n >= 4 else "waiting"
    with db() as q:
        q(
            "UPDATE searches SET state=?,updated=?,hits=?,due=? WHERE tenant=? AND keyword=? AND day=? AND lease=?",
            (status, int(time.time()), hits, now + 300 * 2 ** min(n, 5), *row, lease),
        )
