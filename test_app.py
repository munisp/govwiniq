import unittest, tempfile, os, datetime as dt

folder = tempfile.TemporaryDirectory()
os.environ["DB"] = folder.name + "/test.db"
for k in [
    "MODEL_PROTOCOL",
    "OPS_WEBHOOK",
    "OPS_SIGNING_KEY",
    "SAM_API_KEY",
    "DATABASE_URL",
    "MODE",
    "OIDC_ISSUER",
    "STRIPE_KEY",
    "STRIPE_WEBHOOK",
    "MODEL_URL",
    "REQUIRE_PAYMENT",
    "KAFKA",
]:
    os.environ.pop(k, None)
import main, domain as d
from integrations import payment_intent


class API(unittest.TestCase):
    def test_dashboard(self):
        c = main.app.test_client()
        with c.get("/") as response:
            self.assertEqual(response.status_code, 200)
        self.assertTrue(c.get("/api").json["rows"])
        self.assertEqual(c.post("/api", json={}).status_code, 400)

    def test_isolation_revision_duplicate(self):
        a, _ = main.change("aa", "me")
        b, _ = main.change("bb", "me")
        self.assertNotEqual(a["items"][0]["id"], b["items"][0]["id"])
        action, p = sample()
        _, n = main.change("aa", "me", action, p, 0, "x")
        self.assertEqual(main.change("aa", "me", action, p, 0, "x")[1], n)
        with self.assertRaises(ValueError):
            main.change("aa", "me", action, p, 0, "y")

    def test_payment_format(self):
        self.assertEqual(payment_intent("a", {}, {}, 101)["amount"], "1.01")
        with self.assertRaises(ValueError):
            payment_intent("b", {}, {}, -1)


class Workflow(unittest.TestCase):
    def setUp(self):
        self.t = dt.date(2026, 1, 1)
        self.s = d.seed(self.t)
        self.r = self.s["items"][0]

    def act(self, a, **p):
        d.apply(self.s, a, {"id": self.r["id"], **p}, self.t)

    def test_cycle(self):
        with self.assertRaises(ValueError):
            self.act("decision", choice="Submitted", reason="test")
        self.act("qualify", eligibility="Eligible", basis="check")
        self.act("rate", role="PM", hours="20", rate="175")
        for i in ["1", "2", "3"]:
            self.act("evidence", number=i, owner="J", response="draft", proof="p")
            self.act("review", number=i, verdict="Accept", feedback="yes")
            self.act(
                "evaluate",
                number=i,
                factor="Approach",
                weight="20",
                quality="4",
                rationale="Supported",
            )
        self.act(
            "plan",
            lead="PM",
            cutoff=self.r["due"] + "T16:00-04:00",
            channel="portal",
            reference="L1",
            strategy="Coverage",
            offer="8000",
            other="300",
            pursuit="200",
        )
        self.act(
            "clearance",
            kind="other",
            company="Demo",
            exception="Exercise L1 permits direct delivery without registration",
            primary="Demo",
            submitter="Lead",
            route="portal",
            reference="L1",
            access="Exercise role verified",
            eligibility="Example",
            challenge="Delivery evidence",
            resolution="Acceptance tests",
            confirmed="yes",
        )
        self.act("sign", review="reviewed")
        self.act("decision", choice="Submitted", reason="ref")
        self.act("outcome", result="Won", lessons="a")
        self.assertEqual(d.view(self.s, self.t)["metrics"][-1][-1], "100%")

    def test_amendment(self):
        self.act("amend", source="B", scope="new", due="2030-02-01")
        self.assertFalse(d.ready(self.r, self.t))
        self.assertEqual(len(self.r["versions"]), 1)

    def test_sam(self):
        from unittest.mock import patch

        with patch.object(
            d,
            "sam",
            return_value=[
                dict(title="test", noticeId="abc", responseDeadLine="2030-02-01")
            ],
        ):
            self.act("sam")
            self.assertTrue(self.s["items"][-1]["pending"])
            with self.assertRaises(ValueError):
                self.act("sam")

    def test_retrieval(self):
        self.act(
            "library",
            name="Sample reference",
            skills="FHIR",
            proof="FHIR interoperability",
        )
        self.assertIn("Verify Sample reference", str(d.view(self.s, self.t)))


def sample():
    return "profile", dict(skills="FHIR")
