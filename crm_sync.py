"""Bounded read-only imports. Provider credentials never enter a workspace."""

import csv, io, os, re, json, hashlib, time
from urllib.parse import urlsplit, quote
import requests
from flask import request, abort
import crm, advisor, discovery
from common import text, require


def config(t):
    if t != os.getenv("CRM_TENANT"):
        return []
    return [
        k
        for k, keys in {
            "Salesforce": ["SF_HOST", "SF_TOKEN"],
            "Dynamics": ["DYNAMICS_HOST", "DYNAMICS_TOKEN"],
            "Microsoft": ["GRAPH_DRIVE", "GRAPH_FOLDER", "GRAPH_TOKEN"],
        }.items()
        if all(os.getenv(s) for s in keys)
    ]


def fetch(url, token, params=None):
    r = requests.get(
        url,
        headers={"Authorization": "Bearer " + token, "Accept": "application/json"},
        params=params,
        timeout=(4, 12),
        allow_redirects=False,
    )
    if r.status_code != 200:
        raise requests.RequestException()
    return r.json()


def contacts(source, p):
    if source == "CSV":
        items = list(
            csv.DictReader(
                io.StringIO(text(p, "csv", 500000).lstrip("\ufeff")), strict=True
            )
        )
    elif source == "Salesforce":
        host = os.environ["SF_HOST"]
        require(
            re.fullmatch(r"[a-zA-Z0-9-]+\.my\.salesforce\.com", host),
            "Check Salesforce hostname",
        )
        records = fetch(
            "https://" + host + "/services/data/v62.0/query",
            os.environ["SF_TOKEN"],
            {
                "q": "SELECT Name,Email,Title,Phone,Account.Name,HasOptedOutOfEmail,DoNotCall FROM Contact WHERE Email != null AND AccountId != null ORDER BY LastModifiedDate DESC LIMIT 250"
            },
        )["records"]
        items = [
            dict(
                name=x["Name"],
                email=x["Email"],
                role=x.get("Title"),
                account=x["Account"]["Name"],
                phone=x.get("Phone"),
                blocked=x.get("HasOptedOutOfEmail") or x.get("DoNotCall"),
            )
            for x in records
        ]
    else:
        require(source == "Dynamics")
        host = os.environ["DYNAMICS_HOST"]
        require(
            re.fullmatch(r"[a-zA-Z0-9-]+\.crm[0-9]*\.dynamics\.com", host),
            "Check Dynamics hostname",
        )
        records = fetch(
            "https://" + host + "/api/data/v9.2/contacts",
            os.environ["DYNAMICS_TOKEN"],
            {
                "$select": "fullname,emailaddress1,jobtitle,telephone1,donotemail,donotphone",
                "$expand": "parentcustomerid_account($select=name)",
                "$filter": "emailaddress1 ne null and parentcustomerid_account/accountid ne null",
                "$orderby": "modifiedon desc",
                "$top": "250",
            },
        )["value"]
        items = [
            dict(
                name=x["fullname"],
                email=x["emailaddress1"],
                role=x.get("jobtitle"),
                phone=x.get("telephone1"),
                account=x["parentcustomerid_account"]["name"],
                blocked=x.get("donotphone") or x.get("donotemail"),
            )
            for x in records
        ]
    return normalize(items)


def normalize(items):
    require(isinstance(items, list) and 1 <= len(items) <= 250, "Supply 1–250 contacts")
    result = []
    for x in items:
        require(isinstance(x, dict))
        blocked = str(x.get("blocked", "")).casefold().strip()
        require(
            blocked in ("yes", "true", "1", "on", "no", "false", "0", "", "none"),
            "Invalid contact preference",
        )
        rec = dict(
            account=text(x, "account"),
            name=text(x, "name"),
            email=text(x, "email").lower(),
            role=crm.optional(x, "role"),
            phone=crm.optional(x, "phone"),
            blocked=blocked in ("yes", "true", "1", "on"),
        )
        crm.fields({"kind": "contact"}, rec)
        result.append(rec)
    require(
        len({x["email"] for x in result}) == len(result),
        "Resolve duplicate email addresses in this batch",
    )
    return result


def apply(q, t, actor, items, now, source):
    report = dict(accounts=0, created=0, updated=0, unchanged=0)
    for x in normalize(items):
        account = crm.unique(q, t, "account", " ".join(x["account"].casefold().split()))
        if not account:
            account = crm.create(
                q,
                t,
                actor,
                dict(
                    kind="account",
                    name=x["account"],
                    category="Prospect",
                    region="Confirm region",
                ),
                now,
                set(),
            )["id"]
            report["accounts"] += 1
        key = crm.unique(q, t, "contact", x["email"])
        if not key:
            crm.create(
                q,
                t,
                actor,
                {**x, "kind": "contact", "account": account},
                now,
                set(),
            )
            report["created"] += 1
        else:
            old = crm.read(q, t, key, "contact")
            require(
                old["account"] == account,
                "Email already linked to another account. Review ownership.",
            )
            x["blocked"] = x["blocked"] or old["status"] == "Do not contact"
            r = old.copy()
            for k in ("phone", "role"):
                x[k] = x[k] or old[k]
            crm.fields(r, x)
            if old != r:
                crm.save(q, t, actor, r, "Imported", now, source, old)
                report["updated"] += 1
            else:
                report["unchanged"] += 1
    return report


def library(p):
    host = (
        "https://graph.microsoft.com/v1.0/drives/"
        + quote(os.environ["GRAPH_DRIVE"], safe="")
        + "/items/"
    )
    token = os.environ["GRAPH_TOKEN"]
    files = fetch(
        host + quote(os.environ["GRAPH_FOLDER"], safe="") + "/children",
        token,
        {"$select": "id,name,size,file,eTag", "$top": "100"},
    )["value"]
    visible = [
        dict(id=f["id"], name=f["name"], version=f["eTag"])
        for f in files
        if "file" in f
        and f["size"] <= 2000000
        and f["name"].lower().endswith((".pdf", ".txt", ".docx"))
    ]
    if not p.get("file"):
        return dict(files=visible)
    doc = next(
        (
            x
            for x in visible
            if x["id"] == p["file"] and x["version"] == p.get("version")
        ),
        None,
    )
    require(doc, "File changed or unavailable. Refresh the list.")
    # Request a fresh content location only for the selected item. Never forward Graph authorization.
    with requests.get(
        host + quote(doc["id"], safe="") + "/content",
        headers={"Authorization": "Bearer " + token, "If-Match": doc["version"]},
        allow_redirects=False,
        timeout=10,
        stream=True,
    ) as r:
        require(r.status_code == 302, "Check Microsoft file access")
        url = r.headers["Location"]
        dest = urlsplit(url)
        require(
            dest.scheme == "https"
            and dest.hostname
            and dest.hostname.endswith(
                (".sharepoint.com", ".1drv.com", ".onedrive.com")
            )
            and not dest.username
            and dest.port in (None, 443),
            "Unsupported Microsoft file host",
        )
    with requests.get(url, timeout=12, stream=True, allow_redirects=False) as r:
        require(r.status_code == 200, "File download failed")
        data = bytearray()
        for chunk in r.iter_content(65536):
            data.extend(chunk)
            require(len(data) <= 2000000)
    try:
        full, _ = discovery.read(bytes(data), doc["name"].split(".")[-1].lower())
    except Exception:
        raise ValueError("Use a searchable document") from None
    return dict(full=full, key=hashlib.sha256(data).hexdigest())


def snapshot(q, t):
    records = q(
        "SELECT id,version FROM crm_records WHERE tenant=? AND kind IN ('account','contact') ORDER BY id",
        (t,),
    ).fetchall()
    return hashlib.sha256(json.dumps(records).encode()).hexdigest()


def install(app, db, identity, dsn):
    @app.route("/crm/import", methods=["GET", "POST"])
    def intake():
        t, actor, roles = identity()
        if "admin" not in roles:
            abort(403)
        with db() as q:
            if not advisor.limit(q, t):
                abort(app.response_class("Payment required", status=402))
        available = ["CSV"] + config(t)
        if request.method == "GET":
            with db() as q:
                runs = [
                    dict(source=k, due=d, report=json.loads(r))
                    for k, d, r in q(
                        "SELECT source,due,report FROM crm_sync_runs WHERE tenant=?",
                        (t,),
                    ).fetchall()
                ]
            return dict(sources=available, runs=runs)
        p = request.get_json()
        if (
            not isinstance(p, dict)
            or p.get("consent") is not True
            or p.get("source") not in available
        ):
            abort(403)
        source = p["source"]
        try:
            if source == "Microsoft":
                return library(p)
            if p.get("op") == "preview":
                items = contacts(source, p)
                with db() as q:
                    return dict(items=items, snapshot=snapshot(q, t))
            require(p.get("op") == "apply")
            with db() as q:
                row = q(
                    "SELECT rev FROM spaces WHERE tenant=?"
                    + (" FOR UPDATE" if dsn else ""),
                    (t,),
                ).fetchone()
                if not row:
                    abort(404)
                if not advisor.limit(q, t):
                    abort(app.response_class("Payment required", status=402))
                if snapshot(q, t) != p.get("snapshot"):
                    abort(409)
                return apply(q, t, actor, p.get("items"), int(time.time()), source)
        except requests.RequestException:
            return (
                dict(
                    error="Provider unavailable. Check read permissions and configuration."
                ),
                503,
            )
        except (ValueError, KeyError, TypeError, csv.Error, AttributeError) as e:
            return (
                dict(error=str(e) if type(e) == ValueError else "Invalid source data"),
                422,
            )


def init(q):
    q(
        "CREATE TABLE IF NOT EXISTS crm_sync_runs(tenant TEXT,source TEXT,lease TEXT,due BIGINT,report TEXT,PRIMARY KEY(tenant,source))"
    )


def daily(db, t, dsn):
    """One explicitly configured source per workspace. Never hold locks during I/O."""
    source = os.getenv("CRM_DAILY_SOURCE", "")
    if source not in ("Salesforce", "Dynamics") or source not in config(t):
        return
    import uuid

    lease = uuid.uuid4().hex
    now = int(time.time())
    with db() as q:
        if not advisor.limit(q, t):
            return
        q(
            "INSERT INTO crm_sync_runs VALUES(?,?,'',0,'{}') ON CONFLICT DO NOTHING",
            (t, source),
        )
        if not q(
            "UPDATE crm_sync_runs SET lease=?,due=? WHERE tenant=? AND source=? AND due<=?",
            (lease, now + 900, t, source, now),
        ).rowcount:
            return
        prior = snapshot(q, t)
    try:
        batch = contacts(source, {})
        with db() as q:
            row = q(
                "SELECT rev FROM spaces WHERE tenant=?"
                + (" FOR UPDATE" if dsn else ""),
                (t,),
            ).fetchone()
            if (
                not row
                or not advisor.limit(q, t)
                or config(t).count(source) != 1
                or snapshot(q, t) != prior
            ):
                raise ValueError("Changed during synchronization")
            if not q(
                "UPDATE crm_sync_runs SET lease='',due=? WHERE tenant=? AND source=? AND lease=?",
                (now + 86400, t, source, lease),
            ).rowcount:
                return
            report = apply(q, t, "scheduler", batch, now, source)
            q(
                "UPDATE crm_sync_runs SET report=? WHERE tenant=? AND source=?",
                (json.dumps(dict(at=now, status="Complete", **report)), t, source),
            )
    except (ValueError, TypeError, KeyError, AttributeError, requests.RequestException):
        with db() as q:
            q(
                "UPDATE crm_sync_runs SET lease='',due=?,report=? WHERE tenant=? AND source=? AND lease=?",
                (
                    now + 3600,
                    json.dumps(
                        dict(
                            at=now,
                            status="Review provider, contact conflicts or access. Retrying in one hour.",
                        )
                    ),
                    t,
                    source,
                    lease,
                ),
            )
