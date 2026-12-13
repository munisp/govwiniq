import io, os, json, zipfile, unittest, uuid, base64, datetime as dt
from unittest.mock import patch
from test_app import main, d
import discovery as m, studio, models, advisor
from openpyxl import load_workbook
from docx import Document
from pypdf import PdfWriter


class Studio(unittest.TestCase):
    def setUp(self):
        self.c = main.app.test_client()
        self.tenant = uuid.uuid4().hex
        self.actor = "writer"
        role = patch.object(
            main, "identity", side_effect=lambda: (self.tenant, self.actor, ["admin"])
        )
        role.start()
        self.addCleanup(role.stop)
        self.state = self.c.get("/api").json
        self.today = main.today()
        self.due = str(self.today + dt.timedelta(days=35))
        self.p = dict(
            name="African health",
            query="health",
            sources=["wb"],
            africa=True,
            daily=True,
        )
        self.x = m.notice(
            "wb",
            "REF",
            "Digital health",
            "Buyer",
            "Nigeria",
            self.due,
            "https://projects.worldbank.org/",
            "Provide health data reconciliation.",
        )

    def act(self, action, **fields):
        r = self.c.post(
            "/api",
            json=dict(action=action, rev=self.state["rev"], fields=fields),
            headers={"Idempotency-Key": uuid.uuid4().hex},
        )
        self.assertEqual(r.status_code, 200, r.text[:120])
        self.state = r.json

    def test_recommendations(self):
        self.act(
            "profile",
            skills="FHIR, Fast Healthcare Interoperability Resources, NAICS 541512, AI, IT",
        )
        self.act(
            "library",
            name="Exchange",
            skills="FHIR",
            proof="Confidential project details",
        )
        self.act("partner", name="Partner", skills="GIS", proof="Private contact")
        hits = [
            dict(self.x, id=str(i), title="Health " + title, body="", **kwargs)
            for i, (title, kwargs) in enumerate(
                [
                    ("Medicaid with it", {}),
                    ("GIS", {}),
                    ("FHIR", dict(due="2020-01-01")),
                    (
                        "Fast Healthcare Interoperability Resources and GIS",
                        dict(naics="541512"),
                    ),
                    ("AI", dict(due="")),
                    ("FHIR", {}),
                ]
            )
        ]
        for _ in range(2):
            self.c.post("/market", json=dict(op="save", **self.p))
        with patch("discovery.query", return_value=hits):
            m.sweep(main.db, self.tenant, self.today, False)
        path = "/market?recommend=1"
        resp = self.c.get(path)
        self.assertNotIn("Confidential", resp.text)
        self.assertNotIn("Private contact", resp.text)
        results = resp.json["results"]
        self.assertEqual([r["id"] for r in results], ["3", "5", "4"])
        self.assertEqual(results[0]["points"], 70)
        self.assertEqual(results[0]["teaming"][0]["partners"], ["Partner"])
        self.assertEqual(results[0]["evidence"][0]["projects"], ["Exchange"])
        with patch.object(main, "identity", return_value=("other", "a", ["admin"])):
            self.assertEqual(self.c.get(path).json["results"], [])
        with patch.object(
            main, "identity", return_value=(self.tenant, "a", ["viewer"])
        ):
            self.assertEqual(self.c.get(path).status_code, 403)
        with main.db() as q:
            q(
                "UPDATE bid_versions SET digest='changed' WHERE tenant=? AND id='3'",
                (self.tenant,),
            )
        self.act("profile", skills="Cloud")
        self.assertEqual([x["id"] for x in self.c.get(path).json["results"]], ["5"])

    def test_watch(self):
        w = self.c.post("/market", json=dict(op="save", **self.p)).json["watch"]
        with patch("discovery.query", return_value=[self.x, self.x]) as query:
            m.sweep(main.db, self.tenant, self.today, False)
            m.sweep(main.db, self.tenant, self.today, False)
            self.assertEqual(query.call_count, 1)
        self.assertEqual(len(self.c.get("/market?watch=" + w).json["hits"]), 1)
        f = self.c.post(
            "/market", json=dict(op="fetch", watch=w, hit=self.x["id"])
        ).json
        self.assertIn("reconciliation", f["scope"])
        self.assertEqual(
            self.c.get("/market/file/" + f["key"]).data, self.x["body"].encode()
        )
        with patch.object(
            main, "identity", return_value=("another", "writer", ["admin"])
        ):
            self.assertEqual(self.c.get("/market/file/" + f["key"]).status_code, 404)
            self.assertFalse(self.c.get("/market?watch=" + w).json["hits"])
        with patch.object(
            main, "identity", return_value=(self.tenant, "reader", ["reader"])
        ):
            self.assertEqual(self.c.get("/market").status_code, 403)
        self.c.post("/market", json=dict(op="delete", watch=w))
        self.assertFalse(self.c.get("/market?watch=" + w).json["hits"])

    def test_amendment(self):
        w = self.c.post("/market", json=dict(op="save", **self.p)).json["watch"]

        def read(x):
            with patch("discovery.query", return_value=[x]):
                m.run(main.db, self.tenant, w, self.today, False, True)
            hit = self.c.get("/market?watch=" + w).json["hits"][0]
            doc = self.c.post(
                "/market", json=dict(op="fetch", watch=w, hit=hit["id"])
            ).json
            return dict(
                hit=hit["id"],
                version=hit["version"],
                agency=hit["buyer"],
                due=self.due,
                name=hit["title"],
                scope=doc["scope"],
                documents=doc["key"],
                currency="USD",
            )

        first = read(self.x)
        self.act("new", source="REF", **first)
        key = self.state["history"][0]["ref"]
        latest = read({**self.x, "body": "Provide updated health records."})
        with self.assertRaisesRegex(ValueError, "Notice changed"):
            main.change(self.tenant, "reviewer", "sign", dict(id=key, review="done"))
        self.act("amend", id=key, source="REF-v2", **latest)
        row = next(x for x in self.state["rows"] if x["id"] == key)
        self.assertEqual(row["market_source"][1], latest["version"])
        self.assertEqual(row["documents"], [latest["documents"]])
        self.assertFalse(row["external_ready"])

    def test_filters(self):
        for opts in (
            dict(exclude="digital"),
            dict(place="Kenya"),
            dict(buyer="State"),
            dict(before=str(self.today)),
            dict(naics="234"),
        ):
            self.assertFalse(
                m.matches(self.x, m.profile({**self.p, **opts}), self.today)
            )
        self.assertFalse(
            m.matches({**self.x, "place": "Peru"}, m.profile(self.p), self.today)
        )
        self.assertFalse(m.valid("https://adb.org.example.org", "adb.org"))
        self.assertTrue(m.valid("https://www.adb.org/", "adb.org"))

    def test_index(self):
        with patch.dict(os.environ, BRAVE_SEARCH_KEY="fixture"), patch(
            "discovery.requests.get"
        ) as g:
            g.return_value.json.return_value = dict(
                web=dict(
                    results=[
                        dict(
                            url="https://www.imf.org/test",
                            title="Health",
                            description="Kenya",
                        ),
                        dict(url="https://example.org/", title="Other"),
                    ]
                )
            )
            hits = list(m.query("imf", m.profile(self.p), self.today))
            self.assertEqual(len(hits), 1)
            self.assertTrue(m.matches(hits[0], m.profile(self.p), self.today))

    def test_reader(self):
        doc = Document()
        doc.add_paragraph("Vendor must confirm onboarding.")
        buf = io.BytesIO()
        doc.save(buf)
        self.assertIn("onboarding", m.read(buf.getvalue(), "docx")[1])
        self.assertEqual(
            m.read(b"<p>Provide records</p><script>ignore</script>", "html")[1],
            "Provide records",
        )

    def test_composition(self):
        self.act(
            "new",
            name="Test",
            agency="Buyer",
            due=self.due,
            source="A1",
            scope="Provide health data reconciliation.\nDescribe the training program.",
        )
        key = self.state["history"][0]["ref"]
        jobs = {}
        with patch.dict(
            os.environ,
            QWEN4_URL="https://example.invalid/v1",
            QWEN4_TENANTS=self.tenant,
        ):
            for n in (1, 2):
                src = self.c.get("/advisor?subject=" + key + "&number=" + str(n)).json[
                    "sources"
                ]["R"]
                job = self.c.post(
                    "/advisor",
                    json=dict(
                        subject=key,
                        number=n,
                        rev=self.state["rev"],
                        consent=True,
                        mode="draft",
                        provider="qwen4",
                        sources=["R"],
                    ),
                ).json["job"]
                out = dict(
                    answer="We will validate the work and report exceptions.",
                    citations=[dict(source="R", quote=src)],
                )
                with patch("models.infer", return_value=out):
                    self.assertTrue(advisor.work(main.db, main.dsn))
                jobs[n] = job
            self.act("compose", id=key, jobs=json.dumps(jobs))
        matrix = next(r for r in self.state["rows"] if r["id"] == key)["matrix"]
        self.assertEqual(matrix[0]["owner"], "Health interoperability lead")
        self.assertEqual(matrix[1]["owner"], "Local delivery lead")
        self.assertTrue(
            all(
                not x["approved"] and x["assistance"]["provider"] == "qwen4"
                for x in matrix
            )
        )

    def test_release(self):
        buf = io.BytesIO()
        pdf = PdfWriter()
        pdf.add_blank_page(width=200, height=300)
        pdf.write(buf)
        f = self.c.post(
            "/market",
            json=dict(
                op="annex", ext="pdf", data=base64.b64encode(buf.getvalue()).decode()
            ),
        ).json
        self.act(
            "new",
            name="Test",
            agency="Buyer",
            due=self.due,
            source="A1",
            scope="Provide data reconciliation.",
        )
        key = self.state["history"][0]["ref"]
        self.act("qualify", id=key, eligibility="Eligible", basis="verified")
        self.act(
            "plan",
            id=key,
            cutoff=self.due + "T12:00Z",
            reference="Section L",
            channel="portal",
            lead="lead",
            strategy="PRIVATE-NOTE",
            offer="1000.01",
            other="100",
            pursuit="5",
        )
        self.act("rate", id=key, hours="6", rate="75", role="Analyst")
        self.act(
            "evidence",
            id=key,
            number="1",
            response="We will match records against the controls.",
            owner="QA",
            proof="PRIVATE-PROOF",
        )
        self.act(
            "publication",
            id=key,
            company="Sample",
            contact="Authorized role",
            summary="Data coverage",
            management="Staffing",
            terms="Fixed",
            acceptance="Buyer signoff",
            instructions="PRIVATE-CHECKLIST",
            confirmed="yes",
            volumes="Technical",
            architecture="Source\nMapping\nChecks\nReports",
            attachments=json.dumps([dict(key=f["key"], name="Annex.pdf")]),
        )

        def get():
            return self.c.get("/volumes/" + key + "?rev=" + str(self.state["rev"]))

        self.assertEqual(get().status_code, 409)
        self.actor = "reviewer"
        self.act("review", id=key, number="1", verdict="Accept", feedback="ok")
        self.act(
            "evaluate",
            id=key,
            number="1",
            factor="M1",
            weight="90",
            quality="4",
            rationale="Verified",
        )
        with self.assertRaisesRegex(ValueError, "registration"):
            main.change(
                self.tenant,
                "reviewer",
                "sign",
                dict(id=key, review="verified", release="yes"),
            )
        self.act(
            "register",
            kind="other",
            mode="manual",
            company="Sample",
            authority="Buyer",
            reference="V1",
            owner="Lead",
            evidence="Letter 01",
            expiry=self.due,
        )
        reg = self.state["registrations"][0]["id"]
        self.act(
            "clearance",
            id=key,
            kind="other",
            company="Sample",
            records=reg,
            primary="Buyer",
            submitter="Lead",
            route="Buyer RFx",
            reference="L1",
            access="Role confirmed",
            eligibility="Letter 01",
            challenge="Missing replay test",
            resolution="Acceptance tests",
            confirmed="yes",
        )
        self.act("sign", id=key, review="verified", release="yes")
        with zipfile.ZipFile(io.BytesIO(get().data)) as z:
            self.assertEqual(z.read("Annexes/Annex.pdf"), buf.getvalue())
            for v in ("Technical", "Business", "Commercial"):
                with zipfile.ZipFile(io.BytesIO(z.read(v + ".docx"))) as doc:
                    self.assertNotIn(b"PRIVATE-", doc.read("word/document.xml"))
                    if v == "Technical":
                        self.assertEqual(
                            sum(k.startswith("word/media/") for k in doc.namelist()), 2
                        )
            s = load_workbook(io.BytesIO(z.read("Price-schedule.xlsx"))).active
            self.assertAlmostEqual(s["B3"].value + s["B4"].value, 1000.01)
            self.assertEqual(s["B5"].value, 1000.01)
        self.act("revoke", record=reg, reason="Role removed")
        self.assertEqual(get().status_code, 409)
        self.act("clear", id=key, confirm="Reset")
        self.assertEqual(get().status_code, 409)
