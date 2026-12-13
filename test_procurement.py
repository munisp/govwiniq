import json, unittest, datetime as dt
import domain, capture
from common import money


class Tenders(unittest.TestCase):
    def setUp(self):
        self.t = dt.date(2028, 1, 1)
        self.s = domain.blank()
        self.end = "2028-05-10T16:00:00+01:00"
        self.release = dict(
            id="r1",
            ocid="ocds-demo-NG",
            date="2028-01-03T12:00:00Z",
            buyer=dict(name="Sample buyer"),
            tender=dict(
                title="Health data quality",
                status="active",
                value=dict(currency="NGN"),
                tenderPeriod=dict(endDate=self.end),
            ),
        )
        self.import_rows([self.release])
        self.r = self.s["items"][0]
        self.plan = dict(
            id=self.r["id"],
            cutoff=self.end,
            lead="Lead",
            reference="Page 3",
            channel="portal",
            strategy="Quality",
            offer="450000000",
            other="4000000",
            pursuit="350000",
        )

    def import_rows(self, rows):
        domain.apply(
            self.s, "ocds", dict(package=json.dumps(dict(releases=rows))), self.t
        )

    def amend(self):
        domain.apply(
            self.s,
            "amend",
            dict(
                id=self.r["id"], due=self.end[:10], source="A1", scope="Submit approach"
            ),
            self.t,
        )

    def test_currency(self):
        self.assertTrue(self.r["pending"])
        self.amend()
        domain.apply(self.s, "plan", self.plan, self.t)
        d = capture.dashboard(self.s, self.t)
        self.assertEqual(d["offer_total"], 0)
        self.assertEqual(d["totals"], {"NGN": 45000000000})
        self.assertEqual(money(45000000000, "NGN"), "NGN 450,000,000.00")
        self.assertEqual(domain.view(self.s, self.t)["rows"][0]["currency"], "NGN")

    def test_withdraw(self):
        self.amend()
        self.import_rows(
            [
                dict(
                    self.release,
                    id="r2",
                    date="2028-02-05T00:00:00Z",
                    tender=dict(status="cancelled"),
                )
            ]
        )
        self.assertTrue(self.r["pending"])
        with self.assertRaises(ValueError):
            self.amend()
        with self.assertRaises(ValueError):
            self.import_rows([self.release])

    def test_changed_cutoff(self):
        self.amend()
        with self.assertRaises(ValueError):
            domain.apply(
                self.s, "plan", dict(self.plan, cutoff="2028-05-10T16:00:00Z"), self.t
            )
        self.import_rows(
            [
                dict(
                    self.release,
                    id="r2",
                    date="2028-02-05T00:00:00Z",
                    tender=dict(
                        self.release["tender"],
                        tenderPeriod=dict(endDate="2028-06-01T12:00:00Z"),
                    ),
                )
            ]
        )
        self.assertTrue(self.r["pending"])
        self.assertEqual(len(self.s["items"]), 1)

    def test_invalid_currency(self):
        bad = dict(
            self.release,
            ocid="example",
            tender=dict(self.release["tender"], value=dict(currency="EUR")),
        )
        with self.assertRaises(ValueError):
            self.import_rows([bad])
