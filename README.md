# GovWinIQ

**Version 0.2.0 • staging candidate**

## Subscriber pilot

Use illustrated monthly USD prices of $199 Starter, $499 Professional and $1,999 Enterprise. Offer a test workspace through Keycloak with a tenant mapped to the subscriber. Daily watch accepts one SAM.gov title query per tenant or off. It reads up to 50 notices from the last 14 days per run with SAM_API_KEY. USAspending reads one page of up to 25 award hits and adds watch records. An award end date does not establish the option or recompete date. Check original notices, eligibility and amendments manually. Do not enter proprietary material as public API search terms.

For offline extraction install PyMuPDF and Tesseract with English language data in an isolated environment. Run python extract.py solicitation.pdf > candidates.txt. Review each candidate against the original before pasting into New version. OCR is heuristic. Verify third-party licensing before distributing the optional extractor with a hosted commercial offering.

The reviewer must be different from response authors. No government submission or award is automated. Readiness measures accepted evidence and capability overlap. Test disqualification rate, author time and adjudicated win rate among comparable opportunities before claiming any improvement. References are https://open.gsa.gov/api/get-opportunities-public-api/ and https://api.usaspending.gov/docs/intro-tutorial .

Start with [the release and verification guide](docs/OPERATIONS.md). The desktop walkthrough uses synthetic records, a local database and simulated permissions. The deployed configuration requires a separate identity realm, service credentials, payment environment and Kubernetes target. The source and Git bundle contain no configured remote.



A capture and proposal workspace for one subscriber organization per tenant. The working name needs trademark review before marketing.

## Walkthrough

1. Set capabilities and add verified past performance and potential teaming partners. Track incumbent and option end dates in the profile directory. These are reminders based on operator entries, not predictions of a new procurement.
2. Add a pursuit with one requirement per line. To retrieve a page of up to 50 recent notices, set SAM_API_KEY on the backend and search a title. Imported notices need a full version pasted via New version before review. Check the source notice, attachments, cutoff time, timezone, Q&A and every amendment. Dates here have day precision only.
3. Document eligibility, then map Sections L and M or their equivalents to individually numbered rows. Include mandatory forms and delivery instructions. Each row needs an owner, proposed response, reference and review. New versions reset row approvals and eligibility. Review retained labor assumptions separately.
4. The local TF-IDF coach retrieves relevant project and partner text and flags missing terms and unquantified claims. Verify every suggested source. The readiness indicator awards up to 80 points for accepted rows and 20 for matching the subscriber’s comma-separated capabilities. A blocked bid can have a high score. It cannot pass final review without eligibility, pricing and all accepted rows.
5. Enter loaded rates and hours. The labor subtotal excludes nonlabor items and does not establish price competitiveness. Have a reviewer check the actual price volume and amendments. Export the worksheet and record a separate external submission receipt or no-bid decision. Record win or loss and feedback after award.

## Measure improvement

Compare subscribers’ last 12 months of eligible, adjudicated submissions with a matched pilot cohort by agency, incumbent status, set-aside and value band. Track no-bids separately. Measure disqualifications, missing mandatory items, review churn, time spent and contribution per pursuit. The displayed win rate uses only Won and Lost. Review sample sizes and selection effects before attributing changes to the tool. No guarantee or trained prediction is made.

Try five design partners at $499 per month before expanding. At that price 2,005 subscribers exceed $1 million per month. Pricing and retention are hypotheses. Production onboarding, comprehensive feeds and automated submission are outside this build. Reference https://open.gsa.gov/api/get-opportunities-public-api/ and https://www.acquisition.gov/far/15.305
## Quick start

Use a clean Python 3.12 environment and synthetic data. From this folder on macOS or Linux run the following commands.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python main.py
```

Open http://127.0.0.1:8112 in a browser. The first visit seeds examples. Data persists in local.db. Refresh to see scheduled updates or changes from another operator. The default demo has no live payment, messaging or submission actions. The Export button downloads the current view including activity, which may contain sensitive entries. Keep it private.

For all three languages install Go 1.24+, Rust 1.85+ and Make. In the activated environment run make build test then sh start.sh after stopping the Python demo. Go handles ingress, Python owns business logic and persistence, and Rust runs a calculation with a Python fallback in quick start. Browser screens use plain HTML, CSS and JavaScript. See docs/OPERATIONS.md for production gaps, lakehouse examples, infrastructure options and configuration.

## HTTP contract

GET /api returns rows, actions, metrics, recent history and the current revision. POST /api requires JSON with action, fields (string values including the selected record id) and rev. Set a fresh Idempotency-Key per operation and reuse it only for retries. The last 500 keys are remembered per workspace. On conflict, reload and reconcile. The forms in web/config.js enumerate accepted field names. The database retains the event index separately from the last 100 displayed events. Logged actions are not a complete audit of field changes.


## Browser verification

After make build, stop the running demo, install Playwright with python -m pip install playwright and run python -m playwright install chromium. Run python browser_check.py from the project root in a clean demo environment with no database or identity variables set. This uses a temporary SQLite database. CHROME_BIN optionally selects an installed Chromium executable.
