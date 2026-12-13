# TenderLattice 0.11 • CRM and case operations

Use a local demo with synthetic data or a dedicated staging tenant. The production launch gate remains closed until the checks in COMMISSIONING.md pass. A clean database creates the CRM, import and partner tables on startup. Back up an existing installation before upgrading. Keep the existing repository, chart, OAuth client and topic identifiers.

## Walk through a pursuit

1. Open **CRM & cases**. Create an account for the agency or partner, then add a contact. Account names are unique within the tenant after case and whitespace normalization. Contact emails are unique across that tenant's accounts. An opt-out prevents an import from clearing the preference. This release does not send email or call contacts.
2. Open **Linked CRM records** on the pursuit to see its CRM items. Add a deal, select the account and check the pursuit reference. Enter the forecast in the selected bid currency and its expected close date. Only one deal can link to each pursuit. CRM stage changes do not sign a proposal, mark it submitted or update historical procurement outcomes. Reconcile awards with the pursuit decision.
3. Use the account timeline to review calls, emails, meetings, decisions, notes and evidence references. Store approved references only. An account timeline includes all records under the account. A case timeline includes its follow-ups. Administrators and operators have workspace-wide visibility. Readers cannot access CRM. Owner names are routing labels. Use the exact identity subject for **My queue**.
4. Create a registration, proposal, partner, delivery, billing or support case, or select compliance. Assign an owner, priority and team queue. Add follow-ups with local dates and times. Tasks store absolute timestamps. The dashboard sorts by next deadline and shows queue performance. **Overdue** covers active cases and unfinished tasks.
5. Move New to Working when first acknowledged. A decision note is required for every transition. Working can move to Waiting or Resolved. Waiting can return to Working or proceed to Resolved. The deadline clock continues while waiting. Complete every child task before resolution. Only administrators can close a resolved case. Reopening a resolved or closed case returns to Working and starts a new service cycle. Prior cycles remain in the audit timeline.
6. Administrators can change case priority with a reason. Targets are recalculated from the cycle's original opening time. An already recorded response retains its original target. A prior escalation remains visible until reopening. Metrics reflect the current cycle.

| Priority | First acknowledgement | Resolution |
|---|---:|---:|
| Critical | 1 hour | 8 hours |
| High | 4 hours | 24 hours |
| Normal | 12 hours | 72 hours |
| Low | 24 hours | 168 hours |

These are 24-hour calendar defaults, not contractual promises. The Temporal or cron cycle checks currently overdue items. It records one escalation per observed level and queues a metadata-only notification when OPS_WEBHOOK is configured. The application does not deliver customer communications. A linked open deal triggers one high-priority case for a cutoff from 72 hours ahead through 24 hours past. Without an exact cutoff it uses midnight UTC on the due date as a conservative reminder. A changed cutoff can produce a fresh reminder. Confirm the buyer's local time separately.

Open pipeline values use planning weights of 10% for Lead, 30% for Qualified, 50% for Capture, 70% for Proposal and 85% for Submitted. Won value is separate. Lost value is excluded. These are assumptions, independent of historical estimates. Large tenants should benchmark workspace-wide list loading and timeline sizes before rollout.

## Imports and provider access

In **CRM & cases → Sync**, preview [contact rows](contacts-example.csv), review them and approve the import. At most 250 contacts are processed per batch. An email conflict across organizations rejects the whole batch. Refresh the preview after contact or account changes. A new organization is a prospect pending region confirmation. Select a dedicated workspace through CRM_TENANT for provider access. Use managed, rotating read credentials outside the repository.

| Provider | Configuration | Behavior |
|---|---|---|
| Salesforce | SF_HOST and SF_TOKEN | Use a hostname ending in .my.salesforce.com. Queries the most recently modified 250 contacts with email and account. |
| Dynamics | DYNAMICS_HOST and DYNAMICS_TOKEN | Use a tenant CRM hostname. Reads up to 250 new or updated contacts ordered by modification date. |
| SharePoint and OneDrive for Business | GRAPH_DRIVE, GRAPH_FOLDER and GRAPH_TOKEN | Uses the configured Microsoft Graph drive folder. Browse the first 100 items, select a supported file up to 2 MB and approve a passage for the project library. No recursive crawl. |

Leave CRM_DAILY_SOURCE unset for manual imports. Configure exactly Salesforce or Dynamics to authorize daily incoming writes for the configured tenant. This is one-way recent-contact synchronization. It does not backfill all pages, delete local contacts, write upstream or renew provider credentials. Run only against a suitably scoped source. Overlapping imports use a database lease. Provider calls run outside the transaction. Conflicts roll back the batch and retry after an hour. Check Sync for results. The manual import path is available for reviewed batches.

## Partner checks and shared passages

Go to **Growth desk → Partners** as an administrator. Verify each counterparty independently and record the private evidence reference and expiry. A check lasts at most one year and depends on the published listing. This is a human attestation. No external credential authority is queried.

An invitation discloses the approved project title. Both organizations must publish current listings and verify each other. The invited administrator must accept before either party shares text. Only specifically approved passages and the posting organization's name are shown in a room. The latest 50 passages appear in the interface. Private CRM records, diligence notes, supporting files and proposal volumes are excluded. Revoking verification hides the drafts until both checks are current again. Ending the collaboration retires the room. Replacing or withdrawing a listing also retires access. Database history remains subject to the operator's retention policy. This is a passage exchange, not joint editing of an entire proposal.

## AI review and translation

Configure model routes, approved tenants and the advisor worker per ASSISTANT.md. In Proposal assistant choose English, French, Portuguese or Arabic translation. Send only R, the selected requirement. Source quotes and digit preservation are checked. A bilingual reviewer must verify the result against the original. No automatic submission or replacement occurs.

In **Growth desk → Rehearsal**, choose a requirement and evaluator role, enter or dictate an answer, and explicitly authorize one panelist. Each turn consumes one model request. The service sends that requirement, role and answer only. It returns a citation-checked critique and follow-up. Select the follow-up and use local read-aloud if supported. Each request is independent. The application stores metering metadata without the interview transcript. Review the provider's retention policy before sending confidential information. Live voice depends on local browser support.

## Billing and release

Run python catalog.py for a local preview. In an authorized Stripe test environment use python catalog.py --apply to provision missing monthly prices and obtain the five price IDs for deploy/settings.example. The command checks existing lookup keys, currency, interval, mode and amounts. Existing mismatched products require review. It performs no charges. Live execution requires matching production credentials and live billing settings. Complete the hosted checkout, renewal, cancellation and reconciliation tests described in GROWTH.md before enabling payments.

Run python -m unittest -q, python browser_check.py, python advisor_check.py and python chart_check.py. Use deploy/stack-check.sh only on an isolated test host. Run python commission.py with the approved acceptance folder. Live commissioning additionally needs --online and externally approved evidence. Local fixtures cannot verify a real Stripe merchant, model, provider account or Kubernetes deployment. Historical outcomes require authentic subscriber decisions and pre-submission scores.

## API summary

| Interface | Purpose |
|---|---|
| GET /crm and GET /crm?id=… | Dashboard and record history |
| POST /crm | create, edit, activity, link, priority, assign, stage, complete or transition. Supply Idempotency-Key and the record version for updates. Replaying the same payload is safe. |
| GET and POST /crm/import | Administrator provider status, contact preview and apply with snapshot, or selected Microsoft document extraction |
| GET and POST /teaming | Administrator diligence and bilateral room actions |
| POST /interview | One explicitly consented evaluator turn tied to a pursuit revision |
| POST /advisor | Asynchronous translate_en, translate_fr, translate_pt and translate_ar modes using R alone |

The database stores CRM notes and changes as business data. Restrict access, define retention and test backup restoration. Application history is append-only through the CRM API. It is not tamper-proof against database administrators. Set production permissions, encryption, retention and audit controls before real customer use.
