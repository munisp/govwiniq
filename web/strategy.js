function strategyTools(r) {
  if (!r.actions.includes("sign")) return;
  const b = node("button", "Win strategy");
  b.className = "primary";
  b.onclick = () => protect(() => strategyPage(r), b);
  $("panel").querySelector(".actions").prepend(b);
}
async function strategyAPI(path, data) {
  const res = await fetch(path, {
    method: data ? "POST" : "GET",
    headers: { "Content-Type": "application/json" },
    body: data ? JSON.stringify(data) : undefined,
    cache: "no-store",
  });
  if (!res.ok)
    throw Error(
      (await res.json().catch(() => ({}))).error ||
        {
          400: "Check your selections.",
          402: "An active plan is required.",
          403: "Check your permissions, consent and provider configuration.",
          409: "The record or selection changed. Refresh the workspace.",
          422: "Verify the current notice, response and inputs.",
          429: "Insufficient daily model requests.",
        }[res.status] ||
        "Analysis unavailable",
    );
  return res.json();
}
const gridTable = (heads, rows) =>
  '<div class="matrixScroll"><table><thead><tr>' +
  heads.map((h) => "<th>" + esc(h) + "</th>").join("") +
  "</tr></thead><tbody>" +
  rows
    .map(
      (row) =>
        "<tr>" +
        row.map((cell) => "<td>" + esc(cell) + "</td>").join("") +
        "</tr>",
    )
    .join("") +
  "</tbody></table></div>";
async function strategyPage(r, tab = "Review panel") {
  const path = "?subject=" + encodeURIComponent(r.id);
  const [a, p] = await Promise.all([
    strategyAPI("/strategy" + path),
    strategyAPI("/panel" + path),
  ]);
  if (a.rev !== state.rev || p.rev !== state.rev)
    throw Error("Workspace changed. Reload the page.");
  const tabs = [
    "Review panel",
    "Historical bids",
    "Competition",
    "Price to win",
    "Decision brief",
  ];
  const fmt = (n) => cash(n, r.currency);
  const reload = (k) => strategyPage(r, k || tab);
  showDesk(
    "Win strategy",
    "<h3>" +
      esc(r.title) +
      '</h3><p class="muted">' +
      esc(r.subtitle) +
      " · Internal analysis only · Revision " +
      a.rev +
      '</p><div class="actions">' +
      tabs
        .map(
          (k) =>
            '<button class="' +
            (k === tab ? "primary" : "") +
            '" data-tab="' +
            k +
            '">' +
            k +
            "</button>",
        )
        .join("") +
      '</div><section id="analysisContent"></section>',
  );
  desk
    .querySelectorAll("[data-tab]")
    .forEach(
      (b) => (b.onclick = () => protect(() => reload(b.dataset.tab), b)),
    );
  const body = $("analysisContent");
  const box = (title, main, warning = false) =>
    '<div class="hero ' +
    (warning ? "warn" : "") +
    '"><h3>' +
    esc(title) +
    "</h3>" +
    esc(main) +
    "</div>";
  const save = async (data) => {
    await strategyAPI("/strategy", {
      ...data,
      subject: r.id,
      rev: a.rev,
      version: a.version,
      archive_version: a.archive_version,
    });
    await reload();
  };
  function bind(id, fn) {
    const form = $(id);
    if (form)
      form.onsubmit = (e) => {
        e.preventDefault();
        protect(
          () => fn(Object.fromEntries(new FormData(form)), form),
          e.submitter,
        );
      };
  }
  if (tab === "Review panel") {
    const assigned = new Set(p.rows.map((x) => x.number));
    const waiting = p.rows.some((x) =>
      Object.values(x.reviews).some((y) =>
        ["queued", "running"].includes(y.state),
      ),
    );
    const choices = r.matrix
      .map((x, i) =>
        !x.response || assigned.has(i + 1)
          ? ""
          : "<details><summary>R" +
            (i + 1) +
            " · " +
            esc(x.body.slice(0, 110)) +
            "</summary><pre>" +
            esc(
              [
                x.body,
                x.response,
                x.evaluation?.factor,
                x.proof ? "Optional evidence · " + x.proof : "",
              ]
                .filter(Boolean)
                .join("\n\n"),
            ) +
            "</pre></details>" +
            check("row_" + (i + 1), "Evaluate R" + (i + 1)),
      )
      .join("");
    body.innerHTML =
      box(
        p.paired +
          " paired reviews · " +
          p.rows.length +
          " selected · " +
          p.total +
          " total",
        p.enabled
          ? Object.values(p.models).join(" and ") +
              " · " +
              p.remaining +
              " requests available today"
          : "Configure two distinct authorized Qwen4 and Ergo routes to start a panel.",
        !p.enabled,
      ) +
      "<p>Each model sees only the requirement, draft, factor when available and optional proof. The two reviewers do not see each other’s answers or the human rating. Scores apply only to selected rows. Unrated rows use weight 1.</p>" +
      (p.complete
        ? box(
            "Selected rows · weighted scores out of 100",
            Object.entries(p.weighted)
              .map(([k, v]) => k + " " + v)
              .join("  /  ") +
              " · Review first " +
              (p.revisit.map((n) => "R" + n).join(", ") || "no flagged gaps"),
          )
        : "") +
      p.rows
        .map(
          (x) =>
            '<section class="result"><h3>R' +
            x.number +
            " · " +
            esc(x.factor) +
            " · " +
            esc(x.lens) +
            " · weight " +
            x.weight +
            '</h3><div class="split">' +
            Object.entries(x.reviews)
              .map(
                ([provider, v]) =>
                  '<div class="reviewCard"><label>' +
                  esc(provider) +
                  "</label><h3>" +
                  esc(v.result ? v.result.score + "/5" : v.state) +
                  "</h3>" +
                  (!v.result
                    ? ""
                    : "<p>" +
                      esc(v.result.answer) +
                      "</p>" +
                      v.result.citations
                        .map(
                          (c) =>
                            "<blockquote>" +
                            esc(c.source + " · " + c.quote) +
                            "</blockquote>",
                        )
                        .join("")) +
                  "</div>",
              )
              .join("") +
            "</div></section>",
        )
        .join("") +
      (waiting
        ? "<p>Evaluation running. Return to this revision to see the completed panel.</p>"
        : "") +
      (p.enabled && choices
        ? '<form id="panelForm"><h3>Choose draft rows</h3><label>Review role<select name="lens">' +
          Object.keys(p.lenses)
            .map((k) => "<option>" + esc(k) + "</option>")
            .join("") +
          '</select></label><button type="button" id="selectRows">Select within daily quota</button>' +
          choices +
          check("proof", "Include each selected row’s proof when available") +
          check(
            "consent",
            "I authorize both named services to receive these inputs. Each selected row uses two requests and may incur charges.",
          ) +
          '<button class="primary">Run independent evaluations</button></form>'
        : !choices
          ? "<p>Write responses in the matrix to add more rows.</p>"
          : "");
    if ($("selectRows"))
      $("selectRows").onclick = () =>
        desk
          .querySelectorAll("[name^=row_]")
          .forEach(
            (el, i) =>
              (el.checked = i < Math.min(100, Math.floor(p.remaining / 2))),
          );
    bind("panelForm", async (f) => {
      const numbers = Object.keys(f)
        .filter((k) => k.startsWith("row_"))
        .map((k) => Number(k.slice(4)));
      if (!numbers.length || !f.consent)
        throw Error("Choose at least one row and confirm transmission.");
      await strategyAPI("/panel", {
        subject: r.id,
        rev: p.rev,
        numbers,
        lens: f.lens,
        proof: !!f.proof,
        consent: true,
      });
      await reload();
    });
    if (waiting) {
      async function poll() {
        if (body !== $("analysisContent")) return;
        const next = await strategyAPI("/panel" + path);
        if (body !== $("analysisContent")) return;
        if (next.rev !== p.rev)
          throw Error("Workspace changed. Reload before evaluating again.");
        if (
          next.rows.some((x) =>
            Object.values(x.reviews).some((y) =>
              ["queued", "running"].includes(y.state),
            ),
          )
        )
          marketTimer = setTimeout(() => protect(poll), 2000);
        else await reload();
      }
      marketTimer = setTimeout(() => protect(poll), 1700);
    }
  }
  const h = a.history,
    s = h.stats;
  const pct = (v) => (v == null ? "—" : (v * 100).toFixed(1) + "%");
  const statsTable = gridTable(
    ["Cohort", "Decisions", "Won", "Win rate", "95% Wilson interval"],
    [
      ["All", s.overall],
      ["Below 80", s.below_80],
      ["80 and above", s.at_least_80],
      ["Same buyer", h.same_buyer],
    ].map(([name, x]) => [
      name,
      x.awards,
      x.wins,
      pct(x.rate),
      x.wilson95?.map(pct).join(" – ") || "—",
    ]),
  );
  if (tab === "Historical bids") {
    body.innerHTML =
      box(
        "Current human score " + (h.quality ?? "pending"),
        "Mean score for wins at this buyer · " +
          (h.mean_won ?? "insufficient data"),
      ) +
      statsTable +
      "<p>Matched comparison · " +
      s.matched_pairs +
      " effective pairs. Difference in win rates for higher versus lower scores · " +
      (s.matched_rate_difference === null
        ? "insufficient overlap"
        : (100 * s.matched_rate_difference).toFixed(1) + " percentage points") +
      ". " +
      s.excluded_from_matching +
      " decisions lack complete matching attributes. This comparison cannot establish causation.</p>" +
      (h.terms.length
        ? "<h3>Check coverage of these solicitation terms</h3><p>These terms occur in prior winning text but are absent from the current draft. Review meaning and relevance before revising.</p>" +
          gridTable(
            ["Term", "Wins containing it", "Losses containing it"],
            h.terms.map((x) => [x.term, x.wins, x.losses]),
          )
        : "") +
      '<h3>Related past responses</h3><p class="muted">Same buyer first, then overlap of solicitation terms with historical proposal text. These excerpts are internal. Obtain permission before reusing any claim.</p>' +
      h.neighbors
        .map(
          (x) =>
            "<details><summary>" +
            esc(
              x.outcome +
                " · " +
                x.agency +
                " · " +
                x.id +
                " · " +
                Math.round(100 * x.overlap) +
                "% textual similarity",
            ) +
            "</summary><pre>" +
            esc(
              [x.reference, x.excerpt, x.lesson].filter(Boolean).join("\n\n"),
            ) +
            "</pre></details>",
        )
        .join("") +
      (state.admin
        ? '<form id="archiveForm"><h3>Import historical proposals and debriefs</h3><button type="button" id="template">Download CSV template</button><input type="file" id="historyFile" required accept=".csv"><p>Use pre-submission scores on the same 0–100 scale. ISO timestamps require a timezone. Use Won or Lost. Proposal text, lesson and source reference are optional. This data stays outside model prompts.</p>' +
          check(
            "permit",
            "I have permission to replace the " +
              a.imported +
              " imported workspace records. Locally recorded decisions are preserved.",
          ) +
          '<button class="primary">Import and benchmark</button></form>'
        : "");
    if (a.archive_ids.length) {
      body.insertAdjacentHTML(
        "beforeend",
        '<form id="pastDocument"><h3>Attach text from a past proposal</h3><label>Imported bid ID<select name="record">' +
          a.archive_ids
            .map((id) => "<option>" + esc(id) + "</option>")
            .join("") +
          '</select></label><input id="pastFile" type="file" accept=".pdf,.docx,.txt" required>' +
          check(
            "consent",
            "I am authorized to replace this record’s proposal text for internal benchmarking. No provider transmission.",
          ) +
          "<button>Extract and compare</button></form>",
      );
      bind("pastDocument", async (f) => {
        const file = $("pastFile").files[0];
        if (!f.consent || file.size > 2000000)
          throw Error("Confirm permission and choose a file under 2 MB.");
        const data = await new Promise((resolve, reject) => {
          const fr = new FileReader();
          fr.onerror = reject;
          fr.onload = () => resolve(fr.result.split(",")[1]);
          fr.readAsDataURL(file);
        });
        await save({
          op: "document",
          record: f.record,
          ext: file.name.split(".").pop().toLowerCase(),
          document: data,
          consent: true,
        });
      });
    }
    if ($("template"))
      $("template").onclick = () =>
        download(
          "bid-history.csv",
          "id,agency,set_aside,value_band,incumbent,scored,submitted,decided,readiness,outcome,proposal,lesson,reference\n",
        );
    bind("archiveForm", async (f) => {
      const file = $("historyFile").files[0];
      if (file.size > 1800000 || !f.permit)
        throw Error("Confirm replacement and select a CSV under 1.8 MB.");
      await save({ op: "archive", csv: await file.text(), consent: true });
    });
  }
  const competitors = gridTable(
    [
      "Recipient",
      "Awards",
      "Observed amount",
      "Same buyer",
      "Ending in 365 days",
      "Price comparisons",
    ],
    a.competitors.map((x) => [
      x.firm,
      x.count,
      cash(x.total, x.currency),
      x.same_buyer,
      x.ending.join(", ") || "—",
      x.verified,
    ]),
  );
  if (tab === "Competition") {
    body.innerHTML =
      box(
        "Public award evidence",
        "A keyword result is a lead. Award amounts can include different periods, options or funding actions. Verify the record before using it. End dates do not establish a recompete.",
      ) +
      (state.admin
        ? '<form id="lookupForm">' +
          input("keyword", "USAspending public keyword", "", "text", true) +
          check("consent", "Send this public keyword to USAspending") +
          '<button class="primary">Search federal awards</button></form><details><summary>Enter published award · any jurisdiction</summary><form id="awardForm"><div class="split">' +
          [
            ["award", "Award ID"],
            ["agency", "Buyer"],
            ["firm", "Recipient"],
            ["url", "Public source", "url"],
            ["amount", "Total published amount"],
            ["start", "Performance start", "date"],
            ["end", "Performance end", "date"],
            ["scope", "Scope", "long"],
          ]
            .map(([k, title, type]) => input(k, title, "", type, true))
            .join("") +
          '<label>Currency<select name="currency">'+bidCurrencies.map(c=>'<option '+(r.currency===c?'selected':'')+'>'+c+'</option>').join('')+'</select></label></div><button>Save published award</button></form></details>'
        : "") +
      competitors +
      Object.entries(a.awards)
        .map(
          ([k, x]) =>
            "<details><summary>" +
            esc(
              x.firm +
                " · " +
                x.id +
                " · " +
                cash(x.amount, x.currency) +
                (x.basis ? " · selected" : ""),
            ) +
            "</summary><p>" +
            esc([x.agency, x.start, x.end, x.scope].join(" · ")) +
            '</p><a href="' +
            esc(x.url) +
            '" target="_blank" rel="noopener noreferrer">Inspect source ↗</a><p>' +
            esc(x.basis || "Excluded from pricing") +
            "</p>" +
            (state.admin
              ? '<button data-remove="' +
                k +
                '">Remove award</button>' +
                (x.currency === r.currency
                  ? '<form id="verify' +
                    k +
                    '">' +
                    input(
                      "months" + k,
                      "Verified months of work",
                      x.months,
                      "number",
                      true,
                    ) +
                    input(
                      "scale" + k,
                      "Comparable scope as % of award scope",
                      (x.scale || 10000) / 100,
                      "text",
                      true,
                    ) +
                    input(
                      "basis" + k,
                      "Document comparable work, pricing basis, options and adjustments",
                      x.basis,
                      "long",
                      true,
                    ) +
                    check(
                      "consent",
                      "I checked this amount, term and scope against the published record",
                    ) +
                    "<button>Use as comparable</button></form>"
                  : "<p>Excluded due to currency.</p>")
              : "") +
            "</details>",
        )
        .join("");
    bind("lookupForm", (f) =>
      save({ op: "lookup", keyword: f.keyword, consent: !!f.consent }),
    );
    bind("awardForm", (f) => save({ ...f, op: "award" }));
    desk
      .querySelectorAll("[data-remove]")
      .forEach(
        (b) =>
          (b.onclick = () =>
            protect(() => save({ op: "remove", key: b.dataset.remove }), b)),
      );
    for (const k of Object.keys(a.awards))
      bind("verify" + k, (f) =>
        save({
          op: "verify",
          key: k,
          consent: !!f.consent,
          months: f["months" + k],
          scale: bps(f["scale" + k]),
          basis: f["basis" + k],
        }),
      );
  }
  function bps(n) {
    if (!/^\d+(\.\d{1,2})?$/.test(n))
      throw Error("Enter a nonnegative percentage with up to two decimals.");
    return String(Math.round(Number(n) * 100));
  }
  const price = a.price,
    cfg = a.settings || {};
  const priceTable = price
    ? gridTable(
        [
          "Scenario",
          "Offer",
          "Stressed contribution",
          "Margin",
          "Net if won after pursuit",
          "Break-even win rate",
          "Comparables below",
          "Modeled lead (points)",
          "Constraint check",
        ],
        price.rows.map((x) => [
          x.name,
          fmt(x.price),
          fmt(x.contribution),
          x.margin + "%",
          fmt(x.after_pursuit),
          x.break_even === null ? "—" : x.break_even + "%",
          x.below + " of " + price.n,
          x.lead ?? "—",
          x.feasible ? "Within limits" : "Outside limits",
        ]),
      )
    : "";
  if (tab === "Price to win") {
    body.innerHTML =
      box(
        "Price sensitivity · " + r.currency,
        "Test an offer against your costs, risk buffer and comparable awards. The floor is a margin constraint. Quartiles describe selected records and cannot predict an award.",
      ) +
      (state.admin
        ? '<form id="priceForm"><div class="split">' +
          input(
            "months",
            "Proposed performance months",
            cfg.months,
            "number",
            true,
          ) +
          input(
            "risk",
            "Cost overrun stress %",
            cfg.risk === undefined ? "" : cfg.risk / 100,
            "text",
            true,
          ) +
          input(
            "marginFloor",
            "Minimum contribution margin %",
            cfg.margin === undefined ? "" : cfg.margin / 100,
            "text",
            true,
          ) +
          input(
            "ceiling",
            "Buyer ceiling · leave blank if unknown",
            cfg.ceiling ? cfg.ceiling / 100 : "",
          ) +
          '</div><details><summary>Optional rival simulation</summary><p>Only for a two-offer scenario with linear technical weighting and lowest price divided by offer for price points. Enter hypothetical assumptions. No confidential competitor data. Leave rival price blank to omit.</p><div class="split">' +
          input(
            "rival_price",
            "Hypothetical competing total",
            cfg.rival_price ? cfg.rival_price / 100 : "",
          ) +
          input(
            "ours",
            "Our technical score / 100",
            cfg.ours === undefined ? "" : cfg.ours / 100,
          ) +
          input(
            "rival",
            "Rival technical score / 100",
            cfg.rival === undefined ? "" : cfg.rival / 100,
          ) +
          input(
            "price_weight",
            "Price weight %",
            cfg.price_weight === undefined ? "" : cfg.price_weight / 100,
          ) +
          "</div></details>" +
          input(
            "reason",
            "Pricing basis and assumptions",
            cfg.reason,
            "long",
            true,
          ) +
          '<button class="primary">Calculate scenarios</button></form>'
        : "") +
      (price
        ? box(
            "Stressed floor · " + fmt(price.floor),
            "Delivery " +
              fmt(price.cost) +
              " · Stressed cost " +
              fmt(price.stressed) +
              " · " +
              price.n +
              " verified comparisons. " +
              (cfg.rival_price
                ? price.target === null
                  ? "No finite cutoff under this scoring assumption. "
                  : "Strict score advantage up to " +
                    fmt(price.target) +
                    ". " +
                    (price.target < price.floor
                      ? "No offer satisfies both floor and score advantage. "
                      : "")
                : "") +
              (price.conflict
                ? "Ceiling below floor. Reconsider scope or decline."
                : price.market_gap
                  ? "Floor above the upper quartile. Review the cost structure."
                  : price.n < 3
                    ? "Select at least three comparisons to see price quartiles."
                    : ""),
            price.conflict || price.market_gap,
          ) + priceTable
        : "<p>Complete the capture plan, labor estimate and pricing assumptions first.</p>") +
      (price &&
      state.admin &&
      price.rows.some((x) => x.feasible && x.name !== "current")
        ? '<form id="adoptForm"><label>Scenario<select name="scenario">' +
          price.rows
            .filter((x) => x.feasible && x.name !== "current")
            .map(
              (x) =>
                '<option value="' +
                x.name +
                '">' +
                esc(x.name + " · " + fmt(x.price)) +
                "</option>",
            )
            .join("") +
          "</select></label>" +
          input(
            "rationale",
            "Why this offer is supportable",
            "",
            "long",
            true,
          ) +
          check(
            "approve",
            "I authorize replacing the planned offer and resetting publication and commercial approvals.",
          ) +
          "<button>Apply to capture plan</button></form>"
        : "");
    bind("priceForm", (f) =>
      save({
        op: "settings",
        months: f.months,
        risk: bps(f.risk),
        margin: bps(f.marginFloor),
        ceiling: f.ceiling,
        reason: f.reason,
        ...(f.rival_price
          ? {
              rival_price: f.rival_price,
              ours: bps(f.ours),
              rival: bps(f.rival),
              price_weight: bps(f.price_weight),
            }
          : {}),
      }),
    );
    bind("adoptForm", async (f) => {
      if (!f.approve) throw Error("Approval required.");
      action = "adopt_price";
      await sync({
        id: r.id,
        scenario: f.scenario,
        rationale: f.rationale,
        analysis_version: String(a.version),
        expected_price: String(
          price.rows.find((x) => x.name === f.scenario).price,
        ),
      });
      leaveDesk();
    });
  }
  if (tab === "Decision brief") {
    body.innerHTML =
      '<button id="brief" class="primary">Download private analysis</button><h3>Release blockers</h3>' +
      esc(
        [...r.capture.issues, ...r.registration_gaps].join(" · ") ||
          "Confirm current approval and deadline.",
      ) +
      "<h3>Independent challenge</h3>" +
      esc(
        p.complete
          ? "Revisit rows " +
              (p.revisit.join(", ") || "none flagged") +
              " · " +
              p.paired +
              " of " +
              p.total +
              " rows covered"
          : "No complete paired evaluation",
      ) +
      reviewRows(r) +
      "<h3>Historical decisions</h3>" +
      statsTable +
      "<h3>Public recipient comparisons</h3>" +
      competitors +
      "<h3>Price sensitivity</h3>" +
      (priceTable || "Pending inputs") +
      "<p>" +
      esc(a.adopted?.rationale) +
      "</p>";
    $("brief").onclick = () =>
      download(
        "INTERNAL-" + r.id + ".json",
        JSON.stringify(
          {
            classification: "Internal only",
            pursuit: r.title,
            analysis: a,
            panel: p,
            review: r.improvements,
            blockers: r.capture.issues,
            registration: r.registration_gaps,
          },
          null,
          2,
        ),
      );
  }
}
