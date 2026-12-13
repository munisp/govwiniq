"""Read-only production checks. Approval records remain under external change control."""

import argparse, datetime as dt, hashlib, json, os, re
from pathlib import Path
import requests
import billing, domain, feeds, integrations, models, preflight, readiness

GATES = "qwen4 ergo sam nigeria stripe keycloak tigerbeetle opensearch fluvio openappsec wazuh opencti kubecost flink spark ray sedona outcomes capacity recovery security support".split()


def evidence(path, image, now):
    root = Path(path).resolve()
    d = json.loads((root / "acceptance.json").read_text())
    if (
        not re.fullmatch(r"[\w./:-]+@sha256:[0-9a-f]{64}", image)
        or d["image"] != image
        or not d["target"]
        or d["target"] != os.getenv("PUBLIC_URL")
    ):
        return ["Release identity mismatch"]
    issues = []
    for k in GATES:
        try:
            record = d["records"][k]
            file = root / (k + ".pdf")
            if (
                record["status"] != "accepted"
                or not record["owner"].strip()
                or not record["ticket"].strip()
                or not dt.date.fromisoformat(record["verified"])
                <= now
                < dt.date.fromisoformat(record["expires"])
                or file.is_symlink()
                or not 0 < file.stat().st_size <= 32 * 1024**2
                or hashlib.sha256(file.read_bytes()).hexdigest() != record["sha256"]
            ):
                raise ValueError()
        except (KeyError, TypeError, ValueError, AttributeError, OSError):
            issues.append(k + " acceptance missing, expired or mismatched")
    return issues


def get(url, **kwargs):
    r = requests.get(url, timeout=(4, 12), allow_redirects=False, **kwargs)
    if r.status_code != 200:
        raise ValueError()
    return r.json()


def prices():
    for plan, amount in billing.PLANS.items():
        key = billing.price(plan)
        if not re.fullmatch("price_[a-zA-Z0-9]+", key):
            raise ValueError()
        p = get(
            "https://api.stripe.com/v1/prices/" + key,
            auth=(os.environ["STRIPE_KEY"], ""),
        )
        r = p["recurring"]
        if not (
            p["id"] == key
            and p["active"] is True
            and p["livemode"] is True
            and p["currency"] == "usd"
            and p["unit_amount"] == amount
            and r["interval"] == "month"
            and r["interval_count"] == 1
            and r["usage_type"] == "licensed"
        ):
            raise ValueError()


def discovery():
    issuer = os.environ["OIDC_ISSUER"]
    d = get(issuer.rstrip("/") + "/.well-known/openid-configuration")
    if d["issuer"] != issuer or not all(
        d[k].startswith("https://")
        for k in ("authorization_endpoint", "token_endpoint", "jwks_uri")
    ):
        raise ValueError()
    if not get(d["jwks_uri"])["keys"]:
        raise ValueError()


def runtime():
    s, r = readiness.observe()
    if (
        s["warnings"]
        or r["rev"] <= 0
        or len(set(r.values())) != 1
        or any(x["state"] != "sent" for x in s["delivery"])
        or set(s["enabled"]) != {x["destination"] for x in s["delivery"]}
    ):
        raise ValueError()


def mirror():
    import psycopg

    t = os.environ["AUTOMATION_TENANT"]
    with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=5) as c:
        c.read_only = True
        raw = c.execute(
            "SELECT body FROM events WHERE tenant=%s ORDER BY rev DESC LIMIT 1", (t,)
        ).fetchone()[0]
        event = integrations.projection(t, raw)
        headers = (
            {"Authorization": os.environ["SEARCH_AUTH"]}
            if os.getenv("SEARCH_AUTH")
            else {}
        )
        if (
            get(
                os.environ["OPENSEARCH"].rstrip("/")
                + "/"
                + domain.slug
                + "/_doc/"
                + event["id"],
                headers=headers,
            )["_source"]
            != event
        ):
            raise ValueError()
        rows = c.execute(
            "SELECT tenant,id,debit,credit,cents FROM journals WHERE tenant=%s ORDER BY id",
            (t,),
        )
        batch = rows.fetchmany(50)
        if not batch:
            raise ValueError()
        while batch:
            integrations.tb_batch(batch, "verify")
            batch = rows.fetchmany(50)


def nigeria():
    domain.apply(
        domain.blank(),
        "ocds",
        {"package": json.dumps(feeds.fetch())},
        dt.datetime.now(dt.timezone.utc).date(),
    )


def sam():
    rows = domain.sam(
        {"query": os.getenv("SAM_CHECK_QUERY", "services")},
        dt.datetime.now(dt.timezone.utc).date(),
    )
    if not rows or not all(x.get("noticeId") and x.get("title") for x in rows):
        raise ValueError()


def check(folder, online):
    e = os.environ
    errors = preflight.inspect(e, billing.PLANS)
    for k, v in dict(
        MODE="deployed",
        BILLING_MODE="live",
        ENABLE_LIVE_BILLING="yes",
        SCHEDULER="temporal",
        TEMPORAL_TLS="1",
        OUTBOX_MODE="dedicated",
        KAFKA_CONSUMER="1",
        ADVISOR_ENABLED="1",
    ).items():
        if e.get(k) != v:
            errors.append(k + " not configured for production")
    for k in [
        *integrations.FLAGS.values(),
        "AUTOMATION_TENANT",
        "SAM_API_KEY",
        "NG_OCDS_TENANT",
        "NG_OCDS_URL",
    ]:
        if not e.get(k):
            errors.append(k + " missing")
    if not e.get("STRIPE_KEY", "").startswith("sk_live_"):
        errors.append("Live merchant key required")
    if set(models.allowed(e.get("AUTOMATION_TENANT", ""))) != set(models.NAMES):
        errors.append("Both provider routes required for validation tenant")
    config_ok = not errors
    try:
        errors.extend(
            evidence(
                folder, e.get("IMAGE", ""), dt.datetime.now(dt.timezone.utc).date()
            )
        )
    except (KeyError, TypeError, ValueError, OSError):
        errors.append("Acceptance manifest unavailable")
    if online and config_ok:
        for test in [prices, discovery, runtime, mirror, sam, nigeria]:
            try:
                test()
            except Exception:
                errors.append(test.__name__ + " verification failed")
    else:
        errors.append("Live checks incomplete")
    return errors


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("folder")
    a.add_argument("--online", action="store_true")
    args = a.parse_args()
    errors = check(args.folder, args.online)
    print(
        json.dumps(
            dict(
                decision="BLOCKED" if errors else "READY FOR RELEASE REVIEW",
                issues=errors,
            ),
            indent=2,
        )
    )
    raise SystemExit(2 if errors else 0)
