"""Run an isolated, synthetic capture-to-outcome exercise. No external bid or funds."""

import tempfile, os, sys, datetime as dt, uuid
from pathlib import Path


def exercise(directory, volumes=False):
    if any(
        os.getenv(k)
        for k in (
            "DATABASE_URL",
            "OIDC_ISSUER",
            "STRIPE_KEY",
            "OPS_WEBHOOK",
            "SAM_API_KEY",
            "MODEL_URL",
            "MODE",
            "TB_ADDRESSES",
            "KAFKA",
            "REDIS_URL",
            "DAPR_PORT",
        )
    ):
        raise RuntimeError("Run in a clean local environment")
    os.environ["DB"] = str(Path(directory) / "exercise.db")
    import main

    c = main.app.test_client()
    state = c.get("/api").get_json()
    due = (main.today() + dt.timedelta(days=25)).isoformat()
    key = ""

    def act(action, **fields):
        nonlocal state, key
        res = c.post(
            "/api",
            json=dict(rev=state["rev"], action=action, fields=dict(id=key, **fields)),
            headers={"Idempotency-Key": uuid.uuid4().hex},
        )
        if res.status_code != 200:
            raise RuntimeError(str(res.get_json()))
        state = res.get_json()
        if action == "new":
            key = state["history"][0]["ref"]

    act("profile", skills="Medicaid, interoperability, data quality, FHIR")
    act(
        "library",
        name="Synthetic claims pilot",
        skills="data quality, Medicaid",
        proof="Demonstration acceptance record 01",
    )
    act(
        "partner",
        name="Example interoperability partner",
        skills="FHIR",
        proof="Mock teaming register 02",
    )
    lines = [
        (
            "Describe Medicaid data quality reconciliation.",
            "Reconcile file totals, rejects and accepted records against a signed control report for every batch. Route discrepancies to the data steward within one business day.",
            "Data lead",
            "Technical approach",
            "35",
        ),
        (
            "Provide a FHIR interoperability test plan.",
            "Run schema, validation and round-trip tests on each agreed exchange profile. Record failures by severity and retest corrections before release.",
            "Integration lead",
            "Interoperability",
            "40",
        ),
        (
            "Describe knowledge transfer and acceptance.",
            "Deliver two guided sessions and a recorded handover exercise. Ask the agency lead to sign the acceptance checklist after an independent replay.",
            "Delivery lead",
            "Transition",
            "25",
        ),
    ]
    scope = "\n".join(x[0] for x in lines)
    act(
        "new",
        name="Sample Medicaid modernization",
        agency="Demonstration Health Agency",
        source="SYN-101",
        scope=scope,
        due=due,
    )
    act(
        "amend",
        source="SYN-101 A1",
        scope=scope.replace("knowledge transfer", "operational handover"),
        due=due,
    )
    act(
        "qualify",
        eligibility="Eligible",
        basis="Synthetic solicitation eligibility worksheet 1",
    )
    act(
        "plan",
        lead="Capture director",
        cutoff=due + "T15:00-05:00",
        channel="Simulation only",
        reference="Section L.1",
        strategy="Show an auditable trail from source file to signed handover.",
        offer="495000",
        other="35000",
        pursuit="14000",
    )
    for role, hour, rate in [
        ("Data lead", "960", "155"),
        ("Integration lead", "840", "175"),
        ("Delivery lead", "480", "145"),
    ]:
        act("rate", role=role, hours=hour, rate=rate)
    for i, (_, response, owner, factor, weight) in enumerate(lines, 1):
        act(
            "evidence",
            number=str(i),
            owner=owner,
            proof=f"Synthetic exercise appendix {i}",
            response=response,
        )
        act(
            "review",
            number=str(i),
            verdict="Accept",
            feedback="Mapped to the demonstration instruction",
        )
        act(
            "evaluate",
            number=str(i),
            factor=factor,
            weight=weight,
            quality="4",
            rationale="Names a deliverable and review procedure",
        )

    def authorize():
        act(
            "clearance",
            kind="other",
            company="Example Health Systems • Synthetic exercise",
            exception="Simulated instructions L.2 waive vendor enrollment",
            primary="Demo",
            submitter="Demo lead",
            route="Simulation only",
            reference="L.2 A1",
            access="Mock submission walkthrough",
            eligibility="Synthetic eligibility record",
            challenge="Reproducibility of totals",
            resolution="Reviewed controls in R1",
            confirmed="yes",
        )

    if volumes:
        act(
            "publication",
            company="Example Health Systems • Synthetic exercise",
            contact="Proposal director, Example Health Systems (illustrative bidder)",
            summary="The agency needs to explain how each reported encounter contributes to the totals used for oversight. We propose a reconciliation service that traces an encounter from receipt through validation to disposition. An agency reviewer can reproduce each batch total and see the reason for every exception before accepting a file.",
            management="The program director will hold a weekly decision meeting with the agency product owner. The data lead will own control totals and exception resolution. The integration lead will maintain exchange profiles, test cases and release records. During transition, the delivery lead will pair each operator with an agency counterpart and record which duties have passed independent verification. A missed reconciliation will pause release of the affected batch until the agency resolves the discrepancy.",
            terms="Illustrative fixed price in USD for the work described in this exercise. The schedule includes labor, verification and handover. The proposed offer remains valid for 60 days from the submission deadline. We propose payment of 20% on approval of the baseline, 50% on successful exchange testing and 30% on signed handover. Buyer and bidder must agree any change to scope and acceptance criteria before additional work begins.",
            acceptance="At kickoff, the agency and data lead will select representative files and agree expected counts. In a controlled test, the integration lead will introduce a duplicate, an invalid code and a missing identifier. The test passes when every input has one disposition, the exception log identifies the reason for each rejection and replay produces identical totals. The agency will receive the signed test record, versioned rules and a guide for repeating the exercise.",
            instructions="Simulation. Three volumes, crosswalk and workbook. No real buyer, forms or certifications.",
            architecture="Encounter files\nFHIR mapping\nControl totals\nAgency review",
            volumes="Technical,Technical,Business",
            confirmed="yes",
        )
        authorize()
        act(
            "sign",
            review="Checked simulated requirements and external documents",
            release="yes",
        )
        with c.get("/volumes/" + key + "?rev=" + str(state["rev"])) as res:
            if res.status_code != 200:
                raise RuntimeError("Release blocked")
            return res.get_data()
    authorize()
    act("sign", review="Synthetic review completed against amendment A1")
    r = next(x for x in state["rows"] if x["id"] == key)
    with c.get("/packet/" + key + "?digest=" + r["digest"]) as result:
        if result.status_code != 200:
            raise RuntimeError("Package not released")
        data = result.get_data()
    act("decision", choice="Submitted", reason="Simulation receipt 01")
    act(
        "outcome",
        result="Lost",
        lessons="Illustrative debrief. Add a cost sensitivity table for the next evaluation.",
    )
    assert state["portfolio"]["agencies"]["Demonstration Health Agency"]["Lost"] == 1
    print("PASS • Synthetic bid, amendment, review, package, receipt and debrief")
    return data


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        result = exercise(tmp, "--volumes" in sys.argv)
        if len(sys.argv) > 1:
            with open(sys.argv[1], "xb") as f:
                f.write(result)
