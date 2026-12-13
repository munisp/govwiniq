import sqlite3, json, hashlib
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

                page.click("#crm")
                page.click('[data-create="account"]')
                page.fill("#c_name", "Demo agency")
                page.fill("#c_region", "Nigeria")
                page.click("#crmEditor .primary")
                page.click('[data-child="case"]')
                page.fill("#c_name", "Portal registration")
                page.fill("#c_description", "Check portal access")
                page.click("#crmEditor .primary")
                page.fill("#transition textarea", "Assigned and acknowledged")
                page.click("#transition .primary")
                page.wait_for_selector("text=Assigned and acknowledged")
                page.click('[data-child="task"]')
                page.fill("#c_name", "Follow up")
                page.fill("#c_deadline", "2027-01-01T12:00")
                page.click("#crmEditor .primary")
                page.fill("#complete input", "Finished")
                page.click("#complete .primary")
                page.wait_for_selector("text=Finished")
                page.click('[data-section="Overview"]')
                page.wait_for_selector(".crmItem")
                assert page.evaluate("document.body.scrollWidth <= innerWidth")
                page.click('[data-section="Sync"]')
                page.wait_for_selector("#crmImport")
                page.click("#backDesk")
                page.click("#growth")
                page.wait_for_selector("#briefFile")
                assert page.title() == "TenderLattice"
                page.click('[data-area="Knowledge"]')
                page.get_by_text("Extract evidence from a document", exact=True).click()
                page.set_input_files(
                    "#evidenceFile",
                    dict(
                        name="record.txt",
                        mimeType="text/plain",
                        buffer=b"Project completed 20 exchanges.",
                    ),
                )
                page.check('#readEvidence input[type="checkbox"]')
                page.click("#readEvidence button")
                page.fill("#recordName", "Example record")
                page.fill("#tags", "FHIR")
                page.fill("#excerpt", "Project completed 20 exchanges.")
                page.click("#evidenceSave button")
                page.wait_for_selector("#links td:text('Example record')")
                for area, control in [
                    ("Knowledge", "#skillQuery"),
                    ("Forecasts", "#geo"),
                    ("War room", "#assign"),
                    ("Win estimate", "#addHistory"),
                    ("Pricing", "#simulate"),
                    ("Partners", "#publish"),
                    ("Lessons", "#growthContent table"),
                    ("Rehearsal", "#practice"),
                ]:
                    page.click('[data-area="' + area + '"]')
                    page.wait_for_selector(control)
                    assert page.evaluate(
                        "document.body.scrollWidth <= innerWidth"
                    ), area
                page.fill("#answer", "We will validate 100 encounter files per day.")
                page.click("#practice .primary")
                page.wait_for_selector("#growthContent .result")
                page.click('[data-area="Forecasts"]')
                page.click("#africaHub")
                page.wait_for_selector("#watchForm")
                assert page.is_checked("[name=pub_plans]")
                page.click("#backDesk")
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
                page.get_by_text("Win strategy", exact=True).click()
                page.click('[data-tab="Price to win"]')
                for k, v in dict(
                    months="12", risk="10", marginFloor="15", reason="Simulation only"
                ).items():
                    page.fill("#" + k, v)
                page.click("#priceForm .primary")
                page.wait_for_selector("text=Stressed floor")
                page.fill("#rationale", "Approved training price")
                page.check("#adoptForm input[type=checkbox]")
                page.click("#adoptForm button")
                page.wait_for_selector("#desk", state="hidden")
                act("review", "3", "Accept", "Rechecked the updated schedule")
                act("evaluate", "3", "Pricing", "20", "4", "Reconciled")
                act("sign", "OK")
                with page.expect_download() as download:
                    page.click(".packet")
                import zipfile

                assert (
                    "response-draft.docx"
                    in zipfile.ZipFile(download.value.path()).namelist()
                )
                page.get_by_text("Build proposal", exact=True).click()
                page.fill("#company", "Example Company")
                page.fill("#contact", "Authorized contact")
                page.fill("#summary", "Verified delivery approach")
                page.fill("#instructions", "Verify price format, forms and deadline")
                page.check("#volumeForm input[type=checkbox]")
                page.click("#volumeForm .primary")
                page.wait_for_selector("text=Review volumes")
                page.get_by_text("Submission checks", exact=True).click()
                page.click("#manageRecords")
                page.select_option("#method", "manual")
                for k, v in dict(
                    reference="V1",
                    owner="Lead",
                    expiry=due,
                    evidence="Portal receipt 1",
                ).items():
                    page.fill("#" + k, v)
                page.click("#regForm .primary")
                page.wait_for_selector("[data-revoke]")
                page.click("#resume")
                page.check("#bidCheck input[name^=use_]")
                for k, v in dict(
                    submitter="Lead",
                    access="Portal test",
                    eligibility="Eligibility confirmed",
                    challenge="Proof",
                    resolution="Reviewed test results",
                ).items():
                    page.fill("#" + k, v)
                page.check("#bidCheck input[type=checkbox][required]")
                page.click("#bidCheck .primary")
                page.wait_for_selector("#bidCheck", state="hidden")
                act(
                    "sign",
                    "Approved after review",
                    "I verified current originals, all forms, signatures, format, pricing and every volume against buyer instructions",
                )
                with page.expect_download() as release:
                    page.get_by_text("Download submission ZIP", exact=True).click()
                assert len(zipfile.ZipFile(release.value.path()).namelist()) == 5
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
                assert "Enterprise Plus" in page.locator("#panel").inner_text()
                hit = dict(
                    id="abc",
                    source="wb",
                    title="FHIR support",
                    body="Provide FHIR services.",
                    due="2099-01-01",
                    url="",
                    place="Nigeria",
                    buyer="Demo",
                    links=[],
                    ref="REF",
                )
                raw = json.dumps(hit, sort_keys=True)
                with sqlite3.connect(tmp + "/trial.db") as db:
                    db.execute(
                        "INSERT INTO bid_watches VALUES(?,?,?,?,?,?)",
                        (
                            "sandbox",
                            "demo",
                            json.dumps(dict(name="demo", query="FHIR", sources=["wb"])),
                            0,
                            "",
                            "{}",
                        ),
                    )
                    db.execute(
                        "INSERT INTO bid_hits VALUES(?,?,?,?,?)",
                        ("sandbox", "demo", "abc", "wb", raw),
                    )
                    db.execute(
                        "INSERT INTO bid_versions VALUES(?,?,?)",
                        ("sandbox", "abc", hashlib.sha256(raw.encode()).hexdigest()),
                    )
                    extra = json.dumps(
                        dict(
                            hit,
                            id="def",
                            title="Cloud support",
                            body="Provide cloud services.",
                        ),
                        sort_keys=True,
                    )
                    db.execute(
                        "INSERT INTO bid_hits VALUES(?,?,?,?,?)",
                        ("sandbox", "demo", "def", "wb", extra),
                    )
                    db.execute(
                        "INSERT INTO bid_versions VALUES(?,?,?)",
                        ("sandbox", "def", hashlib.sha256(extra.encode()).hexdigest()),
                    )
                page.click("#matches")
                page.wait_for_selector("[data-review]")
                assert page.locator("[data-review]").count() == 2
                page.check("[name=proofOnly]")
                assert page.locator("[data-review]").count() == 1
                assert "Example record" in page.locator("#matchList").inner_text()
                page.uncheck("[name=proofOnly]")
                assert page.evaluate("document.body.scrollWidth <= innerWidth")
                page.click("[data-review]")
                page.click('[data-get="-1"]')
                page.wait_for_selector("#originals summary")
                assert "FHIR" in page.input_value("#scope")
                page.click("#returnSearch")
                page.click("[data-suggest='0']")
                assert page.input_value("#query") == "FHIR"
                assert page.is_checked("[name=daily]")
                page.click("#discover")
                page.click("#manual")
                page.set_input_files(
                    "#upload",
                    dict(
                        name="notice.txt",
                        mimeType="text/plain",
                        buffer=b"Provide a data quality report.",
                    ),
                )
                page.wait_for_selector("#originals summary")
                assert "data quality" in page.input_value("#scope")
                assert page.evaluate("document.body.scrollWidth <= innerWidth")
                print(width, "PASS", flush=True)
                page.close()
            finally:
                gate.terminate()
                api.terminate()
                api.wait()
                gate.wait()
    b.close()
