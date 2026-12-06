"use strict";

const view = document.getElementById("view");
const message = document.getElementById("announcement");
const header = document.getElementById("header-actions");
let session = null;
let surface = "review";
let demoMode = false;
let refreshTimer = null;

function node(tag, text, kind)
{
  const element = document.createElement(tag);
  if (text !== undefined) element.textContent = String(text);
  if (kind) element.className = kind;
  return element;
}

function group(...children)
{
  const element = node("div", undefined, "actions");
  element.append(...children);
  return element;
}

function card(title, kind = "")
{
  const section = node("section", undefined, "card " + kind);
  if (title) section.append(node("h2", title));
  return section;
}

function text(value, kind)
{
  return node("p", value, kind);
}

function say(value = "", bad = false)
{
  message.textContent = value;
  message.className = bad ? "error" : "";
}

function screen(...children)
{
  clearInterval(refreshTimer);
  view.replaceChildren(...children);
  document.getElementById("main").focus({preventScroll: true});
}

async function api(path, body)
{
  const options = {cache: "no-store", credentials: "same-origin"};
  if (body !== undefined)
  {
    options.method = "POST";
    options.headers = {"Content-Type": "application/json"};
    if (session) options.headers["X-CSRF-Token"] = session.csrf;
    options.body = JSON.stringify(body);
  }
  const response = await fetch(path, options);
  const value = await response.json();
  if (!response.ok)
  {
    throw new Error(value.error || "The request could not be completed.");
  }
  return value;
}

function button(label, action, secondary = false)
{
  const control = node("button", label, secondary ? "secondary" : undefined);
  control.type = "button";
  control.addEventListener("click", async () =>
  {
    control.disabled = true;
    try
    {
      say();
      await action();
    }
    catch (error)
    {
      say(error.message, true);
    }
    finally
    {
      control.disabled = false;
    }
  });
  return control;
}

function inputField(parent, label, options = {})
{
  const box = node("label", label, "field");
  let input;
  if (options.choices)
  {
    input = node("select");
    for (const choice of options.choices)
    {
      const option = node("option", Array.isArray(choice) ? choice[1] : choice);
      option.value = Array.isArray(choice) ? choice[0] : choice;
      input.append(option);
    }
  }
  else
  {
    input = node(options.multiline ? "textarea" : "input");
    if (!options.multiline) input.type = options.type || "text";
    if (options.max) input.maxLength = options.max;
  }
  if (options.value !== undefined) input.value = options.value;
  if (options.required) input.required = true;
  box.append(input);
  parent.append(box);
  return input;
}

function check(parent, label, initial = false)
{
  const wrapping = node("label", undefined, "check");
  const input = node("input");
  input.type = "checkbox";
  input.checked = initial;
  wrapping.append(input, node("span", label));
  parent.append(wrapping);
  return input;
}

function table(headers, data)
{
  const wrap = node("div", undefined, "table-wrap");
  const tableNode = node("table");
  const head = node("thead");
  const headerRow = node("tr");
  for (const name of headers)
  {
    const heading = node("th", name);
    heading.scope = "col";
    headerRow.append(heading);
  }
  head.append(headerRow);
  const body = node("tbody");
  for (const values of data)
  {
    const row = node("tr");
    for (const value of values)
    {
      const cell = node("td");
      if (value instanceof Node) cell.append(value);
      else cell.textContent = value === null || value === undefined ? "—" : String(value);
      row.append(cell);
    }
    body.append(row);
  }
  tableNode.append(head, body);
  wrap.append(tableNode);
  return wrap;
}

function installSession(me)
{
  session = me;
  header.replaceChildren(button("Sign out", async () =>
  {
    await api("/api/logout", {});
    session = null;
    header.replaceChildren();
    loginScreen();
  }, true));
  return route();
}

function loginScreen()
{
  const panel = card(null, "narrow");
  const admin = surface === "admin" && location.pathname !== "/expert";
  const expert = surface === "admin" && !admin;
  panel.append(node("h1", admin ? "Administrator sign-in" : expert ? "Expert sign-in" : "Start your review"));
  if (demoMode) panel.append(text("Synthetic demonstration. This is not a research collection.", "notice"));
  if (!admin && !expert)
  {
    panel.append(text("Read a question and its passages, then choose the option that best matches what you see."));
    panel.append(text("Participation is voluntary and has no effect on grades or attendance.", "muted"));
  }
  const form = node("form");
  const credential = inputField(form, admin ? "Administrator password" : "Reviewer code",
                                {type: "password", max: 512, required: true});
  credential.autocomplete = admin ? "current-password" : "off";
  const submit = node("button", "Sign in");
  submit.type = "submit";
  form.append(submit);
  form.addEventListener("submit", async (event) =>
  {
    event.preventDefault();
    submit.disabled = true;
    try
    {
      say();
      await installSession(await api("/api/login", {credential: credential.value.trim(), admin}));
    }
    catch (error)
    {
      say(error.message, true);
    }
    finally
    {
      submit.disabled = false;
    }
  });
  panel.append(form);
  if (admin)
  {
    const link = node("a", "Expert sign-in");
    link.href = "/expert";
    panel.append(text("Use the separate expert sign-in for an issued expert code.", "muted"), link);
  }
  screen(panel);
}

function practice(panel)
{
  const practiceBox = node("details");
  practiceBox.append(node("summary", "Worked practice example"));
  practiceBox.append(text("Question: Where is the red folder?\nPassage: The red folder is on shelf 3.\nThe passage gives the location directly, so choose “Yes” for direct support.", "sample"));
  practiceBox.append(text("Use only the displayed passages. Select “I'm unsure” when the evidence or wording leaves you uncertain. For citations, check the cited passage against the specific claim."));
  panel.append(practiceBox);
}

async function studentScreen()
{
  const state = await api("/api/student");
  const panel = card(null, "narrow");
  panel.append(node("h1", state.name));
  if (state.demo) panel.append(text("Synthetic demonstration", "notice"));
  if (state.state !== "open")
  {
    panel.append(text("This evaluation session is not collecting responses."));
  }
  else if (state.consent_required)
  {
    panel.append(node("h2", "Before you take part"), text(state.notice, "notice"));
    const adult = check(panel, "I am 18 or older.");
    const agreement = check(panel, "I have read the notice and I freely choose to take part.");
    panel.append(button("Agree and continue", async () =>
    {
      await api("/api/consent", {adult: adult.checked, voluntary: agreement.checked, notice_hash: state.notice_hash});
      await studentScreen();
    }));
  }
  else
  {
    const progress = state.progress;
    practice(panel);
    panel.append(text(progress.qualified ? `${progress.completed} of ${progress.target} reviews submitted` :
      `${progress.calibration_done} of ${progress.calibration_target} calibration exercises submitted`));
    const meter = node("progress");
    meter.max = progress.qualified ? progress.target : progress.calibration_target;
    meter.value = progress.qualified ? progress.completed : progress.calibration_done;
    meter.setAttribute("aria-label", "Review progress");
    panel.append(meter);
    if (progress.qualification === "needs_review")
    {
      panel.append(text("Calibration needs administrator review. Please contact the study administrator."));
    }
    else if (progress.completed >= progress.target)
    {
      panel.append(text("You have completed your review workload."));
    }
    else
    {
      panel.append(button("Continue", studentNext));
    }
    panel.append(button("Withdraw from the study", withdrawScreen, true));
  }
  screen(panel);
}

async function studentNext()
{
  const data = await api("/api/student/next", {});
  if (data.task)
  {
    reviewScreen(data.task, data.progress, studentNext);
    return;
  }
  await studentScreen();
  if (data.pool_empty) say("No eligible task is available for you right now.");
}

function withdrawScreen()
{
  const panel = card("Withdraw from the study", "narrow");
  panel.append(text("Your code will stop working. Your past entries will be excluded from review statistics. Ask the study administrator about any further data removal."));
  panel.append(group(button("Confirm withdrawal", async () =>
  {
    await api("/api/withdraw", {withdraw: true});
    session = null;
    header.replaceChildren();
    screen(card("Withdrawal recorded"));
  }), button("Go back", studentScreen, true)));
  screen(panel);
}

function showContent(panel, task)
{
  panel.append(node("p", task.question, "question"));
  if (task.evidence.length)
  {
    panel.append(node("h3", "Evidence passages"));
    task.evidence.forEach((item, index) =>
    {
      const label = task.answer ? item.id : String(index + 1);
      const passage = node("div", undefined, "passage");
      passage.append(node("strong", "Passage " + label), text(item.text));
      panel.append(passage);
    });
  }
  if (task.answer)
  {
    panel.append(node("h3", "Answer"));
    if (!task.answer.claims.length) panel.append(text("The answer declined to answer."));
    task.answer.claims.forEach((claim) =>
    {
      panel.append(text(claim.text, "preserve"));
      panel.append(text("Cites " + claim.evidence_ids.join(", "), "muted"));
    });
    task.answer.unresolved.forEach((reason) => panel.append(text(reason, "muted")));
  }
  if (task.terminology && task.terminology.length)
  {
    const terms = node("details");
    terms.append(node("summary", "Approved definitions"));
    task.terminology.forEach((term) => terms.append(text(`${term.term} · ${term.definition} (${term.version})`)));
    panel.append(terms);
  }
}

function reviewScreen(task, progress, next)
{
  const top = card();
  const title = task.stage === "practice_calibration" ? "Calibration exercise" : task.stage === "expert" ? "Independent expert review" : "Review one item";
  top.append(node("h1", title));
  if (progress)
  {
    const info = task.stage === "practice_calibration" ? `${progress.calibration_done} of ${progress.calibration_target} calibration exercises submitted`
      : `${progress.completed} of ${progress.target} reviews submitted`;
    top.append(text(info, "muted"));
  }
  const reading = card("Question and evidence");
  showContent(reading, task);
  const assessment = card("Your judgment");
  const form = node("form");
  const draft = task.draft || {answers: {}, rationale: ""};
  const choiceFields = {};
  for (const dimension of task.dimensions)
  {
    const field = node("fieldset");
    field.append(node("legend", dimension.prompt));
    choiceFields[dimension.id] = [];
    for (const choice of dimension.choices)
    {
      const label = node("label", undefined, "choice");
      const input = node("input");
      input.type = "radio";
      input.name = dimension.id;
      input.value = choice.value;
      input.checked = draft.answers[dimension.id] === choice.value;
      choiceFields[dimension.id].push(input);
      label.append(input, node("span", choice.label));
      field.append(label);
    }
    form.append(field);
  }
  const rationale = inputField(form, task.stage === "expert" ? "Expert rationale" : "Short explanation (optional)",
                              {multiline: true, max: 1200, value: draft.rationale});
  form.append(text("Keep names and personal details out of your explanation.", "muted"));
  const status = text(task.draft ? "Draft restored." : "Changes save automatically.", "muted");
  status.setAttribute("role", "status");
  const base = "/api/task/" + encodeURIComponent(task.assignment_id);
  let timer;
  let handedOff = false;
  let pending = Promise.resolve();
  function data()
  {
    const answers = {};
    for (const [key, inputs] of Object.entries(choiceFields))
    {
      const selected = inputs.find((input) => input.checked);
      if (selected) answers[key] = selected.value;
    }
    return {answers, rationale: rationale.value, version: task.version};
  }
  function saveDraft()
  {
    if (handedOff) return;
    const snapshot = data();
    pending = pending.catch(() => {}).then(async () =>
    {
      await api(base + "/save", snapshot);
      status.textContent = "Draft saved.";
    });
    pending.catch((error) => { status.textContent = "Draft not saved. " + error.message; });
  }
  form.addEventListener("input", () =>
  {
    clearTimeout(timer);
    status.textContent = "Saving draft…";
    timer = setTimeout(saveDraft, 550);
  });
  const submit = button("Submit final judgment", async () =>
  {
    clearTimeout(timer);
    await pending.catch(() => {});
    const latest = data();
    if (Object.keys(latest.answers).length !== task.dimensions.length)
    {
      await api(base + "/submit", latest);
      throw new Error("Choose an answer or “I'm unsure” for each question.");
    }
    if (!window.confirm("Submit this judgment? You cannot edit it after submission.")) return;
    const response = await api(base + "/submit", latest);
    if (!response.submitted) throw new Error("Your judgment is incomplete.");
    handedOff = true;
    const finish = card("Judgment submitted", "narrow");
    finish.append(text("Your responses were saved."), button("Continue", next));
    screen(finish);
  });
  form.addEventListener("submit", (event) => event.preventDefault());
  form.append(group(submit, button("Save draft", async () =>
  {
    clearTimeout(timer);
    saveDraft();
    await pending;
  }, true)), status);
  assessment.append(form);
  const columns = node("div", undefined, "evaluation");
  columns.append(reading, assessment);
  screen(top, columns);
}

function pct(value)
{
  return value === null || value === undefined ? "Undefined" : (value * 100).toFixed(1) + "%";
}

function metric(value)
{
  return value === null || value === undefined ? "Undefined" : value.toFixed(3);
}

async function adminScreen()
{
  const top = card();
  top.append(node("h1", "Administration"),
             text("Manage approvals, local reviewers and the active evaluation session.", "muted"));
  const work = node("div");
  function panel(title, fill)
  {
    return button(title, async () =>
    {
      clearInterval(refreshTimer);
      work.replaceChildren();
      await fill(work);
    }, true);
  }
  top.append(group(panel("Overview", overview), panel("Sessions", sessionsPanel), panel("Reviewers", reviewersPanel),
                   panel("Task approvals", unitsPanel), panel("Export and backup", exportsPanel)));
  screen(top, work);
  await overview(work);
}

async function overview(root)
{
  const panel = card("Participation and reliability");
  root.replaceChildren(panel);
  async function refresh()
  {
    const data = await api("/api/admin/stats");
    if (!panel.isConnected) return;
    panel.replaceChildren(node("h2", "Participation and reliability"),
      text(`${data.completed_units}/${data.eligible_units} completed units · ${data.independent_student_judgments} independent student judgments · ${data.expert_judgments} expert judgments`),
      text(`${data.remaining_units} eligible units remaining · ${data.active_assignments} active assignments`),
      table(["Agreement", "Unanimous", "Majority", "Uncertainty", "Fleiss’ κ", "Nominal α"], [[pct(data.agreement.raw_agreement),
        pct(data.agreement.unanimous_agreement), pct(data.agreement.majority_agreement), pct(data.agreement.uncertainty_rate),
        metric(data.agreement.fleiss_kappa), metric(data.agreement.krippendorff_nominal_alpha)]]),
      text(data.sampling, "muted"));
    for (const [label, records] of [["Per category", data.per_category], ["Per domain", data.per_domain],
      ["Per dimension", data.per_dimension]])
    {
      const details = node("details");
      details.append(node("summary", label));
      details.append(table(["Group", "Ratings", "Raw", "Fleiss’ κ", "Nominal α"], Object.entries(records).map(([key, val]) =>
        [key, val.ratings, pct(val.raw_agreement), metric(val.fleiss_kappa), metric(val.krippendorff_nominal_alpha)])));
      panel.append(details);
    }
    const disagreements = node("details");
    disagreements.append(node("summary", `Disagreement queue (${data.disagreement_queue.length})`));
    for (const unit of data.disagreement_queue)
    {
      disagreements.append(group(button(unit, async () => showUnit(root, unit), true),
        button("Send to expert", async () =>
        {
          await api("/api/admin/audit", {disagreement: unit});
          say("Queued for expert review.");
        })));
    }
    panel.append(disagreements);
    const count = inputField(panel, "Consensus audit sample size", {type: "number", value: 5});
    const seed = inputField(panel, "Sampling seed", {type: "number", value: 31});
    panel.append(button("Sample unanimous units", async () =>
    {
      const result = await api("/api/admin/audit", {count: Number(count.value), seed: Number(seed.value)});
      say(`${result.selected.length} unit(s) queued for expert audit.`);
    }));
  }
  await refresh();
  refreshTimer = setInterval(() =>
  {
    if (panel.isConnected && !panel.contains(document.activeElement)) refresh().catch(() => {});
  }, 20000);
}

async function sessionsPanel(root)
{
  const data = await api("/api/admin/rounds");
  const panel = card("Evaluation sessions");
  panel.append(text(`${data.round.name} · ${data.round.state}`));
  panel.append(group(...["open", "paused", "closed"].map((action) => button(
    {open:"Open collection", paused:"Pause collection", closed:"Close collection"}[action], async () =>
    {
      if (action === "closed" && !window.confirm("Close this evaluation session? It cannot be reopened.")) return;
      await api("/api/admin/rounds", {action});
      await sessionsPanel(root);
    }, action !== "open"))));
  const selector = inputField(panel, "Select an existing session", {choices: data.all.map((r) => [r.id, `${r.name} (${r.state})`]), value: data.round.id});
  panel.append(button("Switch current session", async () =>
  {
    await api("/api/admin/rounds", {action:"select", id:selector.value});
    await sessionsPanel(root);
  }, true));
  const form = card("Create a draft session");
  const name = inputField(form, "Session name", {max:100});
  const notice = inputField(form, "Exact consent notice", {multiline:true, max:6000, value:data.round.consent});
  const ethics = inputField(form, "Institutional ethics decision and reference", {multiline:true,max:2000});
  const values = {};
  const configs = [["replicas","Reviewers per unit",3],["workload","Research units per student",15],
    ["calibration_n","Calibration exercises",3],["threshold","Minimum calibration fraction",0.8],
    ["qc_every","Research units between approved QC (0 disables)",5],["lease_seconds","Reservation duration in seconds",86400]];
  for (const [key,label,initial] of configs)
  {
    const input = inputField(form,label,{type:"number",value:initial});
    input.step = key === "threshold" ? "0.01" : "1";
    values[key] = input;
  }
  form.append(button("Create draft", async () =>
  {
    const configured = Object.fromEntries(Object.entries(values).map(([key,value]) => [key,Number(value.value)]));
    await api("/api/admin/rounds", {action:"create",name:name.value,consent:notice.value,ethics:ethics.value,...configured});
    await sessionsPanel(root);
  }));
  root.replaceChildren(panel,form);
}

async function reviewersPanel(root)
{
  const data = await api("/api/admin/stats");
  const panel = card("Reviewer codes");
  const role = inputField(panel, "Code type", {choices: [["student","Student"],["expert","Expert"]]});
  const issued = text("", "notice");
  panel.append(group(button("Create one code", async () =>
  {
    const value = await api("/api/admin/reviewers", {role:role.value});
    issued.textContent = `Deliver privately. This code is shown once: ${value.code}\nReviewer ID: ${value.reviewer_id}`;
  })), issued);
  const progress = card("Per-reviewer progress");
  progress.append(table(["Reviewer", "Role", "State", "Research", "Calibration", "QC", "Flags", "Manage"], data.reviewers.map((r) =>
    [r.id,r.role,r.state,r.research,pct(r.calibration_mean),pct(r.qc_mean),r.flags.join(", "),
      r.state === "active" ? button("Revoke", async () =>
      {
        if (!window.confirm("Revoke this reviewer code and close its active sessions?")) return;
        await api("/api/admin/reviewers",{revoke:r.id});
        await reviewersPanel(root);
      }, true) : "—"])));
  root.replaceChildren(panel,progress);
}

async function unitsPanel(root)
{
  const panel = card("Task approvals");
  const q = inputField(panel, "Search question or unit ID", {max:150});
  const kind = inputField(panel, "Task type", {choices:[["","All"],"benchmark","calibration","sufficiency","dense","answer","assessment"]});
  const eligibility = inputField(panel, "Eligibility", {choices:[["","All"],"pending","non_expert","expert"]});
  const results = node("div");
  let offset = 0;
  async function load(position)
  {
    offset = position;
    const response = await api("/api/admin/units?" + new URLSearchParams({q:q.value,kind:kind.value,eligibility:eligibility.value,offset}));
    results.replaceChildren(table(["Unit", "Type", "Domain", "Eligibility", "Student sharing"], response.rows.map((r) =>
      [r.restricted ? r.id : button(r.id, () => showUnit(root,r.id), true),r.kind,r.domain,r.restricted ? "Restricted" : r.eligibility,r.share ? "Approved" : "Off"])));
    const paging = group();
    if (offset) paging.append(button("Previous page", () => load(offset-50),true));
    if (response.more) paging.append(button("Next page", () => load(offset+50),true));
    results.append(paging);
  }
  panel.append(button("Apply filters", () => load(0)), results);
  root.replaceChildren(panel);
  await load(0);
}

async function showUnit(root, id)
{
  clearInterval(refreshTimer);
  const data = await api("/api/admin/unit/" + encodeURIComponent(id));
  const reading = card("Exact review material");
  showContent(reading,data.content);
  const controls = card("Eligibility and sharing");
  const prior = data.approval;
  const eligibility = inputField(controls,"Eligibility",{choices:[["pending","Pending review"],["non_expert","Non-expert eligible"],["expert","Expert required"]],value:prior?.eligibility || "pending"});
  const purpose = inputField(controls,"Unit use",{choices:["research","calibration","qc"],value:prior?.purpose || (id.startsWith("calibration:") ? "calibration" : "research")});
  const share = check(controls,"The exact question and excerpts may be shared with students.",Boolean(prior?.share));
  const notes = inputField(controls,"Review and sharing provenance",{multiline:true,max:2000,value:prior?.notes || ""});
  const key = inputField(controls,"Expert-approved calibration or QC key as JSON",{multiline:true,
    value:prior?.key_json || "",max:1000});
  controls.append(text("Expected dimension IDs: " + data.dimensions.join(", "), "muted"));
  const confirmed = check(controls,"An expert independently approved this answer key.");
  controls.append(group(button("Save approval",async() =>
  {
    await api("/api/admin/approval",{unit:id,eligibility:eligibility.value,share:share.checked,purpose:purpose.value,
      answer_key:key.value.trim() ? JSON.parse(key.value) : null,notes:notes.value,key_reviewed:confirmed.checked});
    say("Approval saved.");
  }), button("Back to task list",() => unitsPanel(root),true)));
  const details = node("details");
  details.append(node("summary","Source and prior judgments"),node("pre",JSON.stringify({
    provenance:data.provenance,judgments:data.judgments,adjudications:data.adjudications},null,2)));
  controls.append(details);
  root.replaceChildren(reading,controls);
}

function exportsPanel(root)
{
  const panel = card("Export and backup");
  const links = [ ["Download JSON","/api/admin/export/json"],["Download CSV","/api/admin/export/csv"] ].map(([label,href]) =>
  {
    const link = node("a",label,"link-button secondary");
    link.href = href;
    return link;
  });
  panel.append(group(...links,button("Create local database backup",async() =>
  {
    const backup = await api("/api/admin/backup",{});
    say(`Backup saved beside the database in ${backup.folder}/${backup.name}`);
  })),text("Use the JSON file for validated research handoff. Restore a backup into a new local database using the documented command.","muted"));
  root.replaceChildren(panel);
}

async function expertScreen()
{
  const data = await api("/api/expert/queue");
  const panel = card();
  panel.append(node("h1","Expert review"),text("Record an independent judgment first. Use adjudication to resolve disagreement or audit consensus."));
  for (const item of data.queue)
  {
    panel.append(group(button(item.id,async() =>
    {
      const result = await api("/api/expert/next",{unit:item.id});
      reviewScreen(result.task,null,expertScreen);
    },true),button("Adjudicate",() => expertAdjudicate(item.id),true),node("span",item.reason,"muted")));
  }
  if (!data.queue.length) panel.append(text("No units are approved for expert review."));
  screen(panel);
}

async function expertAdjudicate(unit)
{
  const detail = await api("/api/expert/discussion/" + encodeURIComponent(unit));
  const panel = card("Independent judgments and adjudication");
  showContent(panel,detail.content);
  panel.append(node("pre",JSON.stringify(detail.prior,null,2)));
  const decisions = inputField(panel,"Final decisions as JSON",{multiline:true,max:2000});
  panel.append(text("Supported dimension IDs: " + detail.dimensions.join(", "),"muted"));
  const rationale = inputField(panel,"Expert rationale",{multiline:true,max:1500});
  panel.append(group(button("Append adjudication",async() =>
  {
    await api("/api/expert/adjudicate",{unit,decisions:JSON.parse(decisions.value),rationale:rationale.value});
    say("Adjudication saved. Earlier judgments were preserved.");
    await expertScreen();
  }),button("Back to expert queue",expertScreen,true)));
  screen(panel);
}

function route()
{
  if (session.role === "admin") return adminScreen();
  if (session.role === "expert") return expertScreen();
  return studentScreen();
}

async function start()
{
  try
  {
    const info = await api("/api/info");
    surface = info.surface;
    demoMode = info.demonstration;
    document.getElementById("surface").textContent = demoMode ? "Synthetic demonstration" : "Local research portal";
    try
    {
      await installSession(await api("/api/me"));
    }
    catch (error)
    {
      loginScreen();
    }
  }
  catch (error)
  {
    say(error.message,true);
    screen(card("Portal unavailable"));
  }
}

start();
