(() => {
    "use strict";
    const config = JSON.parse(document.getElementById("single-review-config").textContent);
    const panel = document.getElementById("single-review");
    const storageKey = config.protocol + ":judgments";
    const keyOf = row => JSON.stringify([row.question_id, row.question_version, row.review_slot, row.reviewer_id]);
    const identity = value => value.trim().replace(/\s+/g, " ").toLowerCase();
    const versions = new Map(config.rows.map(row => [row.question_id, row]));
    const candidates = config.visible_ids.map(id => versions.get(id));
    const candidateIds = new Set(config.visible_ids);
    const formFields = {};
    const labels = {
        "question_validity": "Question correctness",
        "category_correctness": "Proposed category correctness (reference packet)",
        "reference_answer_correctness": "Reference answer correctness",
        "evidence_refs": "Evidence or group IDs, separated by semicolons",
        "duration_minutes": "Active review time in minutes",
    };
    let drafts = new Map();
    let start = null;
    let elapsed = 0;
    let active = null;
    let dirty = false;

    function element(tag, content = "", parent = panel) {
        const child = document.createElement(tag);
        child.textContent = content;
        parent.append(child);
        return child;
    }

    function field(parent, name, options = null, type = "text") {
        const label = element("label", labels[name] || name.replaceAll("_", " "), parent);
        const input = element(options ? "select" : type === "textarea" ? "textarea" : "input", "", label);
        if (options) {
            for (const value of ["", ...options]) {
                const option = element("option", value || "Select…", input);
                option.value = value;
            }
        } else if (input.tagName === "INPUT") {
            input.type = type;
        }
        return input;
    }

    function button(parent, title, action) {
        const input = element("button", title, parent);
        input.type = "button";
        input.addEventListener("click", action);
        return input;
    }

    element("h2", "Record a human judgment");
    const instructions = config.blind
        ? "Make an independent first pass here. Switch to the reference packet to assess category correctness before saving a complete judgment."
        : "Record your own findings. The proposed categories, explanations, and corrections are draft construction material.";
    element("p", instructions);
    const nav = element("fieldset");
    const reviewer = field(nav, "reviewer_id");
    reviewer.placeholder = "Stable human pseudonym";
    const slot = field(nav, "review_slot", ["A", "B"]);
    slot.value = "A";
    const picker = field(nav, "candidate", []);
    const status = element("p");
    status.setAttribute("role", "status");
    const editor = element("fieldset");
    editor.addEventListener("input", () => { dirty = true; });
    for (const [name, options] of Object.entries(config.choices)) {
        formFields[name] = field(editor, name, options);
    }
    const facts = field(editor, "essential_facts_checked", null, "checkbox");
    const evidence = formFields.evidence_refs = field(editor, "evidence_refs");
    const duration = formFields.duration_minutes = field(editor, "duration_minutes", null, "number");
    duration.min = "0.01";
    duration.step = "0.01";
    const comments = formFields.comments = field(editor, "comments", null, "textarea");
    element("p", "Check essential facts against the passages when an answer is present. For absence judgments, describe the corpus scope and what you checked.");

    function persist() {
        try {
            localStorage.setItem(storageKey, JSON.stringify([...drafts.values()]));
            return "Saved locally. Export CSV and back up JSON before closing.";
        } catch {
            return "Held in this page. Export CSV and back up JSON before closing.";
        }
    }

    function merge(records) {
        if (!Array.isArray(records)) throw new Error("Expected a JSON record list");
        let matched = 0;
        for (const row of records) {
            if (!row || !config.header.every(name => typeof row[name] === "string")) continue;
            const item = versions.get(row.question_id);
            if (!item || item.question_version !== row.question_version || item.intake_key !== row.intake_key
                    || !["A", "B"].includes(row.review_slot) || !row.reviewer_id.trim()
                    || row.reviewer_role !== "human_reviewer") continue;
            drafts.set(keyOf(row), row);
            matched++;
        }
        return matched;
    }

    function matchingDraft(item) {
        if (!item) return undefined;
        return [...drafts.values()].find(row => row.question_id === item.question_id
            && row.question_version === item.question_version && row.review_slot === slot.value
            && identity(row.reviewer_id) === identity(reviewer.value));
    }

    function load(key) {
        active = candidates.find(row => row.intake_key === key);
        const draft = matchingDraft(active);
        for (const [name, input] of Object.entries(formFields)) input.value = draft?.[name] || "";
        const lines = comments.value.split(/\r?\n/);
        facts.checked = lines.includes(config.facts);
        comments.value = lines.filter(line => line !== config.facts).join("\n");
        start = null;
        elapsed = 0;
        dirty = false;
        const saved = [...drafts.values()].filter(row => row.review_slot === slot.value
            && identity(row.reviewer_id) === identity(reviewer.value)).length;
        status.textContent = (draft ? "Saved local judgment. " : "No saved local judgment selected. ")
            + saved + " saved for this reviewer and slot.";
    }

    function canLeave() {
        return !dirty || window.confirm("Discard unsaved changes to this judgment?");
    }

    function refreshOptions() {
        const initial = active?.intake_key;
        const visible = candidates.filter(row => !document.getElementById("q" + row.intake_key).hidden);
        if (dirty && initial && !visible.some(row => row.intake_key === initial)) {
            visible.unshift(active);
        }
        picker.replaceChildren();
        for (const row of visible) {
            const option = element("option", row.intake_key, picker);
            option.value = row.intake_key;
        }
        if (initial && visible.some(row => row.intake_key === initial)) picker.value = initial;
        if (picker.value !== initial) load(picker.value);
    }

    picker.addEventListener("change", () => {
        if (!canLeave()) picker.value = active?.intake_key || "";
        else load(picker.value);
    });
    for (const input of [reviewer, slot]) {
        input.addEventListener("change", () => {
            if (dirty) {
                status.textContent = "The visible form still has unsaved changes. Check the reviewer and slot before saving.";
            } else load(picker.value);
        });
    }
    for (const input of document.querySelectorAll("#search, select[data-facet]")) {
        input.addEventListener("input", refreshOptions);
        input.addEventListener("change", refreshOptions);
    }
    function move(offset) {
        const next = picker.options[picker.selectedIndex + offset];
        if (next && canLeave()) {
            picker.value = next.value;
            load(picker.value);
        }
    }
    button(nav, "Previous", () => move(-1));
    button(nav, "Next", () => move(1));
    button(nav, "Open selected question", () => document.getElementById("q" + picker.value)?.scrollIntoView());
    for (const row of candidates) {
        const card = document.getElementById("q" + row.intake_key);
        button(card, "Review " + row.intake_key, () => {
            if (active?.intake_key !== row.intake_key) {
                if (!canLeave()) return;
                picker.value = row.intake_key;
                load(picker.value);
            }
            panel.scrollIntoView();
        });
    }
    const actions = element("fieldset");
    button(actions, "Start or resume timer", () => {
        if (start === null && active) start = performance.now();
        status.textContent = "Review timer running.";
    });
    function pause() {
        if (start !== null) {
            elapsed += performance.now() - start;
            start = null;
            duration.value = Math.max(0.01, elapsed / 60000 + (matchingDraft(active)
                ? Number(matchingDraft(active).duration_minutes) : 0)).toFixed(2);
        }
    }
    button(actions, "Pause timer", pause);
    button(actions, "Save completed judgment", () => {
        pause();
        if (!active || !reviewer.value.trim() || !slot.value || !Number.isFinite(Number(duration.value))
                || Number(duration.value) <= 0 || !Object.keys(config.choices).every(name => formFields[name].value)
                || (formFields.recommendation.value !== "approve" && !comments.value.trim())) {
            status.textContent = "Choose a candidate and complete every assessment, reviewer ID, and duration. Explain non-approvals.";
            return;
        }
        if (active.imported_slots.includes(slot.value)) {
            status.textContent = "This slot already contains an imported judgment for the current version.";
            return;
        }
        const scope = formFields.answerability.value;
        if (formFields.recommendation.value === "approve" && (
            scope === "unanswerable" ? !comments.value.trim() : !facts.checked || !evidence.value.trim()
        )) {
            status.textContent = "Record evidence references and confirm essential facts, or explain the absence judgment.";
            return;
        }
        const record = {
            question_id: active.question_id, question_version: active.question_version,
            intake_key: active.intake_key, review_slot: slot.value, reviewer_id: reviewer.value.trim(),
            reviewer_role: "human_reviewer", reviewed_at: new Date().toISOString(),
        };
        for (const [name, input] of Object.entries(formFields)) record[name] = input.value.trim();
        if (facts.checked) record.comments = [config.facts, record.comments].filter(Boolean).join("\n");
        const previous = matchingDraft(active);
        if (previous) drafts.delete(keyOf(previous));
        drafts.set(keyOf(record), record);
        elapsed = 0;
        dirty = false;
        status.textContent = persist();
    });

    function download(name, body, type) {
        const url = URL.createObjectURL(new Blob([body], {type}));
        const link = document.createElement("a");
        link.href = url;
        link.download = name;
        document.body.append(link);
        link.click();
        link.remove();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
    }
    const cell = value => '"' + value.replaceAll('"', '""') + '"';
    button(actions, "Export reviewer CSV", () => {
        const records = [...drafts.values()].filter(row => candidateIds.has(row.question_id)
            && row.review_slot === slot.value
            && identity(row.reviewer_id) === identity(reviewer.value)
            && !versions.get(row.question_id).imported_slots.includes(row.review_slot));
        if (!records.length) {
            status.textContent = "No completed local judgments for the selected reviewer and slot.";
            return;
        }
        const rows = [config.header, ...records.map(row => config.header.map(key => row[key]))];
        download("human-judgments-" + slot.value + ".csv", "\uFEFF" + rows.map(row => row.map(cell).join(",")).join("\r\n"),
            "text/csv;charset=utf-8");
        status.textContent = records.length + " completed local judgments exported. Import the CSV using the project command.";
    });
    button(actions, "Back up JSON", () => download("local-review-backup.json",
        JSON.stringify([...drafts.values()], null, 2), "application/json"));
    const restore = field(actions, "restore_json_backup", null, "file");
    restore.accept = ".json,application/json";
    restore.addEventListener("change", async () => {
        if (!restore.files.length || !canLeave()) return;
        try {
            const count = merge(JSON.parse(await restore.files[0].text()));
            load(picker.value);
            status.textContent = count + " exact-version local judgments restored. " + persist();
        } catch (error) {
            status.textContent = "Backup could not be restored. " + error.message;
        } finally {
            restore.value = "";
        }
    });
    window.addEventListener("beforeunload", event => {
        if (dirty) {
            event.preventDefault();
            event.returnValue = "";
        }
    });
    try {
        merge(JSON.parse(localStorage.getItem(storageKey) || "[]"));
    } catch {
        // Some browsers disable storage on local file pages. Exports still work.
    }
    refreshOptions();
})();
