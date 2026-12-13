# TenderLattice 0.7 | Supplier registration and proposal review

**Operating decision** — allow discovery and drafting while registration is pending. Hold the final external package and submission record until an administrator confirms event-specific authority. An internal preview never constitutes permission to submit. No registration or bid has been filed by this release.

## Onboarding a subscriber

1. Ask the subscriber to name the bidding legal entity, registration owner, authorized submitter, alternate and independent reviewer. If a team bids with different prime contractors, use the exact legal entity for each bid.
2. Save searches in Find tenders, then open Registrations. The administrator sees tasks based on saved searches and active pursuits. These are category reminders. Resolve each issuing agency and portal separately. Selecting a category shows guidance and official links where available.
3. Follow the original buyer notice to the correct registration process. Check deadlines for requests to participate, briefings, site visits, prequalification and questions. Some close much earlier than final submissions. Confirm whether a local partner, license, paid document, invitation or bid security is required. Record the exact clause and evidence owner.
4. A subscriber's authorized representative completes external identity checks, account creation, certifications and terms. Use pending status while approval is outstanding. Never store passwords, one-time codes, access tokens, bank information or raw personal identity documents in the register.
5. A workspace administrator records the exact legal name, primary agency and portal name, vendor or application ID, owner, evidence reference, and date to renew or recheck. Keep underlying evidence in the organization's authorized records system. For agencies with no formal expiry choose a conservative next review date. Mark the record manual only after inspecting current issuer evidence. If superseded, revoke the previous record and link the replacement to affected bids.
6. Add all required registrations for the same bidder to the submission check. A subscriber bidding through multiple institutions needs to verify each required portal and level. Check the correct contact can open the actual event as a respondent. Confirm the current version, file types, sizes, envelopes, required financial forms, time zone and receipt procedure. A public listing alone does not prove account access. Never send a test offer to the buyer.

## Registration research and decision rules

The solicitation and current amendments control. These examples guide initial review. They are not a complete register of national, state or local rules.

| Source | Evidence to inspect | Official guidance |
|---|---|---|
| US federal | For an applicable SAM registration clause, verify active status at the required stages, exact UEI, legal bidder, representations and any restriction on participation. A UEI alone does not show active registration. Record the separate offer portal and role. | [SAM entity registration](https://sam.gov/entity-registration) · [FAR 52.204-7](https://www.acquisition.gov/far/52.204-7) |
| State example, Maryland | Confirm both eMMA vendor steps and the correct organization contact. Use the issuing state's own requirements elsewhere. | [Maryland vendor guide](https://procurement.maryland.gov/wp-content/uploads/sites/12/2022/05/eMMA-Vendor-User-Guide-1.1.pdf) |
| Local example, New York City | For PASSPort RFx responses check an active vendor account and the relevant user role. Full enrollment has a different purpose. | [NYC PASSPort FAQ](https://www.nyc.gov/site/mocs/passport/passport-faqs.page) |
| World Bank project | Locate the implementing agency in the specific notice. Verify borrower rules, eligibility, document access and actual delivery route. | [Project opportunities](https://projects.worldbank.org/en/projects-operations/opportunities) · [Borrower procurement](https://www.worldbank.org/ext/en/what-we-do/project-procurement/for-borrowers) |
| IMF | Follow official participation instructions for PRISM through Coupa. Verify the invitation and event access. | [IMF supplier guide](https://www.imf.org/en/about/procurement/guide-for-suppliers) |
| Gates Foundation | Separate funding calls from purchases. Check the specific RFP or invitation, applicant type, permitted geography, budget and submission system. | [Grant applicant FAQ](https://www.gatesfoundation.org/about/how-we-work/grant-applicant-faq) |
| Asian Development Bank | Check CMS for ADB-administered consulting, all mandatory questions and any executing agency exception. | [ADB EOI instructions](https://www.adb.org/business/how-to/how-to-submit-eoi) |
| African Development Bank | Use the corporate vendor kiosk for internal purchases. For project or consulting work follow the specific procurement route. | [AfDB vendor kiosk](https://www.afdb.org/en/about-us/corporate-procurement/vendor-kiosk) |
| UN and UNDP | Confirm the required registration level with the agency and check the separate tender workspace, including Quantum where specified. | [UNGM registration levels](https://help.ungm.org/hc/en-us/articles/360012883840-The-Level-1-and-or-Level-2-registrations-have-not-been-evaluated-yet-why) · [UNDP procurement](https://www.undp.org/procurement) |
| Nigeria | Check whether the issuing authority requires federal contractor registration, a separate state registration or both. Confirm required statutory documentation against the current tender. | [BPP registration procedure](https://bpp.gov.ng/wp-content/uploads/2019/01/REGISTRATION-PROCEDURE.pdf) |

## Release and renewal controls

- Complete the technical responses, pricing, evaluation and proposal volumes before **Submission checks**. Confirm that the company in the volumes matches the legal bidder. Enter the exact primary authority name from the selected record. Multiple records may be required.
- When a notice explicitly dispenses with registration at this stage, leave registrations unselected and document the authority and precise exception. This is a human decision. A missing account or an unavailable API is not an exception. The software checks for a supplied explanation but cannot adjudicate its legal sufficiency.
- Record the named submitter, event or delivery address, instructions, eligibility evidence, access check, strongest likely evaluator objection and how the team addressed it. In authenticated deployments an author cannot clear, evaluate, review or sign the same pursuit.
- TenderLattice rechecks stored evidence at external sign-off, final ZIP download and recording submission. It blocks missing, pending, revoked, expired and mismatched records. Evidence must cover the later of the local and UTC cutoff dates. Access reviews and SAM API observations older than seven calendar days require refreshing. These timing choices are internal defaults. The portal can change earlier. Recheck immediately before submission.
- A changed proposal or plan requires new clearance. Revocation invalidates linked open releases. A downloaded copy cannot be recalled. The authorized person must submit on the official channel, save the confirmation and record its reference. The platform cannot verify a manually entered receipt or certify acceptance. Record promptly because the current workflow closes at cutoff.
- Registrations displays a 30-day renewal warning. The dashboard does not send external reminders. The administration API exposes registration details to admins. Treat workspace exports as confidential.

## Optional SAM status check

Provide SAM_ENTITY_API_KEY through the application's managed secret environment with authorized Entity Management API read access. This is separate from procurement discovery configuration. Select Query SAM.gov by UEI. The adapter requests only the entity registration section using the [GSA Entity Management API](https://open.gsa.gov/api/entity-api/). It expects one matching UEI, matching legal name, Active status, All Awards code Z2, a current registration expiration date and a negative exclusion flag. It stores the evidence reference and expiry. Restricted records, ambiguous results and service errors do not yield an API match. This is an administrator-initiated check. There is no continuous portal connection. Manual evidence requires independent verification. The API adapter has been exercised against fixtures only.

## How to improve competitive quality

For a US negotiated acquisition, start with the published factors and subfactors in [FAR 15.305](https://www.acquisition.gov/far/15.305). For other competitions follow their stated selection method. Do not invent official weights for pass/fail or unweighted factors.

| Review | Concrete decision | Evidence to retain |
|---|---|---|
| Bid or no bid | Stop if a mandatory condition cannot be met. Consider permissible teaming where a specific capability is missing. | Clause, responsible partner, commitment and deadline |
| Technical | Assign one accountable lead and acceptance test to each major deliverable. | Diagram, work breakdown, named artifacts, measurable test and recovery action |
| Prior success | Tie a comparable delivery to each claimed advantage. Separate proposed targets from past results. | Approved reference, scope, dates, scale, baseline, measured result and source |
| Commercial | Reconcile labor, staffing capacity, local costs, tax assumptions, currency, options and exclusions against the buyer schedule. | Independent cost build, staffing reconciliation and variance explanations |
| Independent evaluation | Score only what the evaluator can locate. Fix outstanding mandatory gaps first, then the highest weighted shortfalls. | Factor, weight, score, page citation, strongest objection and corrective action |
| Final delivery | Rehearse file preparation without transmitting. Target completion one business day early when practical. | Correct envelope names, signatures, addenda, official receipt and timestamp |
| Debrief | Record actual strengths, weaknesses, price feedback and disqualifications after wins and losses. | Buyer comments separated from team hypotheses, owner and due date |

The **Evaluator priorities** panel shows unrated and flagged rows. The review order uses weight multiplied by the gap to an internal five-point rating. This is a triage aid. For example, improving an internal rating on a 40-weight factor from 3 to 4 changes the internal score more than improving a 10-weight factor by one point. Treat minimum thresholds and mandatory conditions separately. The measurable-result check is a keyword heuristic. Inspect the underlying text even if no warning appears. Debriefs use exact normalized buyer names and show up to three prior decisions in workspace order.

**Example for a Medicaid modernization bid.** Instead of promising high-quality data, propose reconciling each file’s accepted, rejected and duplicate records to the incoming control total. Demonstrate the process on a buyer-approved test batch with a known duplicate and invalid code. The data lead will trace exceptions, rerun the corrected file and obtain the agency’s acceptance of the reconciliation report. Include a verified comparable reference only if the bidder can document it. This is a proposed acceptance approach, not a claim of historical performance.

Measure on-time receipts, administrative rejection rate, shortlisting, technical score by factor, evaluated price differences, win rate among decided bids and realized margin. Separate agencies, incumbent status, contract size and selection methods. Use the existing history.py tool for timestamped retrospective analysis. Track no-bids separately so a change in pursuit mix does not masquerade as a better proposal. No improvement in win rate has been demonstrated yet.
