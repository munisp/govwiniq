$("matches").onclick = () => protect(recommended, $("matches"));
async function recommended() {
  showDesk("Recommended opportunities", "<p>Checking your saved searches…</p>");
  const r = await fetch("/market?recommend=1", { cache: "no-store" });
  if (!r.ok)
    throw Error(
      {
        402: "Active subscription required.",
        403: "Operator access required.",
      }[r.status] || "Could not load recommendations.",
    );
  const m = await r.json();
  if (desk.hidden) return;
  showDesk(
    "Recommended opportunities",
    `
 <div class="hero">
 <h3>Search by capability</h3>
 <p>Choose a skill to prepare a daily search. Check the keywords and publishers before saving. Use public search terms only.</p>
 ${m.skills.map((k, i) => '<button data-suggest="' + i + '">' + esc(k) + "</button>").join("") || "<p>Add your capabilities or tag a past project to get started.</p>"}
 <div class="actions"><button id="editSkills">Edit capabilities</button><button id="editProjects">Add past work</button><button id="manageSearch">Find tenders</button></div>
 </div>
 <h3>${m.total} potential matches across saved searches</h3>
 <p>Showing up to 100 untracked notices. Confirm the deadline, registration, eligibility and current requirements with the buyer.</p>
 <details><summary>How matching works</summary><p>Each distinct capability or past project skill adds 20 points up to 60. Project references add 10 per supported skill up to 20. Title and exact NAICS matches add 10 each. Partner skills earn no points. Results from incomplete checks appear last. Points measure keyword overlap only. They cannot predict an award.</p></details>
 <div class="actions">${check("proofOnly", "With past work")}${check("datedOnly", "Known deadline")}</div>
 <div id="matchList"></div>`,
  );
  $("editSkills").onclick = () => {
    leaveDesk();
    show("profile");
  };
  $("editProjects").onclick = () => {
    leaveDesk();
    show("library");
  };
  function start(term = "") {
    currentWatch = "";
    protect(() => finder(term));
  }
  $("manageSearch").onclick = () => start();
  desk
    .querySelectorAll("[data-suggest]")
    .forEach(
      (b) =>
        (b.onclick = () => start(m.skills[b.dataset.suggest].slice(0, 110))),
    );
  function renderMatches() {
    $("matchList").innerHTML =
      m.results
        .map((x, i) => {
          if (
            (desk.querySelector("[name=proofOnly]").checked && !x.supported) ||
            (desk.querySelector("[name=datedOnly]").checked && !x.due)
          )
            return "";
          return `<article class="result">
 <span class="tag">${x.points} fit points</span>
 <span class="tag ${x.due ? "" : "warn"}">${x.due ? "Due " + esc(x.due) : "Verify deadline"}</span>
 ${x.checked ? "" : '<span class="tag warn">Incomplete publisher check</span>'}
 ${x.lead ? '<span class="tag warn">Indexed lead</span>' : ""}
 <h3>${esc(x.title)}</h3>${esc([x.buyer, x.place, x.source.toUpperCase(), x.naics, x.setaside].filter(Boolean).join(" · "))}
 <ul>${x.evidence.map((e) => "<li><strong>" + esc(e.skill) + "</strong> · " + esc(e.term) + " in " + esc(e.field) + " · " + (e.projects.length ? "Past work — " + esc(e.projects.join(", ")) : "Add supporting evidence") + "</li>").join("")}</ul>
 ${x.teaming.map((e) => "<p>Partner only · " + esc(e.skill) + " — confirm availability with " + esc(e.partners.join(", ")) + "</p>").join("")}
 <p class="muted">${esc(x.body)}</p>
 <button class="primary" data-review="${i}">Review solicitation</button>
 ${x.url ? '<a target="_blank" rel="noreferrer" href="' + esc(x.url) + '">Publisher ↗</a>' : ""}
 </article>`;
        })
        .join("") ||
      "<p>No matching notices here yet. Review filters or add a saved search above.</p>";
    desk.querySelectorAll("[data-review]").forEach(
      (b) =>
        (b.onclick = () => {
          const x = m.results[b.dataset.review];
          currentWatch = x.watch;
          intake(x, recommended);
        }),
    );
  }
  desk.querySelector("[name=proofOnly]").onchange = desk.querySelector("[name=datedOnly]").onchange = renderMatches;
  renderMatches();
}
