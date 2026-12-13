"""Isolated browser and local HTTP protocol exercise. No provider credentials or model weights."""

import json, os, tempfile, subprocess, sys, time, threading
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from playwright.sync_api import sync_playwright

seen = []


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        context = json.loads(body["messages"][1]["content"])
        assert list(context) == ["R"] or set(context) == {"R", "D", "lens"}
        model = body["model"]
        if model == "us.amazon.ergo-1.0":
            assert (
                self.path == "/openai/v1/chat/completions"
                and body["max_completion_tokens"] >= 8192
            )
        else:
            assert model == "Qwen/Qwen4-35B-A3B" and self.path == "/v1/chat/completions"
        seen.append(model)
        result = dict(
            answer="Review source files and confirm acceptance criteria before delivery.",
            citations=[dict(source="R", quote=context["R"])],
        )
        if "D" in context:
            result["score"] = 4 if "Qwen" in model else 2
            result["citations"].append(dict(source="D", quote=context["D"]))
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(
            json.dumps(
                dict(
                    choices=[
                        dict(
                            finish_reason="stop",
                            message=dict(content=json.dumps(result)),
                        )
                    ]
                )
            ).encode()
        )


with tempfile.TemporaryDirectory() as d, sync_playwright() as p:
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    root = "http://127.0.0.1:" + str(server.server_port)
    env = dict(
        HOME=os.environ["HOME"],
        PATH=os.environ["PATH"],
        DB=d + "/trial.db",
        QWEN4_URL=root,
        ERGO_URL=root + "/openai",
        QWEN4_TENANTS="sandbox",
        ERGO_TENANTS="sandbox",
        PORT="18112",
    )
    api = subprocess.Popen([sys.executable, "main.py"], env=env)
    try:
        b = p.chromium.launch(
            executable_path=os.getenv("CHROME_BIN"), args=["--no-sandbox"]
        )
        time.sleep(1)
        for width, provider in [(1280, "qwen4"), (390, "ergo")]:
            page = b.new_page(viewport=dict(width=width, height=860))
            page.set_default_timeout(8000)
            page.goto("http://127.0.0.1:18112/")
            page.click("#assist")
            page.locator("#assistBody select").nth(1).select_option(provider)
            page.locator("#assistBody input").last.check()
            page.get_by_text("Request assistance", exact=True).click()
            page.get_by_text("Open in response editor", exact=True).click()
            assert (
                "Review source files"
                in page.locator("textarea[name=response]").input_value()
            )
            assert page.locator("textarea[name=proof]").input_value() == ""
            if provider == "ergo":
                page.fill("input[name=owner]", "Synthetic writer")
                page.fill("textarea[name=proof]", "Verified fixture")
                page.click("dialog form .primary")
                page.wait_for_selector("dialog form", state="hidden")
                saved = page.request.get("http://127.0.0.1:18112/api").json()
                assert saved["rev"] == 1 and any(
                    r["matrix"][0].get("assistance", {}).get("provider") == "ergo"
                    for r in saved["rows"]
                )
                page.close()
                continue
            page.click("#cancel")
            assert page.request.get("http://127.0.0.1:18112/api").json()["rev"] == 0
            page.close()
        assert seen == ["Qwen/Qwen4-35B-A3B", "us.amazon.ergo-1.0"]
        print(
            "PASS • both local protocol fixtures, browser draft review and no automatic save"
        )
        for width in (1280, 390):
            page = b.new_page(viewport=dict(width=width, height=860))
            page.on("pageerror", lambda ex: print("Browser error", ex))
            page.set_default_timeout(11000)
            page.goto("http://127.0.0.1:18112/")
            page.get_by_text("Win strategy", exact=True).click()
            if width == 1280:
                page.click("#selectRows")
                page.check("#panelForm [name=consent]")
                page.click("#panelForm .primary")
            page.wait_for_selector("text=weighted scores out of 100")
            assert page.locator(".reviewCard").count() == 2
            assert "80" in page.locator("#analysisContent").inner_text()
            page.click('[data-tab="Historical bids"]')
            page.set_input_files("#historyFile", "docs/benchmark-sample.csv")
            page.check("#archiveForm [name=permit]")
            page.click("#archiveForm .primary")
            page.get_by_text("2 effective pairs", exact=False).wait_for()
            page.click('[data-tab="Competition"]')
            page.wait_for_selector("#lookupForm")
            page.click('[data-tab="Decision brief"]')
            with page.expect_download() as dl:
                page.click("#brief")
            report = json.loads(dl.value.path().read_text())
            assert (
                report["panel"]["paired"] == 1 and report["analysis"]["imported"] == 4
            )
            assert page.evaluate("document.body.scrollWidth<=innerWidth")
            page.close()
        assert len(seen) == 4
        print(
            "PASS • paired model scores, citations, historical CSV and decision download"
        )
        b.close()
    finally:
        api.terminate()
        api.wait()
        server.shutdown()
