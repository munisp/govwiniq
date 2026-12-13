# TenderLattice 0.6.0 | Global procurement and proposal preparation

## Subscriber workflow

1. Open **Find tenders**. Name a watch, choose publishers and enter public keywords. Example searches include health with Africa focus, Medicaid with a Maryland location, and interoperability with a federal NAICS prefix. Use separate watches when filters differ across publishers. The operator and admin roles share up to 12 saved searches per organization.
2. Select **Save and search**. The search starts in the background. The browser polls for completion. **Run daily** schedules another check after 24 hours through the existing sweep. The database holds a ten-minute lease during retrieval. A failed provider check can leave earlier results visible. Inspect publisher status and open the official procurement record before acting.
3. Choose **Get documents** to retrieve a notice. Select each relevant attachment, including pricing instructions, evaluation criteria and amendments. When a publisher requires sign-in, use its own authorized download workflow and **Import solicitation**. A search listing or an expression of interest may cover only a preliminary selection stage.
4. Open the original documents and compare each page with the editable matrix. Add missing clauses, remove navigation and false matches, join wrapped paragraphs, and enter section references. Confirm buyer, currency, deadline and latest version. Save the pursuit. A linked watch that later returns changed content for the same ID will block sign-off and the external download. Reopen **Get documents**, collect the complete set and select **Replace version**. This resets the plan, prices, eligibility and approvals. Changes outside the search window, withdrawn listings, new IDs, and replacement attachments at unchanged links may escape detection.
5. Add verified references through **Past work**. Select **Draft by specialty** when an approved inference provider is connected. Review each proposed role, requirement and source before consenting. Select only evidence permitted for that provider. The worker requests a separate draft for each selected row, checks quotations and numeric references, then returns results for review. Keep the page open. Check the cited evidence and select the outputs to add. Existing responses remain intact. Drafts enter the matrix unapproved. A workspace revision change may invalidate outstanding work.
6. Complete **Eligibility**, set the capture plan and add labor categories, hours and loaded rates. Once labor exists, reopen the plan to calculate a proposed offer at a target contribution margin. Delivery cost equals labor plus other delivery costs. The suggested offer divides delivery cost by one minus the target margin and rounds up to the next cent. Pursuit expense remains separate. Confirm all commercial assumptions with the authorized pricing lead.
7. Edit responses, review each requirement and rate it against the evaluation criteria. Rework low ratings. Use **Build proposal** to edit the executive summary, technical flow, handover, staffing, terms, external contact, volume assignments and internal checklist. Attach only buyer-facing PDFs. Cost shares allocate the approved offer to named labor categories and other expenses, with cumulative rounding so the schedule reconciles to the cent. A buyer-specific workbook, unit price table or tax breakdown requires separate preparation when mandated.
8. Download **Review volumes** and compare every file with the instructions. The preview contains draft Word headers. Check the required language, page limits, diagrams, prohibited price disclosures, attachment names, certifications, amendment acknowledgments, currency, taxes, validity, authorized signatures, eligibility and exact portal cutoff. The reviewer can open the proposal builder to read the internal checklist. Saving it makes the reviewer an author. In an authenticated workspace an author cannot perform the independent review or sign-off.
9. In **Final review** select external release only after all checks are complete. **Download submission ZIP** becomes available for the approved revision until cutoff. If the portal requires separate envelopes, extract and upload only the specified documents. Never send the internal review ZIP. Record the external receipt using **Record decision**. TenderLattice does not submit, sign on behalf of a bidder, or guarantee compliance.

## Publisher coverage

| Source | Access and limits |
|---|---|
| World Bank | Project notices via the public procnotices search endpoint. Two pages of 30 before local filtering. Normalized notice text and eligible World Bank links. Some borrower documents require separate retrieval. |
| US federal | SAM_API_KEY activates the existing 14-day SAM.gov title query. Up to three pages of 50. Review available resource links. Restricted resources may require a portal session. |
| Nigeria | NG_OCDS_URL and NG_OCDS_TENANT enable the approved single-tenant release package. The search view captures structured metadata. Obtain the actual solicitation separately. |
| US states, cities and counties | BRAVE_SEARCH_KEY enables domain-scoped index queries for state domains, city and county domains, broader .gov results and procurement networks. Coverage varies by publisher. Check the jurisdiction on each lead. |
| Multilateral and development | Indexed leads from IMF, Gates Foundation and Grand Challenges, Asian Development Bank, African Development Bank, UN procurement, health agencies, African Union, regional institutions and donor organizations. Gates results are labeled funding leads. Classify grants and contracts separately before pursuing. |

Public keywords, place and buyer filters can be sent to the configured search service. Use a plan that permits the intended storage and use. One indexed watch can issue multiple requests per source. Approve a provider spending limit before enabling recurring searches. Indexed queries request 20 results per domain group. Local matching keeps up to 50 results per source per run. Repeated IDs collapse within a source and watch. No single index covers every jurisdiction. The Africa filter uses place names or text heuristics and can miss alternate spellings and languages. Deadline ranges exclude undated listings. Matching requires every keyword, ignores case and rejects any excluded phrase. NAICS and set-aside filters need structured metadata.

## Configuration and operation

Use Python 3.12 with requirements.txt and optional.txt installed. In a clean sandbox run DB=training.db python main.py. Open http://127.0.0.1:8112 in a local browser. Do not put real bids or credentials in a demo. For deployment follow PRODUCTION.md, ASSISTANT.md and COMMISSIONING.md. The production hold remains in place.

Inject search credentials into the API and scheduler runtime secret. Extend indexed domains through BID_STATE_DOMAINS, BID_LOCAL_DOMAINS and BID_INTL_DOMAINS with space-separated host names. Keep inference keys in the advisor worker. Qwen4 and Ergo use the existing allowlists and daily usage limits. Specialist roles are prompt guidance selected by requirement text. They include health interoperability, data engineering, cloud architecture, finance systems, energy, local delivery, program management, contracts, commercial and general solution design. They are not independently credentialed experts. Source matching cannot prove every assertion or establish buyer acceptance.

The first application startup creates bid_watches, bid_hits, bid_versions and bid_docs alongside existing tables. Back up the database before deployment. The document store contains original uploads, downloaded files or normalized notice text. Deleting a watch removes its search results but preserves source documents and version references. Establish tenant-specific storage limits, retention, deletion, independent file handling review and backup procedures before live use. Search runs use the API worker pool and the existing scheduled sweep for recovery. Monitor runtime against the Temporal activity timeout at production scale.

Supported inputs include searchable PDFs up to 250 pages, DOCX and UTF-8 text. Online downloads are capped at 12 MB. Browser uploads are limited to 2 MB each. The reader limits extracted text to 350,000 characters. A pursuit accepts up to 20 linked sources and 1,500 requirement lines within 180,000 characters. PDF page tags are available for extracted candidate requirements. Word tables and paragraphs may be extracted out of document order. The importer does not interpret scanned images, complex forms or native spreadsheets. Use a verified searchable copy. External annexes accept up to 12 PDFs with distinct plain filenames. Signed PDFs are preserved byte-for-byte.

## Verification

Run the following in an isolated environment. The browser exercises require the built Go gateway, Chromium and Playwright. The sample ZIP illustrates a fictional Medicaid data quality response. The synthetic sign-off is confined to the pilot.

```sh
python -m unittest -q
python pilot.py
python pilot.py sample-volumes.zip --volumes
python browser_check.py
python advisor_check.py
python chart_check.py
```

The live World Bank browser exercise searched health with Africa focus, returned seven matching notices in this run and converted a Nigerian result to a local pursuit. This was a point-in-time check. No proposal went to a buyer. Other index integrations and model routes require live acceptance. The current submission format is three English Word volumes, two technical diagrams and one governance diagram embedded in Word, an Excel offer schedule, a CSV crosswalk and optional PDF annexes. The application supports USD and NGN. It cannot decide that a generic package satisfies a specific procurement.
