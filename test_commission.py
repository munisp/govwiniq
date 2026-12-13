import unittest, os, datetime as dt, tempfile, hashlib, json, csv, sqlite3
from unittest.mock import patch, Mock
from pathlib import Path
from contextlib import contextmanager
import benchmark, billing, commission, history, feeds, watchlist, models
from deploy import addons


class Commission(unittest.TestCase):
    def test_gate(self):
        with patch.dict(os.environ, {}, clear=True), patch("commission.get") as get:
            self.assertIn("Live checks incomplete", commission.check("", True))
            get.assert_not_called()

    def test_records(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(
            os.environ, PUBLIC_URL="https://example.invalid"
        ):
            image = "image@sha256:" + "a" * 64
            record = dict(
                status="accepted",
                ticket="42",
                owner="fixture",
                reviewer="second",
                verified="2026-01-01",
                expires="2026-02-01",
                sha256=hashlib.sha256(b"fixture").hexdigest(),
            )
            for k in commission.GATES:
                (Path(tmp) / (k + ".pdf")).write_bytes(b"fixture")
            (Path(tmp) / "acceptance.json").write_text(
                json.dumps(
                    dict(
                        target=os.environ["PUBLIC_URL"],
                        image=image,
                        records={k: record for k in commission.GATES},
                    )
                )
            )
            self.assertFalse(commission.evidence(tmp, image, dt.date(2026, 1, 1)))
            self.assertTrue(commission.evidence(tmp, image, dt.date(2026, 2, 1)))
            (Path(tmp) / "capacity.pdf").write_bytes(b"edited")
            self.assertEqual(
                len(commission.evidence(tmp, image, dt.date(2026, 1, 2))), 1
            )

    def test_prices(self):
        env = {"PRICE_" + k.upper(): "price_" + k for k in billing.PLANS}

        def price(url, **kw):
            i = url.split("/")[-1]
            return dict(
                id=i,
                active=True,
                livemode=True,
                currency="usd",
                unit_amount=billing.PLANS[i[6:]],
                recurring=dict(
                    interval="month", interval_count=1, usage_type="licensed"
                ),
            )

        with patch.dict(os.environ, env, STRIPE_KEY="fixture"), patch(
            "commission.get", side_effect=price
        ):
            commission.prices()
            with patch(
                "commission.get",
                return_value={**price("price_Starter"), "livemode": False},
            ):
                with self.assertRaises(ValueError):
                    commission.prices()

    def test_runtime(self):
        s = dict(
            enabled=["dapr"],
            delivery=[dict(destination="dapr", state="sent")],
            warnings=[],
        )
        r = dict(rev=1, redis=1, kafka=1)
        with patch("readiness.observe", return_value=(s, r)):
            commission.runtime()
            r["redis"] = 2
            with self.assertRaises(ValueError):
                commission.runtime()

    def test_history(self):
        with open("docs/illustrative-history.csv") as f:
            rows = list(csv.DictReader(f))
        d = history.evaluate(rows)
        self.assertEqual(d["matched_pairs"], 2)
        self.assertEqual(d["matched_rate_difference"], 0)
        for edit in [
            dict(readiness="nan"),
            dict(scored=rows[0]["decided"]),
            dict(id=" demo2 "),
        ]:
            with self.assertRaises(ValueError):
                history.evaluate([{**rows[0], **edit}] + rows[1:])

    def test_bench(self):
        with patch.dict(os.environ, QWEN4_URL="https://example.invalid"), patch(
            "models.infer", side_effect=[None, models.Invalid(), models.Unavailable()]
        ):
            r = benchmark.run("qwen4")
            self.assertEqual(r["validated"], 1)
            self.assertEqual(r["requests"], 3)
            with self.assertRaises(ValueError):
                benchmark.run("qwen4", 100)

    def test_feed(self):
        c = sqlite3.connect(":memory:")
        self.addCleanup(c.close)

        @contextmanager
        def db():
            with c:
                yield c.execute

        watchlist.init(c.execute)
        change = Mock()
        with patch.dict(
            os.environ, NG_OCDS_URL="https://example.invalid", NG_OCDS_TENANT="qa"
        ), patch(
            "feeds.fetch", side_effect=[ValueError(), {"releases": [{}]}]
        ) as fetch, patch(
            "feeds.time.time", return_value=100
        ) as now:

            def run(tenant):
                feeds.run(db, tenant, "2026-01-01", change, False)

            run("other")
            run("qa")
            run("qa")
            self.assertEqual(fetch.call_count, 1)
            now.return_value = 1000
            run("qa")
            run("qa")
            self.assertEqual(change.call_count, 1)
            self.assertEqual(watchlist.history(c.execute, "qa")[0]["state"], "complete")

    def test_addons(self):
        with self.assertRaises(ValueError):
            addons.run({}, apply=True)
        with tempfile.TemporaryDirectory() as tmp, patch(
            "subprocess.check_output", return_value=b"fixture"
        ) as cmd:
            p = Path(tmp) / "fixture.tgz"
            p.write_bytes(b"fixture")
            digest = hashlib.sha256(p.read_bytes()).hexdigest()
            config = {
                name: dict(
                    namespace=name,
                    chart=str(p),
                    values=str(p),
                    chart_sha256=digest,
                    values_sha256=digest,
                    workloads=["deployment/test"],
                )
                for name in addons.NAMES
            }
            addons.run(config)
            self.assertEqual(cmd.call_count, 8)
            p.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                addons.run(config)
