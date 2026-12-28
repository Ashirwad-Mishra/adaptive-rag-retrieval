"""Import sealed research artifacts and portable future packets without granting visibility."""

from pathlib import Path
import json

from .schema import KINDS, digest, hash_value, json_text, plain

FUTURE_SCHEMA = "portal-review-packet-v1"


def unit(unit_id, kind, qid, qversion, partition, question, evidence, answer, provenance,
         category="other", domain="other", difficulty="unknown", expert_locked=False, terminology=()):
    for value, name in ((unit_id, "review unit"), (qid, "question ID"), (qversion, "question version"),
                        (category, "category"), (domain, "domain"), (difficulty, "difficulty")):
        plain(value, 240, name)
    if kind not in KINDS or partition not in ("train", "validation", "demo", "restricted"):
        raise ValueError("Unsupported review kind or partition.")
    if type(expert_locked) is not bool:
        raise ValueError("Invalid expert classification.")
    restricted = partition == "restricted"
    if restricted:
        question, evidence, answer, terminology = "", [], None, ()
    else:
        plain(question, 20000, "question")
    safe_evidence = []
    for item in evidence:
        safe_evidence.append({"id": plain(item["id"], 240, "citation ID"),
                              "text": plain(item["text"], 35000, "excerpt")})
    allowed = {item["id"] for item in safe_evidence}
    if len(allowed) != len(safe_evidence) or len(safe_evidence) > 50:
        raise ValueError("Evidence identifiers must be unique and bounded.")
    safe_answer = None
    if answer is not None:
        status = answer["status"]
        if status not in ("answered", "partially_answered", "abstained", "generation_error"):
            raise ValueError("Unknown answer status.")
        claims = [{"text": plain(item["text"], 15000, "claim"),
                   "evidence_ids": [plain(e, 240, "answer citation") for e in item["evidence_ids"]]} for item in answer["claims"]]
        if any(not set(item["evidence_ids"]) <= allowed for item in claims):
            raise ValueError("Answer citation missing from the exact supplied context.")
        safe_answer = {"status": status, "claims": claims,
                       "unresolved": [plain(text, 6000, "unresolved item") for text in answer["unresolved"]]}
    terms = []
    for term in terminology:
        terms.append({"term": plain(term["term"], 120, "term"),
                      "definition": plain(term["definition"], 1000, "definition"),
                      "version": plain(term["version"], 120, "terminology version")})
    content = {"question": question, "evidence": safe_evidence, "answer": safe_answer, "terminology": terms}
    if not provenance.get("artifact_sha256"):
        raise ValueError("Source artifact hash is mandatory.")
    hash_value(provenance["artifact_sha256"], "artifact digest")
    return (unit_id, kind, qid, qversion, digest(content), partition, category, domain, difficulty,
            int(restricted), int(expert_locked), json_text(content), json_text(provenance))


def put_units(store, rows):
    added = 0
    with store.db(True) as db:
        mode = db.execute("SELECT value FROM settings WHERE key='mode'").fetchone()[0]
        for row in rows:
            if (row[5] == "demo") != (mode == "demo"):
                raise ValueError("Synthetic and research data require separate databases.")
            previous = db.execute("SELECT * FROM units WHERE id=?", (row[0],)).fetchone()
            if previous:
                if tuple(previous) != row:
                    raise ValueError("A stable unit ID refers to different content. Import a new version.")
                continue
            db.execute("INSERT INTO units VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)", row)
            added += 1
    return added


def original_review_units(project):
    """Verify historical inventories and use their existing immutable IDs."""
    from app.benchmark_data.expansion import check_seal
    from app.benchmark_data.identifiers import file_sha256
    from app.benchmark_data.schema import read_json
    from app.evaluation.router_training_data import ingest, lines
    release = project / "data/benchmarks/academic-multidomain-v1"
    source = release / "annotation/single-review-v1/inputs"
    check_seal(source)
    entries = read_json(source / "catalog.json")["entries"]
    samples = read_json(source / "calibration.json")["records"]
    inputs = ingest(project)
    phase4d = project / "data/experiments/phase4d-review/2026-12-06T071019962344+0000-01e26082da-workload-v2"
    phase4f2 = project / "data/experiments/phase4f2/2026-12-06T081442811111+0000-c03d528b43"
    phase4f3c = project / "data/experiments/phase4f3c/2026-12-06T131951616519+0000-bff93e4346"
    pilot = project / "data/experiments/phase4f3b/groq-micro-pilot-2026-12-06T124846182568+0000-87b58b0278"
    for root in (phase4d, phase4f2, phase4f3c, pilot):
        check_seal(root)

    def binding(path, **extra):
        return {"artifact": path.relative_to(project).as_posix(), "artifact_sha256": file_sha256(path),
                "seal_sha256": file_sha256(path.parent / "SHA256SUMS.txt"), **extra}

    def context_content(passages):
        return [{"id": row["evidence_id"], "text": row["text"]} for row in passages]

    def facet(entry, name):
        return entry.get("facets", {}).get(name) or "unknown"

    def question_row(qid, raw, sample=False):
        kind = "calibration" if sample else "benchmark"
        uid = f"{kind}:{qid}"
        qversion = raw["question_version"]
        path = source / ("calibration.json" if sample else "catalog.json")
        phase = inputs.phases.get(qid)
        if phase is None:
            return unit(uid, kind, qid, qversion, "restricted", "", [], None, binding(path), expert_locked=True)
        record = raw["record"]
        passages = [{"id": span["evidence_id"], "text": span["quote"]}
                    for group in record["gold_evidence_groups"] for span in group["items"]]
        passages = list({item["id"]: item for item in passages}.values())
        locked = record["answerability"] in {"unanswerable", "multiple_documents"}
        return unit(uid, kind, qid, qversion, phase, record["question"], passages, None, binding(path),
                    facet(raw, "category"), facet(raw, "domain"), facet(raw, "difficulty"), locked)

    def task(qid, qversion, metadata, uid, kind, question, passages, answer=None, locked=False):
        entry = inputs.entries[qid]
        if entry["question_version"] != qversion:
            raise ValueError("The review packet question version differs from the authorized release.")
        return unit(uid, kind, qid, qversion, inputs.phases[qid], question, passages, answer, metadata,
                    facet(entry, "category"), facet(entry, "domain"), facet(entry, "difficulty"), locked or entry["record"]["answerability"] == "multiple_documents")

    yield from (question_row(qid, raw) for qid, raw in entries.items())
    for sample in samples:
        qid = sample["question_id"]
        assert entries[qid]["question_version"] == sample["question_version"]
        yield question_row(qid, entries[qid], sample=True)
    path = phase4d / "review-packets.jsonl"
    metadata = binding(path)
    for packet in lines(path):
        yield task(packet["question_id"], packet["question_version"], {**metadata, "context_schema": packet["context_schema"],
                   "context_sha256": packet["representative_payload_sha256"]}, packet["context_id"], "sufficiency",
                   packet["query"], context_content(packet["passages"]))
    path = phase4f2 / "dense-verification-packets.jsonl"
    metadata = binding(path)
    for packet in lines(path):
        yield task(packet["question_id"], packet["question_version"], {**metadata, "intake_key": packet["intake_key"]},
                   packet["dense_context_id"], "dense", packet["query"], context_content(packet["dense_passages"]))
    matches = lines(pilot / "per-job-observations.jsonl") if (pilot / "per-job-observations.jsonl").exists() else (
        read_json(pilot / "matched-observations.json")["rows"])
    contexts = {(row["question_id"], ctx["payload_sha256"]): ctx["source_passages"]
                for row in matches for ctx in row["supplied_contexts"]}
    path = phase4f3c / "semantic-review-units.json"
    metadata = binding(path, pilot_seal=file_sha256(pilot / "SHA256SUMS.txt"))
    for key, group in read_json(path)["pilot_units"].items():
        for uid, row in group.items():
            qid = row["question_id"]
            context_hash = row["context_payload_sha256"]
            exact = row["exact_output"]
            is_answer = key == "answer_or_abstention"
            yield task(qid, row["question_version"],
                       {**metadata, "mapped_jobs": row["mapped_jobs"], "context_sha256": context_hash,
                        "original_assessment_metadata": None if is_answer else exact},
                       uid, "answer" if is_answer else "assessment", inputs.entries[qid]["record"]["question"],
                       context_content(contexts[qid, context_hash]), exact if is_answer else None)


def future_units(path, project):
    """Accept only sealed portable packets bound to authorized question versions."""
    from app.benchmark_data.expansion import check_seal
    from app.benchmark_data.identifiers import file_sha256
    from app.evaluation.router_training_data import ingest
    source = Path(path).resolve()
    assert source.parent != Path(project).resolve()
    check_seal(source.parent)
    packet = json.loads(source.read_bytes())
    if packet.get("schema") != FUTURE_SCHEMA:
        raise ValueError("Unknown portable packet schema.")
    inputs = ingest(Path(project))
    for row in packet["units"]:
        qid = row["question_id"]
        phase = inputs.phases.get(qid)
        if phase not in {"train", "validation"}:
            raise ValueError("Packet contains an unauthorized research question.")
        entry = inputs.entries[qid]
        if entry["question_version"] != row["question_version"] or entry["record"]["question"] != row["question"]:
            raise ValueError("Packet question does not match the exact authorized version.")
        content_hash = digest({"question": row["question"], "evidence": row["evidence"], "answer": row.get("answer")})
        if content_hash != row["content_sha256"]:
            raise ValueError("Portable packet content hash mismatch.")
        locked = row.get("expert_required", False) or entry["record"]["answerability"] in {"unanswerable", "multiple_documents"}
        metadata = {"artifact": source.name, "artifact_sha256": file_sha256(source),
                    "seal_sha256": file_sha256(source.parent / "SHA256SUMS.txt"), "origin": row["provenance"]}
        yield unit(row["id"], row["kind"], qid, row["question_version"], phase, row["question"], row["evidence"],
                   row.get("answer"), metadata, row.get("category", "other"), row.get("domain", "other"),
                   row.get("difficulty", "unknown"), locked, row.get("terminology", ()))
