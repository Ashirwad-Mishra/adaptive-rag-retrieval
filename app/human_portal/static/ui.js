"use strict";

const view = document.getElementById("view");
const message = document.getElementById("announcement");
const header = document.getElementById("header-actions");
let session = null;
let surface = "review";
let demoMode = false;
let expertUrl = null;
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

function loginScreen(mode = "login")
{
  const panel = card(null, "narrow");
  const admin = surface === "admin" && location.pathname !== "/expert";
  const expert = surface === "admin" && !admin;
  const register = mode === "register" && !admin;
  const legacy = mode === "legacy" && !admin;
  panel.append(node("h1", admin ? "Administrator sign-in" : register ? (expert ? "Expert registration" : "Student registration") :
    expert ? "Expert sign-in" : "Sign in to review"));
  if (demoMode) panel.append(text("Synthetic demonstration. Use a fictional name and PIN.", "notice"));
  const form = node("form");
  let credential;
  let name;
  let pin;
  let acknowledged;
  let accessCode;
  if (admin || legacy)
  {
    credential = inputField(form, admin ? "Administrator password" : "Existing reviewer code",
      {type:"password", max:512, required:true});
    credential.autocomplete = admin ? "current-password" : "off";
  }
  else
  {
    name = inputField(form, "Name", {max:120, required:true});
    name.autocomplete = "name";
    pin = inputField(form, "PIN", {type:"password", max:12, required:true});
    pin.inputMode = "numeric";
    pin.pattern = "[0-9]{4,12}";
    pin.autocomplete = register ? "new-password" : "current-password";
    if (register)
    {
      panel.append(text("Choose a PIN of 4 to 12 digits. Use the same name and PIN when you return."));
      if (expert)
      {
        accessCode = inputField(form, "Private expert access code", {type:"password", max:128, required:true});
        accessCode.autocomplete = "off";
      }
      acknowledged = check(form, "I understand my name is stored on this computer for sign-in and seen by the administrator. The research export uses a separate reviewer ID.");
      acknowledged.required = true;
    }
  }
  const submit = node("button", register ? "Register" : "Sign in");
  submit.type = "submit";
  form.append(submit);
  form.addEventListener("submit", async (event) =>
  {
    event.preventDefault();
    submit.disabled = true;
    try
    {
      say();
      const body = credential ? {credential: admin ? credential.value : credential.value.trim(), admin}
        : {name:name.value, pin:pin.value};
      if (register)
      {
        body.role = expert ? "expert" : "student";
        body.notice_acknowledged = acknowledged.checked;
        if (expert) body.expert_code = accessCode.value;
      }
      const identity = await api(register ? "/api/register" : "/api/login", body);
      if (accessCode) accessCode.value = "";
      await installSession(identity);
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
    panel.append(link);
  }
  else
  {
    const options = group();
    if (mode !== "login") options.append(button("Back to sign-in", () => loginScreen(), true));
    else
    {
      options.append(button(expert ? "Register as Expert" : "Register as Student", () => loginScreen("register"), true));
      if (!expert && expertUrl)
      {
        const link = node("a", "Register as Expert");
        link.href = expertUrl + "#register";
        options.append(link);
      }
      options.append(button("I have an older reviewer code", () => loginScreen("legacy"), true));
    }
    panel.append(options);
    if (!admin && !expert && !expertUrl && !register) panel.append(text("Expert registration is available on the study computer.", "muted"));
  }
  screen(panel);
}

function practice(panel, expanded = false)
{
  const practiceBox = node("details");
  practiceBox.open = expanded;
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
    const status = {
      draft: "You’re signed in. Reviews will be available when the researcher finishes setting up the study.",
      paused: "You’re signed in. The researcher has temporarily paused reviews.",
      closed: "The study has stopped accepting reviews."
    };
    panel.append(text(status[state.state] || "Reviews are currently unavailable."));
    if (state.state !== "closed")
    {
      practice(panel);
      panel.append(button("Check again", studentScreen));
    }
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
    practice(panel, progress.calibration_done === 0);
    panel.append(text(progress.qualified ? `${progress.completed} reviews submitted` :
      `${progress.calibration_done} of ${progress.calibration_target} calibration exercises submitted`));
    const meter = node("progress");
    if (!progress.qualified)
    {
      meter.max = progress.calibration_target;
      meter.value = progress.calibration_done;
      meter.setAttribute("aria-label", "Calibration progress");
      panel.append(meter);
    }
    if (progress.qualification === "needs_review")
    {
      panel.append(text("Calibration needs administrator review. Please contact the study administrator."));
    }
    else
    {
      panel.append(button(progress.qualified ? "Continue reviewing" : "Begin calibration", () => studentNext()));
    }
    panel.append(button("Withdraw from the study", withdrawScreen, true));
  }
  screen(panel);
}

async function studentNext(confirmation = "")
{
  const data = await api("/api/student/next", {});
  if (data.task)
  {
    reviewScreen(data.task, data.progress, studentNext);
    if (confirmation) say(confirmation);
    return;
  }
  await studentScreen();
  if (data.pool_empty) say((confirmation ? confirmation + " " : "") + "No more items are available right now.");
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
      : `${progress.completed} reviews submitted`;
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
    await next("Judgment submitted.");
  });
  form.addEventListener("submit", (event) => event.preventDefault());
  form.append(group(submit, button("Save draft", async () =>
  {
    clearTimeout(timer);
    saveDraft();
    await pending;
  }, true)), status);
  form.append(button("Skip this item", async () =>
  {
    clearTimeout(timer);
    await pending.catch(() => {});
    await api(base + "/skip", {});
    handedOff = true;
    await next("Item skipped.");
  }, true));
  if (session.role === "expert") top.append(button("Expert queue", async () =>
  {
    clearTimeout(timer);
    saveDraft();
    await pending;
    await expertQueueScreen();
  }, true));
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
             text("Manage study approvals, collection and reviewers.", "muted"));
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
  const settings = node("details");
  settings.append(node("summary", "Settings"),
    group(panel("Collection settings", collectionPanel), panel("Reviewers", reviewersPanel),
      panel("Task approvals", unitsPanel), panel("Preview student view", previewStudent)));
  top.append(group(panel("Overview", overview), panel("Export and backup", exportsPanel)), settings);
  screen(top, work);
  await overview(work);
}

function setupPanel(root, data)
{
  const {round, readiness} = data;
  const panel = card("Collection setup");
  const stateLabel = {draft: "Waiting for setup", paused: "Paused", open: "Accepting reviews", closed: "Ended"};
  panel.append(text(round.name + " · " + (stateLabel[round.state] || round.state)));
  if (round.state === "closed")
  {
    panel.append(button("Collection settings", () => collectionPanel(root), true));
    return panel;
  }
  if (round.state === "draft") panel.append(text("Reviews start automatically once the required approvals are recorded."));
  const checklist = node("ol");
  const steps = [
    [readiness.ethics_recorded, "Record the study approval and consent notice", () => collectionPanel(root)],
    [readiness.calibration_approved >= readiness.calibration_required,
      `Approve calibration exercises (${readiness.calibration_approved}/${readiness.calibration_required})`,
      () => unitsPanel(root, "calibration")],
    [readiness.research_approved > 0, `Approve a student task (${readiness.research_approved} approved)`,
      () => unitsPanel(root, "benchmark")],
  ];
  for (const [done, label, action] of steps)
  {
    const item = node("li");
    if (done) item.append(node("span", "Done · " + label));
    else item.append(button(label, action, true));
    checklist.append(item);
  }
  panel.append(checklist);
  if (round.state === "paused" && readiness.ready)
  {
    panel.append(button("Resume reviews", async () =>
    {
      await api("/api/admin/rounds", {action:"open"});
      await overview(root);
    }));
  }
  return panel;
}

async function overview(root)
{
  clearInterval(refreshTimer);
  const data = await api("/api/admin/rounds");
  const panel = card("Participation and reliability");
  root.replaceChildren(panel);
  if (data.round.state !== "open")
  {
    const setup = node("details");
    const status = {draft:"Approvals needed before reviewing", paused:"Reviews are paused", closed:"Collection has ended"};
    setup.append(node("summary", status[data.round.state]), setupPanel(root, data));
    root.append(setup);
  }
  async function refresh()
  {
    const data = await api("/api/admin/stats");
    if (!panel.isConnected) return;
    panel.replaceChildren(node("h2", "Participation and reliability"),
      text(`${data.completed_units}/${data.eligible_units} completed units · ${data.independent_student_judgments} independent student judgments · ${data.expert_judgments} expert judgments`),
      text(`${data.registered_reviewers} registered · ${data.active_reviewers} signed in · ${data.total_judgments} total submissions`),
      text(`${data.remaining_units} units below target · ${data.active_assignments} active assignments · ${pct(data.review_coverage)} reached the ${data.target_reviewers_per_unit}-review target`),
      table(["Awaiting first review", "One review", "Two reviews", "Three or more"], [[
        data.review_distribution["0"], data.review_distribution["1"], data.review_distribution["2"], data.review_distribution["3"]]]));
    panel.append(node("h2", "Recent responses"));
    if (data.recent_responses.length)
    {
      panel.append(table(["Submitted", "Reviewer ID", "Role", "Item", "Responses"], data.recent_responses.map((row) =>
      {
        const response = node("details");
        response.append(node("summary", "View response"));
        for (const [criterion, answer] of Object.entries(row.answers))
        {
          response.append(text(`${criterion.replaceAll("_", " ")} — ${answer.replaceAll("_", " ")}`));
        }
        if (row.rationale) response.append(text(row.rationale));
        return [new Date(row.submitted * 1000).toLocaleString(), row.reviewer, row.role, row.unit, response];
      })));
    }
    else panel.append(text("No student or expert research responses yet."));
    panel.append(table(["Agreement", "Unanimous", "Majority", "Uncertainty", "Fleiss’ κ", "Nominal α"], [[pct(data.agreement.raw_agreement),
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
    const experts = node("details");
    experts.append(node("summary", `Expert queue (${data.expert_review_queue.length})`));
    data.expert_review_queue.forEach((unit) => experts.append(button(unit, () => showUnit(root, unit), true)));
    panel.append(experts);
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

async function collectionPanel(root)
{
  const data = await api("/api/admin/rounds");
  const panel = card("Collection settings");
  panel.append(text(`${data.round.name} · ${data.round.state}`));
  const availableActions = [];
  if (data.round.state === "open") availableActions.push("paused");
  if (data.round.state !== "closed") availableActions.push("closed");
  if (data.round.state === "paused" && data.readiness.ready)
  {
    availableActions.unshift("open");
  }
  panel.append(group(...availableActions.map((action) => button(
    {open:"Resume reviews",
      paused:"Pause reviews", closed:"End collection"}[action], async () =>
    {
      if (action === "closed" && !window.confirm("End collection for this study? It cannot be reopened.")) return;
      await api("/api/admin/rounds", {action});
      await collectionPanel(root);
    }, action !== "open"))));
  if (data.round.state === "draft")
  {
    const draft = card("Edit current draft");
    const draftName = inputField(draft, "Study name", {max:100, value:data.round.name});
    const draftConsent = inputField(draft, "Consent notice", {multiline:true, max:6000, value:data.round.consent});
    const draftEthics = inputField(draft, "Institutional approval decision or reference",
      {multiline:true, max:2000, value:data.round.ethics});
    draft.append(group(button("Save draft settings", async () =>
    {
      await api("/api/admin/rounds", {action:"update_draft", id:data.round.id, name:draftName.value,
        consent:draftConsent.value, ethics:draftEthics.value});
      await overview(root);
      say("Draft settings saved.");
    }), button("Back to collection setup", () => overview(root), true)));
    panel.append(draft);
  }
  const otherCollections = node("details");
  otherCollections.append(node("summary", "Manage other collections"));
  const selector = inputField(otherCollections, "Select an existing collection", {choices: data.all.map((r) => [r.id, `${r.name} (${r.state})`]), value: data.round.id});
  otherCollections.append(button("Switch current collection", async () =>
  {
    await api("/api/admin/rounds", {action:"select", id:selector.value});
    await collectionPanel(root);
  }, true));
  const form = card("Create a separate collection");
  const name = inputField(form, "Study name", {max:100});
  const notice = inputField(form, "Exact consent notice", {multiline:true, max:6000, value:data.round.consent});
  const ethics = inputField(form, "Institutional ethics decision and reference", {multiline:true,max:2000});
  const values = {};
  const configs = [["replicas","Target reviewers per unit",3],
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
    await collectionPanel(root);
  }));
  otherCollections.append(form);
  panel.append(otherCollections);
  root.replaceChildren(panel);
}

function previewStudent(root)
{
  const panel = card("Student screen preview", "narrow");
  panel.append(text("Fictional example. Preview selections are never saved.", "notice"));
  showContent(panel, {question:"Where is the red folder?", evidence:[{id:"A",text:"The red folder is on shelf 3."}],
    answer:{claims:[{text:"The red folder is on shelf 3.",evidence_ids:["A"]}],unresolved:[]}});
  inputField(panel, "Does the passage support the answer?", {choices:["Select an option","Yes","No","I’m unsure"]});
  panel.append(button("Back to collection setup", () => overview(root), true));
  root.replaceChildren(panel);
}

async function reviewersPanel(root)
{
  const [data, expertAccess] = await Promise.all([api("/api/admin/stats"), api("/api/admin/expert-access")]);
  const access = card("Global expert access code");
  access.append(text("Share the code privately with qualified expert reviewers only. The code does not verify academic expertise."));
  access.append(text(expertAccess.configured ? "One code is active for new expert registrations." : "Expert registration is disabled until you set a code."));
  const accessForm = node("form");
  const code = inputField(accessForm, expertAccess.configured ? "New expert access code" : "Expert access code",
    {type:"password", max:128, required:true});
  code.minLength = 12;
  code.autocomplete = "new-password";
  accessForm.addEventListener("submit", (event) => event.preventDefault());
  accessForm.append(button(expertAccess.configured ? "Rotate code" : "Set code", async () =>
  {
    if (!accessForm.reportValidity()) return;
    await api("/api/admin/expert-access", {action:"set", code:code.value});
    code.value = "";
    await reviewersPanel(root);
    say("Code saved. Existing expert accounts can still sign in.");
  }));
  access.append(accessForm);
  if (expertAccess.configured) access.append(button("Revoke code", async () =>
  {
    if (!window.confirm("Stop new expert registrations? Existing experts can still sign in.")) return;
    await api("/api/admin/expert-access", {action:"revoke"});
    await reviewersPanel(root);
    say("Expert access code revoked.");
  }, true));
  const panel = card("Registered reviewers");
  const consoleArea = node("div");
  const rows = data.reviewers.map((reviewer) =>
  {
    const name = reviewer.name ? reviewer.name + " · " + reviewer.id : reviewer.id;
    const controls = group();
    if (reviewer.state === "active")
    {
      if (reviewer.name)
      {
        controls.append(button("Reset PIN", async () =>
        {
          const form = card("Reset PIN");
          const pin = inputField(form, "New PIN", {type:"password",max:12});
          pin.inputMode = "numeric";
          form.append(button("Save PIN", async () =>
          {
            await api("/api/admin/reviewers", {reset:reviewer.id,pin:pin.value});
            await reviewersPanel(root);
            say("PIN changed. Tell the reviewer privately.");
          }));
          consoleArea.replaceChildren(form);
          pin.focus();
        }, true));
      }
      else
      {
        controls.append(button("Replace older code", async () =>
        {
          if (!window.confirm("Replace the existing code and sign the reviewer out?")) return;
          const issued = await api("/api/admin/reviewers", {replace:reviewer.id});
          consoleArea.replaceChildren(text("Share privately: " + issued.code, "notice"));
        }, true));
      }
      controls.append(button("Revoke access", async () =>
      {
        if (!window.confirm("Revoke this reviewer’s access?")) return;
        await api("/api/admin/reviewers",{revoke:reviewer.id});
        await reviewersPanel(root);
      }, true));
    }
    return [name,reviewer.role,reviewer.state,reviewer.research,pct(reviewer.calibration_mean),
      pct(reviewer.qc_mean),reviewer.flags.join(", "),controls];
  });
  panel.append(consoleArea, table(["Reviewer", "Role", "State", "Reviews", "Calibration", "QC", "Flags", "Manage"], rows));
  root.replaceChildren(access, panel);
}

async function unitsPanel(root, initialKind = "")
{
  const panel = card("Task approvals");
  const q = inputField(panel, "Search question or unit ID", {max:150});
  const kind = inputField(panel, "Task type", {choices:[["","All"],"benchmark","calibration","sufficiency","dense","answer","assessment"],value:initialKind});
  const eligibility = inputField(panel, "Eligibility", {choices:[["","All"],"pending","non_expert","expert"]});
  const results = node("div");
  let offset = 0;
  async function load(position)
  {
    offset = position;
    const response = await api("/api/admin/units?" + new URLSearchParams({q:q.value,kind:kind.value,eligibility:eligibility.value,offset}));
    const approvalBox = card("Approve reviewed tasks in bulk");
    const notes = inputField(approvalBox, "Sharing review notes", {multiline:true,max:2000});
    const confirmed = check(approvalBox, "I reviewed the exact content for the selected tasks and approve sharing it with students.");
    const selected = new Map();
    const unitRows = response.rows.map((r) =>
    {
      const cell = node("span");
      if (!r.restricted && !r.expert_locked && r.eligibility !== "expert" && r.kind !== "calibration" && (!r.purpose || r.purpose === "research"))
      {
        selected.set(r.id, check(cell, "Select for bulk approval"));
      }
      return [r.restricted ? "Restricted question" : button(r.question, () => showUnit(root, r.id, kind.value), true),
              r.kind, r.domain, r.restricted ? "Restricted" : r.eligibility, r.share ? "Approved" : "Off", cell];
    });
    approvalBox.append(button("Approve selected tasks", async () =>
    {
      const units = [...selected].filter(([, choice]) => choice.checked).map(([id]) => id);
      const result = await api("/api/admin/approval/bulk", {units,reviewed_exact_content:confirmed.checked,notes:notes.value});
      await load(position);
      say(`${result.approved} student tasks approved.`);
    }));
    results.replaceChildren(table(["Question", "Type", "Domain", "Eligibility", "Student sharing", "Bulk approval"], unitRows));
    if (selected.size) results.append(approvalBox);
    const paging = group();
    if (offset) paging.append(button("Previous page", () => load(offset-50),true));
    if (response.more) paging.append(button("Next page", () => load(offset+50),true));
    results.append(paging);
  }
  panel.append(group(button("Apply filters", () => load(0)), button("Back to collection setup", () => overview(root), true)), results);
  root.replaceChildren(panel);
  await load(0);
}

async function showUnit(root, id, previousKind = "")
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
  const keyPanel = node("section");
  const savedKey = prior?.key_json ? JSON.parse(prior.key_json) : {};
  const keyChoices = data.key_options.map((item) =>
  {
    const choices = [["", "Choose the approved answer"], ...item.choices
      .filter((choice) => choice.value !== "uncertain").map((choice) => [choice.value, choice.label])];
    const select = inputField(keyPanel, item.prompt, {choices, value:savedKey[item.id] || ""});
    return [item.id, select];
  });
  const confirmed = check(keyPanel, "An expert independently approved these answers.");
  controls.append(keyPanel);
  function showAnswerKey()
  {
    keyPanel.hidden = purpose.value === "research";
  }
  purpose.addEventListener("change", showAnswerKey);
  showAnswerKey();
  controls.append(group(button("Save approval",async() =>
  {
    const entries = keyChoices.filter(([, select]) => select.value).map(([id, select]) => [id, select.value]);
    const answerKey = purpose.value === "research" || !entries.length ? null : Object.fromEntries(entries);
    await api("/api/admin/approval",{unit:id,eligibility:eligibility.value,share:share.checked,purpose:purpose.value,
      answer_key:answerKey,notes:notes.value,key_reviewed:confirmed.checked});
    await unitsPanel(root, previousKind);
    say("Approval saved.");
  }), button("Back to task list",() => unitsPanel(root, previousKind),true)));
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

async function expertNext(status = "")
{
  const {task} = await api("/api/expert/next", {});
  if (task) reviewScreen(task, null, expertNext);
  else await expertQueueScreen();
  if (status || !task) say([status, task ? "" : "No eligible expert review is available right now."].filter(Boolean).join(" "));
}

async function expertQueueScreen()
{
  const data = await api("/api/expert/queue");
  const reviewed = new Set(data.reviewed);
  const panel = card();
  panel.append(node("h1","Expert review"), button("Find or resume next review", async () =>
  {
    const {task} = await api("/api/expert/next", {});
    if (task) reviewScreen(task, null, expertNext);
    else say("No eligible item is available for you while the queue is empty or collection is paused.");
  }));
  const submitted = data.queue.filter((item) => reviewed.has(item.id));
  if (submitted.length) panel.append(node("h2", "Your submitted expert reviews"));
  for (const item of submitted) panel.append(group(node("span", item.id), button("Adjudicate", () => expertAdjudicate(item.id), true)));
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
    await expertQueueScreen();
  }),button("Back to expert queue",expertQueueScreen,true)));
  screen(panel);
}

async function route()
{
  if (session.role === "admin") return adminScreen();
  if (session.role === "expert") return expertNext();
  const student = await api("/api/student");
  if (student.state === "open" && !student.consent_required
      && student.progress.qualification !== "needs_review"
      && (student.progress.qualified || student.progress.calibration_done > 0))
  {
    return studentNext();
  }
  return studentScreen();
}

async function start()
{
  try
  {
    const info = await api("/api/info");
    surface = info.surface;
    demoMode = info.demonstration;
    expertUrl = info.expert_url;
    document.getElementById("surface").textContent = demoMode ? "Synthetic demonstration" : "Local research portal";
    try
    {
      const expertPage = surface === "admin" && location.pathname === "/expert";
      if (expertPage && location.hash === "#register")
      {
        history.replaceState(null, "", location.pathname);
        loginScreen("register");
        return;
      }
      const identity = await api("/api/me");
      if (surface === "admin" && identity.role !== (expertPage ? "expert" : "admin"))
      {
        loginScreen();
        return;
      }
      await installSession(identity);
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
