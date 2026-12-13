# TenderLattice • Growth desk

Version 0.10.0 is a pilot release. The display name defaults to TenderLattice. Set PLATFORM_NAME to change it. The repository, chart name, OAuth client, Kafka topics, ledger identifiers and database keys retain the govwiniq identifier for upgrade compatibility. A working name still requires commercial clearance.

## First use

Open **Growth desk** from the main navigation. Select a pursuit before reviewing its strategy. The workspace is available to operators and administrators with an active subscription, or in the local sandbox. Use synthetic data in the sandbox.

1. In **Knowledge**, import the synthetic [evidence CSV](knowledge-example.csv) or extract a passage from a searchable PDF, DOCX or text file. The extraction preview accepts up to 2 MB. The browser compares the selected excerpt with extracted text and adds a file digest to the source. The server does not retain that original in this workflow. Keep approved originals independently. CSV entries are subscriber declarations. Reviewers should verify each passage against its source.
2. In **Forecasts**, import [sample signals](signals-example.csv), adjusting dates to the next 36 months. Choose **Africa search** or **Track early signals** to prepare publisher selections. Review public keywords and save a search to start discovery.
3. Open **Recommended** to select an opportunity and retrieve documents. Verify the solicitation, amendments and deadline before creating a pursuit. In **Knowledge**, review which projects, people, certificates, vehicles and partners share tags with each requirement.
4. In **Director**, check the next action for each pursuit. The first successful scheduler cycle of each UTC day stores a snapshot including up to five current matches, ten forecasts and three recurring loss themes. The next day's snapshot replaces it. Download the brief to preserve a copy. Live tasks update on reopening the desk.
5. In **War room**, assign owners and review dates. Use the evaluator panel for two separate model reviews where enabled. The six checks cover capture, response coverage, independent evaluation, pricing, compliance and release. Changes to the solicitation version reset the assignment and practice view. Revisit assignments if the plan changes. They are planning aids and do not authorize a submission.
6. In **Pricing**, configure the plan, labor and rival assumptions through **Edit price assumptions**. Use the simulator to test uncertainty. Revisit the price-to-win page to adopt an offer explicitly and repeat the required review.
7. In **Rehearsal**, select a row and evaluator perspective. Use the 90-second clock and enter a transcript. Local English read-aloud and dictation depend on browser and device support. Dictation requires local recognition support and microphone permission. Practice feedback measures vocabulary overlap and numeric specificity. A reviewer must assess factual accuracy and persuasiveness. The latest 30 feedback records include actor IDs, timestamps and missing terms. The application does not persist answers or audio.
8. In **Partners**, an administrator can explicitly publish company, market, skills and contact information to other subscribed workspaces for 90 days. Replacing a listing renews the period. Withdrawal removes it from future queries. Never include confidential contacts. The directory shows up to 100 self-reported cards ranked by shared scope terms. Perform independent checks before forming a team.
9. Record actual decisions and debriefs through the pursuit workflow, or use **Win strategy → Historical bids**. **Lessons** displays buyer results, confidence intervals and overlapping loss themes detected by keywords. Prior buyer-specific themes inform Blue team checks. Use a negative and positive sample when reviewing keyword quality.

## Data and model limits

| Capability | Operation and boundaries |
|---|---|
| Corporate evidence | Skill links are phrase and alias matches. CSV imports accept 1–250 records per file. Only projects become past performance. Person, certificate and vehicle records stay separate. Direct SharePoint, Drive, CRM and HR synchronization remains open. |
| Forecasts | Subscriber plans and award ends from tracked awards feed a rolling 1,096-day view. Award dates are timing proxies. Scheduled discovery supports indexed forecasts, industry days, multilateral plans and selected African portals using BRAVE_SEARCH_KEY. Search hits go to the finder for review. No exhaustive coverage, automatic translation or guaranteed future publication date. |
| Director | Temporal, cron or the local loop refreshes the brief through main.sweep. Conditional jobs use the existing background queue and optional model endpoint with a rules fallback. No autonomous external outreach, signatures or bids. |
| Estimate | Same normalized buyer and same pre-submission rating band below 80 or at least 80. Requires eligibility and complete ratings. Use consistent historical scores, include losses and avoid reimporting local decisions. The newest 30 submissions form a validation group. At least 70 earlier awards must have been known before the first validation submission. The training rate must fall within 5–95%, both outcomes must appear in validation and the rate gap must be at most 10 percentage points. The displayed estimate combines the entire cohort. The Brier score evaluates the earlier training rate on the holdout. This is a cohort baseline, not an independently calibrated individual forecast. It does not infer the effect of changing an offer. |
| Simulation | Each feasible candidate uses the same 2,000 seeded draws. The rival price follows a symmetric triangular distribution with selectable range of 0–80% around the supplied price. Costs vary uniformly between base and stressed cost. A two-offer inverse-price rule treats ties as losses. Mean net subtracts pursuit cost in every draw. Simulated lead share is not the historical win estimate. |
| Partner directory | Only the four approved listing fields and expiration cross organization boundaries. A verified marketplace, automated diligence, joint workspaces and contract execution remain open. |
| Rehearsal and learning | Prompts and feedback use rules. No live human-like voice panel, automated factual grading, model retraining or cross-subscriber benchmarking. |

## Monthly subscriptions

All tiers share the core workflows. These daily organization quotas apply to proposal assistant requests and paired evaluator jobs, with each provider request counted separately. They are engineering defaults pending operating-cost review. Background administrative jobs use their own worker limits.

| Plan | USD per month | Requests per UTC day | Stripe price ID variable |
|---|---:|---:|---|
| Starter | $199 | 5 | PRICE_STARTER |
| Professional | $599 | 40 | PRICE_PROFESSIONAL |
| Business | $1,499 | 100 | PRICE_BUSINESS |
| Enterprise | $4,999 | 200 | PRICE_ENTERPRISE |
| Enterprise Plus | $9,999 | 500 | PRICE_ENTERPRISEPLUS |

Enterprise Plus uses the base monthly price. Higher custom quotes are handled separately. Do not issue a custom amount through these exact-price webhooks.

Before upgrading, back up the database and save the existing Stripe price IDs. For active or pending pre-0.10 Professional and Enterprise orders, set PRICE_LEGACY_PROFESSIONAL and PRICE_LEGACY_ENTERPRISE to their old $499 and $1,999 IDs. Configure five distinct monthly USD prices for new orders. Deployment checks require distinct legacy settings when applicable. New order references begin with v2_. Existing subscriptions are never repriced by this release.

Configure the hosted portal for the supported operations. Disable self-service plan switching and proration until invoice reconciliation supports them. The webhook requires a single exact-price USD line. Discounts, additional tax lines, custom amounts, refunds and disputes require separate handling. Verify each plan in Stripe test mode, including cancellations, retries and legacy renewals. Follow [commissioning](COMMISSIONING.md) before any live deployment.

## Interfaces and checks

- GET /growth?subject=ID&spread=15 returns the selected workspace and scenario results. Omit the subject for portfolio views.
- POST /growth accepts publish, withdraw, assign and practice. Pass the current workspace rev. Assign and practice also require the room version. Administrators manage listings and assignments. Operators can practice.
- POST /api accepts administrator-only knowledge and signals actions using the normal revision and idempotency headers. Fields include csv and consent set to yes. The project import feeds existing matching and proposal evidence workflows.
- POST /market with extract and explicit consent returns document text and SHA-256 to administrators. The approval interface saves only the chosen record.
- The application adds team_directory and growth_log on startup. Growth records reuse bid_analysis for versioned private state. Configure backup, retention and deletion procedures before handling customer data.
- Run python -m unittest -q, python browser_check.py, python advisor_check.py and python chart_check.py in the development environment. Use deploy/stack-check.sh on an isolated test host. Browser fixtures rely on locally built gateway and engine binaries. See [deployment](PRODUCTION.md).
