import datetime as dt, json, zipfile, io, uuid, unittest, os
from unittest.mock import patch, Mock
from docx import Document
from test_app import main, d
import stream, integrations, capture, packet


class Pursuit(unittest.TestCase):
    def setUp(self):
        self.t = main.today()
        self.s = d.blank()
        due = (self.t + dt.timedelta(days=10)).isoformat()
        d.apply(
            self.s,
            "new",
            dict(
                name="Data validation",
                agency="Test",
                scope="Submit a validation plan",
                source="L",
                due=due,
            ),
            self.t,
        )
        self.r = self.s["items"][0]
        self.plan = dict(
            cutoff=due + "T14:00-04:00",
            reference="L.3",
            channel="portal",
            lead="Lead",
            strategy="Private strategy",
            offer="15000",
            other="2000",
            pursuit="1000",
        )
        self.act("plan", **self.plan)
        self.act("rate", hours="80", rate="100", role="Analyst")
        self.act("qualify", eligibility="Eligible", basis="Test")
        self.act(
            "evidence",
            number="1",
            owner="Writer",
            proof="=Internal",
            response="Verify 100% of records.",
        )
        self.act("review", number="1", verdict="Accept", feedback="Covered")
        self.rating = dict(
            number="1", factor="M.1", weight="25", quality="4", rationale="Supported"
        )
        self.act("evaluate", **self.rating)
        self.act("sign", review="Checks complete")

    def act(self, action, **kwargs):
        d.apply(self.s, action, dict(id=self.r["id"], **kwargs), self.t)

    def test_break_even(self):
        x = capture.summary(self.r, self.t)
        self.assertEqual(
            (x["quality"], x["contribution"], x["break_even"]), (80, 500000, 20)
        )
        self.act("plan", **{**self.plan, "offer": "9000"})
        self.assertFalse(d.gates(self.r, self.t))

    def test_cutoff(self):
        self.assertTrue(d.ready(self.r, self.t))
        with patch("capture.instant", return_value=capture.cutoff(self.r)):
            self.assertFalse(d.ready(self.r, self.t))
        with self.assertRaises(ValueError):
            self.act("plan", **{**self.plan, "cutoff": self.r["due"] + "T14:00"})

    def test_red_team(self):
        self.act("evaluate", **{**self.rating, "quality": "2"})
        with self.assertRaises(ValueError):
            self.act("sign", review="bad")
        self.act(
            "evidence", number="1", owner="Writer", proof="Source", response="Revision"
        )
        self.assertNotIn("evaluation", self.r["req"][0])
        self.assertFalse(self.r["req"][0]["approved"])

    def test_amendment_and_digest(self):
        self.r["rates"][0]["rate"] += 10
        self.assertFalse(d.ready(self.r, self.t))
        self.act("amend", source="A2", scope="Provide data", due=self.r["due"])
        self.assertEqual(self.r["changes"]["removed"], ["Submit a validation plan"])
        self.assertFalse(self.r["rates"])
        self.assertNotIn("plan", self.r)

    def test_export(self):
        z = zipfile.ZipFile(packet.build(self.r, self.t, 10))
        doc = Document(io.BytesIO(z.read("response-draft.docx")))
        content = " ".join(x.text for x in doc.paragraphs)
        self.assertIn("Verify 100%", content)
        self.assertNotIn("Private strategy", content)
        self.assertNotIn("Internal", content)
        self.assertIn(b"'=Internal", z.read("internal/compliance.csv"))

    def test_packet_access(self):
        client = main.app.test_client()
        tenant = uuid.uuid4().hex
        with main.db() as q:
            q("INSERT INTO spaces VALUES(?,1,?)", (tenant, json.dumps(self.s)))
        path = "/packet/" + self.r["id"] + "?digest=" + self.r["digest"]
        with patch.object(main, "identity", return_value=(tenant, "a", ["reader"])):
            self.assertEqual(client.get(path).status_code, 403)
        with patch.object(main, "identity", return_value=("other", "a", ["admin"])):
            self.assertEqual(client.get(path).status_code, 404)
        with patch.object(main, "identity", return_value=(tenant, "a", ["operator"])):
            self.assertEqual(client.get(path + "0").status_code, 409)
            with client.get(path) as response:
                self.assertEqual(response.status_code, 200)

    def test_sam_change(self):
        item = dict(
            noticeId="N1",
            title="Data",
            responseDeadLine=self.r["due"],
            naicsCode="541512",
        )
        self.act("sam", _notices=[item])
        new = self.s["items"][-1]
        d.apply(
            self.s,
            "amend",
            dict(id=new["id"], source="L", due=self.r["due"], scope="Do work"),
            self.t,
        )
        self.assertFalse(new["pending"])
        self.act("sam", _notices=[dict(item, naicsCode="541519")])
        self.assertTrue(new["pending"])
        self.assertEqual(len(self.s["items"]), 2)

    def test_replay(self):
        t = uuid.uuid4().hex
        s, n = main.change(t, "a", "profile", dict(skills="demo"))
        x = integrations.projection(t, json.dumps(s["history"][0]))
        msg = Mock()
        msg.key.return_value = x["workspace"].encode()
        msg.value.return_value = json.dumps(x).encode()
        msg.partition.return_value = 0
        msg.offset.return_value = 777
        for _ in range(2):
            self.assertTrue(stream.record(main.db, msg))
        msg.value.return_value = json.dumps(dict(x, action="invented")).encode()
        self.assertFalse(stream.record(main.db, msg))
        with main.db() as q:
            self.assertEqual(
                stream.activity(q, t), [dict(action="profile", latest=1, count=1)]
            )

    def test_separate_reviewer(self):
        tenant = uuid.uuid4().hex
        r = main.change(tenant, "writer")[0]["items"][0]
        main.change(
            tenant,
            "writer",
            "evidence",
            dict(
                id=r["id"], number="1", owner="Writer", proof="P1", response="Approach"
            ),
        )
        with patch.object(main, "issuer", "fixture"), patch.object(
            main, "identity", return_value=(tenant, "writer", ["admin"])
        ), patch.dict(os.environ, REQUIRE_PAYMENT="0"):
            res = main.app.test_client().post(
                "/api",
                headers={"Idempotency-Key": "test"},
                json=dict(
                    action="review",
                    fields=dict(
                        id=r["id"], number="1", verdict="Accept", feedback="OK"
                    ),
                    rev=1,
                ),
            )
            self.assertEqual(res.status_code, 403)


class Watch(unittest.TestCase):
    def test_daily(self):
        import watchlist

        tenant = uuid.uuid4().hex
        s, _ = main.change(
            tenant, "writer", "watch", dict(query="Medicaid\nFHIR\nFHIR")
        )
        with patch.dict(os.environ, SAM_API_KEY="fixture"), patch.object(
            d, "sam", side_effect=[[], ValueError("offline")]
        ) as sam:
            for _ in range(2):
                watchlist.run(main.db, tenant, s, main.today(), main.change, False)
            self.assertEqual(sam.call_count, 2)
            with main.db() as q:
                self.assertEqual(
                    {v["state"] for v in watchlist.history(q, tenant)},
                    {"complete", "waiting"},
                )

    def test_disabled(self):
        import watchlist

        self.assertEqual(watchlist.queries("off"), [])
        with self.assertRaises(ValueError):
            watchlist.queries("a\nb\nc\nd\ne\nf")


class Readiness(unittest.TestCase):
    def test_missing(self):
        from readiness import assess

        self.assertEqual(assess({})["decision"], "BLOCKED")

    def test_mismatch(self):
        from readiness import assess

        report = assess(
            {},
            dict(enabled=[], warnings=[], delivery=[]),
            dict(rev=2, redis=1, kafka=2),
        )
        self.assertTrue(any("revisions" in x for x in report["issues"]))
