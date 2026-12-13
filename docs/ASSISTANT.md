# TenderLattice 0.4.0 | Proposal assistant and tender imports

**Status — synthetic staging.** The adapters, queue, UI and reviewer controls were exercised using local HTTP test doubles. No weights or credentials are included. Live Qwen4 and Amazon Ergo execution, cluster rollout and commercial acceptance are outstanding. The deployment guide in docs/PRODUCTION.md covers the base stack.

## Try the workflow

Run the following commands from the extracted govwiniq directory with Python 3.12. Use an isolated environment without real secrets. The assistant browser exercise uses temporary loopback endpoints and a temporary workspace. It tests both provider payloads, the result display, cancellation and a deliberate author save. The ordinary demo hides the assistant unless a provider has been configured for the sandbox tenant.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt -r optional.txt playwright
python -m playwright install chromium
python -m unittest -q
python advisor_check.py
python pilot.py sample.zip
```

For a local sandbox with an approved private model, set QWEN4_URL to the HTTPS API base ending in /v1 and QWEN4_TENANTS to sandbox. Supply QWEN4_KEY from the environment only if required. Use DB=training.db python main.py and open http://127.0.0.1:8112. The local demo starts its own worker for enabled sandbox providers. Never expose this unauthenticated training mode.

1. Select a verified open pursuit and choose Proposal assistant. Imported notices require a verified solicitation version first.
2. Select a requirement and choose a draft, critique or buyer clarification questions. Critique requires the existing response.
3. Inspect the exact sources. R is the current requirement. D is the response. P is its proof. E entries are up to four library or partner excerpts ranked by keyword overlap. Only R is preselected. Select only text approved for processing by the named provider. Changing a source, provider or task clears the authorization checkbox.
4. Inspect quotations and confirm that each supports the proposed claim. Matching a quote does not establish accuracy or sufficiency. The assistant rejects unknown references, missing requirement quotes, unsupported numerical strings and malformed responses. It cannot detect all unsupported qualitative claims.
5. Open a draft in the editor. Check the approach, add a source reference and identify the author. Saving records the provider, model, task ID, cited labels and whether the answer changed. It invalidates prior response approval. The internal review JSON carries this information. A human reviewer must still evaluate and sign. Critiques and questions are advisory only.

## Model configuration

The provider configuration is opt-in per tenant. A comma-separated exact workspace list is required for each provider. There is no automatic cross-provider fallback. An empty list exposes no workspace. The separate legacy MODEL_URL background inference path must remain disabled with the new deployed assistant. Rule-based capture tasks remain available.

| Setting | Qwen4 | Amazon Ergo 1.0 |
|---|---|---|
| Default model | Qwen/Qwen4-35B-A3B | us.amazon.ergo-1.0 |
| API base | QWEN4_URL for a private OpenAI-compatible vLLM server | ERGO_URL such as https://bedrock-runtime.us-west-2.amazonaws.com/openai |
| Model override | QWEN4_MODEL | ERGO_MODEL |
| Provider credentials | QWEN4_KEY | ERGO_KEY as a Bedrock bearer API key |
| Allowed workspaces | QWEN4_TENANTS | ERGO_TENANTS |
| Optional trust bundle | QWEN4_CA | ERGO_CA |
| Request format | JSON object response, 4,096 token budget | Chat Completions, low reasoning effort and 8,192 completion tokens |

US Bedrock routing is the default. The global profile requires an explicit change. Check deployment and data residency permissions first. Only final JSON content is read. The system does not retain provider reasoning fields. Prompt and response bodies must also be excluded from proxy and provider logs according to your approved information handling policy.

The API and worker need identical model names, endpoint bases and tenant lists. Use a separate API secret for live interviews and a worker secret for asynchronous jobs. Use python advisor.py as the worker entry point outside the local demo. An authorized operator or admin with a current subscription may request assistance. Repeated requests with identical inputs reuse the job for that workspace revision. A workspace change invalidates outstanding results. The worker retries transient failures up to three attempts, checks the configured route before sending, and clears result bodies after seven days. Saved author responses follow the normal workspace retention policy.

The initial daily organization limits are 5 Starter, 40 Professional, 100 Business, 200 Enterprise and 500 Enterprise Plus requests. These are engineering defaults in advisor.LIMITS. The quota counts new requests including failures, with a UTC day boundary. Retrying the same job internally does not consume another application quota unit. Provider charges can still accrue. Confirm margins and retention policies before sale.

## Deployment

1. Configure the normal prerequisites in docs/PRODUCTION.md, including a non-production tenant, test billing, Kafka, Dapr and Redis. Set AUTOMATION_TENANT to the matching workspace.
2. For an externally managed Qwen4 endpoint or Bedrock, start with deploy/models.yaml. Replace the placeholder values in a private override. Create modelSecret for the advisor and interviewSecret for the API through the cluster's secret manager. Do not put QWEN4_KEY or ERGO_KEY in the shared runtime secret.
3. For self-hosted Qwen4 instead use deploy/qwen-private.yaml. Supply a verified vLLM image pinned by digest, an existing read-only volume with the model at its root, a GPU node pool, the TLS secret for govwiniq-qwen, and a trust ConfigMap with ca.crt. Set the QWEN4_KEY entry in both secrets to match the local server's single API key. Confirm support for non-root execution and the specific model with the selected image. GPU count and memory are starting values for benchmarking. The internal Service exposes port 8443. NetworkPolicy requires enforcement by the cluster network implementation and permits only the advisor and API pods as clients. Model weights must be staged beforehand.
4. Render the base staging profile with one model overlay and a private values override. The release helper accepts one VALUES file, so merge the intended settings into that file before using the helper. Validate native resources and installed CRDs against the target cluster first.

```sh
helm template govwiniq chart -n govwiniq -f deploy/staging.yaml -f deploy/models.yaml -f /secure/tenant.yaml
python -m pip install kubernetes-validate PyYAML
python chart_check.py
```

5. Run the following probes only from an approved environment with access to the endpoints. Each enabled probe makes a potentially billable synthetic request. No customer record is used. A successful response checks the format and quotations only. Use the individual probe for a one-model deployment. The combined gate requires both providers and the base stack.

```sh
python models.py qwen4
python models.py ergo
python readiness.py --runtime --models
```

## Nigeria and US bids

Use Import tenders as an administrator. Paste an OCDS release package with up to 100 releases. Include ocid, release id, timestamp with timezone, buyer name, tender title, active status, tenderPeriod.endDate with timezone and value.currency from the list in RELEASE12.md. The newest release per OCID is used. Newer changes reopen review and inactive notices block new versions. The latest imported deadline must match the capture plan. This importer does not poll a live Nigerian procurement portal. Confirm the original tender and attachments independently.

Manual pursuits support the same 16 currencies. Enter all prices and costs in the bid's currency. Portfolio totals are separated and worksheets show the selected currency. Stripe subscriptions and the TigerBeetle receipt mirror continue to use USD. No conversion or naira settlement occurs.

## Before live operation

- Verify each actual model with approved test cases, assess unsupported claims and reviewer acceptance, measure latency, token cost and failure rate, and enforce vendor-specific data handling restrictions.
- Complete live identity, billing and source acceptance, reconciliation with a running TigerBeetle replica, and failover, capacity and backup restoration drills. Commission the gateway and observability services in the target environment.
- Existing OpenSearch and Fluvio adapters, Mojaloop preview and distributed analytics assets still require external acceptance or additional implementation. OpenAppSec, Wazuh, OpenCTI and Kubecost are outside this application chart.
- Keep sensitive submissions out of the pilot. The application does not autonomously file bids or guarantee an award.

[Qwen model card](https://huggingface.co/Qwen/Qwen4-35B-A3B) · [Amazon Ergo API guide](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-amazon-ergo-1-0-coding-tools.html) · [vLLM serving reference](https://docs.vllm.ai/en/stable/cli/serve/)
