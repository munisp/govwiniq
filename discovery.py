"""Subscriber watches and bounded retrieval of published notices."""

import datetime as dt, hashlib, io, json, os, re, time, uuid, zipfile
from html.parser import HTMLParser
from urllib.parse import urlsplit, urljoin
from concurrent.futures import ThreadPoolExecutor
import requests
from flask import request, abort, send_file
from common import text, require
import billing, domain, recommendations

# Each indexed result must come from a selected publisher.
DIRECT = {
    "uk": "UK · Find a Tender",
    "global_ocds": "International · approved OCDS release package",
    "sam": "Federal · SAM.gov",
    "wb": "World Bank · projects",
    "ng": "Nigeria · OCDS",
}
INDEX = {
    "plans": (
        "Development finance · procurement plans",
        "worldbank.org afdb.org adb.org isdb.org",
    ),
    "early": (
        "US · forecasts and industry days",
        "acquisition.gov gsa.gov sam.gov hhs.gov dhs.gov",
    ),
    "regional": (
        "Africa · national procurement portals",
        "bpp.gov.ng tenders.go.ke nest.go.tz etenders.gov.za umucyo.gov.rw",
    ),
    "state": (
        "US states",
        "alabama.gov alaska.gov az.gov arkansas.gov ca.gov colorado.gov ct.gov delaware.gov florida.gov georgia.gov hawaii.gov idaho.gov illinois.gov in.gov iowa.gov ks.gov ky.gov la.gov maine.gov maryland.gov mass.gov michigan.gov mn.gov ms.gov mo.gov mt.gov nebraska.gov nv.gov nh.gov nj.gov nm.gov ny.gov nc.gov nd.gov ohio.gov oklahoma.gov oregon.gov pa.gov ri.gov sc.gov sd.gov tn.gov texas.gov utah.gov vermont.gov virginia.gov wa.gov wv.gov wisconsin.gov wyo.gov",
    ),
    "local": (
        "US counties and cities",
        "nyc.gov dc.gov montgomerycountymd.gov baltimorecity.gov fairfaxcounty.gov chicago.gov lacounty.gov houstontx.gov",
    ),
    "sl": (
        "US state & local bid networks",
        "procurement.opengov.com bidnetdirect.com bonfirehub.com planetbids.com bidsandtenders.net",
    ),
    "imf": ("International Monetary Fund", "imf.org"),
    "gates": (
        "Gates Foundation · funding & RFPs",
        "gatesfoundation.org grandchallenges.org",
    ),
    "adb": ("Asian Development Bank", "adb.org"),
    "afdb": ("African Development Bank", "afdb.org"),
    "un": ("UN procurement & UNDP", "ungm.org procurement-notices.undp.org unops.org"),
    "health": (
        "WHO, UNICEF, Gavi & Global Fund",
        "who.int unicef.org gavi.org theglobalfund.org",
    ),
    "au": (
        "African Union & regional bodies",
        "au.int africacdc.org ecowas.int eac.int sadc.int",
    ),
    "donors": (
        "EU, development banks & donors",
        "ted.europa.eu eib.org isdb.org ebrd.com giz.de afd.fr mcc.gov",
    ),
    "intl": (
        "International · other institutions",
        "ifc.org worldbank.org wfp.org unfpa.org unhcr.org fao.org iom.int",
    ),
}
AFRICA = "africa|african|afrique|algeria|angola|benin|botswana|burkina faso|burundi|cabo verde|cape verde|cameroon|central african republic|chad|comoros|congo|drc|côte d’ivoire|cote d'ivoire|ivory coast|djibouti|egypt|equatorial guinea|eritrea|eswatini|ethiopia|gabon|gambia|ghana|guinea|kenya|lesotho|liberia|libya|madagascar|malawi|mali|mauritania|mauritius|morocco|mozambique|namibia|niger|nigeria|rwanda|sao tome|são tomé|senegal|seychelles|sierra leone|somalia|south africa|sudan|tanzania|togo|tunisia|uganda|zambia|zimbabwe|zanzibar"


def sources():
    d = INDEX.copy()
    for key in ("state", "local", "intl"):
        extra = os.getenv("BID_" + key.upper() + "_DOMAINS", "").lower().split()
        require(all(re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,}", x) for x in extra))
        d[key] = (d[key][0], d[key][1] + " " + " ".join(extra))
    return d


def revision(x):
    return hashlib.sha256(json.dumps(x, sort_keys=True).encode()).hexdigest()


def current(q, tenant, item):
    if not item.get("market_source"):
        return True
    ref, digest = item["market_source"]
    row = q(
        "SELECT digest FROM bid_versions WHERE tenant=? AND id=?", (tenant, ref)
    ).fetchone()
    return bool(row and row[0] != "withdrawn" and row[0] == digest)


def init(q):
    q(
        "CREATE TABLE IF NOT EXISTS bid_release_times(tenant TEXT,id TEXT,published TEXT,PRIMARY KEY(tenant,id))"
    )
    q(
        "CREATE TABLE IF NOT EXISTS bid_versions (tenant TEXT,id TEXT,digest TEXT,PRIMARY KEY(tenant,id))"
    )
    q(
        "CREATE TABLE IF NOT EXISTS bid_watches (tenant TEXT,id TEXT,config TEXT,due BIGINT,lease TEXT,report TEXT,PRIMARY KEY(tenant,id))"
    )
    q(
        "CREATE TABLE IF NOT EXISTS bid_hits (tenant TEXT,watch TEXT,id TEXT,publisher TEXT,body TEXT,PRIMARY KEY(tenant,watch,id))"
    )
    q(
        "CREATE TABLE IF NOT EXISTS bid_docs (tenant TEXT,id TEXT,origin TEXT,ext TEXT,content BYTEA,PRIMARY KEY(tenant,id))"
    )


def profile(p):
    require(isinstance(p, dict))
    keys = p.get("sources")
    require(
        isinstance(keys, list)
        and 1 <= len(keys) <= len(DIRECT) + len(INDEX)
        and all(isinstance(k, str) and k in {**DIRECT, **INDEX} for k in keys),
        "Select publishers",
    )
    opts = {
        k: p.get(k, "").strip()
        for k in ("exclude", "place", "buyer", "after", "before", "naics", "setaside")
    }
    for k in ("after", "before"):
        if opts[k]:
            dt.date.fromisoformat(opts[k])
    require(
        not opts["before"] or opts["before"] >= opts["after"], "Check deadline range"
    )
    require(all(len(x) <= 180 for x in opts.values()))
    return dict(
        name=text(p, "name", 80),
        query=text(p, "query", 110),
        sources=list(dict.fromkeys(keys)),
        africa=p.get("africa") is True,
        daily=p.get("daily") is True,
        **opts,
    )


def clean(s):
    return re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", " ", str(s or "")).strip()


def valid(url, hosts):
    try:
        u = urlsplit(url)
        return (
            u.scheme == "https"
            and not u.username
            and not u.password
            and u.port in (None, 443)
            and u.hostname
            and any(
                u.hostname == x or u.hostname.endswith("." + x) for x in hosts.split()
            )
        )
    except ValueError:
        return False


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.lines = []
        self.ignore = 0
        self.links = []

    def handle_starttag(self, tag, attrs):
        if tag in ("style", "script", "noscript"):
            self.ignore += 1
        if tag in ("br", "p", "li", "tr", "div", "h1", "h2", "h3"):
            self.lines.append("\n")
        if tag == "a" and dict(attrs).get("href"):
            self.links.append(dict(attrs)["href"])

    def handle_endtag(self, tag):
        if tag in ("style", "script", "noscript"):
            self.ignore = max(0, self.ignore - 1)

    def handle_data(self, v):
        if not self.ignore:
            self.lines.append(v)

    def parse(self, v):
        self.feed(v)
        return "\n".join(
            " ".join(x.split()) for x in "".join(self.lines).splitlines() if x.strip()
        )


def notice(k, ref, title, buyer, place, due, url, body="", links=(), **opts):
    key = hashlib.sha256((k + "|" + ref).encode()).hexdigest()[:24]
    d = clean(due)[:10]
    if d:
        dt.date.fromisoformat(d)
    require(len(body) <= 350000, "Document too large")
    return dict(
        id=key,
        source=k,
        ref=clean(ref)[:250],
        title=clean(title)[:250],
        buyer=clean(buyer)[:250],
        place=clean(place)[:200],
        due=d,
        url=url,
        body=clean(body),
        links=list(links)[:30],
        **opts,
    )


UK = "https://www.find-tender.service.gov.uk/api/1.0/ocdsReleasePackages"


def ocds_pages(k):
    url = UK + "?stages=tender&limit=50" if k == "uk" else os.environ["GLOBAL_OCDS_URL"]
    require(
        valid(
            url,
            (
                "www.find-tender.service.gov.uk"
                if k == "uk"
                else os.environ["GLOBAL_OCDS_HOST"]
            ),
        )
    )
    seen = set()
    for _ in range(3):
        require(url not in seen, "Repeated page")
        seen.add(url)
        with requests.get(
            url, stream=True, timeout=(4, 15), allow_redirects=False
        ) as response:
            require(response.status_code == 200)
            data = bytearray()
            for chunk in response.iter_content(65536):
                data.extend(chunk)
                require(len(data) <= 8000000)
        page = json.loads(data)
        require(isinstance(page["releases"], list) and len(page["releases"]) <= 500)
        yield from page["releases"]
        url = (page.get("links") or {}).get("next")
        if not url or k != "uk":
            break
        require(url.split("?")[0] == UK)


def international(k, t, updates=None):
    import capture

    latest = {}
    failure = None
    pages = iter(ocds_pages(k))
    while True:
        try:
            release = next(pages)
        except StopIteration:
            break
        except (requests.RequestException, ValueError, KeyError) as exc:
            failure = exc
            break
        if not release.get("tender") and "tenderCancellation" not in release.get(
            "tag", []
        ):
            continue
        key = text(release, "ocid")
        stamp = dt.datetime.fromisoformat(text(release, "date"))
        require(stamp.tzinfo)
        if key not in latest or stamp > latest[key][0]:
            latest[key] = (stamp, release)
    for key, (stamp, release) in latest.items():
        uid = hashlib.sha256((k + "|" + key).encode()).hexdigest()[:24]
        if updates is not None:
            updates[uid] = (
                stamp.astimezone(dt.timezone.utc).isoformat(timespec="microseconds"),
                "withdrawn",
            )
        tender = release.get("tender") or {}
        if tender.get("status") != "active" or "tenderCancellation" in release.get(
            "tag", []
        ):
            continue
        due = (tender.get("tenderPeriod") or {}).get("endDate")
        if not due:
            continue
        end = dt.datetime.fromisoformat(due)
        if not end.tzinfo or end <= capture.instant(t):
            continue
        buyer = (release.get("buyer") or tender.get("procuringEntity") or {}).get(
            "name", ""
        )
        country = "United Kingdom" if k == "uk" else os.environ["GLOBAL_OCDS_COUNTRY"]
        ref = text(release, "id")
        host = (
            "www.find-tender.service.gov.uk"
            if k == "uk"
            else os.environ["GLOBAL_OCDS_HOST"]
        )
        links = [
            d["url"]
            for d in tender.get("documents") or []
            if d.get("url") and valid(d["url"], host)
        ]
        url = (
            "https://www.find-tender.service.gov.uk/Notice/"
            + requests.utils.quote(ref, safe="")
            if k == "uk"
            else (links[0] if links else "")
        )
        currency = (tender.get("value") or {}).get("currency", "")
        body = "\n".join(
            [
                tender.get("description") or "",
                "OCID " + key,
                "Release " + ref,
                "Deadline " + due,
                "Currency " + str(currency or "Confirm with buyer"),
            ]
        )
        item = notice(
            k,
            key,
            tender.get("title"),
            buyer,
            country,
            due,
            url,
            body,
            links,
            kind="Tender",
            currency=currency,
            release=ref,
            published=stamp.isoformat(),
        )

        if updates is not None:
            updates[uid] = (updates[uid][0], revision(item))
        yield item
    if failure:
        raise failure


def record_updates(q, tenant, updates, found):
    for uid, (published, digest) in sorted(updates.items()):
        if (
            uid not in found
            and not q(
                "SELECT 1 FROM bid_versions WHERE tenant=? AND id=?", (tenant, uid)
            ).fetchone()
        ):
            continue
        if not q(
            "INSERT INTO bid_release_times VALUES(?,?,?) ON CONFLICT(tenant,id) DO UPDATE SET published=excluded.published WHERE bid_release_times.published<=excluded.published",
            (tenant, uid, published),
        ).rowcount:
            found.pop(uid, None)
            continue
        q(
            "UPDATE bid_versions SET digest=? WHERE tenant=? AND id=? AND digest<>?",
            (digest, tenant, uid, digest),
        )


def query(k, p, t):
    term = p["query"]
    if k in ("uk", "global_ocds"):
        yield from international(k, t)
    elif k == "sam":
        for v in domain.sam(dict(query=term), t):
            if str(v.get("active", "yes")).lower() == "no":
                continue
            ref = v["noticeId"]
            yield notice(
                k,
                ref,
                v["title"],
                v.get("fullParentPathName"),
                json.dumps(v.get("placeOfPerformance") or {}, ensure_ascii=False),
                v.get("responseDeadLine") or v.get("reponseDeadLine"),
                "https://sam.gov/opp/" + ref + "/view",
                links=[x for x in v.get("resourceLinks") or [] if valid(x, "sam.gov")],
                naics=v.get("naicsCode"),
                setaside=v.get("typeOfSetAsideDescription"),
            )
    elif k == "wb":
        for page in range(2):
            r = requests.get(
                "https://search.worldbank.org/api/v2/procnotices",
                params=dict(format="json", rows=30, qterm=term, os=page * 30),
                timeout=(3, 9),
            )
            r.raise_for_status()
            rows = r.json()["procnotices"]
            for v in rows:
                if v.get("notice_status") != "Published" or not v.get(
                    "submission_deadline_date"
                ):
                    continue
                ref = v["id"]
                parser = Page()
                body = parser.parse(v.get("notice_text", ""))
                yield notice(
                    k,
                    ref,
                    v.get("bid_description") or v.get("project_name"),
                    v.get("contact_organization") or v.get("project_name"),
                    v.get("project_ctry_name"),
                    v["submission_deadline_date"],
                    "https://projects.worldbank.org/en/projects-operations/procurement-detail/"
                    + ref,
                    body,
                    [x for x in parser.links if valid(x, "worldbank.org")],
                    kind=v.get("notice_type"),
                )
            if len(rows) < 30:
                break
    elif k == "ng":
        import feeds

        x = domain.blank()
        domain.apply(x, "ocds", dict(package=json.dumps(feeds.fetch())), t)
        for v in x["items"]:
            info = v["notice_info"]
            yield notice(
                k,
                v["notice"],
                v["name"],
                v["agency"],
                "Nigeria",
                v["due"],
                "",
                json.dumps(info, ensure_ascii=False),
            )
    else:
        label, hosts = sources()[k]
        # Limit each indexed request to a small group of publisher domains.
        names = hosts.split()
        scopes = [
            " OR ".join("site:" + x for x in names[i : i + 5])
            for i in range(0, len(names), 5)
        ]
        if k in ("state", "local"):
            scopes.insert(
                0,
                "site:gov "
                + ("state" if k == "state" else "(city OR county OR municipal)"),
            )
            hosts += " gov"
        seen = set()
        intent = {
            "plans": '("procurement plan" OR "general procurement notice" OR "plan de passation" OR "plano de aquisições")',
            "early": '("forecast" OR "industry day" OR "sources sought" OR "request for information")',
            "regional": '(tender OR procurement OR "appel d’offres" OR concurso OR مناقصة)',
        }.get(k, "(tender OR procurement OR RFP OR solicitation OR EOI)")
        for scope in scopes:
            words = " ".join(
                [
                    term,
                    p["place"],
                    p["buyer"],
                    "Africa" if p["africa"] and not p["place"] else "",
                ]
            )
            res = requests.get(
                "https://api.search.brave.com/res/v1/web/search",
                params=dict(
                    q=f"({scope}) {intent} {words}",
                    count=20,
                ),
                headers={
                    "X-Subscription-Token": os.environ["BRAVE_SEARCH_KEY"],
                    "Accept": "application/json",
                },
                timeout=(3, 7),
                allow_redirects=False,
            )
            res.raise_for_status()
            for v in res.json().get("web", {}).get("results", []):
                url = v["url"]
                if not valid(url, hosts) or url in seen:
                    continue
                seen.add(url)
                yield notice(
                    k,
                    url,
                    Page().parse(v["title"]),
                    urlsplit(url).hostname,
                    "",
                    "",
                    url,
                    Page().parse(v.get("description", "")),
                    lead=True,
                    kind=(
                        "Early signal • verify timing"
                        if k in ("plans", "early")
                        else "Funding lead" if k == "gates" else "Indexed lead"
                    ),
                )


def matches(x, p, t):
    hay = " ".join(
        str(x.get(key) or "")
        for key in ("title", "buyer", "place", "body", "ref", "kind")
    ).casefold()
    d = x["due"]
    if (
        d
        and d < str(t)
        or p["after"]
        and d < p["after"]
        or p["before"]
        and (not d or d > p["before"])
    ):
        return False
    if p["africa"] and not re.search(
        r"\b(" + AFRICA + r")\b", (x["place"] or hay).casefold()
    ):
        return False
    if any(w.strip().casefold() in hay for w in p["exclude"].split(",") if w.strip()):
        return False
    if any(w.casefold() not in hay for w in p["query"].split()):
        return False
    for key in ("buyer", "place", "naics", "setaside"):
        target = (
            str(x.get(key) or "")
            if key in ("naics", "setaside") or x.get(key) and not x.get("lead")
            else hay
        )
        if p[key].casefold() not in target.casefold():
            return False
    return True


def enabled(k, t):
    if k == "uk":
        return True
    if k == "global_ocds":
        return bool(
            os.getenv("GLOBAL_OCDS_TENANT") == t
            and all(os.getenv("GLOBAL_OCDS_" + v) for v in ("URL", "HOST", "COUNTRY"))
        )
    if k == "wb":
        return True
    if k == "ng":
        return bool(os.getenv("NG_OCDS_URL") and os.getenv("NG_OCDS_TENANT") == t)
    return bool(os.getenv("SAM_API_KEY" if k == "sam" else "BRAVE_SEARCH_KEY"))


def run(db, tenant, wid, t, paid, manual=False):
    now = int(time.time())
    lease = uuid.uuid4().hex
    with db() as q:
        if paid and not billing.valid(q, tenant):
            return
        row = q(
            "SELECT config,due,lease FROM bid_watches WHERE tenant=? AND id=?",
            (tenant, wid),
        ).fetchone()
        if not row:
            return
        cfg = json.loads(row[0])
        if not manual and not cfg["daily"] and not row[2]:
            return
        if not q(
            "UPDATE bid_watches SET lease=?,due=? WHERE tenant=? AND id=? AND config=? AND (due<=? OR (lease='' AND ?=1))",
            (lease, now + 600, tenant, wid, row[0], now, int(manual)),
        ).rowcount:
            return

    changes = {k: {} for k in cfg["sources"]}

    def collect(k):
        found = {}
        if not enabled(k, tenant):
            return k, found, "Not connected"
        try:
            stream = (
                international(k, t, changes[k])
                if k in ("uk", "global_ocds")
                else query(k, cfg, t)
            )
            for x in stream:
                if len(found) < 50 and x["title"] and matches(x, cfg, t):
                    found[x["id"]] = x
                if len(found) >= 50 and k not in ("uk", "global_ocds"):
                    break
        except Exception:
            return k, found, "Partial" if found else "Unavailable"
        return k, found, "Checked"

    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(collect, cfg["sources"]))
    report = dict(
        at=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        results={
            k: dict(status=status, count=len(found)) for k, found, status in results
        },
    )
    with db() as q:
        if not q(
            "UPDATE bid_watches SET lease='',due=?,report=? WHERE tenant=? AND id=? AND lease=?",
            (now + 86400, json.dumps(report), tenant, wid, lease),
        ).rowcount:
            return
        for k, found, status in results:
            record_updates(q, tenant, changes[k], found)
            if status == "Checked":
                q(
                    "DELETE FROM bid_hits WHERE tenant=? AND watch=? AND publisher=?",
                    (tenant, wid, k),
                )
            for x in found.values():
                q(
                    "INSERT INTO bid_versions VALUES(?,?,?) ON CONFLICT(tenant,id) DO UPDATE SET digest=excluded.digest",
                    (tenant, x["id"], revision(x)),
                )
                q(
                    "INSERT INTO bid_hits VALUES(?,?,?,?,?) ON CONFLICT(tenant,watch,id) DO UPDATE SET body=excluded.body",
                    (tenant, wid, x["id"], k, json.dumps(x)),
                )
    return report


def sweep(db, tenant, t, paid):
    with db() as q:
        rows = q(
            "SELECT id FROM bid_watches WHERE tenant=? AND due<=?",
            (tenant, int(time.time())),
        ).fetchall()
    for (key,) in rows:
        run(db, tenant, key, t, paid)


def read(data, ext):
    if ext == "pdf":
        from pypdf import PdfReader

        pdf = PdfReader(io.BytesIO(data))
        require(0 < len(pdf.pages) <= 250, "Use up to 250 pages")
        pages = [clean(pg.extract_text()) for pg in pdf.pages]
        require(
            all(pages),
            "Scanned or blank pages detected. Verify and supply a searchable copy.",
        )
    elif ext == "docx":
        from docx import Document

        with zipfile.ZipFile(io.BytesIO(data)) as z:
            require(sum(i.file_size for i in z.infolist()) <= 20000000)
        doc = Document(io.BytesIO(data))
        pages = [
            "\n".join(
                [p.text for p in doc.paragraphs]
                + [
                    " | ".join(c.text for c in row.cells)
                    for tab in doc.tables
                    for row in tab.rows
                ]
            )
        ]
    else:
        raw = data.decode("utf-8-sig", errors="replace")
        pages = [Page().parse(raw) if ext == "html" else raw]
    full = clean("\n".join(pages))
    require(
        0 < len(full) <= 350000, "Supply a readable document up to 350,000 characters"
    )
    rows = []
    for i, page in enumerate(pages, 1):
        for line in clean(page).splitlines():
            if re.search(
                r"\b(shall|must|required|submit|provide|describe|demonstrate|minimum|criteria|evaluation|price|pricing|deadline|deliverables?|doit|devra|exigences|soumettre|obrigatório|deverá)\b",
                line,
                re.I,
            ):
                rows.append((f"[p.{i}] " if ext == "pdf" else "") + line.strip())
    return full, "\n".join(rows)


def retrieve(x, idx):
    if idx == -1 and not x.get("lead") and x["body"]:
        return x["body"].encode(), "txt", x["url"]
    hosts = {
        "sam": "sam.gov",
        "wb": "worldbank.org",
        "uk": "www.find-tender.service.gov.uk",
        "global_ocds": os.getenv("GLOBAL_OCDS_HOST", ""),
    }.get(x["source"]) or sources().get(x["source"], ("", ""))[1]
    if x["source"] in ("local", "state"):
        hosts += " gov"
    url = x["url"] if idx == -1 else x["links"][idx]
    require(valid(url, hosts), "Open the publisher and import its official document")
    with requests.get(url, timeout=(4, 12), stream=True, allow_redirects=False) as res:
        require(
            res.status_code == 200,
            "Document unavailable. Download from the portal and import.",
        )
        data = bytearray()
        for b in res.iter_content(65536):
            data.extend(b)
            require(len(data) <= 12000000, "Document exceeds 12 MB")
        kind = res.headers.get("Content-Type", "")
        ext = (
            "pdf"
            if data.startswith(b"%PDF")
            else (
                "docx"
                if data.startswith(b"PK")
                else "html" if "html" in kind else "txt" if "text/plain" in kind else ""
            )
        )
        require(ext, "Import a PDF, DOCX or text file")
        return bytes(data), ext, url


runner = ThreadPoolExecutor(2)


def install(app, db, identity, today, paid):
    def user():
        tenant, actor, roles = identity()
        if not set(roles) & {"admin", "operator"}:
            abort(403)
        if paid():
            with db() as q:
                if not billing.valid(q, tenant):
                    abort(app.response_class("Payment required", status=402))
        return tenant

    @app.get("/market/file/<key>")
    def original(key):
        tenant = user()
        with db() as q:
            r = q(
                "SELECT ext,content FROM bid_docs WHERE tenant=? AND id=?",
                (tenant, key),
            ).fetchone()
        if not r:
            abort(404)
        return send_file(
            io.BytesIO(bytes(r[1])),
            as_attachment=True,
            download_name="source-" + key[:12] + "." + r[0],
            mimetype="application/octet-stream",
            max_age=0,
        )

    @app.route("/market", methods=["GET", "POST"])
    def market():
        tenant = user()
        try:
            if request.method == "GET":
                with db() as q:
                    if request.args.get("recommend") == "1":
                        return recommendations.feed(q, tenant, today(), revision)
                    watches = [
                        dict(
                            id=i,
                            config=json.loads(c),
                            running=bool(l and (l == "queued" or due > time.time())),
                            report=json.loads(r),
                        )
                        for i, c, l, due, r in q(
                            "SELECT id,config,lease,due,report FROM bid_watches WHERE tenant=? ORDER BY id",
                            (tenant,),
                        ).fetchall()
                    ]
                    hits = []
                    for (raw,) in q(
                        "SELECT body FROM bid_hits WHERE tenant=? AND watch=?",
                        (tenant, request.args.get("watch", "")),
                    ).fetchall():
                        x = json.loads(raw)
                        x["version"] = revision(x)
                        x["body"] = x["body"][:340]
                        hits.append(x)
                return dict(
                    watches=watches,
                    hits=sorted(hits, key=lambda x: x["due"] or "9999"),
                    sources={
                        k: dict(name=v, enabled=enabled(k, tenant))
                        for k, v in {
                            **DIRECT,
                            **{k: v[0] for k, v in INDEX.items()},
                        }.items()
                    },
                )
            p = request.get_json()
            require(isinstance(p, dict))
            op = p["op"]
            wid = text(p, "watch", 32) if p.get("watch") else ""
            if op == "save":
                cfg = profile(p)
                with db() as q:
                    if wid:
                        require(
                            q(
                                "UPDATE bid_watches SET config=?,due=0,lease='',report='{}' WHERE tenant=? AND id=?",
                                (json.dumps(cfg), tenant, wid),
                            ).rowcount
                        )
                        q(
                            "DELETE FROM bid_hits WHERE tenant=? AND watch=?",
                            (tenant, wid),
                        )
                    else:
                        require(
                            q(
                                "SELECT COUNT(*) FROM bid_watches WHERE tenant=?",
                                (tenant,),
                            ).fetchone()[0]
                            < 12,
                            "Up to 12 watches",
                        )
                        wid = uuid.uuid4().hex
                        q(
                            "INSERT INTO bid_watches VALUES(?,?,?,0,'','{}')",
                            (tenant, wid, json.dumps(cfg)),
                        )
                return dict(watch=wid)
            if op == "delete":
                with db() as q:
                    q("DELETE FROM bid_hits WHERE tenant=? AND watch=?", (tenant, wid))
                    q("DELETE FROM bid_watches WHERE tenant=? AND id=?", (tenant, wid))
                return dict(deleted=True)
            if op == "run":
                # A durable queue. The application scheduler claims due watches.
                with db() as q:
                    require(
                        q(
                            "UPDATE bid_watches SET due=0,lease='queued' WHERE tenant=? AND id=? AND (lease='' OR due<=?)",
                            (tenant, wid, int(time.time())),
                        ).rowcount,
                        "Already running or removed",
                    )
                runner.submit(run, db, tenant, wid, today(), paid())
                return dict(queued=True), 202
            require(op in ("fetch", "upload", "annex", "extract"))
            if op == "extract":
                if "admin" not in identity()[2]:
                    abort(403)
                require(p.get("consent") is True, "Confirm document permission")
            if op == "fetch":
                with db() as q:
                    row = q(
                        "SELECT body FROM bid_hits WHERE tenant=? AND watch=? AND id=?",
                        (tenant, wid, text(p, "hit")),
                    ).fetchone()
                require(row, "Refresh search")
                x = json.loads(row[0])
                idx = int(p.get("index", -1))
                require(-1 <= idx < len(x["links"]))
                data, ext, origin = retrieve(x, idx)
            else:
                import base64

                ext = text(p, "ext")
                require(ext in ("pdf", "docx", "txt"))
                data = base64.b64decode(p["data"], validate=True)
                origin = "subscriber upload"
            try:
                if op == "annex":
                    from pypdf import PdfReader

                    require(
                        ext == "pdf"
                        and data.startswith(b"%PDF")
                        and len(PdfReader(io.BytesIO(data)).pages) > 0
                    )
                    full = scope = ""
                else:
                    full, scope = read(data, ext)
            except Exception:
                raise ValueError(
                    "Cannot extract this document. Supply searchable PDF, DOCX or plain text."
                ) from None
            key = hashlib.sha256(data).hexdigest()
            if op == "extract":
                return dict(key=key, full=full)
            with db() as q:
                q(
                    "INSERT INTO bid_docs VALUES(?,?,?,?,?) ON CONFLICT DO NOTHING",
                    (tenant, key, origin, ext, data),
                )
            return dict(key=key, origin=origin, full=full, scope=scope)
        except (
            TypeError,
            ValueError,
            IndexError,
            KeyError,
            AttributeError,
            requests.RequestException,
        ) as exc:
            return (
                dict(
                    error=(
                        str(exc)
                        if type(exc) == ValueError
                        else "Check the publisher, filters or document"
                    )
                ),
                422,
            )
