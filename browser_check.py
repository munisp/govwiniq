import os, subprocess, tempfile, time
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.launch(
        executable_path=os.getenv("CHROME_BIN"), args=["--no-sandbox"]
    )
    for width in (1280, 390):
        d, port = ".", 8112
        with tempfile.TemporaryDirectory() as tmp:
            api = subprocess.Popen(
                [
                    __import__("sys").executable,
                    "-m",
                    "gunicorn",
                    "--no-control-socket",
                    "-b",
                    "127.0.0.1:8099",
                    "main:app",
                ],
                cwd=d,
                env=dict(os.environ, DB=tmp + "/trial.db"),
            )
            gate = subprocess.Popen(["./gateway"], cwd=d)
            try:
                time.sleep(1)
                page = b.new_page(viewport=dict(width=width, height=860))
                page.set_default_timeout(7000)
                page.goto("http://127.0.0.1:" + str(port))
                page.wait_for_selector(".row")

                def act(k, *values):
                    page.click(".actions [data-act=" + k + "]")
                    for el, x in zip(
                        page.locator("dialog label :is(input,textarea,select)").all(),
                        values,
                    ):
                        if el.evaluate("e=>e.tagName") == "SELECT":
                            el.select_option(label=x)
                        else:
                            el.fill(x)
                    page.click("dialog .primary")
                    page.wait_for_selector("dialog", state="hidden")

                act("qualify", "Eligible", "Reviewed")
                for i in ["1", "2", "3"]:
                    act("evidence", i, "John", "sample proof", "approach")
                    act("review", i, "Accept", "verified")
                    act("evaluate", i, "Technical", "20", "4", "Supported")
                due = page.locator(".active span:last-child em").inner_text()
                act(
                    "plan",
                    "Lead",
                    due + "T13:00-04:00",
                    "Portal",
                    "L.2",
                    "Evidence",
                    "13000",
                    "500",
                    "300",
                )
                act("rate", "PM", "80", "100")
                act("sign", "OK")
                with page.expect_download() as download:
                    page.click(".packet")
                import zipfile

                assert (
                    "response-draft.docx"
                    in zipfile.ZipFile(download.value.path()).namelist()
                )
                act("decision", "Submitted", "external receipt")
                act("outcome", "Won", "Debrief")
                assert "100%" in page.locator("#stats").inner_text()
                page.click("#portfolio")
                page.wait_for_selector("text=Agency outcomes")
                page.click("#servicesBtn")
                page.wait_for_selector("text=No outbound integration enabled")
                page.click("#jobs")
                page.wait_for_selector("text=Agent queue")
                page.click("#plans")
                page.wait_for_selector("text=payment processor disconnected")
                print(width, "PASS", flush=True)
                page.close()
            finally:
                gate.terminate()
                api.terminate()
                api.wait()
                gate.wait()
    b.close()
