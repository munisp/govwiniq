"""Idempotent Stripe monthly price provisioning. Defaults to offline preview."""

import argparse, os, requests
import billing


def ensure(plan, amount, create=False):
    key = f"tenderlattice_{plan.lower()}_{amount}_usd_month"
    if not create:
        return key
    token = os.environ["STRIPE_KEY"]
    live = os.getenv("BILLING_MODE", "test") == "live"
    if not token.startswith("sk_live_" if live else "sk_test_") or (
        live and os.getenv("ENABLE_LIVE_BILLING") != "yes"
    ):
        raise ValueError("Check billing mode and release approval")
    r = requests.get(
        "https://api.stripe.com/v1/prices",
        auth=(token, ""),
        params={"lookup_keys[]": key},
        headers={"Stripe-Version": "2025-06-30.basil"},
        allow_redirects=False,
        timeout=12,
    )
    if r.status_code != 200:
        raise ValueError("Could not read price catalog")
    matches = r.json()["data"]
    if len(matches) > 1:
        raise ValueError("Ambiguous catalog entry")
    name = (
        (os.getenv("PLATFORM_NAME") or "TenderLattice")
        + " "
        + ("Enterprise Plus" if plan == "EnterprisePlus" else plan)
    )
    row = (
        matches[0]
        if matches
        else billing.remote(
            "prices",
            {
                "currency": "usd",
                "unit_amount": amount,
                "recurring[interval]": "month",
                "product_data[name]": name,
                "lookup_key": key,
            },
            key,
        )
    )
    if not (
        row["active"]
        and row["livemode"] == live
        and row["lookup_key"] == key
        and row["unit_amount"] == amount
        and row["currency"] == "usd"
        and row["recurring"]["interval"] == "month"
        and row["recurring"]["interval_count"] == 1
        and row["recurring"]["usage_type"] == "licensed"
    ):
        raise ValueError("Unexpected price configuration. Review existing product.")
    return row["id"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    if not args.apply:
        print("Preview only. These are lookup keys, not Stripe price IDs.")
    for name, value in billing.PLANS.items():
        print(
            ("PRICE_" if args.apply else "LOOKUP_")
            + name.upper()
            + "="
            + ensure(name, value, args.apply)
        )
