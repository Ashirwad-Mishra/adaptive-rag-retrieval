"""Versioned adapters for publisher archives. Retrieval requests carry no gold."""

from collections import defaultdict
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import re
import tarfile
import unicodedata
import zipfile

RAW = Path("data/research-2/phase-2/raw")
PARTITIONS = ("train", "dev", "test")


def normalized(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).split())


def identity(text: str) -> str:
    return sha256(text.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Unit:
    id: str
    document_id: str
    text: str


@dataclass(frozen=True)
class Reference:
    id: str
    kind: str
    answers: tuple[str, ...]
    evidence: tuple[str, ...] = ()
    issues: tuple[str, ...] = ()
    evidence_count: int = 0

    @property
    def group(self) -> frozenset[str]:
        return frozenset(self.evidence) if not self.issues and self.kind != "unanswerable" else frozenset()


@dataclass(frozen=True)
class Provenance:
    archive: str
    member: str
    source_question_id: str


@dataclass(frozen=True)
class Hop:
    id: str
    question: str
    answer: str
    support_index: int


@dataclass(frozen=True)
class Record:
    id: str
    dataset: str
    partition: str
    query: str
    units: tuple[Unit, ...]
    references: tuple[Reference, ...]
    provenance: Provenance
    source_document_id: str | None = None
    hops: tuple[Hop, ...] = ()

    @property
    def answerability(self) -> str:
        kinds = {r.kind for r in self.references}
        if not kinds or "missing" in kinds:
            return "unknown"
        if kinds == {"unanswerable"}:
            return "unanswerable"
        if "unanswerable" in kinds:
            return "mixed"
        return "answerable"

    @property
    def evidence_groups(self) -> tuple[frozenset[str], ...]:
        return tuple(dict.fromkeys(r.group for r in self.references if r.group))


def complete_coverage(groups: tuple[frozenset[str], ...], supplied) -> bool | None:
    """Return undefined when the archive supplies no complete mapped group."""
    covered = frozenset(supplied)
    nonempty = [group for group in groups if group]
    return any(group <= covered for group in nonempty) if nonempty else None


def qasper_units(paper_id: str, paper: dict) -> tuple[Unit, ...]:
    document = f"qasper:{paper_id}"
    units = [Unit(f"{document}:abstract", document, paper["abstract"])]
    for si, section in enumerate(paper["full_text"]):
        for pi, paragraph in enumerate(section["paragraphs"]):
            units.append(Unit(f"{document}:s{si}:p{pi}", document, paragraph))
    return tuple(unit for unit in units if unit.text.strip())


def qasper_reference(entry: dict, exact, canonical) -> Reference:
    answer = entry["answer"]
    if answer["unanswerable"]:
        kind, answers = "unanswerable", ()
    elif answer["yes_no"] is not None:
        kind, answers = "boolean", ("yes" if answer["yes_no"] else "no",)
    elif answer["extractive_spans"]:
        kind, answers = "extractive", tuple(answer["extractive_spans"])
    elif answer["free_form_answer"]:
        kind, answers = "abstractive", (answer["free_form_answer"],)
    else:
        kind, answers = "missing", ()
    issues, evidence = [], []
    for text in answer["evidence"]:
        hits = exact.get(text) or canonical.get(normalized(text), ())
        if "FLOAT SELECTED" in text:
            issues.append("non_text_float")
        elif len(hits) == 1:
            evidence.append(hits[0])
        else:
            issues.append("ambiguous_text" if hits else "unmapped_text")
    if not answer["evidence"] and kind != "unanswerable":
        issues.append("missing_evidence")
    if kind == "missing":
        issues.append("missing_answer")
    return Reference(str(entry["annotation_id"]), kind, answers, tuple(evidence),
                     tuple(issues), len(answer["evidence"]))


def qasper_papers(raw: Path, partition: str):
    member = f"qasper-{partition}-v0.3.json"
    archive = "qasper-test-and-evaluator-v0.3.tgz" if partition == "test" else "qasper-train-dev-v0.3.tgz"
    with tarfile.open(raw / archive, "r:gz") as release:
        with release.extractfile(member) as stream:
            papers = json.load(stream)
    yield from ((archive, member, key, value) for key, value in papers.items())


def qasper_records(raw: Path, partition: str):
    for archive, member, paper_id, paper in qasper_papers(raw, partition):
        units = qasper_units(paper_id, paper)
        exact, canonical = defaultdict(list), defaultdict(list)
        for unit in units:
            exact[unit.text].append(unit.id)
            canonical[normalized(unit.text)].append(unit.id)
        for q in paper["qas"]:
            source_id = str(q["question_id"])
            yield Record(f"qasper:{source_id}", "qasper", partition, q["question"], units,
                         tuple(qasper_reference(a, exact, canonical) for a in q["answers"]),
                         Provenance(archive, member, source_id), f"qasper:{paper_id}")


def musique_records(raw: Path, partition: str):
    archive = "musique_data_v1.0.zip"
    member = f"data/musique_ans_v1.0_{partition}.jsonl"
    with zipfile.ZipFile(raw / archive) as release, release.open(member) as stream:
        for line in stream:
            q = json.loads(line)
            source_id = str(q["id"])
            key = f"musique-ans:{source_id}"
            ids = {}
            units = []
            supporting = set()
            for p in q["paragraphs"]:
                idx = p["idx"]
                if idx in ids:
                    raise ValueError(f"{key}: duplicate paragraph index")
                title = normalized(p["title"]).replace("_", " ").casefold()
                document = f"musique-title:{identity(normalized(title))}"
                ids[idx] = f"{key}:p{idx}"
                units.append(Unit(ids[idx], document, p["paragraph_text"]))
                if p.get("is_supporting") is True:
                    supporting.add(idx)
            hops = tuple(Hop(str(h["id"]), h["question"], h["answer"], h["paragraph_support_idx"])
                         for h in q.get("question_decomposition", ()))
            refs = ()
            if type(q.get("answerable")) is bool:
                issues = []
                kind = "span_or_short" if q["answerable"] else "unanswerable"
                if q["answerable"] and not q.get("answer"):
                    kind = "missing"
                    issues.append("missing_answer")
                if q["answerable"] and not supporting:
                    issues.append("missing_evidence")
                if any(h.support_index not in ids for h in hops):
                    issues.append("invalid_hop_support_index")
                if hops and {h.support_index for h in hops} != supporting:
                    issues.append("support_hop_disagreement")
                answers = tuple(dict.fromkeys(filter(None, (q.get("answer"), *q.get("answer_aliases", ())))))
                refs = (Reference(key, kind, answers,
                                  tuple(ids[idx] for idx in sorted(supporting)), tuple(issues), len(supporting)),)
            yield Record(key, "musique-ans", partition, q["question"], tuple(units), refs,
                         Provenance(archive, member, source_id), hops=hops)


def records(dataset: str, partition: str, raw: Path = RAW):
    if partition not in PARTITIONS:
        raise ValueError("Select an official partition")
    return {"qasper": qasper_records, "musique-ans": musique_records}[dataset](raw, partition)


def leakage_query_key(text: str) -> str:
    return identity(" ".join(re.findall(r"\w+", normalized(text).casefold())))
