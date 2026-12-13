import os, json, unittest, uuid, time
from unittest.mock import patch, Mock
from test_app import main
import models, advisor
from flask import request


def output(source):
    return dict(
        answer="Verify the requested work against the acceptance record.",
        citations=[dict(source="R", quote=source)],
    )


class Assistance(unittest.TestCase):
    def setUp(self):
        self.t = uuid.uuid4().hex
        self.c = main.app.test_client()
        self.role = (self.t, "writer", ["operator"])
        self.env = patch.dict(
            os.environ,
            dict(
                QWEN4_URL="https://inference.invalid/v1",
                ERGO_URL="https://bedrock-runtime.us-west-2.amazonaws.com/openai",
                ERGO_KEY="fixture",
                QWEN4_TENANTS=self.t,
                ERGO_TENANTS=self.t,
            ),
        )
        self.env.start()
        self.addCleanup(self.env.stop)
        self.identity = patch.object(main, "identity", side_effect=lambda: self.role)
        self.identity.start()
        self.addCleanup(self.identity.stop)
        r = self.c.get("/api").json["rows"][0]
        self.fields = dict(
            subject=r["id"],
            number=1,
            rev=0,
            consent=True,
            mode="draft",
            provider="qwen4",
            sources=["R"],
        )
        self.source = r["matrix"][0]["body"]

        def cleanup():
            with main.db() as q:
                q("delete from assistance where tenant=?", (self.t,))

        self.addCleanup(cleanup)

    def enqueue(self, **kw):
        return self.c.post("/advisor", json={**self.fields, **kw})

    def process(self):
        self.assertTrue(advisor.work(main.db, main.dsn))

    def poll(self, jid):
        return self.c.get("/advisor", query_string={"job": jid})

    def test_protocols_and_minimization(self):
        for provider in ["qwen4", "ergo"]:
            with patch("models.requests.post") as post:
                post.return_value.status_code = 200
                post.return_value.json.return_value = dict(
                    choices=[
                        dict(
                            finish_reason="stop",
                            message=dict(
                                content=json.dumps(output(self.source)),
                                reasoning_content="hidden",
                            ),
                        )
                    ]
                )
                jid = self.enqueue(provider=provider).json["job"]
                self.process()
                url = post.call_args.args[0]
                body = post.call_args.kwargs["json"]
                self.assertEqual(
                    json.loads(body["messages"][1]["content"]), {"R": self.source}
                )
                if provider == "ergo":
                    self.assertEqual(body["max_completion_tokens"], 8192)
                    self.assertEqual(body["model"], "us.amazon.ergo-1.0")
                    self.assertTrue(url.endswith("/openai/v1/chat/completions"))
                else:
                    self.assertEqual(body["model"], "Qwen/Qwen4-35B-A3B")
                    self.assertTrue(url.endswith("/v1/chat/completions"))
                    self.assertNotIn("Authorization", post.call_args.kwargs["headers"])
                item = self.poll(jid)
                self.assertEqual(item.json["result"], output(self.source))
                self.assertNotIn("hidden", item.text)
        self.assertEqual(self.c.get("/api").json["rev"], 0)

    def test_interview_and_languages(self):
        data = dict(
            **self.fields, lens="Technical", answer="This is a private interview answer"
        )
        self.assertEqual(
            self.c.post("/interview", json={**data, "consent": False}).status_code, 403
        )
        with patch("models.requests.post") as post:
            result = output(self.source)
            result["citations"].append(dict(source="A", quote=data["answer"]))
            post.return_value.status_code = 200
            post.return_value.json.return_value = dict(
                choices=[
                    dict(finish_reason="stop", message=dict(content=json.dumps(result)))
                ]
            )
            self.assertEqual(self.c.post("/interview", json=data).status_code, 200)
            with main.db() as q:
                row = q(
                    "SELECT selection,result FROM assistance WHERE tenant=? AND mode='interview'",
                    (self.t,),
                ).fetchone()
                self.assertEqual(tuple(row), ("[]", ""))
            for mode in models.TRANSLATIONS:
                self.assertEqual(
                    self.enqueue(mode=mode, sources=["R", "D"]).status_code, 400
                )
                task = self.enqueue(mode=mode).json["job"]
                result = output(self.source)
                post.return_value.json.return_value = dict(
                    choices=[
                        dict(
                            finish_reason="stop",
                            message=dict(content=json.dumps(result)),
                        )
                    ]
                )
                self.process()
                self.assertEqual(self.poll(task).json["state"], "review")

    def test_adoption(self):
        jid = self.enqueue().json["job"]
        with patch("models.infer", return_value=output(self.source)):
            self.process()
        fields = dict(
            id=self.fields["subject"],
            number="1",
            response="A human revision",
            proof="Doc A",
            owner="lead",
            assistance=jid,
        )

        def submit():
            return self.c.post(
                "/api",
                json=dict(action="evidence", rev=0, fields=fields),
                headers={"Idempotency-Key": uuid.uuid4().hex},
            )

        self.role = (self.t, "other", ["operator"])
        self.assertEqual(submit().status_code, 422)
        self.role = (self.t, "writer", ["operator"])
        result = submit()
        self.assertEqual(result.status_code, 200)
        row = next(x for x in result.json["rows"] if x["id"] == fields["id"])["matrix"][
            0
        ]
        self.assertTrue(row["assistance"]["edited"])
        self.assertFalse(row["approved"])

    def test_access(self):
        self.assertEqual(self.enqueue(consent=False).status_code, 403)
        self.assertEqual(self.enqueue(sources=["R", "invented"]).status_code, 400)
        self.assertEqual(self.enqueue(mode="critique").status_code, 400)
        self.assertEqual(self.enqueue(rev=-1).status_code, 409)
        with patch.dict(os.environ, ERGO_TENANTS="another"):
            self.assertEqual(self.enqueue(provider="ergo").status_code, 403)
        jid = self.enqueue().json["job"]
        self.role = (self.t, "peer", ["operator"])
        self.assertEqual(self.poll(jid).status_code, 404)
        self.role = (self.t, "reader", ["reader"])
        self.assertEqual(self.enqueue().status_code, 403)

    def test_duplicate_quota(self):
        with patch.dict(advisor.LIMITS, Enterprise=1):
            self.assertEqual(self.enqueue().json, self.enqueue().json)
            self.assertEqual(self.enqueue(mode="questions").status_code, 429)

    def test_change_while_waiting(self):
        jid = self.enqueue().json["job"]
        main.change(self.t, "a", "profile", dict(skills="new"))
        with patch("models.infer") as call:
            self.process()
            call.assert_not_called()
        self.assertEqual(self.poll(jid).json["state"], "stale")

    def test_route_change(self):
        jid = self.enqueue().json["job"]
        with patch.dict(os.environ, QWEN4_URL="https://different.invalid"), patch(
            "models.infer"
        ) as call:
            self.process()
            call.assert_not_called()
        self.assertEqual(self.poll(jid).json["state"], "stale")

    def test_failure(self):
        jid = self.enqueue().json["job"]
        with patch("models.infer", side_effect=models.Unavailable) as call:
            for i in range(3):
                self.process()
                with main.db() as q:
                    q("UPDATE assistance SET due=0 WHERE id=?", (jid,))
            self.assertEqual({c.args[0] for c in call.call_args_list}, {"qwen4"})
        self.assertEqual(self.poll(jid).json["state"], "unavailable")

    def test_contract_required(self):
        with patch.dict(os.environ, REQUIRE_PAYMENT="1"):
            self.assertEqual(self.enqueue().status_code, 402)

    def test_reject(self):
        for bad in [
            output("unprovided claim"),
            dict(
                output(self.source), answer="We already delivered 2400 pilot programs."
            ),
            dict(output(self.source), extra="x"),
            dict(
                output(self.source), answer="See https://example.org for more detail."
            ),
        ]:
            with self.assertRaises(models.Invalid):
                models.validate(bad, {"R": self.source})

    def test_withhold(self):
        jid = self.enqueue().json["job"]
        with patch("models.infer", side_effect=models.Invalid):
            self.process()
        self.assertEqual(self.poll(jid).json["state"], "withheld")
