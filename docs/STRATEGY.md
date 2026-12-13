# TenderLattice 0.8 | Win strategy

Select **Win strategy** on an open pursuit. Operators and administrators can inspect analysis and request independent reviews, subject to subscription and provider allowlists. Administrators manage imports, competitive records, scenarios and offer changes. Readers cannot access the strategy endpoints.

## Independent evaluation

Use the latest solicitation, map evaluation items to matrix rows and draft the responses. Each row uses its human-entered factor and weight when available. Otherwise the provisional weight is one. Distribute a factor's weight across its rows. Follow the buyer's actual selection method. Pass/fail conditions stay separate.

Choose a role, inspect the selected rows and confirm permission to send the requirement, response, available factor and any selected proof to both providers. The historical archive and pricing tables are outside model context. Text pasted into a selected field may be transmitted. Do not select material a provider cannot receive.

Each row queues two independent jobs through the existing advisor worker. Neither provider receives the other's response or the human rating. Each returns a rating from 1 to 5, a critique and exact quotations from both instruction and draft. Unsupported numeric prose, invalid quotations and malformed output are withheld. Quote matching cannot establish truth.

The display preserves both ratings. Weighted scores are 20 times the weighted average on selected rows. Both results must be valid on every selected row before the scores appear. Compare paired and total row counts. The review order flags disagreements and ratings below four, then prioritizes by weight times the gap from the lower rating to five. Correct weaknesses in the response editor and repeat independent human review.

There is one pair per selected row, actor and workspace revision. Each batch permits up to 100 rows within the shared daily quota. A repeated selection reuses work. Changed inputs, including a different role on a reviewed row, require a new revision. A workspace change makes prior results stale. Results expire after seven days. Save the internal report before editing. The panel cannot authorize an offer or submit a response.

The sixteen roles are instructions for two language models covering capture, procurement, buyer priorities, competition, architecture, healthcare, data, project delivery, international development, teaming, pricing, writing, graphics, evaluation, compliance and executive review. The graphics role reviews descriptions rather than inspecting rendered images. The roles do not represent sixteen separately trained models.

## Historical benchmarking

Download the CSV header from Historical bids or use the fictional benchmark-sample.csv in an isolated sandbox. Importing replaces that organization's previous imported archive, including attached text. Local decisions survive replacement. Do not duplicate them in the CSV. Keep originals separately.

- Supply unique IDs, agency, set-aside, value band, incumbency and timestamps with time zones for scoring, submission and decision. Score by submission and before the outcome. Use a consistent 0–100 rubric. Reject retrospective scores created with knowledge of the award.
- Won and Lost enter the comparison. Submitted and No bid are excluded. Import up to 1,500 records in 1.8 MB. Proposal, lesson and reference are optional. Select an imported ID to replace its proposal text from a searchable PDF, DOCX or UTF-8 text file up to 2 MB. The reader stores extracted text and a file digest. The maximum is 350,000 characters per document and 3.5 million characters across attached proposal text.
- New locally recorded submissions preserve the human score, reference and up to 12,000 characters of the response when recording the receipt. Outcome entry adds the decision time and debrief. These are application timestamps. Old outcomes without snapshots are excluded. Use independently archived records for older bids.
- Results include Wilson intervals and comparisons of scores at least 80 versus below 80 within buyer, set-aside, value band and incumbency. The smaller band count weights each stratum. Unknown matching attributes are excluded from matched estimates. No overlap means no estimate. Small cohorts, changing rubrics and selection bias can mislead. The comparison is retrospective.
- Same-buyer decisions appear first, then token frequency cosine similarity to the current solicitation. The coverage check lists solicitation words present in previous wins but absent from the current draft. Check relevance, meaning, reuse permissions and evidence before applying lessons.

## Competition

Submit only a public keyword to the [USAspending award API](https://api.usaspending.gov/api/v2/search/spending_by_award/). The connector requests up to 25 contract results sorted by amount, favoring larger awards. It skips invalid or nonpositive amounts and missing recipient, source or award IDs. Manually enter published awards for other jurisdictions. Public records alone cannot establish incumbency, intent, bid amounts or performance.

Review agency, period, obligations, options and scope. Recipient totals use normalized names and separate currencies. Different aliases can split one company. End dates within 365 days are leads to research. Awards are deduplicated by agency and award ID. Changed award data clears the comparison selection. Verify the price basis, term and scope of each record before using it.

## Price to win

Set the capture plan and labor rates. Enter expected delivery months, cost stress, minimum margin, optional buyer ceiling and rationale. All bid currencies stay separate. No automatic adjustment for exchange rates, inflation, tax, options or different contract structures is applied.

- Stressed delivery cost equals estimated delivery cost times one plus the stress percentage. The floor divides that figure by one minus the minimum contribution margin. Both round upward to whole minor units. Pursuit expense appears in net proceeds if won and the break-even win rate.
- Normalize a comparison by multiplying the approved amount by proposed months divided by historical months, then by the approved scope percentage. Use 100 for equal scope. This linear adjustment may be inappropriate for fixed milestones. At least three comparable records are required for interpolated quartiles.
- The optional two-offer simulation assumes both bids comply and the buyer awards technical score times technical weight plus 100 times price weight times lowest price divided by offer. Weights sum to one. Use only for applicable rubrics. Enter hypothetical rival inputs, never confidential competitor information. The modeled limit is the highest whole-cent offer with a strictly higher modeled score. Ties are excluded. The ceiling caps the available scenario. If the modeled advantage is unbounded there is no finite cutoff. A tiny positive lead can display as zero after rounding.
- For example, estimated cost 1,000, stress 10% and minimum margin 20% give a floor of 1,375. Against a hypothetical 1,500 offer with equal technical scores and 30% price weighting, the strict modeled limit is 1,499.99. A ceiling of 1,200 makes the margin constraint impossible. None of these figures predicts an award.
- The constraint check covers the cost floor and ceiling. Check the simulated lead separately. Applying a feasible scenario requires an administrator's rationale and confirmation. The server recomputes the selected scenario against current versions. Adoption records the previous offer and operator, changes the plan and resets publication and commercial review. Cleared bids must first be reopened. Recheck all figures and annexes, rerate affected rows, rebuild volumes and repeat independent clearance.

## Operations

The Decision brief downloads a private JSON report of internal economics, evidence excerpts, scoring, scenario assumptions and gaps. Store it separately from external volumes. Never send it to the buyer.

Use ASSISTANT.md for approved provider routes, allowlists, secrets and worker deployment. Configure distinct model IDs and endpoint URLs. The API and worker must share database, model routes and tenant configuration. Only the worker needs provider keys. Distinct URLs cannot verify the actual deployed model weights. Evaluate costs, data rights, service availability and agreement with blinded human reviewers before launch.

Startup adds review_panels and bid_analysis tables. Back up the database before deployment. The latter stores imported workspace data and pursuit-specific research. Restrict operator access and define retention, backup and deletion procedures before loading private bids. No cross-customer training is performed.

Run python -m unittest -q, python browser_check.py and python advisor_check.py after following PRODUCTION.md. The advisor check uses isolated local HTTP fixtures. Follow COMMISSIONING.md for the disposable stack drill. Production acceptance and evaluation with actual historical bids remain open.
