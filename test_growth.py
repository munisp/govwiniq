import unittest, datetime as dt, uuid, os
from unittest.mock import patch
from test_app import main
import growth, domain, discovery


class Growth(unittest.TestCase):
    def setUp(self):
        self.org = uuid.uuid4().hex
        self.auth = (self.org, "alex", ["admin"])
        mocked = patch.object(main, "identity", side_effect=lambda: self.auth)
        mocked.start()
        self.addCleanup(mocked.stop)
        self.c = main.app.test_client()
        self.state = self.c.get("/api").json
        self.item = self.state["rows"][0]
        self.subject = self.item["id"]
        self.url = "/growth?subject=" + self.subject

    def post(self, op, **params):
        return self.c.post(
            "/growth",
            json=dict(op=op, subject=self.subject, rev=self.state["rev"], **params),
        )

    def ingest(self, op, csv):
        response = self.c.post(
            "/api",
            headers={"Idempotency-Key": uuid.uuid4().hex},
            json=dict(
                action=op, rev=self.state["rev"], fields=dict(csv=csv, consent="yes")
            ),
        )
        if response.status_code == 200:
            self.state = response.json
        return response.status_code

    def test_extract(self):
        import base64, hashlib

        data = b"Approved proof for project"
        payload = dict(op="extract", data=base64.b64encode(data).decode(), ext="txt")
        self.assertEqual(self.c.post("/market", json=payload).status_code, 422)
        res = self.c.post("/market", json=dict(**payload, consent=True)).json
        self.assertEqual(res["key"], hashlib.sha256(data).hexdigest())
        self.assertEqual(res["full"], data.decode())
        self.assertEqual(self.c.get("/market/file/" + res["key"]).status_code, 404)
        self.auth = (self.org, "bob", ["operator"])
        self.assertEqual(
            self.c.post("/market", json=dict(**payload, consent=True)).status_code, 403
        )

    def test_desk(self):
        self.assertEqual(self.state["brand"], "TenderLattice")
        self.assertEqual(
            self.ingest(
                "knowledge",
                'kind,name,skills,proof,source\nproject,Demo,"FHIR,HL7",Acceptance,Ref1\nperson,Agent,FHIR,Resume,Ref2',
            ),
            200,
        )
        self.assertEqual(
            self.ingest(
                "signals",
                "name,buyer,country,language,expected,source\nFHIR launch,Buyer,Nigeria,en,"
                + self.item["meta"]
                + ",Plan 8",
            ),
            200,
        )
        growth.daily(main.db, self.org, main.today())
        growth.daily(main.db, self.org, main.today())
        a = self.c.get(self.url).json
        self.assertEqual(a["daily"]["day"], str(main.today()))
        self.assertEqual(a["signals"][0]["fit"], 40)
        self.assertEqual(len(a["knowledge"]["fhir"]), 2)
        self.assertTrue(
            any(
                "Agent" in row["people"] and "Demo" in row["projects"]
                for row in a["trace"]
            )
        )
        self.assertEqual(len(a["checks"]), 6)
        self.assertIsNone(a["probability"]["estimate"])
        res = self.post(
            "assign", version=0, team="Compliance", owner="Sam", due=self.item["meta"]
        )
        self.assertEqual(res.json["owners"]["Compliance"]["owner"], "Sam")
        self.assertEqual(
            self.post("practice", version=0, answer="random", number="1").status_code,
            409,
        )
        answer = "Agree on 37 items with SECRETANSWER"
        res = self.post("practice", version=1, answer=answer, number="1")
        self.assertTrue(res.json["sessions"][0]["checks"]["specificity"])
        self.assertNotIn("SECRETANSWER", res.text)
        self.assertNotIn("SECRETANSWER", self.c.get(self.url).text)

    def test_rollback(self):
        response = self.ingest(
            "knowledge",
            "kind,name,skills,proof,source\npartner,Valid,FHIR,Notes,First\ninvalid,Invalid,FHIR,More,Last",
        )
        self.assertEqual(response, 422)
        self.assertNotIn("Valid", self.c.get(self.url).text)

    def test_listing(self):
        card = dict(
            company=uuid.uuid4().hex,
            skills="FHIR",
            country="NG",
            contact="contact@example.invalid",
        )
        self.assertEqual(self.post("publish", **card).status_code, 422)
        self.assertEqual(self.post("publish", **card, consent=True).status_code, 200)
        with patch.object(
            main, "identity", return_value=(uuid.uuid4().hex, "pat", ["operator"])
        ):
            self.c.get("/api")
            self.assertEqual(self.c.get(self.url).status_code, 404)
            a = self.c.get("/growth")
            self.assertIn(card["company"], a.text)
            self.assertNotIn(self.org, a.text)
            self.assertEqual(self.post("withdraw").status_code, 403)
        self.assertIsNone(self.post("withdraw").json["own"])
        self.assertNotIn(card["company"], self.c.get("/growth").text)
        with patch.dict(os.environ, REQUIRE_PAYMENT="1"):
            for path in (
                "/growth",
                "/market",
                "/panel?subject=" + self.subject,
                "/strategy?subject=" + self.subject,
            ):
                self.assertEqual(self.c.get(path).status_code, 402, path)
        self.auth = (self.org, "pat", ["viewer"])
        self.assertEqual(self.c.get("/growth").status_code, 403)

    def test_history(self):
        r = dict(agency="CMS", eligibility="Eligible", req=[{}])
        scores = dict(rated=1, quality=90)
        start = dt.datetime(2023, 1, 1, tzinfo=dt.timezone.utc)
        rows = [
            dict(
                agency="CMS",
                readiness=90,
                outcome="Won" if i % 2 else "Lost",
                lesson="Technical staffing",
                submitted=(start + dt.timedelta(days=i)).isoformat(),
                decided=(start + dt.timedelta(days=i, hours=4)).isoformat(),
            )
            for i in range(100)
        ]
        self.assertIsNone(growth.probability(rows[:-1], r, scores)["estimate"])
        self.assertEqual(growth.probability(rows, r, scores)["estimate"], 0.5)
        self.assertEqual(growth.learn(rows)["themes"][0][1], 50)
        rows[0]["decided"] = rows[-1]["decided"]
        self.assertIsNone(growth.probability(rows, r, scores)["estimate"])
        rows[0]["decided"] = rows[1]["decided"]
        for x in rows[-30:]:
            x["outcome"] = "Lost"
        self.assertIsNone(growth.probability(rows, r, scores)["estimate"])

    def test_simulation(self):
        today = main.today()
        r = domain.seed(today)["items"][0]
        r.update(
            plan=dict(offer=150000, pursuit=10000, other=0),
            rates=[dict(rate=10000, hours=10)],
        )
        lab = dict(
            settings=dict(
                risk=1000,
                margin=2000,
                months=12,
                ceiling=160000,
                ours=8000,
                rival=8000,
                price_weight=3000,
                rival_price=150000,
            )
        )
        sim = growth.simulate(r, lab, today, 0)
        self.assertTrue(all(row["price"] >= 137500 for row in sim))
        self.assertEqual(next(x for x in sim if x["name"] == "current")["net"], -10000)
        self.assertEqual(growth.simulate(r, lab, today), growth.simulate(r, lab, today))
        lab["settings"]["ceiling"] = 100000
        self.assertFalse(growth.simulate(r, lab, today))

    def test_early(self):
        with patch.dict(os.environ, BRAVE_SEARCH_KEY="fixture"), patch(
            "discovery.requests.get"
        ) as get:
            get.return_value.json.return_value = {
                "web": {
                    "results": [
                        {
                            "url": "https://www.worldbank.org/plan",
                            "title": "Health",
                            "description": "Health procurement plan",
                        }
                    ]
                }
            }
            row = list(
                discovery.query(
                    "plans",
                    dict(query="health", place="", buyer="", africa=True),
                    main.today(),
                )
            )[0]
            self.assertTrue(row["lead"])
            self.assertIn("procurement plan", get.call_args.kwargs["params"]["q"])
