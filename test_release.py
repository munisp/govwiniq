import unittest, os, datetime as dt, tempfile, sqlite3, json
from pathlib import Path
from unittest.mock import patch
import commission, calibration, discovery, crm_sync, requests


class Release(unittest.TestCase):
    def test_notification(self):
        ep = dict(
            url="https://site.invalid/events/stripe",
            livemode=True,
            status="enabled",
            enabled_events=["*"],
        )

        def get(url, **kwargs):
            if url.endswith("/account"):
                return dict(charges_enabled=True, payouts_enabled=True)
            return dict(data=[ep], has_more=False)

        with patch.dict(
            os.environ, STRIPE_KEY="test", PUBLIC_URL="https://site.invalid/"
        ), patch("commission.get", side_effect=get):
            commission.merchant()
            ep["enabled_events"] = ["invoice.paid"]
            with self.assertRaises(ValueError):
                commission.merchant()
            ep.update(enabled_events=["*"], livemode=False)
            with self.assertRaises(ValueError):
                commission.merchant()

    def test_invoice(self):
        paid = dict(
            id="in_123",
            subscription="sub",
            customer="cus",
            amount_paid=500,
            currency="usd",
            status="paid",
            livemode=True,
        )
        with patch.dict(
            os.environ,
            STRIPE_KEY="fixture",
            AUTOMATION_TENANT="fixture",
            DATABASE_URL="fixture",
        ), patch("psycopg.connect") as db, patch("commission.get", return_value=paid):
            conn = db.return_value.__enter__.return_value
            row = conn.execute.return_value.fetchone
            row.side_effect = [("in_123", 500, "cus", "sub"), (1,)] * 2
            commission.paid_invoice()
            self.assertTrue(conn.read_only)
            paid["customer"] = "someone_else"
            with self.assertRaises(ValueError):
                commission.paid_invoice()

    def test_crm(self):
        with patch.dict(os.environ, CRM_TENANT="one"), patch.object(
            crm_sync, "config", return_value=["Salesforce", "Microsoft"]
        ), patch.object(crm_sync, "contacts", return_value=[{}]), patch.object(
            crm_sync, "library", return_value={"files": [{}]}
        ) as lib:
            commission.crm_read()
            lib.assert_called_once_with({})
            lib.return_value = {"files": []}
            with self.assertRaises(ValueError):
                commission.crm_read()

    def test_cohort(self):
        with tempfile.TemporaryDirectory() as root:
            f = Path(root) / "history.csv"
            lines = [Path("docs/illustrative-history.csv").read_text().splitlines()[0]]
            for i in range(100):
                d = dt.date(2020, 1, 1) + dt.timedelta(days=i)
                lines.append(
                    f"{i},Private Buyer,Open,S,No,{d}T01:00Z,{d}T02:00Z,{d}T03:00Z,90,"
                    + ("Won" if i % 2 else "Lost")
                )
            f.write_text("\n".join(lines))
            report = calibration.evaluate(f)
            self.assertEqual(report["eligible"], 1)
            self.assertEqual(report["cohorts"][0]["portfolio_brier"], 0.25)
            self.assertNotIn("Private Buyer", json.dumps(report))
            lines[1] = lines[1].replace("2020-01-01T03", "2021-01-01T03")
            f.write_text("\n".join(lines))
            self.assertFalse(calibration.evaluate(f)["eligible"])

    def test_release_order(self):
        day = dt.date(2025, 1, 1)
        a = dict(
            ocid="test",
            id="a",
            date="2024-12-01T00:00Z",
            buyer={"name": "Unit"},
            tender=dict(
                status="active",
                title="IT",
                value=dict(currency="GBP"),
                tenderPeriod=dict(endDate="2025-06-01T00:00Z"),
            ),
        )
        b = dict(
            ocid="test", id="b", date="2024-12-02T00:00Z", tag=["tenderCancellation"]
        )

        def partial():
            yield a
            raise requests.Timeout()

        with patch.object(discovery, "ocds_pages", return_value=partial()):
            stream = discovery.international("uk", day)
            item = next(stream)
            self.assertEqual(item["currency"], "GBP")
            with self.assertRaises(requests.Timeout):
                next(stream)
        updates = {}
        with patch.object(discovery, "ocds_pages", return_value=[b, a]):
            self.assertFalse(list(discovery.international("uk", day, updates)))
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        q = db.execute
        discovery.init(q)
        key = item["id"]
        digest = discovery.revision(item)
        for tenant in ("one", "two"):
            q("INSERT INTO bid_versions VALUES(?,?,?)", (tenant, key, digest))
        discovery.record_updates(q, "one", updates, {})
        found = {key: item}
        discovery.record_updates(q, "one", {key: ("2024-12-01", digest)}, found)
        self.assertFalse(found)
        self.assertFalse(discovery.current(q, "one", dict(market_source=[key, digest])))
        self.assertTrue(discovery.current(q, "two", dict(market_source=[key, digest])))

    def test_package(self):
        with patch.dict(
            os.environ,
            GLOBAL_OCDS_TENANT="one",
            GLOBAL_OCDS_COUNTRY="Kenya",
            GLOBAL_OCDS_HOST="source.invalid",
            GLOBAL_OCDS_URL="https://different.invalid/package",
        ), patch("discovery.requests.get") as get:
            self.assertTrue(discovery.enabled("global_ocds", "one"))
            self.assertFalse(discovery.enabled("global_ocds", "two"))
            with self.assertRaises(ValueError):
                list(discovery.ocds_pages("global_ocds"))
            get.assert_not_called()
