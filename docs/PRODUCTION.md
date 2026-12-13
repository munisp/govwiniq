# TenderLattice 0.5.0 | Capture workflow and deployment

**Release decision — synthetic staging only.** The project runs independently with its own Git history, application, workers, credentials, data and deployment chart. Use the working name internally pending brand clearance. This release implements a US contracting workflow. Manual pursuits and OCDS imports support the 16 currencies in RELEASE12.md. See ASSISTANT.md for the model worker and new features. No live Nigerian feed, exchange rate conversion or automatic government submission is enabled.

See [Commissioning](COMMISSIONING.md) for the scheduled Nigerian package importer, offline history study, model benchmarks and operational checks.

## Run the software

Extract the archive. Work inside govwiniq or clone govwiniq.bundle into a fresh directory to preserve history. Use Python 3.12. Go 1.24 and Rust 1.85 build the gateway and scoring executable. The local browser demo can use the Python fallback if the binaries are absent.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt -r optional.txt
make build
python -m unittest -q
python pilot.py sample.zip
DB=training.db python main.py
```

Open [the local workspace](http://127.0.0.1:8112). The local demo uses a single operator and synthetic data. Use a fresh directory and clean environment with no deployment variables. The pilot writes to a new filename only and simulates a complete pursuit through an illustrative loss. Never submit or forward the internal ZIP. It includes review notes, pricing, margin and references.

## Subscriber workflow

1. **Set up the organization.** Use Capabilities, Past work and Teaming to maintain relevant keywords, supported outcomes and partner references. The local retrieval engine suggests matching evidence. Verify every claim against its source. Add award IDs or search USAspending for up to 25 candidate incumbents. Confirm option dates directly.
2. **Discover opportunities.** Daily watch replaces the workspace list with up to five title queries, one per line. Enter off to stop. Each query searches the previous 14 days, up to three pages of 50. The scheduler records results, retries failed requests and stops after four failed attempts per day. See Portfolio for run status and returned counts, including duplicates. SAM.gov requires SAM_API_KEY. Use only public keywords.
3. **Confirm the solicitation.** A manually entered pursuit needs one requirement per line. Imported notices remain pending until New version records the actual requirements. Changes to monitored metadata on the same notice reopen review. The system cannot see every changed attachment or associate every new notice ID. Check the authoritative solicitation, questions, notices, forms and amendments before acting. Use the offline extract.py helper with optional PyMuPDF and Tesseract for candidate PDF lines. Preserve page references and verify omissions.
4. **Decide whether to pursue.** Verify set-asides, eligibility and contract vehicles. Enter the local due date and exact offset, such as 2030-05-04T16:00-04:00. Record the buyer, capture lead, delivery channel, source section, differentiator, estimated bid cost, offer price and nonlabor delivery cost. Add loaded labor. A no-bid disposition requires a reason.
5. **Review the response.** Assign evidence and a response to every instruction. In an authenticated workspace, response authors cannot review, rate or sign the same version. Administrators record independent review and a 1–5 rating with a weight of 1–100 and rationale. New versions invalidate eligibility, pricing, author assignments, responses and approvals. The prior version is retained. Comparison identifies added and removed lines. Reordering alone does not count as a change.
6. **Release the internal packet.** Confirm every response and eliminate ratings below three. A positive contribution, valid plan, future cutoff and final review are required. A content digest binds the review to the current version. The download contains a Word draft plus internal compliance CSV, pricing CSV, review JSON and checksums. The Word draft still needs buyer-specific formatting, pricing forms, supporting attachments and an authorized signatory. Check it for content that belongs only in the internal record.
7. **Record results.** Submit externally through the authorized channel and record the receipt before the configured cutoff. Record a win or loss after the award and enter debrief lessons. Portfolio groups outcomes by buyer. Late receipt entry requires a separate controlled exception process outside this build.

## Interpreting the numbers

- Readiness assigns up to 80 points to accepted requirements and 20 to capability keyword overlap. A high score can coexist with a blocked bid.
- Response quality equals 20 times the weighted mean of the internal ratings entered so far. The denominator includes rated items only. The interface displays coverage separately. Use buyer criteria when available and document any internal assumptions.
- Estimated contribution equals the offer less loaded labor and nonlabor delivery costs. Break-even win rate equals bid preparation cost divided by contribution. A ratio above 100% means even a guaranteed win would not cover those estimated costs. Revisit pricing and all indirect costs.
- The portfolio total sums priced open pursuits. It excludes submitted and closed opportunities. Win rate counts wins divided by wins plus losses. Track compliance defects and adjudicated results against comparable historical cohorts before making commercial claims. None of the scores predicts an award.

## Runtime connections

| Component | Implemented behavior | Evidence and limits |
|---|---|---|
| Go, Python and Rust | HTTP edge, Flask business service, Rust scoring with Python fallback | Compiled Go and Rust. Desktop and mobile-width browser workflows passed through the Go gateway and Gunicorn. |
| PostgreSQL | Workspace revisions, audit events, recurring searches, agent jobs, contracts, journals and delivery leases | Disposable database and SQLite exercised. No load or recovery certification. |
| Temporal | One durable operations workflow with a five-minute pause between sweeps, activity timeouts and continuation every 100 cycles | Tested on a development server. No per-bid workflow guarantee. Cron is an alternative. |
| Kafka and Dapr | Direct idempotent producer or Dapr HTTP publish through component bus. The staging chart injects the sidecar only on outbox pods. DAPR_PORT suppresses direct publishing. | Both routes used the same local Kafka topic and hashed workspace key. Local plaintext tests do not validate cluster credentials. |
| Kafka consumer | Verifies event against SQL before recording the projection. Commits offset after SQL. Counts by workspace and action. Replayed IDs are ignored. Invalid records leave partition and offset for investigation. | Actual consumer read the local topic. Replay and mismatch cases tested. |
| Redis | Latest event revision per workspace with an atomic monotonic update and one-hour expiry. Admin view and readiness check read it. | Local server verified. SQL stays authoritative. |
| Stripe and TigerBeetle | Signed, price-checked USD invoices produce one journal entry per invoice. Optional deterministic TigerBeetle account and transfer replication with readback. | Signed fixtures and simulated SDK responses passed. Host denied io_uring so server check remains open. No real funds. |
| APISIX and Keycloak | Ingress or v2 route, TLS configuration, request IDs, OIDC browser login, workspace roles and token checks | Ten chart combinations and local Keycloak token validation passed. Production controllers and gateway remain open. |
| Analytics | PostgreSQL to Delta Lake, daily DataFusion totals to Parquet, separate sample geospatial job | Synthetic snapshot rerun successfully. Local Flink and Spark/Sedona passed. Distributed jobs and Ray remain open. |
| AI and communications | Rules-based assignments and optional inference checklist with review queue. Optional signed operations webhook. | Model contract and webhook fixtures only in this release. No autonomous bid, outbound sales or partner commitment. |
| Additional services | OpenSearch document PUT, optional Fluvio CLI and local Mojaloop preview | Local OpenSearch and Fluvio passed. No production validation or settlement. OpenAppSec, Wazuh, OpenCTI and Kubecost require separate infrastructure and acceptance. |

## Deployment and acceptance

Use an isolated environment for synthetic subscribers. Provision PostgreSQL, Kafka topic govwiniq, Redis, Temporal namespace, Dapr and APISIX controllers, Keycloak and a Stripe test account separately. The chart creates application resources. It does not install those providers.

1. Map the Keycloak audience govwiniq and tenant claim. Assign reader, operator or admin. Add billing to a base role for subscription administration. Requeuing failed integration work requires both admin and operations_reviewer. Register the HTTPS callback at /callback.
2. Populate govwiniq-runtime using deploy/settings.example through a secret manager. Use a dedicated database, encrypted transport, HTTPS origin and strong cookie key. Configure test subscription prices at USD 199, 599, 1,499, 4,999 and 9,999 per month for Starter, Professional, Business, Enterprise and Enterprise Plus respectively. These are proposed prices. They share the core workflow and have different daily proposal assistant quotas. Configure the Stripe webhook at /events/stripe. Verify cancellations and exceptions against the processor.
3. For deploy/staging.yaml provision govwiniq-tls and govwiniq-kafka with brokers, username and password. The Dapr component uses TLS and SCRAM SHA-512. Configure KAFKA and KAFKA_OPTIONS separately for the direct consumer on the same topic, using SSL or SASL_SSL. Set REDIS_URL to a rediss endpoint, TEMPORAL_TLS to 1 and configure the Temporal endpoint. Confirm the APISIX controller namespace matches the NetworkPolicy. Verify Dapr identity injection and certificate trust in the cluster.
4. For optional TigerBeetle use a dedicated ledger, positive cluster ID and TB_ADDRESSES. TB_CREATE_ACCOUNTS and TB_BACKFILL default to no. Review account mapping and history before opting in. The backfill covers existing journal rows. Migrate historical pre-0.3 receipts separately. Run python integrations.py reconcile with AUTOMATION_TENANT to verify locally recorded transfers. This is a subscription receipt mirror only. Refunds, credits, taxes, processor fees and bank reconciliation require separate work.
5. Build and sign a registry image. Export CONTEXT, HOST, IMAGE pinned by digest and VALUES=deploy/staging.yaml. Run deploy/release.sh validate against the intended context. Review the server dry run, then run deploy/release.sh deploy in staging. Use only one scheduler. Drain destinations before switching publishers.
6. Run python preflight.py and python readiness.py --runtime with the actual application environment, including chart-injected variables and AUTOMATION_TENANT. Create synthetic activity first. The full profile expects fresh worker heartbeats, successful deliveries, no backlog and matching latest revisions in PostgreSQL, Redis and the Kafka projection. A stale or expired cache can block the check. Exit 2 indicates a blocker. A pass applies only to this staging check. The /ready route checks database connectivity.

## Operations and testing

Open Integrations as an administrator. Each target retries independently. Sending uses a 75-second lease. After eight failed sends the row enters review. Resolve the remote problem and confirm delivery history before requeuing with a ticket. A backlog blocks later revisions for that target and workspace. No payment instruction is retried by this interface. The stream contains event ID, time, action, revision and workspace hash. Treat metadata as sensitive.

For reproducible Linux integration tests run deploy/stack-check.sh as a non-root user on a clean disposable machine. Install the Python dependencies and place PostgreSQL initdb and postgres, Temporal CLI 1.10.2, Redis 7.4.2 server, Java 21 and daprd 1.16.5 on PATH. Set KAFKA_HOME to an extracted Kafka 3.9.1 distribution. The test launches temporary local services and verifies direct and Dapr publication, real consumption, SQL and cache state, Temporal execution and repeat analytics export. Run deploy/ledger-check.sh separately with TigerBeetle 0.18.1 on a supported disposable host. Run python browser_check.py after make build and installing Playwright with Chromium.

For real use, require live source acceptance, approved data handling for proprietary proposals, role separation tests, revenue reconciliation, backups and restore drills, secret rotation, monitoring, capacity testing and incident ownership. Verify employer and customer restrictions on model use before setting MODEL_URL. Keep sensitive, controlled or classified material out of the pilot. Run a supervised subscriber cohort before expansion.

References for source owners include the [SAM.gov opportunities API](https://open.gsa.gov/api/get-opportunities-public-api/) and [USAspending API](https://api.usaspending.gov/docs/intro-tutorial).
