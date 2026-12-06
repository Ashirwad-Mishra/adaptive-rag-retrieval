"""Bind public rights findings and conditional token admission to sealed evidence."""

from collections import Counter, defaultdict
from pathlib import Path
import csv
from io import StringIO
import re
import sys

from app.benchmark_data.acquisition import atomic_bytes, atomic_json
from app.benchmark_data.expansion import check_seal, seal
from app.benchmark_data.identifiers import file_sha256
from app.benchmark_data.schema import read_json
from app.evaluation.phase4d import run_git
from app.evaluation.run_manifest import utc_timestamp

PARENT = Path("data/experiments/phase4f3c/2026-12-06T131951616519+0000-bff93e4346")
PILOT = Path("data/experiments/phase4f3b/groq-micro-pilot-2026-12-06T124846182568+0000-87b58b0278")
PILOT_CLEARANCE = Path("data/experiments/phase4f3b/groq-assessment-clearance-2026-12-06T123352582266+0000-b743aac518")
BASE = Path("data/benchmarks/academic-multidomain-v1")
USENIX_POLICY = "https://www.usenix.org/conferences/author-resources/submissions-policy"
USENIX_CONSENT = "https://www.usenix.org/sites/default/files/consent_author_proceedings.pdf"
ACL_POLICY = "https://aclanthology.org/faq/copyright/"
ARXIV_TERMS = "https://info.arxiv.org/help/license/index.html"
PUBLIC_MODEL = "https://console.groq.com/docs/model/openai/gpt-oss-120b"
ORG_LIMITS = "https://console.groq.com/docs/rate-limits"
PROJECT_LIMITS = "https://console.groq.com/docs/projects"


def source_findings(notices):
    by_doc = {}
    for doc_id, row in notices.items():
        article = row["publisher_listing"]
        title = row["title"]
        urls = [article]
        paper_pdf = None
        artifact_scope = None
        if "usenix.org/" in article:
            urls.extend([USENIX_POLICY, USENIX_CONSENT])
            status = "article_text_permission_not_established"
            basis = ("Public proceedings access and generic publication consent. Authors retain copyright, and the "
                     "grant to USENIX is non-sublicensable. The publication page and checked bound PDF front matter "
                     "do not establish a downstream grant for the exact article text.")
            license_name = "USENIX publication consent only; downstream text license unverified"
            exclusion = "Any third-party material must be cleared separately. No title-level permission inferred from artifacts."
            if "Browser Extension Developers" in title:
                paper_pdf = "https://www.usenix.org/system/files/usenixsecurity25-agarwal-shubham.pdf"
                urls.extend([paper_pdf, "https://www.usenix.org/system/files/usenixsecurity25-appendix-agarwal-shubham.pdf"])
                artifact_scope = "Paper distinguishes open instruments/code/book from withheld raw transcripts. These artifact statements do not license article text. Review any participant quotation independently."
            elif "Compliance at Scale" in title:
                urls.append("https://www.usenix.org/system/files/usenixsecurity25-appendix-hausladen.pdf")
                artifact_scope = "Separate artifact appendix; no identified grant covering the paper excerpts."
            elif title.startswith("Poby:"):
                paper_pdf = "https://www.usenix.org/system/files/atc25-chang.pdf"
                urls.append(paper_pdf)
            elif title.startswith("GPREEMPT:"):
                urls.extend(["https://www.usenix.org/system/files/atc25-fan.pdf", "https://github.com/thustorage/GPreempt"])
                artifact_scope = "The linked project repository's Apache-2.0 license governs distributed repository material; no extension to publisher PDF text found."
            elif title.startswith("BLADE:"):
                urls.extend(["https://www.usenix.org/system/files/nsdi26-guo-fengqian.pdf", "https://arxiv.org/html/2603.16119v1", ARXIV_TERMS])
                artifact_scope = "The identified arXiv version explicitly carries an arXiv perpetual non-exclusive license, which gives arXiv limited distribution rights."
        elif "arxiv.org/" in article:
            urls.extend(["https://arxiv.org/html/2602.00296v1", ARXIV_TERMS,
                         "https://github.com/ziqiwang0908/RAGRouter-Bench",
                         "https://huggingface.co/datasets/Chaplain0908/RAGRouter"])
            status = "article_text_permission_not_established"
            basis = "Version 1 identifies the arXiv perpetual non-exclusive license. arXiv describes that license as limited distribution rights for arXiv and limits other reuse."
            license_name = "arXiv perpetual non-exclusive license for the manuscript"
            exclusion = "No exact third-party text or dataset permission verified in the manuscript excerpts."
            artifact_scope = "The repository README describes MIT for the project and links to the manuscript by citation. It does not establish a license for the manuscript; dataset terms likewise have separate scope."
        else:
            paper_pdf = "https://aclanthology.org/2026.acl-long.38.pdf"
            urls.extend([paper_pdf, ACL_POLICY,"https://github.com/FastVRAG/FastV-RAG",
                         "https://en.wikipedia.org/wiki/Bigfin_reef_squid", "https://foundation.wikimedia.org/wiki/Policy:Terms_of_Use"])
            status = "article_cc_by_exact_embedded_example_remains_blocked"
            license_name = "CC BY 4.0 for ACL material"
            basis = "The ACL Anthology policy covers ACL material and excludes third-party material. The frozen span includes Figure 4's example outside ordinary article prose; a portion matches the named Wikipedia article."
            exclusion = "The Wikipedia match establishes provenance for part of the example only. Whole-excerpt source mapping and applicable terms and attribution were not established. Paper dataset statements and the code license do not resolve that scope."
            artifact_scope = "Apache-2.0 applies to the FastV-RAG code repository. The paper separately describes VideoSimpleQA as CC BY-NC-SA 4.0; this is not proof of the exact example's provenance."
        by_doc[doc_id] = {**row, "checked_public_urls": list(dict.fromkeys(urls)), "article_status": status,
                          "applicable_license": license_name, "supporting_evidence": basis,
                          "third_party_exclusion": exclusion, "separate_repository_or_artifact": artifact_scope}
    return by_doc


def reevaluate(negative, decisions):
    contexts = defaultdict(list)
    for context in negative["contexts"]:
        contexts[context["question_id"]].append(context)
    candidates = []
    for row in negative["candidates_in_frozen_order"]:
        group = contexts[row["question_id"]]
        assert len({c["system"] for c in group}) == 8
        passed = []
        blocked = []
        for eid in sorted({eid for c in group for eid in c["evidence_ids"]}):
            record = negative["spans"][eid]
            doc = record["source"]["document_id"]
            original = record["clearance"]
            if original == "cc_by_recorded_exact_span_needs_third_party_review":
                passed.append(eid)
            elif doc in decisions:
                blocked.append({"evidence_id": eid, "source": record["source"], "text_sha256": record["text_sha256"],
                                "rights_status": decisions[doc]["article_status"]})
            else:
                raise ValueError("No decision for blocked source")
        candidates.append({**row, "context_count": len(group), "covered_provisionally_licensed_spans": passed,
                           "unresolved_spans": blocked, "eligible_for_provisional_shortlist": not blocked})
    return candidates


def main(run):
    assert len(check_seal(PARENT)) == 13 and len(check_seal(PILOT)) == 13 and len(check_seal(PILOT_CLEARANCE)) == 11
    negative = read_json(run/"negative-complete-contexts.json")
    decisions = source_findings(read_json(run/"publication-notices.json"))
    assert len(decisions) == 18
    candidates = reevaluate(negative, decisions)
    eligible = [row for row in candidates if row["eligible_for_provisional_shortlist"]][:2]
    by_doc = defaultdict(list)
    for row in candidates:
        blocking_docs = {x["source"]["document_id"] for x in row["unresolved_spans"]}
        if len(blocking_docs)==1:
            doc = next(iter(blocking_docs))
            by_doc[doc].append({"question_id":row["question_id"], "question_version":row["question_version"],
                                "question_sha256":row["query_sha256"], "required_exact_spans":row["unresolved_spans"]})
    efficient = [{"document_id":doc,"title":decisions[doc]["title"],"rights_contact_start":decisions[doc]["publisher_listing"],
                  "candidates":rows} for doc,rows in by_doc.items() if len(rows)>=2]
    atomic_json(run/"source-permissions-and-frozen-reranking.json", {
        "provisional_negative_candidates":len(eligible),"documents":decisions,
        "question_decisions_in_frozen_order":candidates,"single_document_permission_paths":efficient,
        "passage_checks":{"candidates":len(candidates),"supplied_context_occurrences":len(negative["contexts"]),
                          "distinct_exact_spans":len(negative["spans"])},
        "prior_selection_policy_sha256":file_sha256(PARENT/"selection-policy.json"),
        "selection_rule":"Reevaluate unchanged candidates in the frozen order. No ranking, context, wording or eligibility rule changed.",
        "frozen_qualifiers":eligible,
    })
    count_data = read_json(run/"token-counted-variants.json")
    pilot_budget = read_json(PILOT/"budget-ledger.json")
    headers = pilot_budget["last_reported_headers"]
    assert headers["x-ratelimit-limit-tokens"]=="8000" and headers["x-ratelimit-limit-requests"]=="1000"
    plan = read_json(PARENT/"resource-and-pacing-plan.json")
    old_keys = {(r["question_id"],r["system"],r["round"],r["stage"])
                for r in plan["request_variants_requiring_tokenizer_or_admission_check"]}
    variants = count_data["results"]
    assert {(r["question_id"],r["system"],r["round"],r["stage"]) for r in variants}==old_keys
    common = {"organization_published_free_rpm":30,"organization_published_free_rpd":1000,
              "organization_published_free_tpm":8000,"organization_published_free_tpd":200000,
              "project":"Existing Free Plan project used by Phase 4F.3B",
              "project_effective_tpm_last_observed":int(headers["x-ratelimit-limit-tokens"]),
              "project_effective_rpd_last_observed":int(headers["x-ratelimit-limit-requests"]),
              "project_configured_rpm_tpd_or_lower_limits_current":None,
              "last_observed_remaining_tpm":int(headers["x-ratelimit-remaining-tokens"]),
              "last_observed_remaining_rpd":int(headers["x-ratelimit-remaining-requests"]),
              "daily_token_headroom":None,"current_minute_token_headroom":None,
              "quota_sources":[PUBLIC_MODEL,ORG_LIMITS,PROJECT_LIMITS]}
    output = []
    for row in variants:
        reserved = row["total_reservation"]
        output.append({**row, **common, "full_window_margin":8000-reserved,
                       "could_fit_with_last_reported_remaining_tpm":reserved<=common["last_observed_remaining_tpm"],
                       "provider_admission_verified":False})
    atomic_json(run/"token-admission-decisions.json", {"results":output,"recorded_headers":headers,
                "static_vocabulary_sha256":count_data["source_hash"],
                "provider_admission_note":"Measured offline token estimates clear the full historical minute ceiling, not the remaining historical minute balance. Replenishment can restore enough capacity if current effective ceilings are unchanged. No daily headroom, provider reserve mechanic, cache credits or current project-specific caps assumed."})
    csv_fields = ("question_id","system","round","stage","estimated_input_tokens","reserved_completion_tokens",
                  "total_reservation","gpt_oss_context_window","organization_published_free_tpm",
                  "project_effective_tpm_last_observed","full_window_margin","decision","quota_replenishment","uncertainty")
    stream=StringIO(newline="")
    writer=csv.DictWriter(stream,fieldnames=csv_fields,extrasaction="ignore")
    writer.writeheader()
    writer.writerows(output)
    atomic_bytes(run/"token-admission-decisions.csv",stream.getvalue().encode("utf-8"))

    d=read_json(PARENT/"execution-manifest.json")
    assert len(d["provisional_ordered_jobs"])==64 and d["attempt_budgets"]["combined_cap"]==165
    index_licenses={}
    docs={doc["document_id"]:doc for doc in read_json(BASE/"corpus.json")["documents"]}
    for path in sorted((BASE/"indexes"/"retrieval-minilm-v1").glob("corpus-*")):
        manifest=read_json(path/"index-manifest.json")
        index_licenses[path.name]=dict(Counter(docs[k]["license_or_access"].split(";")[0] for k in manifest["document_ids"]))
    options={
        "eight_question": {"jobs":64,"questions":8,"cap_first_attempts_from_existing_contexts":120,"automatic_execution":False,
                          "decision":"Approve exact eight-question/101-span shortlist and reduced estimand. Omits the provisional negative stratum; original eight-system corpus/runtime and 64-job order stay intact."},
        "original_ten_question": {"jobs":80,"questions":10,"cap_total_attempts":165,"eligible_negative_questions":len(eligible),
                                  "decision":"Obtain documented article-text grants and any third-party permissions for at least one two-candidate path, then finish exact approvals and seal the full order."},
        "licensed_packet_negative_diagnostic": {"status":"separately_feasible_as_fixed_context_protocol_only",
             "existing_archived_index_license_inventory":index_licenses,
             "protocol":"Reuse a separately authorized, immutable packet from the previously reviewed 24 CC BY PMLR excerpts. With separate approval, define two new negative prompts, verify absent only against that finite packet, and compare grounded generation with and without the frozen assessment/strict abstention gate using the same model and settings.",
             "limits":"No complete licensed-only archived retrieval index exists. The proposed fixed-context comparison is not eight-system retrieval, does not test corpus-wide absence and never substitutes for the missing Phase 4F.3C stratum.",
             "approval":"Separate scope, new exact prompt ownership and finite-packet reference check, current provider quota, and permission to send the exact packet under this new use.",
             "fixed_evidence_seal":file_sha256(PILOT_CLEARANCE/"SHA256SUMS.txt"),
             "fixed_evidence_local_path":(PILOT_CLEARANCE/"local-review-evidence.json").as_posix()},
    }
    atomic_json(run/"execution-options.json",options)
    opt_lines=[]
    for p in efficient:
        opts=", ".join(q["question_id"][-12:] for q in p["candidates"])
        opt_lines.append(f"- {p['title']} is the only remaining source-rights blocker for candidates {opts}. "
                         f"[Publisher listing]({p['rights_contact_start']})")
    lines=["# Execution blocker resolution", "",
          "The exact 24 request variants pass the offline token-capacity screen. The ten-question matched diagnostic remains blocked on passage permissions.", "",
          "## Permission decision", "",
          f"The frozen replay checked all {len(negative['contexts'])} supplied-context occurrences and "
          f"{len(negative['spans'])} unique spans across {len(candidates)} candidates. No candidate passed all rights gates. "
          "USENIX publishes openly while authors retain rights under a non-sublicensable publisher grant. "
          "The arXiv manuscript's non-exclusive license grants limited distribution rights to arXiv. The FastV-RAG embedded example remains outside the verified article-text clearance.",
          "", *opt_lines,
          "", "A written grant should cover the exact hashed passages, copying, and transmission to Groq for research processing. Confirm authority over any third-party content or participant quotations separately. Do not transmit the blocked excerpts while requesting permission unless separately authorized.",
          "", "[All source decisions, exact hashes and minimal permission paths](source-permissions-and-frozen-reranking.json)",
          "", "## Token admission", "",
          f"The unchanged requests reserve {min(x['total_reservation'] for x in output):,}–{max(x['total_reservation'] for x in output):,} "
          "tokens using the pinned Harmony vocabulary, exact message and schema counts, a framing margin, and the frozen completion allowance. "
          "They fit the 131,072-token model context and the full historically observed 8,000 TPM ceiling. "
          "The last saved remaining balance was 2,730 TPM, so each would have had to wait in that observed window. "
          "The replenished window is sufficient only if the effective ceiling remains at least the reservation and concurrent usage leaves enough headroom. "
          "Current lower project limits and daily token headroom are unverified. No prompt text was sent.",
          "", "[Per-variant admission decisions](token-admission-decisions.csv)", "",
          "## Choose the experimental scope", "",
          "| Option | Scope | Decision needed |", "| --- | --- | --- |",
          "| Eight-question diagnostic | 64 jobs across all eight systems, unchanged corpus. No provisional negatives. | Approve the exact provisional content and reduced scope. Check live project quota before execution. |",
          "| Original ten-question diagnostic | 80 matched jobs, all five strata, 165 maximum attempts. | Resolve both negative slots, confirm the rest of the exact text, then seal the full order for one execution approval. |",
          "| Licensed fixed-context negative diagnostic | Separate finite-excerpt test of assessment and abstention. No licensed-only archived index exists. | Approve a separate scope and exact packet and prompts. No pooled comparison or claim of corpus-wide absence. |",
          "", "Nothing was dispatched. No alternative is authorized by this packet."]
    atomic_bytes(run/"consolidated-decisions.md",("\n".join(lines)+"\n").encode("utf-8"))
    atomic_json(run/"resolution-manifest.json", {
        "schema":"phase4f3c-blocker-resolution-v1","recorded_utc":utc_timestamp(),
        "parent_preparation_inventory_sha256":file_sha256(PARENT/"SHA256SUMS.txt"),
        "pilot_inventory_sha256":file_sha256(PILOT/"SHA256SUMS.txt"),
        "pilot_clearance_inventory_sha256":file_sha256(PILOT_CLEARANCE/"SHA256SUMS.txt"),
        "provider_attempts":0,"heldout_accessed":False,"pilot_and_diagnostic_execution":False,
        "git":run_git(Path.cwd()),"full_80_job_manifest_created":False,
        "static_asset":"Public OpenAI tiktoken rank table, hash pinned and used locally. No Groq requests.",
    })
    seal(run)
    print("Verified",len(check_seal(run)),"sealed files.")
    print("Eligible negative candidates:",len(eligible),"minimal permission alternatives:",[p["title"] for p in efficient])
    print("Context, token and old prior seals checked:",len(variants),len(candidates),len(decisions))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
