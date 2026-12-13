import os, uuid, datetime as dt, unittest, time
from unittest.mock import patch, MagicMock
from test_app import main
import crm, crm_sync


class Desk(unittest.TestCase):
    def setUp(self):
        self.t = uuid.uuid4().hex
        self.auth = (self.t, "mira", ["admin"])
        a = patch.object(main, "identity", side_effect=lambda: self.auth)
        a.start()
        self.addCleanup(a.stop)
        self.c = main.app.test_client()
        self.s = self.c.get("/api").json
        self.subject = self.s["rows"][0]["id"]
        self.account = self.write(
            kind="account", name="Agency", region="NG", category="Buyer"
        )["id"]

    def write(self, code=200, op="create", key=None, **kw):
        response = self.c.post(
            "/crm",
            json=dict(op=op, **kw),
            headers={"Idempotency-Key": key or uuid.uuid4().hex},
        )
        self.assertEqual(response.status_code, code, response.text[:240])
        return response.json

    def case(self):
        return self.write(
            kind="case",
            account=self.account,
            name="Portal",
            priority="High",
            queue="Ops",
            description="Check",
            category="Registration",
        )["id"]

    def read(self, key):
        return self.c.get("/crm?id=" + key).json

    def test_case(self):
        k = self.case()
        task = self.write(
            kind="task",
            account=self.account,
            parent=k,
            name="Call",
            deadline="2026-01-01T00:00:00Z",
        )
        self.write(422, "transition", id=k, target="Closed", note="skip", version=1)
        self.write(op="transition", id=k, target="Working", note="Responded", version=1)
        self.write(
            422, "transition", id=k, target="Resolved", note="Incomplete", version=2
        )
        self.write(op="complete", id=task["id"], version=1, note="Done")
        self.write(op="transition", id=k, target="Resolved", note="Success", version=2)
        self.auth = (self.t, "pat", ["operator"])
        self.write(403, "transition", id=k, target="Closed", note="OK", version=3)
        self.auth = (self.t, "mira", ["admin"])
        self.write(op="transition", id=k, target="Closed", note="Reviewed", version=3)
        self.write(op="transition", id=k, target="Working", note="Recurred", version=4)
        self.assertEqual(self.read(k)["record"]["status"], "Working")
        self.assertEqual(len(self.read(self.account)["timeline"]), 8)

    def test_priority(self):
        k = self.case()
        start = self.read(k)["record"]["opened"]
        self.write(
            op="priority",
            version=1,
            id=k,
            priority="Critical",
            note="Blocked submission",
        )
        self.assertEqual(self.read(k)["record"]["resolve_by"], start + 8 * 3600)
        self.assertEqual(self.c.get("/crm").json["queues"]["Ops"]["active"], 1)

    def test_sla(self):
        k = self.case()
        r = self.read(k)["record"]
        for now in (
            r["respond_by"],
            r["respond_by"] + 1,
            r["resolve_by"],
            r["resolve_by"] + 5,
        ):
            crm.sweep(main.db, self.t, main.dsn, now)
        self.assertEqual(self.read(k)["record"]["escalation"], 2)
        self.assertEqual(len(self.read(k)["timeline"]), 3)

    def test_replay(self):
        a = dict(
            op="activity", id=self.account, activity="Call", note="Met buyer", version=1
        )
        self.write(key="first", **a)
        self.assertTrue(self.write(key="first", **a)["replay"])
        self.write(409, key="first", **{**a, "note": "changed"})
        self.write(409, key="second", **a)
        self.write(422, kind="account", name="AGENCY", category="Buyer", region="US")

    def test_isolation(self):
        self.auth = (uuid.uuid4().hex, "mira", ["admin"])
        self.c.get("/api")
        self.assertEqual(self.c.get("/crm?id=" + self.account).status_code, 404)
        self.write(
            404,
            kind="contact",
            account=self.account,
            email="user@sample.invalid",
            name="Test",
        )
        self.auth = (self.t, "mira", ["reader"])
        self.assertEqual(self.c.get("/crm").status_code, 403)
        self.auth = (self.t, "mira", ["admin"])
        with patch.dict(os.environ, REQUIRE_PAYMENT="1"):
            self.assertEqual(self.c.get("/crm").status_code, 402)

    def test_deal(self):
        d = dict(
            kind="deal",
            account=self.account,
            subject=self.subject,
            name="Bid",
            stage="Capture",
            expected="2028-10-11",
            currency="NGN",
            amount="2000",
        )
        self.write(**d)
        self.write(422, **d)
        self.assertEqual(self.c.get("/crm").json["totals"]["NGN"]["weighted"], 100000)
        now = (
            int(
                dt.datetime.fromisoformat(
                    self.s["rows"][0]["meta"] + "T00:00:00Z"
                ).timestamp()
            )
            - 1
        )
        for i in range(2):
            crm.sweep(main.db, self.t, main.dsn, now)
        self.assertEqual(self.c.get("/crm").json["counts"]["case"], 1)

    def test_sync(self):
        p = dict(
            source="CSV",
            consent=True,
            op="preview",
            csv="account,name,email,blocked\nAgency,A,a@b.org,yes",
        )
        preview = self.c.post("/crm/import", json=p).json
        items = preview["items"]

        def submit(rows):
            return self.c.post(
                "/crm/import",
                json=dict(
                    source="CSV",
                    consent=True,
                    op="apply",
                    items=rows,
                    snapshot=preview["snapshot"],
                ),
            )

        self.assertEqual(submit(items).json["created"], 1)
        self.assertEqual(submit(items).status_code, 409)
        preview = self.c.post("/crm/import", json=p).json
        items[0]["blocked"] = False
        self.assertEqual(submit(items).json["unchanged"], 1)
        self.assertEqual(submit([dict(items[0], account="Wrong")]).status_code, 422)
        self.assertEqual(self.c.get("/crm").json["counts"]["account"], 1)
        with patch.dict(
            os.environ,
            CRM_TENANT=self.t,
            SF_HOST="tenant.my.salesforce.com",
            SF_TOKEN="fixture",
        ), patch(
            "crm_sync.fetch",
            return_value={
                "records": [
                    dict(
                        Account=dict(Name="Test"),
                        Name="Test",
                        Email="t@b.org",
                        DoNotCall=True,
                    )
                ]
            },
        ):
            self.assertTrue(
                self.c.post("/crm/import", json={**p, "source": "Salesforce"}).json[
                    "items"
                ][0]["blocked"]
            )
            self.auth = ("another", "x", ["admin"])
            self.assertEqual(
                self.c.post(
                    "/crm/import", json={**p, "source": "Salesforce"}
                ).status_code,
                403,
            )

    def test_daily(self):
        with patch.dict(
            os.environ,
            CRM_TENANT=self.t,
            CRM_DAILY_SOURCE="Dynamics",
            DYNAMICS_HOST="demo.crm.dynamics.com",
            DYNAMICS_TOKEN="fixture",
        ), patch(
            "crm_sync.fetch",
            return_value={
                "value": [
                    dict(
                        fullname="Demo",
                        emailaddress1="ada@demo.invalid",
                        parentcustomerid_account=dict(name="Agency"),
                    )
                ]
            },
        ) as fetch:
            for t in ["other", self.t, self.t]:
                crm_sync.daily(main.db, t, main.dsn)
            fetch.assert_called_once()
            self.assertEqual(
                self.c.get("/crm/import").json["runs"][0]["report"]["created"], 1
            )

    def test_cloud_files(self):
        with patch.dict(
            os.environ,
            GRAPH_DRIVE="drive",
            GRAPH_FOLDER="folder",
            GRAPH_TOKEN="fixture",
        ), patch(
            "crm_sync.fetch",
            return_value=dict(
                value=[dict(id="a", name="proof.txt", eTag="x", file={}, size=10)]
            ),
        ), patch(
            "crm_sync.requests.get"
        ) as get:
            a, b = MagicMock(), MagicMock()
            get.side_effect = [a, b]
            first = a.__enter__.return_value
            first.status_code = 302
            first.headers = {"Location": "https://fixture.sharepoint.com/test"}
            second = b.__enter__.return_value
            second.status_code = 200
            second.iter_content.return_value = [b"Test document"]
            self.assertEqual(
                crm_sync.library(dict(file="a", version="x"))["full"], "Test document"
            )
            self.assertNotIn("headers", get.call_args.kwargs)

    def test_teaming(self):
        a = self.t
        b = uuid.uuid4().hex

        def login(t):
            self.auth = (t, "owner", ["admin"])
            self.c.get("/api")

        def catalog(t):
            login(t)
            self.assertEqual(
                self.c.post(
                    "/growth",
                    json=dict(
                        op="publish",
                        rev=0,
                        consent=True,
                        company="firm" + t,
                        country="NG",
                        skills="FHIR",
                        contact="team",
                    ),
                ).status_code,
                200,
            )

        def current():
            return self.c.get("/teaming").json

        def partner(t):
            return next(
                x["id"] for x in current()["partners"] if x["name"] == "firm" + t
            )

        def send(action, code=200, **kw):
            res = self.c.post("/teaming", json=dict(op=action, consent=True, **kw))
            self.assertEqual(res.status_code, code, res.text[:200])

        catalog(a)
        catalog(b)
        evidence = dict(
            expires=str(main.today() + dt.timedelta(days=9)),
            evidence="private-reference",
        )
        with patch("readiness_bid.sam_result", side_effect=ValueError()):
            send("verify", 422, listing=partner(a), uei="ABCDEFGHIJKL", **evidence)
            self.assertFalse(
                next(x for x in current()["partners"] if x["name"] == "firm" + a)[
                    "check"
                ]
            )

        def change_card(*_):
            with main.db() as q:
                q("UPDATE team_directory SET body=body || ' ' WHERE tenant=?", (a,))
            return evidence["expires"]

        with patch("readiness_bid.sam_result", side_effect=change_card):
            send("verify", 422, listing=partner(a), uei="ABCDEFGHIJKL", **evidence)
        with patch("readiness_bid.sam_result", return_value=evidence["expires"]) as sam:
            send("verify", listing=partner(a), uei="ABCDEFGHIJKL", **evidence)
            sam.assert_called_once_with(
                dict(reference="ABCDEFGHIJKL", company="firm" + a), main.today()
            )
            check = next(x for x in current()["partners"] if x["name"] == "firm" + a)[
                "check"
            ]
            self.assertIn("SAM All Awards", check["evidence"])
            self.assertEqual(check["expires"], str(main.today() + dt.timedelta(days=6)))
        send("invite", listing=partner(a), title="Test case")
        room = current()["rooms"][0]["id"]
        send("share", 422, room=room, version=1, body="too early")
        login(a)
        self.assertNotIn("private-reference", str(current()))
        send("accept", 422, room=room, version=1)
        send("verify", listing=partner(b), **evidence)
        send("accept", room=room, version=1)
        send("share", room=room, version=2, body="shared scope")
        send("share", 409, room=room, version=2, body="stale")
        login(uuid.uuid4().hex)
        self.assertFalse(current()["rooms"])
        send("share", 404, room=room, version=3, body="unrelated")
        login(b)
        self.assertEqual(current()["rooms"][0]["entries"][0]["body"], "shared scope")
        send("revoke", listing=partner(a))
        self.assertFalse(current()["rooms"][0]["entries"])
        send("end", room=room, version=3)
        self.assertFalse(current()["rooms"])
        for t in [a, b]:
            login(t)
            self.c.post("/growth", json=dict(op="withdraw", rev=0))

    def test_catalog(self):
        import catalog

        with patch.dict(
            os.environ, STRIPE_KEY="sk_test_fixture", BILLING_MODE="test"
        ), patch("catalog.requests.get") as fetch, patch("billing.remote") as remote:
            fetch.return_value.status_code = 200
            fetch.return_value.json.return_value = dict(data=[])
            remote.return_value = dict(
                id="price_fixture",
                lookup_key=catalog.ensure("Starter", 19900),
                active=True,
                livemode=False,
                currency="usd",
                unit_amount=19900,
                recurring=dict(
                    interval="month", interval_count=1, usage_type="licensed"
                ),
            )
            self.assertEqual(catalog.ensure("Starter", 19900, True), "price_fixture")
            fetch.return_value.json.return_value = dict(data=[remote.return_value])
            catalog.ensure("Starter", 19900, True)
            remote.assert_called_once()
            with self.assertRaises(ValueError):
                catalog.ensure("Starter", 20000, True)
