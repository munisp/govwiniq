import datetime as dt, os, unittest, uuid
from unittest.mock import patch
from test_app import main, d
import readiness_bid as rb


class Registration(unittest.TestCase):
    def setUp(self):
        self.t = dt.date(2026, 12, 12)
        self.s = d.blank()
        self.r = dict(
            id="a",
            due="2026-12-20",
            plan={"cutoff": "2026-12-20T13:00Z"},
            publisher="sam",
            publication={"company": "Bidder LLC"},
        )
        self.reg = dict(
            kind="sam",
            mode="manual",
            company="Bidder LLC",
            reference="AB12CD34EF56",
            owner="Lead",
            authority="SAM",
            expiry="2027-04-20",
            evidence="SAM document ref",
        )
        rb.record(self.s, self.reg, self.t)
        self.id = self.s["credentials_register"][0]["id"]
        self.p = dict(
            company="Bidder LLC",
            kind="sam",
            records=self.id,
            access="Role check 12/12",
            reference="L.2",
            route="Event 301",
            primary="SAM",
            submitter="Lead",
            eligibility="File A",
            challenge="No proof",
            resolution="Verified example",
            confirmed="yes",
        )

    def test_binding(self):
        for change in (
            dict(records="other"),
            dict(kind="state"),
            dict(records=""),
            dict(company="Other"),
            dict(primary="Unrelated agency"),
            dict(confirmed="no"),
            dict(primary="SAM", submitter=""),
        ):
            with self.assertRaises(ValueError):
                rb.authorize(self.s, self.r, {**self.p, **change}, self.t)
        rb.authorize(self.s, self.r, self.p, self.t)
        self.assertFalse(rb.issues(self.s, self.r, self.t))
        self.assertTrue(rb.issues(self.s, self.r, self.t + dt.timedelta(days=8)))

    def test_expiry(self):
        for change in (
            dict(expiry="2026-12-19"),
            dict(mode="pending"),
            dict(revoked="yes"),
            dict(company="Different bidder"),
        ):
            with self.assertRaises(ValueError):
                rb.authorize(
                    {
                        "credentials_register": [
                            {**self.s["credentials_register"][0], **change}
                        ]
                    },
                    self.r,
                    self.p,
                    self.t,
                )

    def test_multi(self):
        rb.record(self.s, {**self.reg, "kind": "other"}, self.t)
        key = self.s["credentials_register"][1]["id"]
        rb.authorize(self.s, self.r, {**self.p, "records": self.id + "," + key}, self.t)
        rb.revoke(
            self.s,
            dict(record=key, reason="expired"),
        )
        self.assertTrue(rb.issues(self.s, self.r, self.t))

    def test_sam(self):
        record = dict(
            ueiSAM=self.reg["reference"],
            legalBusinessName="BIDDER LLC",
            purposeOfRegistrationCode="Z2",
            registrationStatus="Active",
            registrationExpirationDate="2027-04-20",
            exclusionStatusFlag="N",
        )
        with patch.dict(os.environ, SAM_ENTITY_API_KEY="fixture"), patch(
            "readiness_bid.requests.get"
        ) as req:
            req.return_value.status_code = 200
            req.return_value.json.return_value = {
                "entityData": [{"entityRegistration": record}]
            }
            self.assertEqual(rb.sam_result(self.reg, self.t), "2027-04-20")
            for k, v in dict(
                registrationStatus="Inactive",
                purposeOfRegistrationCode="Z1",
                exclusionStatusFlag="Y",
                ueiSAM="invalid",
                legalBusinessName="another",
                registrationExpirationDate="2026-01-01",
            ).items():
                req.return_value.json.return_value = {
                    "entityData": [{"entityRegistration": {**record, k: v}}]
                }
                with self.assertRaises(ValueError):
                    rb.sam_result(self.reg, self.t)
            req.return_value.status_code = 503
            with self.assertRaises(ValueError):
                rb.sam_result(self.reg, self.t)

    def test_priority(self):
        self.r["req"] = [
            dict(
                approved=True,
                proof="P1",
                evaluation=dict(quality=3, weight=v, factor="F"),
            )
            for v in (10, 40)
        ]
        self.assertEqual([x["row"] for x in rb.priorities(self.r)], [2, 1])

    def test_watch_tasks(self):
        tenant = uuid.uuid4().hex
        c = main.app.test_client()
        with patch.object(main, "identity", return_value=(tenant, "actor", ["admin"])):
            c.get("/api")
            self.assertEqual(
                c.post(
                    "/market",
                    json=dict(
                        op="save",
                        name="Consulting",
                        query="digital",
                        sources=["afdb", "imf"],
                    ),
                ).status_code,
                200,
            )
            self.assertTrue(
                {"afdb", "imf"}
                <= {x["kind"] for x in c.get("/api").json["registration_tasks"]}
            )
        with patch.object(
            main, "identity", return_value=(tenant, "actor", ["operator"])
        ):
            self.assertEqual(
                c.post(
                    "/api",
                    headers={"Idempotency-Key": "qa"},
                    json=dict(action="register", fields=self.reg, rev=0),
                ).status_code,
                403,
            )

    def test_buyer_history(self):
        s = d.seed(self.t)
        s["items"][0].update(state="Lost", lessons="Improve handover evidence")
        s["items"][1]["agency"] = s["items"][0]["agency"]
        rows = d.view(s, self.t)["rows"]
        self.assertTrue(any(x["debriefs"] for x in rows))
