# TenderLattice 0.5.0 commissioning report

**Decision — hold customer launch.** Local exercises passed. Live service acceptance, commercial authorization and operational sign-off remain open. No cloud resources were purchased, live charges created or bids submitted. No external deployment was performed.

## What ran

| Area | Observed result | Still required |
|---|---|---|
| Application | 63 tests on SQLite and 63 on temporary PostgreSQL. Browser workflows at 1280 and 390 pixels. Synthetic Qwen4 and Ergo responses reviewed in the UI. | Real tenant onboarding, support and accessibility acceptance |
| Temporal, Kafka, Dapr, Redis | Local workflow ran. Both publishing paths worked. Two events arrived in order. SQL, consumer and cache revisions agreed. | TLS, managed brokers, sidecars, retries across node replacement and alert routing |
| Flink and lake | Kafka delivered three fixture messages. Local Flink produced two distinct IDs. Delta and Parquet totals matched twice. | Distributed checkpoint restore and late event tests |
| Spark and Sedona | Local Spark ranked six point-to-hub pairs with three nearest results. | Production data scale, shared storage and distributed execution |
| Ray | No successful execution. Automatic approval review rejected a test after the runtime requested cloud instance metadata. It was not retried. | Approved existing Ray Client cluster and operator validation |
| Keycloak and OpenSearch | Local realm issued a token, the application verified it and denied a reader write. Event indexing and repeated replacement matched. | Production realm, SSO, revocation, index retention and recovery |
| Fluvio | Local CLI produced and consumed one identical event. | Approved CLI image and cluster profile, production consumer readback and recovery |
| Capacity | Eight in-process clients across eight synthetic tenants, 200 operations including 40 writes. Observed p95 36.1 ms and 335.1 requests/s in one 0.60 second run. | Sustained authenticated traffic over actual ingress and production-sized data |
| Restore | Temporary PostgreSQL dump restored into another database on the same host. Counts and logical hashes matched across 15 tables and 159 rows. Restore and comparison took 0.039 s. | Independent failure domain, backups under retention, timed failover and failback |
| Kubernetes | Ten Helm renders passed native resource schema checks against Kubernetes 1.32. | Live admission, custom resource validation, APISIX routing, autoscaling and rollout |
| Financial | Fixture billing and ledger checks only. Local TigerBeetle could not start because the host denied io_uring. | Live Stripe lifecycle, ledger replication, readback and aggregate balance reconciliation |

The capacity exercise substituted a test identity. Its timing excludes network, gateway and login. Neither elapsed time is a service commitment.

## Reproduce on a disposable Linux host

Follow PRODUCTION.md for build prerequisites. Use a clean environment with no customer configuration. Use a fresh working directory because lake examples overwrite warehouse outputs. Run all checks with Python assertions enabled.

```sh
make build
python -m unittest -q
python pilot.py
python chart_check.py
python browser_check.py
python advisor_check.py
python history.py docs/illustrative-history.csv
python lake/run.py
```

Install PostgreSQL server and client binaries including pg_dump and pg_restore, Redis, Temporal CLI, daprd and Kafka 3.9.1. Set KAFKA_HOME. For the Flink step set FLINK_HOME to Flink 1.20.1 and FLINK_KAFKA_JAR to the absolute path of flink-sql-connector-kafka 3.3.0-1.20. Omitting either skips Flink. Run deploy/stack-check.sh. The loopback check runs in a clean environment. Keep the Kafka broker and public fixture ports isolated.

Run deploy/services-check.sh with KEYCLOAK_HOME pointing at a fresh Keycloak 26.3.3 distribution and the OpenSearch 2.19.3 minimal distribution on PATH. Use deploy/fluvio-check.sh only on an isolated disposable host with the matching fluvio and fluvio-run binaries, no running cluster and unused ports. The script starts and shuts down a local cluster. The service tests use plaintext loopback fixtures. Never import their realm into production.

For the vector example use PySpark 3.5.5, Apache Sedona 1.7.2 and SEDONA_JAR pointing to the corresponding Spark 3.5 Scala 2.12 shaded JAR. Run SPARK_MASTER='local[2]' python lake/sedona_job.py. For a cluster, provision shared storage and ensure that the relative warehouse path resolves identically for all executors. The optional Ray path requires an approved RAY_ADDRESS starting with ray:// and compatible Ray Client dependencies. No automatic local Ray startup is supported. Validate the example against the sequential output before using approved aggregates. Flink SQL assumes UTC source timestamps and a five-minute watermark. Configure secured Kafka access, persistent checkpoints and a restart policy in the target environment.

## Inference and procurement

1. Choose a GPU instance, precision and context size against a measured memory budget. Set ACCOUNT_ID, AWS_REGION, CLUSTER_NAME, NODE_ROLE_ARN, PRIVATE_SUBNETS and GPU_INSTANCE. The optional EKS plan in deploy/gpu-plan.sh creates a CloudFormation change set for review. It does not execute it. DESIRED_NODES defaults to zero. Review region, subnet access, quotas and spend before execution. Supply the NVIDIA device plugin, weights volume, TLS materials and approved vLLM digest. Set localQwen.dedicatedPool=true when using this node group. The pool template was parsed locally. AWS validation is outstanding.
2. Follow ASSISTANT.md for model endpoints, tenant routes and keys. Combine staging and private model values with the approved Bedrock route. Configure the advisor and interview secrets per RELEASE12.md. Verify the actual model IDs, region, data permissions and account entitlements before benchmarking. No GPU or Bedrock inference was measured here.
3. After cost approval, run each command below in the authorized provider environment. Each issues 15 synthetic requests. Preserve reports alongside the deployment digest, hardware, provider usage and errors. Compare p95 and validated fraction against thresholds approved before the run. A valid citation format alone cannot establish proposal quality.
4. Set SAM_API_KEY and an optional SAM_CHECK_QUERY with recent results. Set NG_OCDS_URL to an approved HTTPS OCDS release package and NG_OCDS_TENANT to one subscribed workspace. The scheduled importer reads up to 100 releases and 1,500,000 bytes, rejects redirects, and retries ordinary failures up to four attempts per day. Inspect Portfolio for results and independently compare IDs, deadlines, cancellations and updates with the publisher. A Kaduna endpoint returned HTTP 500 during a trial. Neither national feed is accepted. The importer does not crawl or paginate a catalog.

```sh
python benchmark.py qwen4 --rounds 5 --concurrency 2 --accept-provider-cost
python benchmark.py ergo --rounds 5 --concurrency 2 --accept-provider-cost
```

## Billing and outcomes

Run staging first with Stripe test credentials. Verify checkout, paid invoice, duplicate event, cancellation, renewal failure, restoration, refunds and disputes. Assign an operator to any business process the application does not handle. Before accepting live billing, confirm all five monthly prices and reconcile actual authorized transactions to receipts, SQL journals, TigerBeetle transfers and balances. Deploy a supported TigerBeetle environment matching the SDK. Run deploy/ledger-check.sh only for a disposable replica. An empty journal cannot satisfy the live readback.

For historical analysis, use the CSV header in illustrative-history.csv with pseudonymous IDs. Keep the private file outside Git. Run python history.py /approved/history.csv in a restricted environment. Use only independently archived scores timestamped by submission and award decisions recorded later. Include losses and define a consistent cohort before looking at results. Submitted and No bid are excluded. The report gives Wilson intervals for rates and compares the two score bands within agency, set-aside, value band and incumbency. Each stratum is weighted by its smaller band count. The four synthetic examples yield two wins and zero matched rate difference. No real historical data was available and there is no demonstrated increase in win probability.

## Infrastructure rollout

For the optional Fluvio image, use deploy/Dockerfile.fluvio with BASE set to a digest-pinned TenderLattice image and FLUVIO_SHA256 set to the verified CLI digest. Use a separate build context containing only the Linux binary named fluvio. Set FLUVIO in the runtime configuration and fluvioConfigSecret in Helm. Mount the client profile under the secret key config, with paths usable from /tmp/.fluvio. The chart mounts it only in outbox pods. This derivative image still requires a build and connection test.

The add-on runner expects four **operator-supplied Helm packages** and protected values. It does not include vendor distributions or configure them automatically. Prepare namespaces, dependencies, licenses and CRDs first. Supply a JSON object with keys openappsec, wazuh, opencti and kubecost. Each value follows this example with actual chart names, paths and SHA-256 digests.

```json
{
  "namespace": "kubecost",
  "chart": "/approved/kubecost.tgz",
  "chart_sha256": "replace-with-archive-digest",
  "values": "/approved/cost-values.yaml",
  "values_sha256": "replace-with-values-digest",
  "workloads": ["deployment/replace-with-rendered-name"]
}
```

Run python deploy/addons.py /approved/addons.json to lint and render. Add --context with the current target context for server-side dry runs. Add --apply only in the approved deployment window. All four preflights precede changes. Helm rolls back a failed release individually. Earlier successful releases remain installed. Preserve previous revisions for rollback. This runner was tested with mocked commands only. Record APISIX policy attachment, benign Wazuh telemetry receipt, approved OpenCTI feed freshness and Kubecost allocation against the namespace. No live installation or operational acceptance was performed.

## Launch decision

Use deploy/release.sh validate-production to validate an isolated candidate, then its production option during an authorized installation window. Keep public traffic disabled. The chart and release script do not enforce organizational sign-off. Configure the release process to require a successful deploy/review.sh job before switching traffic. Use the actual candidate environment and target configuration for all checks. Keep credentials out of shell history and logs.

The staging check python readiness.py --runtime --models uses the test merchant and may incur inference costs. For production, supply the deployed runtime settings including live billing flags, both model routes for AUTOMATION_TENANT, integration endpoints, CONTEXT, IMAGE, PUBLIC_URL and EVIDENCE_DIR. Use a recently active validation tenant with settled journals and no pending deliveries. Run deploy/review.sh from a protected runner. It compares five deployment image references, verifies rollout and readiness, and invokes python commission.py with --online. That command checks price records, discovery keys, delivery and heartbeat state, revision agreement, latest search projection, all tenant journal transfers and sample procurement data. It checks CRM, Graph, invoice and historical evidence as described in RELEASE12.md. It does not initiate payments or post ledger entries. Set ALLOW_MODEL_PROBES=yes to allow billable synthetic inference. Without this approval the review stays blocked. Feed queries consume API quota.

Maintain an externally approved, read-only evidence directory. Include acceptance.json and one PDF named for each record key. The following is an incomplete example.

```json
{
  "image": "registry.example.invalid/govwiniq@sha256:REPLACE",
  "target": "https://candidate.example.invalid",
  "records": {
    "capacity": {
      "status": "accepted",
      "owner": "responsible operator",
      "reviewer": "independent reviewer",
      "ticket": "change reference",
      "verified": "2026-12-12",
      "expires": "2027-01-12",
      "sha256": "digest of capacity.pdf"
    }
  }
}
```

Required keys are crm, microsoft, international, qwen4, ergo, sam, nigeria, stripe, keycloak, tigerbeetle, opensearch, fluvio, openappsec, wazuh, opencti, kubecost, flink, spark, ray, sedona, outcomes, capacity, recovery, security and support. Each document must be between one byte and 32 MiB. The tool checks hashes, dates and metadata. A separate reviewer must authenticate owners, confirm evidence content and verify change authorization. Keep the manifest under independent change control.

Define peak concurrency, response targets, maximum data loss and maximum recovery time before the production exercises. Record sustained authenticated tests, backlog drain, independent backup restore, regional recovery, failback, operational ownership and security acceptance. Missing configuration, stale evidence or incomplete live checks block review with exit code 2. Passing permits a release review only. If verification fails, withhold traffic, restore the previous approved release where appropriate and repeat checks.
