import csv, datetime as dt, io, json, os, unittest, uuid
from pathlib import Path
from unittest.mock import patch
from test_app import main
import advisor, models, strategy, panel, domain


class Strategy(unittest.TestCase):
    def setUp(self):
        self.tenant = uuid.uuid4().hex
        self.role = (self.tenant, "author", ["admin"])
        self.c = main.app.test_client()
        auth = patch.object(main, "identity", side_effect=lambda: self.role)
        auth.start()
        self.addCleanup(auth.stop)
        env = patch.dict(
            os.environ,
            QWEN4_URL="https://one.invalid",
            ERGO_URL="https://two.invalid",
            QWEN4_TENANTS=self.tenant,
            ERGO_TENANTS=self.tenant,
        )
        env.start()
        self.addCleanup(env.stop)
        self.state = self.c.get("/api").json
        self.r = self.state["rows"][0]
        self.key = self.r["id"]
        self.a = self.c.get("/strategy?subject=" + self.key).json
        self.path = "/panel?subject=" + self.key
        self.opts = dict(subject=self.key, rev=0, numbers=[1], consent=True)
        self.settings = dict(
            months="12",
            risk="1000",
            margin="2000",
            reason="stress test",
            ceiling="2000",
        )
        self.sample = Path("docs/benchmark-sample.csv").read_text()

        def cleanup():
            with main.db() as q:
                for table in ("assistance", "review_panels", "bid_analysis"):
                    q("DELETE FROM " + table + " WHERE tenant=?", (self.tenant,))

        self.addCleanup(cleanup)

    def submit(self, op, expected=200, **kw):
        data = dict(
            op=op,
            subject=self.key,
            **{k: self.a[k] for k in ("version", "archive_version", "rev")}
        )
        r = self.c.post("/strategy", json={**data, **kw})
        self.assertEqual(r.status_code, expected, r.text[:140])
        if expected == 200:
            self.a = r.json

    def mutation(self, action, expected=200, **fields):
        res = self.c.post(
            "/api",
            headers={"Idempotency-Key": uuid.uuid4().hex},
            json=dict(
                rev=self.state["rev"], action=action, fields=dict(id=self.key, **fields)
            ),
        )
        self.assertEqual(res.status_code, expected, res.text[:160])
        if expected == 200:
            self.state = res.json
            self.a = self.c.get("/strategy?subject=" + self.key).json

    def plan(self):
        self.mutation("rate", hours="10", rate="100", role="Testing")
        self.mutation(
            "plan",
            cutoff=self.r["meta"] + "T12:00Z",
            reference="A",
            lead="Lead",
            channel="Portal",
            strategy="Independent review",
            offer="1500",
            other="0",
            pursuit="100",
        )

    def test_price(self):
        self.plan()
        self.submit("settings", **self.settings)
        self.assertEqual(self.a["price"]["floor"], 137500)
        self.assertEqual(self.a["price"]["stressed"], 110000)
        self.assertEqual(self.a["price"]["n"], 0)
        self.mutation(
            "adopt_price",
            422,
            analysis_version="0",
            scenario="floor",
            expected_field="0",
        )
        self.mutation(
            "adopt_price",
            analysis_version=str(self.a["version"]),
            scenario="floor",
            **{"expected_price": "137500"},
            rationale="Cost check"
        )
        self.assertEqual(self.a["price"]["rows"][0]["price"], 137500)
        self.assertEqual(self.a["adopted"]["previous"], 150000)

    def test_infeasible(self):
        self.plan()
        self.submit("settings", **{**self.settings, "ceiling": "1200"})
        self.assertTrue(self.a["price"]["conflict"])
        self.mutation(
            "adopt_price",
            422,
            analysis_version=str(self.a["version"]),
            scenario="floor",
            expected_price="137500",
            rationale="Bad",
        )

    def test_boundaries(self):
        for weight in (1, 1500, 5000, 10000):
            for ours in (100, 5000, 8000, 10000):
                for rival in (0, 5000, 8200, 10000):
                    p = 120000
                    target = strategy.threshold(
                        dict(price_weight=weight, ours=ours, rival=rival, rival_price=p)
                    )

                    def edge(x):
                        return (10000 - weight) * (ours - rival) * max(
                            x, p
                        ) + 10000 * weight * (p - x)

                    if target is None:
                        self.assertGreater(edge(10**15), 0)
                    else:
                        if target:
                            self.assertGreater(edge(target), 0)
                        self.assertLessEqual(edge(target + 1), 0)

    def test_hypothesis(self):
        self.plan()
        self.submit(
            "settings",
            **self.settings,
            price_weight="3000",
            ours="8000",
            rival="8000",
            rival_price="1500"
        )
        self.assertEqual(self.a["price"]["target"], 149999)
        self.assertEqual(self.a["price"]["rows"][0]["lead"], 0)

    def test_public(self):
        self.plan()
        self.submit("settings", **self.settings)
        for i in range(4):
            self.submit(
                "award",
                award=str(i),
                agency=self.r["subtitle"],
                url="https://example.invalid/" + str(i),
                firm="Example",
                amount=str(2000 + i * 200),
                scope="training",
                start="2024-01-01",
                end="2026-01-01",
                currency="USD" if i < 3 else "NGN",
            )
            k = next(k for k, a in self.a["awards"].items() if a["id"] == str(i))
            self.submit(
                "verify",
                200 if i < 3 else 422,
                key=k,
                months="24",
                scale="10000",
                basis="Comparable services",
                consent=True,
            )
        prices = {r["name"]: r["price"] for r in self.a["price"]["rows"]}
        self.assertEqual(self.a["price"]["n"], 3)
        self.assertEqual(prices["p50"], 110000)
        self.assertEqual(len(self.a["competitors"]), 2)
        self.assertTrue(self.a["price"]["market_gap"])
        self.submit("settings", 409, **self.settings, version=0)

    def test_archive(self):
        self.submit("archive", csv=self.sample, consent=True)
        h = self.a["history"]
        self.assertEqual(h["stats"]["matched_pairs"], 2)
        self.assertEqual(h["same_buyer"]["wins"], 2)
        self.assertEqual(h["mean_won"], 83)
        self.submit(
            "archive",
            422,
            csv=self.sample.replace("2025-02-01", "2025-06-01"),
            consent=True,
        )
        self.submit(
            "archive", 422, csv=self.sample.replace(",90,", ",NaN,"), consent=True
        )
        self.assertEqual(
            self.c.get("/strategy?subject=" + self.key).json["imported"], 4
        )
        self.role = ("another", "author", ["admin"])
        self.assertEqual(self.c.get("/strategy?subject=" + self.key).status_code, 404)

    def test_document(self):
        import base64

        self.submit("archive", csv=self.sample, consent=True)
        b = base64.b64encode(
            b"Medicaid encounter file scope and profile documentation"
        ).decode()
        self.submit(
            "document", 422, record="unknown", document=b, ext="txt", consent=True
        )
        self.submit(
            "document", record="training-1", document=b, ext="txt", consent=True
        )
        item = next(
            x for x in self.a["history"]["neighbors"] if x["id"] == "training-1"
        )
        self.assertEqual(len(item["document_sha256"]), 64)
        self.assertIn("scope", item["excerpt"])

    def test_lookup(self):
        self.submit("lookup", 422, consent=False, keyword="Demo")
        with patch(
            "specialist.fetch",
            return_value=[
                {
                    "generated_internal_id": "C1",
                    "Award ID": "A",
                    "Recipient Name": "Example",
                    "Award Amount": 120.25,
                }
            ],
        ):
            for _ in range(2):
                self.submit("lookup", keyword="Demo", consent=True)
        self.assertEqual(len(self.a["awards"]), 1)
        self.assertEqual(self.a["competitors"][0]["total"], 12025)
        self.role = (self.tenant, "analyst", ["operator"])
        self.submit("archive", 403, csv=self.sample, consent=True)

    def test_access(self):
        self.role = (self.tenant, "user", ["reader"])
        self.assertEqual(self.c.get(self.path).status_code, 403)
        self.assertEqual(self.c.get("/strategy?subject=" + self.key).status_code, 403)

    def test_panel(self):
        for n in (2, 0):
            self.assertEqual(self.c.post("/panel", json=self.opts).json["queued"], n)
        self.assertFalse(self.c.get(self.path).json["complete"])

        def reply(provider, mode, ctx):
            self.assertEqual(set(ctx), {"R", "D", "lens"})
            return dict(
                score=4 if provider == "qwen4" else 2,
                answer="Clarify the exception handling.",
                citations=[dict(source=k, quote=ctx[k]) for k in ("R", "D")],
            )

        with patch("models.infer", side_effect=reply):
            for _ in range(2):
                self.assertTrue(advisor.work(main.db, main.dsn))
        data = self.c.get(self.path).json
        self.assertTrue(data["complete"])
        self.assertEqual(data["weighted"], {"qwen4": 80, "ergo": 40})
        self.assertEqual(data["rows"][0]["spread"], 2)
        self.assertEqual(self.c.get("/api").json["rev"], 0)
        self.role = (self.tenant, "another", ["admin"])
        self.assertFalse(self.c.get(self.path).json["rows"])
        self.role = (self.tenant, "author", ["admin"])
        self.mutation("profile", skills="Updated")
        self.assertFalse(self.c.get(self.path).json["rows"])

    def test_atomic_quota(self):
        with patch("advisor.limit", return_value=1):
            self.assertEqual(self.c.post("/panel", json=self.opts).status_code, 429)
        self.assertEqual(
            self.c.post("/panel", json={**self.opts, "consent": False}).status_code, 403
        )
        self.assertEqual(
            self.c.post("/panel", json={**self.opts, "numbers": [1, 2]}).status_code,
            422,
        )
        self.assertEqual(self.c.get(self.path).json["remaining"], 200)

    def test_incomplete(self):
        self.c.post("/panel", json=self.opts)
        with patch("models.infer", side_effect=models.Invalid()):
            advisor.work(main.db, main.dsn)
        self.assertIsNone(self.c.get(self.path).json["weighted"])

    def test_panel_validation(self):
        ctx = dict(R="Must validate data", D="We deliver reports")
        x = dict(
            score=3,
            answer="Add a validation report with evidence.",
            citations=[dict(source=k, quote=v) for k, v in ctx.items()],
        )
        self.assertEqual(panel.result(x, ctx), x)
        for opts in [
            dict(score=True),
            dict(score=6),
            dict(citations=x["citations"][:1]),
            dict(answer="We deliver in 888 days without evidence."),
        ]:
            with self.assertRaises(models.Invalid):
                panel.result({**x, **opts}, ctx)
