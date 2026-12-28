"use strict";

const view = document.getElementById("view");
const statusLine = document.getElementById("status");
const survey = "/api/survey";
const admin = "/api/survey-admin/";
let csrf = "";
let resultRefresh;
let draftKey = "";

function element(tag, text, css)
{
  const item = document.createElement(tag);
  if (text !== undefined) item.textContent = text;
  if (css) item.className = css;
  return item;
}

function card(title)
{
  const panel = element("section", undefined, "card");
  if (title) panel.append(element("h2", title));
  return panel;
}

function show(...content)
{
  clearInterval(resultRefresh);
  view.replaceChildren(...content);
  document.getElementById("main").focus();
  window.scrollTo(0, 0);
}

function message(text = "", error = false)
{
  statusLine.textContent = text;
  statusLine.className = error ? "error" : "";
}

async function api(path, body)
{
  const options = {cache: "no-store", credentials: "same-origin"};
  if (body !== undefined)
  {
    options.method = "POST";
    options.headers = {"Content-Type": "application/json", "X-CSRF-Token": csrf};
    options.body = JSON.stringify(body);
  }
  const response = await fetch(path, options);
  const data = await response.json().catch(() => null);
  if (!response.ok)
  {
    const detail = data?.error || data?.detail;
    const error = new Error(typeof detail === "string" ? detail : `The server returned HTTP ${response.status}.`);
    error.status = response.status;
    throw error;
  }
  if (data === null) throw new Error("The server returned an unexpected response.");
  return data;
}

function readDraft()
{
  try
  {
    return JSON.parse(localStorage.getItem(draftKey));
  }
  catch
  {
    return null;
  }
}

function saveDraft(draft)
{
  try
  {
    if (draft) localStorage.setItem(draftKey, JSON.stringify(draft));
    else localStorage.removeItem(draftKey);
  }
  catch
  {
    // A browser that blocks local storage can still submit reviews.
  }
}

async function resume(identity)
{
  csrf = identity.csrf;
  draftKey = "rag-validation-draft:" + identity.reviewer;
  const draft = readDraft();
  if (identity.ready) showItem(identity.item, draft);
  else await next("", draft);
}

function button(label, action, secondary = false)
{
  const control = element("button", label, secondary ? "secondary" : undefined);
  control.type = "button";
  control.addEventListener("click", async () =>
  {
    message();
    control.disabled = true;
    try
    {
      await action();
    }
    catch (error)
    {
      message(error.message, true);
    }
    finally
    {
      control.disabled = false;
    }
  });
  return control;
}

function field(panel, label, type, value = "", max = 2000)
{
  const wrapper = element("label", label, "field");
  const input = element(type === "textarea" ? "textarea" : "input");
  if (type !== "textarea") input.type = type;
  input.value = value;
  input.maxLength = max;
  wrapper.append(input);
  panel.append(wrapper);
  return input;
}

function displayContent(root, item)
{
  root.append(element("h2", "Question"), element("p", item.question, "question"));
  root.append(element("h2", "System response"));
  if (item.answer.status === "abstained") root.append(element("p", "The system declined to answer."));
  for (const claim of item.answer.claims)
  {
    root.append(element("p", claim.text, "passage"));
    if (claim.evidence_ids.length) root.append(element("p", "Cites " + claim.evidence_ids.join(", "), "muted"));
  }
  for (const gap of item.answer.unresolved) root.append(element("p", gap, "passage"));
  root.append(element("h2", "Supporting evidence"));
  if (!item.evidence.length) root.append(element("p", "No supporting passages were supplied.", "muted"));
  for (const passage of item.evidence)
  {
    root.append(element("h3", "Passage " + passage.id), element("p", passage.text, "passage"));
  }
}

async function participation()
{
  const state = await api(survey + "/notice");
  const panel = card("Start reviewing");
  panel.classList.add("narrow");
  panel.append(element("p", state.notice));
  const form = element("form");
  const name = field(form, "Name", "text", "", 120);
  name.required = true;
  name.autocomplete = "name";
  const pin = field(form, "PIN", "password", "", 6);
  pin.required = true;
  pin.inputMode = "numeric";
  pin.pattern = "[0-9]{6}";
  pin.title = "Enter six digits.";
  pin.autocomplete = "off";
  const experience = field(form, "EXP", "text", "", 160);
  experience.placeholder = "Your experience or expertise";
  experience.required = true;
  panel.append(element("p", "Choose a six-digit PIN. Use the same name and PIN when you return.", "muted"));
  const proceed = element("button", "Continue");
  form.append(proceed);
  form.addEventListener("submit", async (event) =>
  {
    event.preventDefault();
    proceed.disabled = true;
    message();
    try
    {
      const identity = await api(survey + "/enter?view=1", {name: name.value, pin: pin.value, experience: experience.value});
      pin.value = "";
      await resume(identity);
    }
    catch (error)
    {
      message(error.message, true);
    }
    finally
    {
      proceed.disabled = false;
    }
  });
  panel.append(form);
  show(panel);
}

async function next(previous = "", draft = null)
{
  const result = await api(survey + "/next?view=1", {previous, resume: draft?.submission_id || ""});
  showItem(result.item, draft);
}

function showItem(item, draft = null)
{
  if (!item)
  {
    saveDraft(null);
    const panel = card("No further item is available");
    panel.append(element("p", "Thank you for taking part."));
    panel.append(button("Finish", finish));
    show(panel);
    return;
  }
  evaluate(item, item.submission_id === draft?.submission_id ? draft : null);
}

async function finish()
{
  await api(survey + "/finish", {});
  saveDraft(null);
  draftKey = "";
  csrf = "";
  const panel = card("Thank you for reviewing");
  panel.append(button("Return to survey", participation, true));
  show(panel);
}

function evaluate(item, draft)
{
  const reading = card();
  displayContent(reading, item);
  const review = card("Your evaluation");
  const form = element("form");
  for (const dimension of item.dimensions)
  {
    const group = element("fieldset");
    group.append(element("legend", dimension.prompt));
    for (const choice of dimension.choices)
    {
      const label = element("label", undefined, "choice");
      const radio = element("input");
      radio.type = "radio";
      radio.name = dimension.id;
      radio.value = choice.value;
      radio.required = true;
      radio.checked = draft?.answers?.[dimension.id] === choice.value;
      label.append(radio, element("span", choice.label));
      group.append(label);
    }
    form.append(group);
  }
  const comment = field(form, "Comment (optional)", "textarea", draft?.comment || "");
  function response()
  {
    return {submission_id: item.submission_id, answers: Object.fromEntries(new FormData(form)), comment: comment.value};
  }
  form.addEventListener("input", () => saveDraft(response()));
  saveDraft(response());
  const actions = element("div", undefined, "actions");
  const submit = element("button", "Submit and Next");
  submit.type = "submit";
  const skip = button("Skip", async () =>
  {
    submit.disabled = true;
    try
    {
      await next(item.submission_id);
    }
    finally
    {
      submit.disabled = false;
    }
  }, true);
  actions.append(submit, skip, button("Finish", finish, true));
  form.append(actions);
  form.addEventListener("submit", async (event) =>
  {
    event.preventDefault();
    if (submit.disabled || skip.disabled) return;
    submit.disabled = true;
    skip.disabled = true;
    message();
    let saved = false;
    try
    {
      const result = await api(survey + "/submit?view=1", response());
      saved = true;
      if (result.ready) showItem(result.item);
      else await next(item.submission_id);
      message("Response saved.");
    }
    catch (error)
    {
      if (error.status === 401)
      {
        await participation();
        return;
      }
      message((saved ? "Response saved. " : "") + error.message, true);
    }
    finally
    {
      submit.disabled = false;
      skip.disabled = false;
    }
  });
  review.append(form);
  show(reading, review);
}

function counts(title, data, label)
{
  const panel = card(title);
  const entries = Object.entries(data);
  if (!entries.length)
  {
    panel.append(element("p", "None yet.", "muted"));
    return panel;
  }
  const list = element("dl");
  for (const [key, value] of entries)
  {
    list.append(element("dt", key), element("dd", label(value)));
  }
  panel.append(list);
  return panel;
}

async function dashboard(updated = null)
{
  const data = updated || await api(admin + "results");
  const summary = card("Survey results");
  const actions = element("div", undefined, "actions");
  for (const format of ["csv", "json"])
  {
    const link = element("a", "Download " + format.toUpperCase(), "link-button secondary");
    link.href = admin + "export/" + format;
    actions.append(link);
  }
  actions.append(button("Download SQLite backup", async () =>
  {
    const result = await fetch(admin + "backup", {method: "POST",
      headers: {"Content-Type": "application/json", "X-CSRF-Token": csrf}, body: JSON.stringify({download: true})});
    if (!result.ok) throw new Error((await result.json()).error || "Backup failed.");
    const url = URL.createObjectURL(await result.blob());
    const link = element("a");
    link.href = url;
    link.download = "rag-survey.sqlite3";
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }, true), button("Refresh results", dashboard, true), button("Sign out", async () =>
  {
    await api("/api/logout", {});
    csrf = "";
    login();
  }, true));
  const responseLabel = data.total === 1 ? "evaluation" : "evaluations";
  const questionLabel = data.evaluated_questions === 1 ? "question" : "questions";
  const accountCount = data.reviewers.length;
  summary.append(element("p", `${data.total} ${responseLabel} · ${data.evaluated_questions} evaluated ${questionLabel}`),
    element("p", `${accountCount} ${accountCount === 1 ? "reviewer" : "reviewers"}`), actions);
  const reviewers = card("Reviewer experience");
  if (!accountCount) reviewers.append(element("p", "No reviewer records yet."));
  for (const row of data.reviewers)
  {
    reviewers.append(element("p", `${row.reviewer_id} · ${row.experience || "EXP not recorded"}`));
  }
  const group = element("div", undefined, "grid");
  group.append(counts("Validations per question", data.by_question, String), reviewers);
  const systems = card("Results by system");
  for (const [system, total] of Object.entries(data.by_system))
  {
    const details = element("details");
    details.append(element("summary", `${system} · ${total} responses`));
    for (const [dimension, values] of Object.entries(data.system_ratings[system] || {}))
    {
      details.append(element("p", dimension.replaceAll("_", " ") + " — "
        + Object.entries(values).map(([choice, count]) => `${choice} (${count})`).join(" · ")));
    }
    systems.append(details);
  }
  if (!Object.keys(data.by_system).length) systems.append(element("p", "No responses yet."));
  const ratings = card("Evaluation ratings");
  if (!Object.keys(data.ratings).length) ratings.append(element("p", "No ratings yet."));
  for (const [dimension, values] of Object.entries(data.ratings))
  {
    const label = dimension.replaceAll("_", " ");
    const stats = Object.entries(values).map(([choice, count]) => `${choice} (${count})`).join(" · ");
    const mean = data.averages[dimension];
    ratings.append(element("h3", label), element("p", stats + (mean === undefined ? "" : ` · Mean ${mean.toFixed(2)}/3`)));
  }
  ratings.append(element("p", "Means use only ordered responses and exclude uncertainty and not-applicable answers.", "muted"));
  const recent = card("Individual responses");
  for (const row of data.responses)
  {
    const item = element("details");
    item.append(element("summary", `${row.submitted_utc} · ${row.question_id}`));
    item.append(element("p", row.reviewer_id ? "Reviewer " + row.reviewer_id : "Earlier anonymous response"));
    for (const [name, value] of Object.entries(row.answers))
    {
      item.append(element("p", `${name} — ${value}`));
    }
    if (row.experience) item.append(element("p", "EXP: " + row.experience));
    if (row.comment) item.append(element("p", row.comment));
    recent.append(item);
  }
  if (!data.responses.length) recent.append(element("p", "No responses yet."));
  const panels = [summary, group, systems, element("p", data.systems_note, "muted"), ratings, recent];
  if (updated) view.replaceChildren(...panels);
  else show(...panels);
  clearInterval(resultRefresh);
  resultRefresh = setInterval(async () =>
  {
    if (document.hidden || view.contains(document.activeElement)) return;
    try
    {
      const latest = await api(admin + "results");
      if (summary.isConnected && (latest.total !== data.total
        || JSON.stringify(latest.reviewers) !== JSON.stringify(data.reviewers))) await dashboard(latest);
    }
    catch
    {
      // The manual refresh control reports connection errors.
    }
  }, 3000);
}

function login()
{
  const panel = card("Administrator sign-in");
  const form = element("form");
  const password = field(form, "Administrator password", "password", "", 512);
  password.autocomplete = "current-password";
  password.required = true;
  const submit = element("button", "Sign in");
  form.append(submit);
  form.addEventListener("submit", async (event) =>
  {
    event.preventDefault();
    message();
    submit.disabled = true;
    try
    {
      csrf = (await api("/api/login", {admin: true, credential: password.value})).csrf;
      await dashboard();
    }
    catch (error)
    {
      message(error.message, true);
    }
    finally
    {
      submit.disabled = false;
    }
  });
  panel.append(form);
  show(panel);
}

async function start()
{
  const config = await api("/api/info");
  if (config.demonstration) document.getElementById("mode").textContent = "Synthetic demonstration";
  if (config.surface === "admin")
  {
    try
    {
      csrf = (await api("/api/me")).csrf;
    }
    catch
    {
      login();
      return;
    }
    await dashboard();
  }
  else
  {
    let identity;
    try
    {
      try
      {
        identity = await api(survey + "/current");
      }
      catch (error)
      {
        if (error.status !== 404 && error.status !== 405) throw error;
        identity = await api(survey + "/me");
      }
    }
    catch (error)
    {
      if (![401, 404, 405].includes(error.status)) throw error;
      await participation();
      return;
    }
    await resume(identity);
  }
}

start().catch((error) => show(element("p", error.message, "error")));
