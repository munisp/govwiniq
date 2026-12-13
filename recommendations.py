"""Explainable opportunity ranking within a subscriber's saved searches."""

import json
import re
import unicodedata

GROUPS = (
    ("FHIR", "fast healthcare interoperability resources"),
    ("EHR", "electronic health record", "electronic health records"),
    ("EMR", "electronic medical record", "electronic medical records"),
    ("HIE", "health information exchange"),
    ("AI", "artificial intelligence"),
    ("ML", "machine learning"),
    ("IT", "information technology"),
    ("GIS", "geographic information systems", "geographic information system"),
    ("T-MSIS", "TMSIS", "transformed medicaid statistical information system"),
    ("cybersecurity", "cyber security"),
    ("Kubernetes", "K8s"),
)


def normalize(value):
    return " ".join(
        re.findall(
            r"[\w+#]+",
            unicodedata.normalize("NFKC", value).casefold().replace("_", " "),
        )
    )


ALIASES = {normalize(term): group for group in GROUPS for term in group}


def index(space):
    skills = {}
    for kind, entries in (
        ("own", [dict(skills=space["capabilities"])]),
        ("projects", space["library"]),
        ("partners", space["partners"]),
    ):
        for entry in entries:
            for tag in entry["skills"].split(","):
                key = normalize(tag)
                if not key:
                    continue
                group = ALIASES.get(key, (tag.strip(),))
                skill = skills.setdefault(
                    normalize(group[0]),
                    dict(
                        label=group[0],
                        terms=tuple(map(normalize, group)),
                        own=False,
                        projects=[],
                        partners=[],
                    ),
                )
                if kind == "own":
                    skill["own"] = True
                elif entry["name"] not in skill[kind]:
                    skill[kind].append(entry["name"])
    return list(skills.values())


def rank(x, skills):
    title, body = (" " + normalize(x[k]) + " " for k in ("title", "body"))
    code = str(x.get("naics") or "")
    evidence, teammates = [], []
    for skill in skills:
        # Prefer the most specific field, regardless of alias order.
        terms = [t for t in skill["terms"] if t != "it"]
        if code and any(t in (code, "naics " + code) for t in terms):
            field, term = "NAICS", code
        else:
            match = next(
                (
                    (field, t)
                    for field, hay in (("title", title), ("description", body))
                    for t in terms
                    if " " + t + " " in hay
                ),
                None,
            )
            if not match:
                continue
            field, term = match
        row = dict(
            skill=skill["label"],
            term=term,
            field=field,
            projects=skill["projects"][:3],
            partners=skill["partners"][:3],
        )
        if skill["own"] or skill["projects"]:
            evidence.append(row)
        else:
            teammates.append(row)
    if not evidence:
        return None
    supported = sum(bool(row["projects"]) for row in evidence)
    points = (
        20 * min(len(evidence), 3)
        + 10 * min(supported, 2)
        + 10 * any(row["field"] == "title" for row in evidence)
        + 10 * any(row["field"] == "NAICS" for row in evidence)
    )
    return dict(
        points=points, evidence=evidence, teaming=teammates, supported=supported
    )


def feed(q, tenant, today, revision):
    row = q("SELECT body FROM spaces WHERE tenant=?", (tenant,)).fetchone()
    if not row:
        return dict(skills=[], results=[], total=0)
    space = json.loads(row[0])
    skills = index(space)
    labels = [s["label"] for s in skills if s["own"] or s["projects"]]
    tracked = {
        item["market_source"][0] for item in space["items"] if item.get("market_source")
    }
    found = {}
    if labels:
        rows = q(
            """SELECT h.watch,h.body,v.digest,w.report
          FROM bid_hits h JOIN bid_versions v ON h.tenant=v.tenant AND h.id=v.id
          JOIN bid_watches w ON h.tenant=w.tenant AND h.watch=w.id
          WHERE h.tenant=? ORDER BY h.watch,h.id""",
            (tenant,),
        )
        while True:
            batch = rows.fetchmany(20)
            if not batch:
                break
            for watch, raw, digest, report in batch:
                x = json.loads(raw)
                key = x["id"]
                if (
                    key in tracked
                    or (x["due"] and x["due"] < str(today))
                    or revision(x) != digest
                ):
                    continue
                status = (
                    json.loads(report)
                    .get("results", {})
                    .get(x["source"], {})
                    .get("status")
                )
                if key in found and (found[key]["checked"] or status != "Checked"):
                    continue
                score = rank(x, skills)
                if score:
                    x.update(
                        score,
                        watch=watch,
                        checked=status == "Checked",
                        version=digest,
                        body=x["body"][:340],
                    )
                    found[key] = x
    results = sorted(
        found.values(),
        key=lambda x: (not x["checked"], -x["points"], x["due"] or "9999", x["id"]),
    )
    return dict(skills=labels, results=results[:100], total=len(results))
