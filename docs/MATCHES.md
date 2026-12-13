# Recommended opportunities

1. Open **Capabilities**. Enter comma-separated services, product names and precise industry terms. For a health IT team, try `FHIR, Medicaid, T-MSIS, data quality, cloud migration, NAICS 541512`. Use only capabilities the organization can demonstrate.
2. Open **Past work**. Tag each relevant engagement and record an approved reference and measurable outcome. Add external expertise separately under **Teaming**.
3. Open **Recommended** and choose a skill. Review the proposed daily search, select connected publishers and save. A six-digit NAICS selection prepares a federal filter and needs a title keyword. Other skills initially select World Bank. Searches match all query words, so save separate searches for different subjects and important synonyms. Saved searches can send terms to external providers. Never include private customer details.
4. Reopen **Recommended** after searches finish. Filter for project support or known deadlines. Review supporting references before making claims. Select **Review solicitation** to collect originals, confirm amendments and create a pursuit. Check registration, the submission channel, exact cutoff and mandatory qualifications before bidding.

## What counts as a match

Admin and operator access follows the existing discovery subscription policy. GET `/market?recommend=1` ranks the current workspace's stored search hits on demand. It sends no profile to a model or publisher. The response includes skill suggestions, total match count and up to 100 results. No extra scheduler or database migration is required.

The matcher looks for whole phrases in the title and stored description, plus exact NAICS codes. It recognizes a small alias dictionary including FHIR, EHR, EMR and T-MSIS. For IT it requires the expanded phrase to avoid matching the pronoun. It does not read attachments or resolve negation. Titles and snippets can omit important requirements.

Each distinct matching capability or project skill earns 20 points up to 60. Tagged project support adds 10 per supported skill up to 20, a title hit adds 10 and a matching NAICS field adds 10. A FHIR title and a Medicaid description with one FHIR project earn 60 points. Partner-only terms give no points and cannot qualify a notice alone. Project tags describe subscriber claims and require independent validation.

Duplicate publisher IDs, superseded versions, past dates and already imported notice IDs are excluded. Retained results from incomplete publisher checks sort after checked results. Within those groups, higher scores come first and earlier dates break ties. Unknown dates remain visible unless filtered. A checked search can be old. Verify currency at the source. Scores measure textual overlap and do not establish eligibility or award probability.
