$("crm").onclick = () => protect(() => relationships(), $("crm"));
const crmNames = {
  account: "Account",
  contact: "Contact",
  deal: "Deal",
  case: "Case",
  task: "Task",
};
async function crmApi(path = "", body = null, key = crypto.randomUUID()) {
  const res = await fetch("/crm" + path, {
    method: body ? "POST" : "GET",
    headers: { "Content-Type": "application/json", "Idempotency-Key": key },
    cache: "no-store",
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!res.ok)
    throw Error(
      (await res.json().catch(() => ({}))).error ||
        {
          402: "An active subscription is required.",
          403: "This action requires additional permissions.",
          409: "Record changed. Refresh before saving.",
        }[res.status] ||
        "CRM unavailable",
    );
  return res.json();
}
async function relationships(
  tab = "Overview",
  id = "",
  newKind = "",
  parent = "",
  linked = "",
) {
  const data = await crmApi(),
    all = data.records,
    byId = new Map(all.map((x) => [x.id, x])),
    r = byId.get(id),
    base = byId.get(parent);
  const details = r ? await crmApi("?id=" + id) : null;
  if (details && details.record.version !== r.version)
    throw Error("Record changed. Refresh and try again.");
  const counts = data.counts;
  const go = (...args) => protect(() => relationships(...args));
  const when = (value) =>
    value ? new Date(value * 1000).toLocaleString() : "—";
  const btn = (k, v, label, primary = false) =>
    '<button type="button" data-' +
    k +
    '="' +
    esc(v) +
    '" class="' +
    (primary ? "primary" : "") +
    '">' +
    esc(label) +
    "</button>";
  const field = (k, title, value = "", type = "text", required = true) =>
    input("c_" + k, title, value, type, required);
  const list = (k, title, opts, v = "", optional = false) =>
    "<label>" +
    esc(title) +
    '<select id="c_' +
    k +
    '" name="c_' +
    k +
    '" ' +
    (optional ? "" : "required") +
    ">" +
    (optional ? '<option value="">None</option>' : "") +
    opts
      .map((o) => {
        const [key, label] = Array.isArray(o) ? o : [o, o];
        return (
          '<option value="' +
          esc(key) +
          '" ' +
          (key === v ? "selected" : "") +
          ">" +
          esc(label) +
          "</option>"
        );
      })
      .join("") +
    "</select></label>";
  const related = (item) => byId.get(item.account)?.name || "";
  const tabs = [
    "Overview",
    ...Object.keys(crmNames),
    "Overdue",
    "My queue",
    ...(state.admin ? ["Sync"] : []),
  ];
  const nav = tabs
    .map((k) =>
      btn("section", k, crmNames[k] ? crmNames[k] + "s" : k, k === tab),
    )
    .join("");
  const kinds = all.some((x) => x.kind === "account")
    ? Object.keys(crmNames)
    : ["account"];
  const create = kinds
    .map((k) => btn("create", k, "+ " + crmNames[k]))
    .join("");
  const stats = [
    ["Active cases", counts.open],
    ["Overdue", counts.overdue],
    ["My queue", counts.mine],
    ["Late responses", counts.late_response],
    ["Late resolutions", counts.late_resolution],
  ];
  showDesk(
    "CRM & cases",
    `<div id="crmRoot"><div class="actions">${nav}</div><div class="crmMetrics">${stats.map(([title, n]) => "<div><small>" + title + "</small><strong>" + (n || 0) + "</strong></div>").join("")}</div><div class="actions">${create}</div><div id="crmView"></div></div>`,
  );
  const root = $("crmRoot"),
    view = $("crmView");
  const form = (key, html, title = "Save") =>
    '<form id="' +
    key +
    '"><div class="split">' +
    html +
    '</div><button class="primary">' +
    title +
    "</button></form>";
  function bind(key, build) {
    const f = $(key);
    if (!f) return;
    let retry, payload;
    f.onsubmit = (e) => {
      e.preventDefault();
      protect(async () => {
        const v = Object.fromEntries(
          [...new FormData(f)].map(([k, value]) => [k.slice(2), value]),
        );
        const body = build(v);
        if (payload !== JSON.stringify(body)) {
          payload = JSON.stringify(body);
          retry = crypto.randomUUID();
        }
        const res = await crmApi("", body, retry);
        await relationships(body.kind || r.kind, res.id);
      }, e.submitter);
    };
  }
  function editor(kind, edit) {
    const x = edit ? r : {},
      isTask = kind === "task";
    const acc =
      x.account || base?.account || all.find((v) => v.kind === "account")?.id;
    const rowOpts = all
      .filter((v) => v.kind === "account")
      .map((v) => [v.id, v.name]);
    const sub = state.rows.map((v) => [v.id, v.title]);
    const contacts = (account) =>
      all
        .filter((v) => v.kind === "contact" && v.account === account)
        .map((v) => [v.id, v.name + " · " + v.email]);
    const pickContact = () =>
      list(
        "contact",
        "Contact",
        contacts(acc),
        base?.kind === "contact" ? base.id : "",
        true,
      );
    let html = field(
      "name",
      ["case", "task"].includes(kind) ? "Summary" : "Name",
      x.name,
    );
    if (!edit) {
      if (kind !== "account" && !(isTask && base))
        html += list("account", "Account", rowOpts, acc);
      if (["deal", "case", "task"].includes(kind) && !(isTask && base))
        html +=
          '<div id="chooseContact">' +
          pickContact() +
          "</div>" +
          list("subject", "Pursuit", sub, linked, true);
      html += field("owner", "Owner", base?.owner || data.actor);
    }
    if (data.types[kind])
      html += list("category", "Category", data.types[kind], x.category);
    if (kind === "account")
      html +=
        field("region", "Country or region", x.region) +
        field("website", "Website", x.website, "text", false);
    if (kind === "contact")
      html +=
        field("email", "Email", x.email, "email") +
        field("phone", "Phone", x.phone, "text", false) +
        field("role", "Role", x.role, "text", false) +
        check("c_blocked", "Do not contact", x.status === "Do not contact");
    if (kind === "deal")
      html +=
        field(
          "amount",
          "Estimated contract value",
          edit ? (x.amount / 100).toFixed(2) : "",
        ) +
        list("currency", "Currency", ["USD", "NGN"], x.currency) +
        field("expected", "Expected close", x.expected, "date") +
        (!edit
          ? list("stage", "Stage", Object.keys(data.stages).slice(0, -2))
          : "");
    if (kind === "case")
      html +=
        field("queue", "Team queue", x.queue || "Capture") +
        (!edit
          ? list(
              "priority",
              "Priority · first response / resolution",
              Object.entries(data.sla).map(([k, [a, b]]) => [
                k,
                k + " · " + a + "h / " + b + "h",
              ]),
              "Normal",
            )
          : "") +
        field("description", "Description", x.description, "long");
    if (isTask)
      html += field(
        "deadline",
        "Deadline · local time",
        x.deadline
          ? new Date(
              x.deadline * 1000 -
                new Date(x.deadline * 1000).getTimezoneOffset() * 60000,
            )
              .toISOString()
              .slice(0, 16)
          : "",
        "datetime-local",
      );
    view.innerHTML =
      "<h2>" +
      (edit ? "Edit " : "New ") +
      crmNames[kind].toLowerCase() +
      "</h2>" +
      (base && isTask ? "<p>Follow up on " + esc(base.name) + "</p>" : "") +
      form("crmEditor", html) +
      btn("section", tab, "Cancel");
    if ($("chooseContact"))
      $("c_account").onchange = (e) => {
        $("chooseContact").innerHTML = list(
          "contact",
          "Contact",
          contacts(e.target.value),
          "",
          true,
        );
      };
    bind("crmEditor", (v) => ({
      ...v,
      op: edit ? "edit" : "create",
      kind,
      id: x.id,
      version: x.version,
      blocked: v.blocked === "on",
      deadline: v.deadline ? new Date(v.deadline).toISOString() : undefined,
      account: base && isTask ? acc : v.account,
      parent: base && isTask ? base.id : "",
    }));
  }
  const item = (x) =>
    `<button class="crmItem" data-view="${esc(x.id)}"><span><small>${esc(crmNames[x.kind])} · ${esc(x.owner)}</small><b>${esc(x.name)}</b>${esc([x.kind === "account" ? x.region : related(x), x.queue, x.priority, x.email, x.kind === "deal" ? cash(x.amount, x.currency) : ""].filter(Boolean).join(" · "))}</span><span><mark class="${x.overdue ? "hot" : ""}">${esc(x.status)}</mark><small>${esc(x.due ? (x.overdue ? "Overdue · " : "Due · ") + when(x.due) : x.expected || "")}</small></span></button>`;
  const subOptions = state.rows.map((x) => [x.id, x.title]);
  if (newKind) editor(newKind, false);
  else if (tab === "Sync") {
    await crmSync(view, go);
  } else if (r) {
    const k = r.kind,
      closed = ["Closed", "Done"].includes(r.status);
    const props = [
      ["Account", related(r)],
      ["Owner", r.owner],
      ["Contact", byId.get(r.contact)?.name],
      ["Parent", byId.get(r.parent)?.name],
      ["Pursuit", state.rows.find((x) => x.id === r.subject)?.title],
      ["Category", r.category],
      ["Email", r.email],
      ["Phone", r.phone],
      ["Role", r.role],
      ["Region", r.region],
      ["Website", r.website],
      ["Queue", r.queue],
      ["Priority", r.priority],
      ["Escalation", r.escalation],
      ["Description", r.description],
      ["First response due", r.respond_by && when(r.respond_by)],
      ["Acknowledged", r.responded && when(r.responded)],
      ["Resolution due", r.resolve_by && when(r.resolve_by)],
      ["Resolved", r.resolved && when(r.resolved)],
      ["Resolution", r.resolution],
      ["Value", r.amount && cash(r.amount, r.currency)],
      ["Expected close", r.expected],
      ["Decision", r.reason],
      ["Due", r.deadline && when(r.deadline)],
    ];
    const relatedRows = all.filter(
      (x) =>
        x.id !== r.id &&
        (x.account === r.id || x.parent === r.id || x.contact === r.id),
    );
    view.innerHTML = `<div class="hero"><label>${esc(crmNames[k] + " · " + r.status + " · v" + r.version)}</label><h2>${esc(r.name)}</h2>
 <div class="actions">${!closed && r.status !== "Resolved" ? btn("edit", k, "Edit") : ""}${k !== "task" && !closed && r.status !== "Resolved" ? btn("child", "task", "Add follow-up") : ""}${k === "account" ? ["contact", "deal", "case"].map((v) => btn("child", v, "Add " + v)).join("") : btn("view", r.account, "View account")}${r.subject ? btn("pursuit", r.subject, "Open pursuit") : ""}</div>
 <div class="split">${props
   .filter((x) => x[1])
   .map(([title, v]) => "<p><b>" + title + "</b><br>" + esc(v) + "</p>")
   .join("")}</div></div>
 ${
   k === "case"
     ? form(
         "transition",
         list(
           "target",
           "Move to",
           data.flow[r.status].filter((x) => x !== "Closed" || state.admin),
         ) + field("note", "Decision or resolution", "", "long"),
         "Update case",
       )
     : ""
 }
 ${k === "deal" && (state.admin || !["Won", "Lost"].includes(r.status)) ? form("stage", list("stage", "Deal stage", Object.keys(data.stages), r.status) + field("reason", "Reason for win or loss", "", "text", false), "Update stage") : ""}
 ${k === "task" && !closed ? form("complete", field("note", "Completion note"), "Complete task") : ""}
 ${!closed ? "<details><summary>Reassign</summary>" + form("assign", field("owner", "Owner", r.owner) + (k === "case" ? field("queue", "Queue", r.queue) : "")) + "</details>" : ""}
 ${!r.subject && ["case", "deal"].includes(k) && !closed && subOptions.length ? "<details><summary>Link pursuit</summary>" + form("link", list("subject", "Pursuit", subOptions)) + "</details>" : ""}
 ${
   k === "case" &&
   state.admin &&
   ["Working", "Waiting", "New"].includes(r.status)
     ? "<details><summary>Change priority</summary>" +
       form(
         "priority",
         list(
           "priority",
           "Priority",
           Object.keys(data.sla).filter((x) => x !== r.priority),
         ) + field("note", "Reason for change"),
         "Change priority",
       ) +
       "</details>"
     : ""
 }
 <details open><summary>Log interaction or supporting evidence</summary>${form("activity", list("activity", "Type", data.activities) + field("note", "Note or evidence reference", "", "long"), "Log activity")}</details>
 ${relatedRows.length ? "<h3>Related records</h3>" + relatedRows.map(item).join("") : ""}
 <h3>Timeline</h3>${details.timeline.map((x) => '<div class="result"><small>' + esc(when(x.at) + " · " + x.actor + " · " + byId.get(x.id)?.name) + "</small><h3>" + esc(x.action) + "</h3>" + esc(x.note) + (Object.keys(x.changes).length ? "<details><summary>Changes</summary><pre>" + esc(JSON.stringify(x.changes, null, 2)) + "</pre></details>" : "") + "</div>").join("")}`;
    for (const op of [
      "transition",
      "priority",
      "stage",
      "assign",
      "activity",
      "link",
      "complete",
    ])
      bind(op, (v) => ({ ...v, op, id: r.id, version: r.version }));
  } else {
    const rows = all
      .filter((x) => !linked || x.subject === linked)
      .filter(
        (x) =>
          tab === "Overview" ||
          x.kind === tab ||
          (tab === "Overdue" && x.overdue) ||
          (tab === "My queue" && x.owner === data.actor && x.due),
      );
    rows.sort((a, b) => (a.due || Infinity) - (b.due || Infinity));
    view.innerHTML =
      (tab === "Overview" && !linked && Object.keys(data.totals).length
        ? "<h3>Deal forecast</h3>" +
          gridTable(
            ["Currency", "Open", "Stage-weighted", "Won"],
            Object.entries(data.totals).map(([k, v]) => [
              k,
              ...["open", "weighted", "won"].map((a) => cash(v[a], k)),
            ]),
          ) +
          "<p>Stage weights are planning assumptions. Lead 10%, qualified 30%, capture 50%, proposal 70%, submitted 85%.</p>"
        : "") +
      '<div class="split">' +
      field(
        "filter",
        "Search account, contact, queue or pursuit",
        "",
        "search",
        false,
      ) +
      list("status", "Status", ["All", ...new Set(rows.map((x) => x.status))]) +
      list("owner", "Owner", ["All", ...new Set(rows.map((x) => x.owner))]) +
      '</div><div id="crmRows"></div>';
    if (tab === "Overview" && !linked && Object.keys(data.queues).length)
      view.insertAdjacentHTML(
        "afterbegin",
        "<h3>Case service levels</h3>" +
          gridTable(
            ["Queue", "Active", "Overdue", "Resolved", "Resolved on time"],
            Object.entries(data.queues).map(([q, x]) => [
              q,
              x.active,
              x.overdue,
              x.resolved,
              x.resolved
                ? Math.round((100 * x.on_time) / x.resolved) + "%"
                : "—",
            ]),
          ),
      );
    if (linked)
      view.insertAdjacentHTML(
        "afterbegin",
        '<div class="hero">Pursuit · ' +
          esc(state.rows.find((x) => x.id === linked)?.title) +
          " " +
          btn("section", "Overview", "Clear filter") +
          "</div>",
      );
    const filter = () => {
      $("crmRows").innerHTML =
        rows
          .filter(
            (x) =>
              ($("c_status").value === "All" ||
                x.status === $("c_status").value) &&
              ($("c_owner").value === "All" ||
                x.owner === $("c_owner").value) &&
              [
                x.name,
                x.email,
                x.priority,
                x.queue,
                x.description,
                x.region,
                x.phone,
                related(x),
                state.rows.find((v) => v.id === x.subject)?.title,
              ]
                .join(" ")
                .toLowerCase()
                .includes($("c_filter").value.toLowerCase()),
          )
          .map(item)
          .join("") ||
        "<p>" +
          (all.length
            ? "No matching records."
            : "Start by creating a buyer, partner or customer account.") +
          "</p>";
    };
    $("c_status").onchange =
      $("c_owner").onchange =
      $("c_filter").oninput =
        filter;
    filter();
  }
  root.onclick = (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    const x = b.dataset;
    if (x.section) go(x.section);
    if (x.create) go(x.create, "", x.create, "", linked);
    if (x.view) go(byId.get(x.view).kind, x.view);
    if (x.edit) editor(x.edit, true);
    if (x.child) go(x.child, "", x.child, id);
    if (x.pursuit) {
      selected = x.pursuit;
      $("search").value = "";
      $("filter").selectedIndex = 0;
      leaveDesk();
    }
  };
}
async function crmSync(view, go) {
  const data = await crmApi("/import");
  const sources = data.sources.filter((x) => x !== "Microsoft");
  view.innerHTML = `<h2>Import contacts</h2><p>Preview up to 250 contacts per import. Matching email addresses update the same account. Existing opt-outs remain in force. This will create missing organizations as prospects.</p>
 <form id="crmImport"><label>Source<select id="crmSource">${sources.map((s) => "<option>" + esc(s) + "</option>").join("")}</select></label><div id="crmCsv"><pre>account,name,email,role,phone,blocked</pre><input type="file" id="crmFile" accept=".csv"></div><label class="check"><input type="checkbox" required>I am authorized to read and import these contacts.</label><button class="primary">Preview contacts</button></form><div id="crmPreview"></div>
 ${data.sources.includes("Microsoft") ? '<hr><h2>SharePoint and OneDrive</h2><button id="readLibrary">Browse approved folder</button><div id="filesList"></div>' : ""}
 <p>Salesforce, Dynamics and Microsoft document access appear when configured for this workspace.</p>`;
  if (data.runs.length)
    view.insertAdjacentHTML(
      "afterbegin",
      gridTable(
        ["Scheduled source", "Last result", "Created", "Updated", "Next check"],
        data.runs.map((x) => [
          x.source,
          x.report.status || "Running",
          x.report.created,
          x.report.updated,
          new Date(x.due * 1000).toLocaleString(),
        ]),
      ),
    );
  $("crmSource").onchange = () => {
    $("crmCsv").hidden = $("crmSource").value !== "CSV";
    $("crmPreview").innerHTML = "";
  };
  $("crmImport").onsubmit = (e) => {
    e.preventDefault();
    protect(async () => {
      const source = $("crmSource").value,
        f = $("crmFile").files[0];
      if (source === "CSV" && (!f || f.size > 500000))
        throw Error("Choose a CSV under 500 KB.");
      const { items, snapshot } = await crmApi("/import", {
        source,
        consent: true,
        op: "preview",
        csv: source === "CSV" ? await f.text() : undefined,
      });
      $("crmPreview").innerHTML =
        "<h3>" +
        esc(source) +
        " · " +
        items.length +
        " contacts</h3>" +
        gridTable(
          ["Account", "Name", "Email", "Role", "Phone", "Opt out"],
          items.map((x) => [
            x.account,
            x.name,
            x.email,
            x.role,
            x.phone,
            x.blocked ? "Yes" : "No",
          ]),
        ) +
        '<button id="applyImport">Import these contacts</button>';
      $("applyImport").onclick = () =>
        protect(async () => {
          const r = await crmApi("/import", {
            source,
            consent: true,
            op: "apply",
            snapshot,
            items,
          });
          $("crmPreview").innerHTML =
            "<p>" +
            r.accounts +
            " new accounts · " +
            r.created +
            " new contacts · " +
            r.updated +
            " updated · " +
            r.unchanged +
            ' unchanged</p><button id="reviewCRM">View contacts</button>';
          $("reviewCRM").onclick = () => go("contact");
        }, $("applyImport"));
    }, e.submitter);
  };
  if ($("readLibrary"))
    $("readLibrary").onclick = () =>
      protect(async () => {
        const get = (fields) =>
          crmApi("/import", { source: "Microsoft", consent: true, ...fields });
        const { files } = await get({});
        $("filesList").innerHTML =
          files
            .map(
              (f, i) =>
                '<button data-doc="' + i + '">' + esc(f.name) + "</button>",
            )
            .join("") + '<div id="crmDoc"></div>';
        view.querySelectorAll("[data-doc]").forEach(
          (b) =>
            (b.onclick = () =>
              protect(async () => {
                const f = files[b.dataset.doc],
                  doc = await get({ file: f.id, version: f.version });
                $("crmDoc").innerHTML =
                  '<pre class="scroll">' +
                  esc(doc.full) +
                  '</pre><form id="capturePassage">' +
                  input("refName", "Project name", "", "text", true) +
                  input("refSkills", "Skills", "", "text", true) +
                  input("refText", "Exact approved excerpt", "", "long", true) +
                  "<button>Approve for project library</button></form>";
                $("capturePassage").onsubmit = (e) => {
                  e.preventDefault();
                  protect(async () => {
                    const quote = $("refText").value.trim();
                    if (!quote || !doc.full.includes(quote))
                      throw Error("Select an exact passage.");
                    const cells = [
                      "project",
                      $("refName").value,
                      $("refSkills").value,
                      quote,
                      f.name.slice(0, 150) + " · SHA256 " + doc.key,
                    ];
                    action = "knowledge";
                    await sync({
                      consent: "yes",
                      csv:
                        "kind,name,skills,proof,source\n" +
                        cells
                          .map((s) => '"' + s.replaceAll('"', '""') + '"')
                          .join(","),
                    });
                    await growthDesk("Knowledge");
                  }, e.submitter);
                };
              }, b)),
        );
      }, $("readLibrary"));
}
