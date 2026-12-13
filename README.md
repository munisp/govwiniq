# TenderLattice

**Version 0.12.0 • production candidate, launch blocked**

See the [0.12 production release guide](docs/RELEASE12.md) for international procurement, partner checks, calibration and launch gates.

Start with [CRM, cases and integrations](docs/CRM.md) for version 0.11 and the [contact import example](docs/contacts-example.csv).

Start with the [TenderLattice growth desk and subscription guide](docs/GROWTH.md) for version 0.10.

See [Capability recommendations](docs/MATCHES.md) for profile-based opportunity discovery.

See [Win strategy, historical comparisons and pricing](docs/STRATEGY.md) for the 0.8 workflow.

See [Registration, submission checks and proposal review](docs/REGISTRATION.md) for the 0.7 release.

Start with [Global search and proposal volumes](docs/GLOBAL.md) for the 0.6 workflow.

See [Commissioning and measured results](docs/COMMISSIONING.md) for the live acceptance procedure and outstanding dependencies.

Read [Qwen4, Amazon Ergo and tender imports](docs/ASSISTANT.md) for the 0.4 release.

Start with [Capture workflow and deployment](docs/PRODUCTION.md). This guide supersedes the 0.2 release instructions. The working name needs clearance before commercialization.

With Python 3.12 in an isolated environment install the dependencies and run the synthetic capture exercise.

```sh
python -m pip install -r requirements.txt -r optional.txt
python pilot.py example.zip
DB=training.db python main.py
```

Open [the TenderLattice workspace](http://127.0.0.1:8112). The separate packet contains confidential working papers and a draft. Review all content before external use. For the Go and Rust build run make build. For verification run python -m unittest -q and follow the integration instructions in the guide.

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
