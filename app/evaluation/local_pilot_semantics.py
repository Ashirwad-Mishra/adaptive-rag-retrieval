"""Evaluate the sealed pilot with the approved loopback-only Ollama judge."""

from argparse import ArgumentParser
from collections import Counter
from contextlib import closing
from http.client import HTTPConnection
import csv
import io
import json
from math import ceil
from pathlib import Path
from random import Random
import re
import sqlite3
from time import perf_counter

from jsonschema import Draft202012Validator, ValidationError

from app.benchmark_data.acquisition import atomic_bytes, atomic_json
from app.benchmark_data.expansion import check_seal
from app.benchmark_data.identifiers import file_sha256, fingerprint
from app.benchmark_data.schema import read_json
from app.evaluation.final_research_audit import verified_inputs
from app.evaluation.final_research_findings import local_memory
from app.evaluation.run_manifest import utc_timestamp

PACKAGE = Path("docs/final-research/phase-3")
FROZEN_RUN = Path("data/experiments/final-research/phase2-20261227")
OUTPUT = Path("data/experiments/final-research/phase3-pilot-qwen3-4b")
PILOT = Path("data/experiments/phase4f3b/groq-micro-pilot-2026-12-06T124846182568+0000-87b58b0278")
CORPUS = Path("data/benchmarks/academic-multidomain-v1")
REGISTRY = Path("data/experiments/phase4f3c/2026-12-06T131951616519+0000-bff93e4346/semantic-review-units.json")
KINDS = ("answer_or_abstention", "assessment")
FIELDS = ("correctness", "completeness", "sufficiency", "assessment_rationale", "abstention")
PORT = 11437


def compact(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def bind(path, value):
    if path.is_file():
        if read_json(path) != value:
            raise ValueError(f"Prepared or checkpointed input changed: {path.name}")
    else:
        atomic_json(path, value)


def local_model(store, configuration):
    model, tag = configuration["tag"].split(":")
    path = store / "manifests" / "registry.ollama.ai" / "library" / model / tag
    local_digest = file_sha256(path)
    manifest = read_json(path)
    layers = []
    for layer in [manifest["config"], *manifest["layers"]]:
        algorithm, checksum = layer["digest"].split(":")
        blob = store / "blobs" / f"{algorithm}-{checksum}"
        if algorithm != "sha256" or blob.stat().st_size != layer["size"] or file_sha256(blob) != checksum:
            raise ValueError(f"Invalid model layer: {layer['mediaType']}")
        layers.append({"type": layer["mediaType"], "sha256": checksum, "bytes": layer["size"]})
    digest = local_digest
    if not digest.startswith(configuration["published_manifest_digest_prefix"]):
        # Ollama may wrap the original registry manifest in an extra manifest layer.
        wrappers = [item for item in layers if item["type"] == "application/vnd.docker.distribution.manifest.v2+json"]
        if len(wrappers) != 1:
            raise ValueError("Missing unique upstream registry manifest")
        digest = wrappers[0]["sha256"]
        upstream = read_json(store / "blobs" / f"sha256-{digest}")
        local_children = [item for item in manifest["layers"] if item["digest"] != f"sha256:{digest}"]
        if (not digest.startswith(configuration["published_manifest_digest_prefix"])
                or upstream["config"] != manifest["config"] or upstream["layers"] != local_children):
            raise ValueError("Ollama manifest differs from approved registry manifest")
    weights = [item for item in layers if item["type"].endswith(".model")]
    if len(weights) != 1 or not weights[0]["sha256"].startswith(configuration["published_weight_digest_prefix"]):
        raise ValueError("Model layer differs from approved Q4_K_M digest")
    template, = [item for item in layers if item["type"].endswith(".template")]
    return {"tag": configuration["tag"], "manifest_sha256": digest, "local_manifest_sha256": local_digest,
            "weight": weights[0],
            "embedded_tokenizer_container_sha256": weights[0]["sha256"], "template": template,
            "all_layers": layers}


def verified_sources():
    verified_inputs(Path.cwd())
    check_seal(PACKAGE)
    check_seal(PILOT)
    check_seal(REGISTRY.parent)
    current = check_seal(FROZEN_RUN)
    return len(current)


def prepare(configuration):
    units = read_json(REGISTRY)["pilot_units"]
    catalog_path = CORPUS / "annotation/single-review-v1/inputs/catalog.json"
    pages_path = CORPUS / "extracted/pages.json"
    catalog = read_json(catalog_path)["entries"]
    pages = {(row["document_id"], row["page_number"]): row["text"]
             for row in read_json(pages_path)["records"]}
    observations_path = PILOT / "per-job-observations.json"
    contexts = {}
    observations = read_json(observations_path)["rows"]
    for row in observations:
        for source in row["supplied_contexts"]:
            passages = source["source_passages"]
            if source["supplied_ids"] != [p["evidence_id"] for p in passages]:
                raise ValueError("Pilot supplied order differs")
            if contexts.setdefault((row["question_id"], source["payload_sha256"]), passages) != passages:
                raise ValueError("Pilot context digest has inconsistent contents")
    if [len(units[kind]) for kind in KINDS] != [13, 7]:
        raise ValueError("Pilot review unit counts differ from the frozen protocol")
    order_rng = Random(configuration["order_seed"])
    repeat_rng = Random(configuration["repeat_subset_seed"])
    slots = []
    repeats = []
    mapping = {}
    for kind in KINDS:
        keys = sorted(units[kind])
        subset = repeat_rng.sample(keys, ceil(len(keys) * configuration["repeat_fraction"]))
        order_rng.shuffle(keys)
        for key in keys:
            unit = units[kind][key]
            qid = unit["question_id"]
            entry = catalog[qid]
            if unit["question_version"] != entry["question_version"]:
                raise ValueError("Pilot question version mismatch")
            passages = contexts[qid, unit["context_payload_sha256"]]
            blinded_key = f"U{len(slots) + 1:02}"
            sources = {}
            visible = []
            for passage in passages:
                source = passage["source"]
                identity = (source["document_id"], source["filename"])
                alias = sources.setdefault(identity, f"D{len(sources) + 1:02}")
                page = pages[source["document_id"], source["page"]]
                if page[source["start"]:source["end"]] != passage["text"]:
                    raise ValueError("Pilot passage differs from the frozen page span")
                visible.append({"evidence_id": passage["evidence_id"], "text": passage["text"],
                                "source": alias, "page": source["page"]})
            output = dict(unit["exact_output"])
            message = {"unit_type": kind, "unit_key": blinded_key, "query": entry["record"]["question"],
                       "evidence": visible, "output": output}
            if kind == KINDS[0]:
                output["claims"] = [{"claim_id": f"C{i}", **claim}
                                    for i, claim in enumerate(output["claims"], 1)]
                if output["status"] in {"answered", "partially_answered"}:
                    message["draft_reference"] = entry["record"]["reference_answer"]
                    message["reference_facts"] = [
                        {"fact_id": f"F{i}", "text": fact}
                        for i, fact in enumerate(entry["details"].get("essential_facts", []), 1)
                    ]
            slots.append({"slot": f"{blinded_key}/1", "message": message})
            if key in subset:
                repeats.append({"slot": f"{blinded_key}/2", "message": message})
            mapping[blinded_key] = {"archived_unit_id": key, "question_id": qid,
                                    "question_version": unit["question_version"],
                                    "context_sha256": unit["context_payload_sha256"],
                                    "mapped_jobs": unit["mapped_jobs"],
                                    "source_aliases": {alias: list(identity) for identity, alias in sources.items()}}
    repeat_rng.shuffle(repeats)
    rubric_path = PACKAGE / "semantic-rubric.md"
    schema_path = PACKAGE / "semantic-output.schema.json"
    if (file_sha256(rubric_path) != configuration["rubric_sha256"]
            or file_sha256(schema_path) != configuration["output_schema_sha256"]):
        raise ValueError("Frozen judge prompts or schema changed")
    rubric = rubric_path.read_text(encoding="utf-8")
    definitions = rubric.split("## Frozen scoring definitions\n\n")[1].split("\n\n## Exact shared")[0]
    instructions = re.search(r"```text\n(.*?)\n```", rubric, flags=re.DOTALL).group(1)
    prepared = {"system": definitions + "\n\n" + instructions, "slots": slots + repeats,
                "source_sha256": {p.as_posix(): file_sha256(p) for p in
                                  (REGISTRY, observations_path, catalog_path, pages_path, rubric_path, schema_path)}}
    return prepared, mapping, read_json(schema_path)


def verify_judgment(result, message, validator):
    validator.validate(result)
    if result["unit_key"] != message["unit_key"]:
        raise ValueError("Returned judgment identity differs")
    evidence = {row["evidence_id"] for row in message["evidence"]}
    claims = {row["claim_id"]: row for row in message["output"].get("claims", [])}
    facts = {row["fact_id"] for row in message.get("reference_facts", [])}
    if (Counter(row["claim_id"] for row in result["claims"]) != Counter(claims.keys())
            or Counter(row["fact_id"] for row in result["facts"]) != Counter(facts)):
        raise ValueError("Claim or fact coverage differs")

    def decision(field, allowed):
        ids = field["evidence_ids"]
        if len(set(ids)) != len(ids) or not set(ids) <= allowed:
            raise ValueError("Judgment cited evidence outside the applicable set")
        if field.get("label") in {"entailed", "contradicted"} and not ids:
            raise ValueError("Entailment or contradiction needs evidence")
        if field.get("label") != "not_applicable" and not field["rationale"].strip():
            raise ValueError("Applicable judgment lacks rationale")

    for name in (*FIELDS, "reference_conflict"):
        decision(result[name], evidence)
    for row in result["claims"]:
        cited = set(claims[row["claim_id"]]["evidence_ids"]) & evidence
        if not cited and row["citation_entailment"]["label"] != "unsupported":
            raise ValueError("Uncited substantive claim is unsupported for citation entailment")
        decision(row["faithfulness"], evidence)
        decision(row["citation_entailment"], cited)
    assessed = message["unit_type"] == "assessment"
    answered = message["output"].get("status") in {"answered", "partially_answered"}
    abstained = message["output"].get("status") == "abstained"
    inapplicable = set()
    if assessed or not answered:
        inapplicable.update(("correctness", "completeness"))
    if not facts:
        inapplicable.add("completeness")
    if not abstained:
        inapplicable.add("abstention")
    if not assessed:
        inapplicable.add("assessment_rationale")
    if any(result[name]["label"] != "not_applicable" for name in inapplicable):
        raise ValueError("Judgment scored an inapplicable field")
    if any(result[name]["label"] == "not_applicable" for name in set(FIELDS) - inapplicable):
        raise ValueError("Judgment omitted an applicable field")


def inspect_runtime(configuration):
    server = loopback("/api/version")
    details = loopback("/api/show", {"model": configuration["tag"], "verbose": True})
    tokenizer = {key: val for key, val in details["model_info"].items() if key.startswith("tokenizer.")}
    if not tokenizer or details["details"]["quantization_level"] != "Q4_K_M":
        raise ValueError("Local judge tokenizer or quantization cannot be verified")
    return {"server": server, "tokenizer_metadata_sha256": fingerprint(tokenizer),
            "effective_template_sha256": fingerprint(details["template"]),
            "details": details["details"], "decoding": configuration["runtime"], "cpu_only": True}


def loopback(path, payload=None):
    with closing(HTTPConnection("127.0.0.1", PORT, timeout=480)) as client:
        client.request("GET" if payload is None else "POST", path,
                       body=None if payload is None else compact(payload).encode("utf-8"),
                       headers={"Content-Type": "application/json"})
        response = client.getresponse()
        body = json.loads(response.read())
        if response.status != 200:
            raise ValueError(f"Loopback Ollama HTTP {response.status}: {str(body.get('error', ''))[:250]}")
        return body


def score(slot, prepared, schema, configuration):
    options = configuration["runtime"]["options"]
    message = compact(slot["message"])
    # Qwen's byte-level BPE cannot exceed one token per content byte. Reserve fixed chat framing.
    bound = len(prepared["system"].encode()) + len(message.encode()) + 256
    if bound + options["num_predict"] > options["num_ctx"]:
        return {"status": "context_admission_unverified", "conservative_prompt_token_bound": bound}
    started = perf_counter()
    reply = loopback("/api/chat", {
        "model": configuration["tag"], "messages": [
            {"role": "system", "content": prepared["system"]},
            {"role": "user", "content": message},
        ], "stream": False, "format": schema, "think": False, "truncate": False, "shift": False,
        "options": {**options, "num_gpu": 0}, "keep_alive": "5m",
    })
    row = {"wall_seconds": perf_counter() - started, "returned_model": reply.get("model"),
           "prompt_tokens": reply.get("prompt_eval_count"), "completion_tokens": reply.get("eval_count"),
           "done_reason": reply.get("done_reason"), "conservative_prompt_token_bound": bound,
           "response_text_local_only": reply.get("message", {}).get("content")}
    if (reply.get("model") != configuration["tag"] or reply.get("done_reason") != "stop"
            or type(row["prompt_tokens"]) is not int or row["prompt_tokens"] + options["num_predict"] > options["num_ctx"]):
        return {**row, "status": "invalid_receipt"}
    try:
        result = json.loads(row["response_text_local_only"])
        verify_judgment(result, slot["message"], Draft202012Validator(schema))
    except (ValueError, TypeError, ValidationError) as error:
        return {**row, "status": "invalid_judgment", "error": str(error).splitlines()[0][:300]}
    return {**row, "status": "scored", "judgment": result}


def publish(output, slots, results, state):
    rows = [{**results.get(slot["slot"], {"status": "pending"}),
             "slot": slot["slot"], "unit_type": slot["message"]["unit_type"]} for slot in slots]
    primary = [row for row in rows if row["slot"].endswith("/1") and row["status"] == "scored"]
    unique_counts = Counter((row["unit_type"], name, row["judgment"][name]["label"])
                            for row in primary for name in FIELDS)
    unique_counts.update((row["unit_type"], name, item[name]["label"]) for row in primary
                         for item in row["judgment"]["claims"] for name in ("faithfulness", "citation_entailment"))
    unique_counts.update((row["unit_type"], "reference_fact", item["status"])
                         for row in primary for item in row["judgment"]["facts"])
    agreement = Counter()
    comparable = Counter()
    disagreements = []
    for row in rows:
        if not row["slot"].endswith("/2") or row["status"] != "scored":
            continue
        prior = results.get(row["slot"].replace("/2", "/1"), {})
        if prior.get("status") != "scored":
            continue
        left, right = prior["judgment"], row["judgment"]
        for field in FIELDS:
            labels = left[field]["label"], right[field]["label"]
            if labels == ("not_applicable", "not_applicable"):
                continue
            comparable[field] += 1
            agreement[field] += labels[0] == labels[1]
            if labels[0] != labels[1]:
                disagreements.append({"slot": row["slot"], "field": field, "primary": labels[0], "repeat": labels[1]})
        for key, identifier, fields in (("claims", "claim_id", ("faithfulness", "citation_entailment")),
                                        ("facts", "fact_id", ("status",))):
            after = {item[identifier]: item for item in right[key]}
            for item in left[key]:
                for field in fields:
                    pair = item[field], after[item[identifier]][field]
                    labels = tuple(value["label"] if isinstance(value, dict) else value for value in pair)
                    comparable[field] += 1
                    agreement[field] += labels[0] == labels[1]
                    if labels[0] != labels[1]:
                        disagreements.append({"slot": row["slot"], "field": field, "item": item[identifier],
                                              "primary": labels[0], "repeat": labels[1]})
    consistency = {key: {"agreements": agreement[key], "pairs": count, "disagreements": count - agreement[key]}
                   for key, count in comparable.items()}
    summary = {"execution": state, "provenance": "automated_model_assisted", "planned_primary_units": 20,
               "planned_repeat_units": 5, "scored_primary_units": len(primary),
               "status_counts": dict(Counter(row["status"] for row in rows)), "consistency": consistency,
               "repeat_disagreements": disagreements}
    measures = [{"unit_type": key[0], "dimension": key[1], "label": key[2], "n": total}
                for key, total in sorted(unique_counts.items())]
    atomic_json(output / "semantic-results.json", {**summary, "counts": measures, "records": rows})
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=("unit_type", "dimension", "label", "n"), lineterminator="\n")
    writer.writeheader()
    writer.writerows(measures)
    atomic_bytes(output / "semantic-results.csv", stream.getvalue().encode())
    lines = ["# Archived pilot semantic evaluation", "", f"**Execution status:** {state['status']}", "",
             f"Valid primary automated judgments: **{len(primary)}/20**. "
             f"Repeat slots completed with valid judgments: **{sum(row['slot'].endswith('/2') and row['status']=='scored' for row in rows)}/5**.",
             "", "The population comprises 13 deduplicated answer/abstention units and seven assessment units "
             "from the two-question training pilot. These are automated model-assisted judgments, with no human verification.",
             "", f"Slot statuses: {compact(summary['status_counts'])}.", ""]
    if state.get("available_bytes") is not None:
        lines.extend([f"Available RAM at launch check: {state['available_bytes'] / 1024**3:.2f} GiB. "
                      f"Frozen minimum before model load: {state['floor_bytes'] / 1024**3:.2f} GiB.", ""])
    if not primary:
        lines.extend(["Semantic rates and consistency are unavailable. Pending slots have no judgment.", ""])
    else:
        lines.extend(["| Unit type | Dimension | Label | Count |", "| --- | --- | --- | ---: |",
                      *(f"| {r['unit_type']} | {r['dimension']} | {r['label']} | {r['n']} |" for r in measures),
                      "", "## Repeat consistency", "", f"`{compact(consistency)}`", "",
                      "Agreement on repeated scoring measures consistency under this judge and configuration. "
                      "It does not establish correctness. The negative pilot question remains provisionally unanswerable.", ""])
    atomic_bytes(output / "semantic-evaluation-report.md", "\n".join(lines).encode())


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("model_store", type=Path)
    parser.add_argument("--inspect", action="store_true", help="Read loopback model metadata without loading weights")
    parser.add_argument("--score", action="store_true", help="Score via the dedicated loopback service when RAM permits")
    args = parser.parse_args()
    frozen_files = verified_sources()
    configuration = read_json(PACKAGE / "semantic-judge-config.json")
    model = local_model(args.model_store, configuration)
    prepared, mapping, schema = prepare(configuration)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    bind(OUTPUT / "blinded-inputs.json", prepared)
    bind(OUTPUT / "blind-map-local-only.json", mapping)
    bind(OUTPUT / "model-artifact.json", model)
    state = {"status": "prepared", "checked_utc": utc_timestamp(), "verified_phase2_files": frozen_files,
             "available_bytes": (local_memory() or {}).get("available_bytes_at_inventory"),
             "floor_bytes": configuration["headroom_floor_bytes"]}
    enough_memory = (state["available_bytes"] or 0) >= state["floor_bytes"]
    if args.inspect or (args.score and enough_memory):
        bind(OUTPUT / "runtime-identity.json", inspect_runtime(configuration))
    identity = fingerprint([prepared, model, configuration, file_sha256(Path(__file__))])
    with closing(sqlite3.connect(OUTPUT / "semantic-checkpoint.sqlite3")) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS identity (id INTEGER PRIMARY KEY CHECK(id=1), digest TEXT)")
        db.execute("INSERT OR IGNORE INTO identity VALUES(1,?)", (identity,))
        db.execute("CREATE TABLE IF NOT EXISTS results (slot TEXT PRIMARY KEY, result TEXT NOT NULL)")
        if db.execute("SELECT digest FROM identity WHERE id=1").fetchone() != (identity,):
            raise ValueError("Checkpoint belongs to different pilot inputs, model or settings")
        results = {key: json.loads(value) for key, value in db.execute("SELECT slot,result FROM results")}
        if args.score and enough_memory:
            for slot in prepared["slots"]:
                if slot["slot"] not in results:
                    row = score(slot, prepared, schema, configuration)
                    db.execute("INSERT INTO results VALUES (?,?)", (slot["slot"], compact(row)))
                    db.commit()
                    results[slot["slot"]] = row
                    print(f"{slot['slot']} {row['status']}", flush=True)
            state["status"] = "completed_with_recorded_outcomes"
        elif not enough_memory:
            state["status"] = "blocked_insufficient_ram"
        publish(OUTPUT, prepared["slots"], results, state)
    print(json.dumps(state))


if __name__ == "__main__":
    main()
