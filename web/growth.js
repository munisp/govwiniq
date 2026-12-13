$("growth").onclick = () => protect(() => growthDesk(), $("growth"));
async function growthDesk(
  tab = "Director",
  subject = selected,
  spread = 15,
  updated = null,
) {
  const r = state.rows.find((x) => x.id === subject) || state.rows[0];
  const a =
    updated ||
    (await strategyAPI(
      "/growth?subject=" +
        encodeURIComponent(r?.id || "") +
        "&spread=" +
        spread,
    ));
  if (a.rev !== state.rev)
    throw Error("Workspace changed. Reload before continuing.");
  const tabs = [
    "Director",
    "Knowledge",
    "Forecasts",
    "War room",
    "Win estimate",
    "Pricing",
    "Rehearsal",
    "Partners",
    "Lessons",
  ];
  const go = (name, id = r?.id) => protect(() => growthDesk(name, id, spread));
  const choice = (x, y) =>
    '<option value="' + esc(x) + '">' + esc(y) + "</option>";
  const pct = (n) => (n == null ? "—" : (n * 100).toFixed(1) + "%");
  const interval = (x) => x?.wilson95?.map(pct).join(" – ") || "—";
  const required = (key, title, v = "", type = "text") =>
    input(key, title, v, type, true);
  const submit = (label) =>
    '<button class="primary">' + esc(label) + "</button>";
  showDesk(
    "Growth desk",
    `<div class="actions" id="growthNav">${tabs.map((k) => '<button data-area="' + k + '" class="' + (k === tab ? "primary" : "") + '">' + k + "</button>").join("")}</div>
 <label>Selected pursuit<select id="growthSubject">${state.rows.map((x) => choice(x.id, x.title)).join("")}</select></label>
 <section id="growthContent"></section>`,
  );
  const content = $("growthContent");
  if (r) $("growthSubject").value = r.id;
  $("growthSubject").onchange = (e) => go(tab, e.target.value);
  desk
    .querySelectorAll("[data-area]")
    .forEach((b) => (b.onclick = () => go(b.dataset.area)));
  function bind(id, fn) {
    const f = $(id);
    if (f)
      f.onsubmit = (e) => {
        e.preventDefault();
        protect(() => fn(Object.fromEntries(new FormData(f))), e.submitter);
      };
  }
  async function post(op, fields) {
    const res = await strategyAPI("/growth", {
      ...fields,
      op,
      rev: state.rev,
      version: a.version,
      subject: r?.id || "",
      spread,
    });
    await growthDesk(tab, r?.id, spread, res);
  }
  function imports(kind, head) {
    if (!state.admin) return;
    content.insertAdjacentHTML(
      "beforeend",
      `<details><summary>Import approved ${kind} CSV</summary>
 <p>Use this header. Quote fields containing commas. Up to 250 rows per file.</p><pre>${esc(head)}</pre>
 <form id="bulk"><input type="file" id="recordsFile" accept=".csv" required><label class="check"><input type="checkbox" required>These records are approved for this workspace.</label>${submit("Import")}</form></details>`,
    );
    bind("bulk", async () => {
      const f = $("recordsFile").files[0];
      if (f.size > 500000) throw Error("Split this file into smaller batches.");
      const csv = await f.text();
      action = kind;
      await sync({ csv, consent: "yes" });
      await growthDesk(tab, r?.id);
    });
  }
  if (tab === "Director") {
    const leads = a.brief.work;
    content.innerHTML = `<div class="hero"><label>LIVE BRIEF · ${a.brief.day}</label><h2>${leads.length} active pursuits · ${a.signals.length} upcoming signals</h2>
 <p>Review the next action for each pursuit. Open the agent queue for background drafts.</p>
 <div class="actions"><button id="agentLink">Agent queue</button><button id="briefFile">Download current brief</button>${a.daily.day ? '<button id="morning">Saved brief · ' + esc(a.daily.day) + "</button>" : ""}</div></div>
 ${leads.map((x) => '<div class="result"><button class="right" data-room="' + esc(x.id) + '">Review</button><label>' + esc(x.due + " · " + x.owner) + "</label><h3>" + esc(x.name) + "</h3>" + esc(x.next) + "</div>").join("") || "<p>Create a pursuit or start with Forecasts.</p>"}`;
    if (a.daily.recommendations?.length)
      content.insertAdjacentHTML(
        "afterbegin",
        "<h3>Top leads · " +
          esc(a.daily.day) +
          "</h3>" +
          gridTable(
            ["Title", "Source", "Fit", "Deadline", "Check"],
            a.daily.recommendations.map((x) => [
              x.title,
              x.source,
              x.points,
              x.due || "Verify",
              x.checked ? "Checked" : "Partial",
            ]),
          ) +
          '<button id="leadLink">Review recommendations</button>',
      );
    if ($("leadLink")) $("leadLink").onclick = () => protect(recommended);
    $("agentLink").onclick = () => {
      leaveDesk();
      $("jobs").click();
    };
    $("briefFile").onclick = () =>
      download("live-brief.json", JSON.stringify(a.brief, null, 2));
    if ($("morning"))
      $("morning").onclick = () =>
        download("daily-brief.json", JSON.stringify(a.daily, null, 2));
    desk
      .querySelectorAll("[data-room]")
      .forEach((b) => (b.onclick = () => go("War room", b.dataset.room)));
  } else if (tab === "Knowledge") {
    content.innerHTML =
      '<h2>Corporate evidence by skill</h2><p>Link a project, person, partner, certificate or vehicle to each skill. Check the source before reusing evidence. Only project tags count as past work.</p><input type="search" placeholder="Filter by skill or record" id="skillQuery"><div id="links"></div>';
    const rows = Object.entries(a.knowledge).flatMap(([k, v]) =>
      v.map((z) => [k, z.kind, z.name, z.source]),
    );
    const filter = () =>
      ($("links").innerHTML = gridTable(
        ["Skill", "Type", "Record", "Reference"],
        rows.filter((v) =>
          v
            .join(" ")
            .toLowerCase()
            .includes($("skillQuery").value.toLowerCase()),
        ),
      ));
    if (a.trace)
      content.insertAdjacentHTML(
        "afterbegin",
        "<h3>Evidence candidates by requirement</h3><p>Review each match in the source. A blank project column flags a possible evidence gap.</p>" +
          gridTable(
            [
              "Row",
              "Skills",
              "Projects",
              "People",
              "Credentials / vehicles",
              "Partners",
            ],
            a.trace.map((x) => [
              "R" + x.number,
              ...[
                x.skills,
                x.projects,
                x.people,
                x.credentials,
                x.partners,
              ].map((v) => v.join(", ") || "—"),
            ]),
          ),
      );
    $("skillQuery").oninput = filter;
    filter();
    imports("knowledge", "kind,name,skills,proof,source");
    if (state.admin) {
      content.insertAdjacentHTML(
        "beforeend",
        `<details><summary>Extract evidence from a document</summary>
      <p>Use an approved PDF, DOCX or text file up to 2 MB. The original is processed in memory. Only the record you approve below is saved.</p>
      <form id="readEvidence"><input type="file" id="evidenceFile" required accept=".pdf,.docx,.txt"><label class="check"><input type="checkbox" required>I have permission to process this file.</label>${submit("Extract text")}</form>
      <div id="previewEvidence"></div></details>`,
      );
      bind("readEvidence", async () => {
        const file = $("evidenceFile").files[0];
        if (file.size > 2000000) throw Error("File exceeds 2 MB.");
        $("previewEvidence").innerHTML = "";
        const data = await new Promise((resolve, reject) => {
          const reader = new FileReader();
          reader.onload = () => resolve(reader.result.split(",")[1]);
          reader.onerror = reject;
          reader.readAsDataURL(file);
        });
        const result = await market({
          op: "extract",
          consent: true,
          ext: file.name.split(".").pop().toLowerCase(),
          data,
        });
        $("previewEvidence").innerHTML =
          `<pre class="scroll">${esc(result.full)}</pre>
        <form id="evidenceSave"><label>Record type<select name="kind">${["project", "person", "certificate", "vehicle", "partner"].map((k) => choice(k, k)).join("")}</select></label>
        ${required("recordName", "Record name")}${required("tags", "Skills separated by commas")}${required("excerpt", "Copy a verified passage exactly, up to 3,000 characters", "", "long")}${required("citation", "Reference and page", file.name.slice(0, 160))}${submit("Save approved evidence")}</form>`;
        bind("evidenceSave", async (v) => {
          if (!v.excerpt.trim() || !result.full.includes(v.excerpt.trim()))
            throw Error("Use an exact passage from the extracted text.");
          const fields = [
            v.kind,
            v.recordName,
            v.tags,
            v.excerpt,
            v.citation + " · SHA256 " + result.key,
          ];
          const line = fields
            .map((s) => '"' + s.replaceAll('"', '""') + '"')
            .join(",");
          action = "knowledge";
          await sync({
            csv: "kind,name,skills,proof,source\n" + line,
            consent: "yes",
          });
          await growthDesk(tab, r?.id);
        });
      });
    }
  } else if (tab === "Forecasts") {
    content.innerHTML = `<h2>Global forecast · next 36 months</h2><p>Plan dates and award end dates are leads. Verify procurement timing and funding with the buyer.</p>
 <div class="actions"><button id="allSources">Search publishers</button><button id="trackAward">Track award</button><button id="africaHub">Africa search</button><button id="earlyHub">Track early signals</button></div>
 <input type="search" id="geo" placeholder="Country, language or buyer"><div id="forecasts"></div>`;
    $("allSources").onclick = () => protect(() => finder());
    $("earlyHub").onclick = () =>
      protect(async () => {
        currentWatch = "";
        await finder();
        for (const key of ["early", "plans"])
          desk.querySelector("[name=pub_" + key + "]").checked = true;
        desk.querySelector("[name=daily]").checked = true;
      });
    $("africaHub").onclick = () =>
      protect(async () => {
        currentWatch = "";
        await finder();
        desk.querySelector("[name=africa]").checked = true;
        for (const key of ["afdb", "plans", "regional"])
          desk.querySelector("[name=pub_" + key + "]").checked = true;
      });
    $("trackAward").onclick = () => {
      leaveDesk();
      show("recompete");
    };
    const filter = () => {
      $("forecasts").innerHTML =
        a.signals
          .map((x, i) => [x, i])
          .filter(([x]) =>
            [x.name, x.holder, x.place, x.language]
              .join(" ")
              .toLowerCase()
              .includes($("geo").value.toLowerCase()),
          )
          .map(
            ([x, i]) =>
              `<div class="result"><span class="tag">${x.fit} fit points</span> ${esc(x.end)} · ${x.days} days<h3>${esc(x.name)}</h3>${esc([x.holder, x.place, x.language].filter(Boolean).join(" · "))}<p>${esc(x.basis)} · ${esc(x.source)}</p><strong>${esc(x.action)}</strong> <button data-signal="${i}">Prepare search</button></div>`,
          )
          .join("") ||
        "<p>Track an award or import a procurement plan to start.</p>";
      desk.querySelectorAll("[data-signal]").forEach(
        (b) =>
          (b.onclick = () =>
            protect(async () => {
              currentWatch = "";
              const x = a.signals[b.dataset.signal];
              await finder(x.name.slice(0, 110));
              $("place").value = x.place || "";
            })),
      );
    };
    $("geo").oninput = filter;
    filter();
    imports("signals", "name,buyer,country,language,expected,source");
  } else if (tab === "Lessons") {
    const l = a.learning;
    content.innerHTML = `<h2>${l.overall.wins} wins from ${l.overall.awards} decisions</h2><p>Debrief keyword themes can overlap. Validate each against the original feedback.</p>${gridTable(["Loss theme", "Mentions", "Suggested change"], l.themes)}${gridTable(
      ["Buyer", "Decisions", "Wins", "Rate", "95% interval"],
      l.agencies.map((x) => [
        x.agency,
        x.awards,
        x.wins,
        pct(x.rate),
        interval(x),
      ]),
    )}`;
  } else if (tab === "Partners") {
    const c = a.own || {};
    content.innerHTML = `<h2>Subscriber partner directory</h2><p>These are self-reported listings. Verify credentials, conflicts and availability independently. Matching uses the selected scope.</p>
 ${gridTable(
   ["Company", "Market", "Skills", "Shared terms", "Contact", "Expires"],
   a.partners.map((x) => [
     x.company,
     x.country,
     x.skills,
     x.overlap.join(", "),
     x.contact,
     x.expires,
   ]),
 )}
 ${state.admin ? '<form id="publish"><h3>Your listing</h3>' + ["company", "country", "skills", "contact"].map((k) => required(k, k, c[k])).join("") + '<label class="check"><input required type="checkbox">I authorize sharing these four fields for 90 days. Republishing retires existing room access and partner checks.</label>' + submit("Publish listing") + "</form>" + (a.own ? '<button id="withdraw">Withdraw listing</button>' : "") : ""}`;
    if (state.admin)
      await teamRooms(content, () => growthDesk("Partners", r?.id));
    bind("publish", (v) => post("publish", { ...v, consent: true }));
    if ($("withdraw"))
      $("withdraw").onclick = () => protect(() => post("withdraw", {}));
  } else if (!r || !a.current) {
    content.innerHTML =
      "<p>Select an active pursuit with a current notice.</p>";
  } else if (tab === "War room") {
    content.innerHTML = `<h2>Six review teams</h2><p>Assignments and practice history reset on a new solicitation version. Recheck them after edits. Existing release controls still apply.</p>
 <div class="actions"><button id="openPursuit">Open pursuit</button><button id="openStrategy">Evaluator panel</button></div>
 ${Object.entries(a.checks)
   .map(
     ([team, v]) =>
       '<div class="result"><h3>' +
       esc(team) +
       "</h3>" +
       esc(
         a.owners[team]
           ? a.owners[team].owner + " · " + a.owners[team].due
           : "Unassigned",
       ) +
       "<p>" +
       esc(v.join(" • ") || "Automated checks clear. Confirm independently.") +
       "</p></div>",
   )
   .join("")}
 ${
   state.admin
     ? '<form id="assign"><label>Team<select name="team">' +
       Object.keys(a.checks)
         .map((k) => choice(k, k))
         .join("") +
       "</select></label>" +
       required("owner", "Owner") +
       required("due", "Review date", "", "date") +
       submit("Assign") +
       "</form>"
     : ""
 }`;
    $("openPursuit").onclick = () => {
      selected = r.id;
      $("filter").selectedIndex = 0;
      $("search").value = "";
      leaveDesk();
    };
    $("openStrategy").onclick = () => protect(() => strategyPage(r));
    bind("assign", (v) => post("assign", v));
  } else if (tab === "Win estimate") {
    const p = a.probability;
    content.innerHTML = `<div class="hero"><label>HISTORICAL COHORT ESTIMATE</label><h2>${p.estimate == null ? "Estimate withheld" : pct(p.estimate)}</h2>${esc(p.reason)}</div><p>Based on the same buyer and pre-submission rating band, split at 80 points. Confirm imported scores use the same rubric. An estimate cannot guarantee an award.</p>
 ${gridTable(["Comparable decisions", "Training", "Holdout", "Brier score", "Validation gap", "Historical rate interval"], [[p.sample?.awards || 0, p.training, p.validation, p.brier, pct(p.gap), interval(p.sample)]])}<button id="addHistory">Benchmark historical bids</button>`;
    $("addHistory").onclick = () =>
      protect(() => strategyPage(r, "Historical bids"));
  } else if (tab === "Pricing") {
    const money = (n) => cash(n, r.currency);
    content.innerHTML = `<h2>Competitive price simulation</h2><p>2,000 two-offer scenarios vary rival price around your assumption and delivery cost between base and stressed estimates. Ties lose. The lead share is a sensitivity measure. Net contribution includes pursuit cost in every draw.</p>
 <form id="simulate">${required("spread", "Rival price range ± % (0–80)", spread, "number")}${submit("Simulate")}</form>
 ${
   a.sim.length
     ? gridTable(
         ["Scenario", "Offer", "Share ahead", "Mean net"],
         a.sim.map((x) => [
           x.name,
           money(x.price),
           x.lead_pct + "%",
           money(x.net),
         ]),
       )
     : "<p>Set a plan, labor, margin and rival assumptions. Only feasible offers appear.</p>"
 }<button id="assumptions">Edit price assumptions</button>`;
    $("assumptions").onclick = () =>
      protect(() => strategyPage(r, "Price to win"));
    bind("simulate", (v) => growthDesk(tab, r.id, Number(v.spread)));
  } else if (tab === "Rehearsal") {
    content.innerHTML = `<h2>Oral evaluation practice</h2><form id="practice"><label>Requirement<select id="question" name="number">${r.matrix.map((x, i) => choice(i + 1, "R" + (i + 1) + " · " + (x.evaluation?.factor || "Technical"))).join("")}</select></label><p id="promptText"></p><label>Evaluator<select id="lens"><option>Technical</option><option>Program manager</option><option>Commercial</option><option>Compliance</option></select></label><button type="button" id="speak">Read question locally</button><button type="button" id="clock">Start 90 seconds</button>
 ${required("answer", "Answer or paste your transcript", "", "long")}<button type="button" id="dictate" hidden>Dictate locally</button><p>Only keyword feedback and the speaker ID are saved. Check factual accuracy with a reviewer.</p>${submit("Evaluate answer")}</form>
 ${a.sessions
   .map(
     (x) =>
       '<div class="result"><label>R' +
       x.number +
       " · " +
       esc(x.actor) +
       "</label><p>" +
       esc(
         Object.entries(x.checks)
           .map(([k, v]) => k + " " + (v ? "✓" : "—"))
           .join(" · "),
       ) +
       "</p>Terms to review · " +
       esc(x.missing.join(", ") || "None") +
       "<h3>" +
       esc(x.follow) +
       "</h3></div>",
   )
   .join("")}`;
    const ask = () => {
      $("promptText").textContent =
        {
          Technical:
            "How will you meet this requirement and demonstrate success? ",
          "Program manager":
            "Who owns delivery and what happens if a milestone slips? ",
          Commercial: "What assumptions drive your price and delivery risk? ",
          Compliance: "Which approved evidence shows compliance? ",
        }[$("lens").value] + r.matrix[Number($("question").value) - 1].body;
    };
    $("lens").onchange = $("question").onchange = ask;
    $("speak").onclick = () =>
      protect(async () => {
        const voice = window.speechSynthesis
          ?.getVoices()
          .find((v) => v.localService && v.lang.startsWith("en"));
        if (!voice)
          throw Error(
            "No local English voice available. Use the displayed question.",
          );
        const msg = new SpeechSynthesisUtterance($("promptText").textContent);
        msg.voice = voice;
        speechSynthesis.cancel();
        speechSynthesis.speak(msg);
      });
    ask();
    $("clock").onclick = (e) => {
      const btn = e.target;
      btn.disabled = true;
      const until = Date.now() + 90000;
      const timer = setInterval(() => {
        const left = Math.max(0, Math.ceil((until - Date.now()) / 1000));
        btn.textContent = left + " seconds left";
        if (!btn.isConnected || !left) {
          clearInterval(timer);
          btn.disabled = false;
        }
      }, 250);
    };
    const Recognition =
      window.SpeechRecognition || window.webkitSpeechRecognition;
    if (Recognition && "processLocally" in Recognition.prototype) {
      const start = $("dictate");
      start.hidden = false;
      const rec = new Recognition();
      rec.processLocally = true;
      rec.lang = "en-US";
      rec.onresult = (event) => {
        if (start.isConnected) {
          $("answer").value += " " + event.results[0][0].transcript;
          $("answer").dispatchEvent(new Event("input"));
        }
      };
      rec.onerror = () => {
        if (start.isConnected)
          problem(Error("Local dictation unavailable. Enter a transcript."));
      };
      rec.onend = () => {
        start.disabled = false;
        start.textContent = "Dictate locally";
      };
      start.onclick = () =>
        protect(async () => {
          rec.start();
          start.disabled = true;
          start.textContent = "Listening…";
          const timer = setInterval(() => {
            if (!start.isConnected || !start.disabled) {
              clearInterval(timer);
              if (!start.isConnected) rec.abort();
            }
          }, 250);
        });
    }
    bind("practice", (v) => post("practice", v));
    if (state.advisor_enabled) {
      const controls = await strategyAPI(
        "/advisor?subject=" + encodeURIComponent(r.id) + "&number=1",
      );
      if (!content.isConnected) return;
      $("practice").insertAdjacentHTML(
        "afterend",
        `<form id="livePanel"><h3>Model interview</h3><label>Panelist<select name="provider">${Object.entries(
          controls.providers,
        )
          .map(([k, v]) => choice(k, v))
          .join("")}</select></label>
      <label class="check"><input name="consent" type="checkbox" required>I authorize sending the selected requirement, evaluator role and current transcript to this model. Each question uses one request.</label>
      <button class="primary">Ask a follow-up</button><div id="followup"></div></form>`,
      );
      const reset = () => {
        $("livePanel").elements.consent.checked = false;
      };
      for (const e of [
        $("lens"),
        $("question"),
        $("answer"),
        $("livePanel").elements.provider,
      ])
        e.addEventListener("input", reset);
      bind("livePanel", async (v) => {
        const number = Number($("question").value),
          lens = $("lens").value,
          answer = $("answer").value;
        reset();
        const feedback = await strategyAPI("/interview", {
          subject: r.id,
          number,
          lens,
          answer,
          rev: state.rev,
          provider: v.provider,
          consent: v.consent === "on",
        });
        if (
          !content.isConnected ||
          number !== Number($("question").value) ||
          lens !== $("lens").value ||
          answer !== $("answer").value
        )
          return;
        $("followup").innerHTML =
          "<p>" +
          esc(feedback.model) +
          "</p><strong>" +
          esc(feedback.answer) +
          '</strong><button type="button" id="continueOral">Use follow-up question</button>';
        $("continueOral").onclick = () => {
          $("promptText").textContent = feedback.answer;
          $("answer").value = "";
          $("followup").innerHTML = "";
          reset();
        };
      });
    }
  }
}

async function teamRooms(content, refresh) {
  const data = await strategyAPI("/teaming");
  if (!content.isConnected) return;
  const title = (id) => data.partners.find((p) => p.id === id)?.name;
  const submit = (op, fields, b) =>
    protect(async () => {
      await strategyAPI("/teaming", { ...fields, op });
      await refresh();
    }, b);
  const consent = (msg) =>
    '<label class="check"><input type="checkbox" name="consent" required>' +
    esc(msg) +
    "</label>";
  const action = (op, label) =>
    '<button type="button" data-command="' + op + '">' + label + "</button>";
  content.insertAdjacentHTML(
    "beforeend",
    `<h2>Private diligence and joint drafts</h2><p>Only administrators participate. Check the legal entity, qualifications, exclusions and conflicts against original sources. Evidence references stay private. Only invitation titles and explicitly shared passages are sent to the other organization.</p>
 ${data.partners
   .map(
     (
       p,
       i,
     ) => `<details data-peer="${i}"><summary>${esc(p.name)} · ${p.check ? "Checked through " + esc(p.check.expires) : "Review needed"}</summary>
 ${p.check ? "<p>" + esc(p.check.evidence) + "</p>" + action("revoke", "Revoke verification") : '<form data-op="verify">' + '<label>Optional SAM lookup · valid for up to seven calendar days<input name="uei" pattern="[a-zA-Z0-9]{12}" placeholder="12-character UEI"></label><label>Private verification reference<input name="evidenceRef" required></label><label>Valid through<input name="expires" type="date" required></label>' + consent("I checked credentials and conflicts, found no disqualifying issue and authorize SAM lookup if I entered a UEI.") + "<button>Record review</button></form>"}
 ${p.check && data.listed && !data.rooms.some((x) => x.peer === p.id) ? '<form data-op="invite">' + '<label>Shared project title<input name="title" required></label>' + consent("Share this title with the selected partner.") + "<button>Invite partner</button></form>" : ""}</details>`,
   )
   .join("")}
 ${data.rooms
   .map(
     (
       x,
       i,
     ) => `<div class="result" data-room-index="${i}"><h3>${esc(x.title)} · ${esc(title(x.peer))}</h3><p>${esc(x.state)} · ${x.verified ? "Both verifications recorded" : "Waiting for both verifications"}</p>
 ${x.incoming && x.verified && x.state === "Pending" ? '<form data-op="accept">' + consent("I approve this shared workspace.") + "<button>Accept invitation</button></form>" : ""}
 ${x.verified && x.state === "Active" ? '<form data-op="share">' + '<label>Draft passage<textarea name="passage" required></textarea></label>' + consent("Release this passage to the named partner.") + "<button>Share draft</button></form>" : ""}
 ${x.entries.map((v) => "<p>" + esc(v.author) + " · " + esc(new Date(v.at * 1000).toLocaleString()) + "</p><pre>" + esc(v.body) + "</pre>").join("")}
 ${action("end", "End collaboration")}</div>`,
   )
   .join("")}`,
  );
  for (const el of content.querySelectorAll("[data-peer],[data-room-index]")) {
    const room = data.rooms[el.dataset.roomIndex],
      base = room
        ? { room: room.id, version: room.version }
        : { listing: data.partners[el.dataset.peer].id };
    el.querySelectorAll("form").forEach(
      (f) =>
        (f.onsubmit = (e) => {
          e.preventDefault();
          const v = Object.fromEntries(new FormData(f));
          submit(
            f.dataset.op,
            {
              ...base,
              ...v,
              body: v.passage,
              evidence: v.evidenceRef,
              consent: v.consent === "on",
            },
            e.submitter,
          );
        }),
    );
    el.querySelectorAll("[data-command]").forEach(
      (b) =>
        (b.onclick = () => {
          if (confirm("Revoke access to shared drafts?"))
            submit(b.dataset.command, base, b);
        }),
    );
  }
}
