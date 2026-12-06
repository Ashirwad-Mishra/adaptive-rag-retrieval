import json
import os
import re
import time
from pathlib import Path

from dotenv import load_dotenv

from app.ingestion.pdf_loader import load_pdfs
from app.chunking.text_splitter import split_documents
from app.generation.factory import get_llm_provider


load_dotenv()


DOCUMENTS_DIR = Path("data/documents")

OUTPUT_FILE = Path(
    "data/evaluation/candidate_questions.json"
)

TARGET_CANDIDATES = 100

BATCH_SIZE = 5


CATEGORIES = [
    "definition",
    "factual",
    "conceptual",
    "causal",
    "comparative",
    "procedural",
    "multi_hop",
]


# Controlled schedule for the 10-question validation run.
CATEGORY_SCHEDULE = [
    "definition",
    "factual",
    "conceptual",
    "causal",
    "comparative",
    "procedural",
    "multi_hop",
    "conceptual",
    "causal",
    "comparative",
]


def clean_json_response(text):
    """
    Extract a JSON array from an LLM response.

    Handles markdown code fences and additional
    text surrounding the JSON array.
    """

    text = text.strip()

    text = re.sub(
        r"^```(?:json)?\s*",
        "",
        text,
        flags=re.IGNORECASE
    )

    text = re.sub(
        r"\s*```$",
        "",
        text
    )

    start = text.find("[")

    end = text.rfind("]")

    if start != -1 and end != -1:

        return text[
            start:end + 1
        ]

    return text


def is_substantive_chunk(document):
    """
    Reject chunks that are too short or predominantly
    bibliographic metadata.
    """

    text = document.page_content.strip().lower()

    if len(text) < 300:
        return False

    metadata_terms = [
        "received:",
        "accepted:",
        "published:",
        "doi:",
        "copyright",
    ]

    metadata_hits = sum(
        term in text
        for term in metadata_terms
    )

    if metadata_hits >= 2:
        return False

    lines = [
        line.strip()
        for line in text.splitlines()
        if line.strip()
    ]

    if len(lines) <= 12:

        affiliation_terms = [
            "university",
            "school of",
            "department",
            "research lab",
            "college of",
        ]

        affiliation_hits = sum(
            any(
                term in line
                for term in affiliation_terms
            )
            for line in lines
        )

        if affiliation_hits >= 3:
            return False

    return True


def build_batch_prompt(
    documents,
    categories
):
    """
    Generate one question per source chunk.

    The category is controlled by Python rather than
    allowing the LLM to freely choose it.
    """

    passages = []

    for index, document in enumerate(
        documents,
        start=1
    ):

        content = document.page_content.strip()

        passages.append(
            f"""
SOURCE_ID: {index}

REQUIRED CATEGORY: {categories[index - 1]}

PASSAGE:
{content}
"""
        )

    joined_passages = "\n\n".join(
        passages
    )

    return f"""
You are creating an academic evaluation benchmark
for an Adaptive Retrieval-Augmented Generation (Adaptive RAG)
research project.

Generate exactly ONE question for EACH SOURCE_ID.

Each question MUST use the REQUIRED CATEGORY assigned
to that SOURCE_ID.

The category is NOT optional.
Do NOT select a different category.

Every question MUST be answerable using ONLY the
corresponding passage.

CATEGORY DEFINITIONS:

definition:
    Ask what a concept, method, component, or term means.

factual:
    Ask for specific substantive facts, components,
    stages, datasets, systems, or findings.

conceptual:
    Ask for an explanation of an idea, mechanism,
    relationship, or implication.

causal:
    Ask why something happens, why a method is useful,
    or what causes a particular outcome.

comparative:
    Ask about differences, advantages, disadvantages,
    trade-offs, or distinctions between approaches
    explicitly discussed in the passage.

procedural:
    Ask how a process, method, mechanism, or workflow works.

multi_hop:
    Ask a question requiring the connection of multiple
    related pieces of information within the SAME passage.

IMPORTANT BENCHMARK RULES:

1. Generate exactly one question per SOURCE_ID.
2. Use exactly the REQUIRED CATEGORY for that SOURCE_ID.
3. Do not combine different SOURCE_IDs.
4. The answer must be supported entirely by its passage.
5. Do not use outside knowledge.
6. Do not invent facts.
7. Do not invent citations, page numbers, or metadata.
8. Do not ask yes/no questions.
9. Avoid trivial questions copied directly from headings.
10. Avoid author names, affiliations, publication dates,
    DOI numbers, paper titles, and other bibliographic
    metadata unless the substantive passage specifically
    discusses that information.
11. Prefer questions about RAG methods, retrieval,
    routing, indexing, generation, mechanisms, findings,
    limitations, advantages, trade-offs, and processes.
12. Prefer questions that test understanding rather than
    simple keyword matching.
13. For multi_hop questions, connect multiple facts or
    relationships explicitly present in the SAME passage.
14. Do not create a comparative question unless the passage
    actually provides information that allows a comparison.
15. Do not create a procedural question unless the passage
    actually describes a process or mechanism.
16. Do not create a causal question unless the passage
    provides enough information to support the causal answer.
17. Return ONLY valid JSON.
18. Return a JSON ARRAY, not an object.

REQUIRED JSON FORMAT:

[
    {{
        "source_id": 1,
        "question": "...",
        "category": "{categories[0]}"
    }}
]

SOURCE MATERIAL:

{joined_passages}
"""


def generate_batch(
    llm,
    documents,
    categories
):
    """
    Generate one batch of questions.
    """

    prompt = build_batch_prompt(
        documents,
        categories
    )

    response = llm.generate(
        prompt
    )

    response = clean_json_response(
        response
    )

    try:

        results = json.loads(
            response
        )

    except json.JSONDecodeError:

        print(
            "Could not parse LLM response as JSON."
        )

        return []

    if not isinstance(
        results,
        list
    ):

        return []

    return results


def load_existing_questions():
    """
    Load previously generated candidates so generation
    can resume after interruption or quota exhaustion.
    """

    if not OUTPUT_FILE.exists():
        return []

    try:

        with OUTPUT_FILE.open(
            "r",
            encoding="utf-8"
        ) as file:

            data = json.load(
                file
            )

        if isinstance(
            data,
            list
        ):

            return data

    except (
        json.JSONDecodeError,
        OSError
    ):

        pass

    return []


def save_questions(questions):
    """
    Persist current progress.
    """

    OUTPUT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with OUTPUT_FILE.open(
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            questions,
            file,
            indent=4,
            ensure_ascii=False
        )


def question_key(question):
    """
    Normalize a question for duplicate detection.
    """

    return re.sub(
        r"\s+",
        " ",
        question.strip().lower()
    )


def attach_metadata(
    generated,
    document,
    question_id
):
    """
    Attach authoritative metadata from the source
    document rather than trusting the LLM.
    """

    page = document.metadata.get(
        "page_number",
        document.metadata.get(
            "page"
        )
    )

    source = document.metadata.get(
        "source",
        ""
    )

    document_name = document.metadata.get(
        "document_name",
        Path(source).name
        if source
        else "UNKNOWN"
    )

    chunk_id = document.metadata.get(
        "chunk_id",
        ""
    )

    return {
        "id": question_id,
        "question": generated["question"].strip(),
        "category": generated["category"],
        "document": document_name,
        "source": source,
        "relevant_pages": (
            [page]
            if page is not None
            else []
        ),
        "chunk_id": chunk_id,
        "evidence": document.page_content.strip()
    }


def validate_generated(
    generated,
    expected_source_ids,
    expected_categories
):
    """
    Validate the LLM response.

    A generated question is accepted only if:

    - source_id belongs to the current batch
    - source_id is unique
    - question is non-empty
    - category exactly matches the Python-assigned category
    """

    valid = []

    if not isinstance(
        generated,
        list
    ):

        return valid

    seen_source_ids = set()

    for item in generated:

        if not isinstance(
            item,
            dict
        ):

            continue

        source_id = item.get(
            "source_id"
        )

        question = item.get(
            "question"
        )

        category = item.get(
            "category"
        )

        if source_id not in expected_source_ids:
            continue

        if source_id in seen_source_ids:
            continue

        if not isinstance(
            source_id,
            int
        ):

            continue

        if not isinstance(
            question,
            str
        ):

            continue

        if not question.strip():
            continue

        category_index = source_id - 1

        if (
            category_index < 0
            or category_index >= len(
                expected_categories
            )
        ):

            continue

        expected_category = (
            expected_categories[
                category_index
            ]
        )

        if category != expected_category:
            continue

        seen_source_ids.add(
            source_id
        )

        valid.append(
            {
                "source_id": source_id,
                "question": question.strip(),
                "category": category
            }
        )

    return valid


def load_chunks():
    """
    Load all usable PDF chunks and remove obvious
    bibliographic/metadata-only chunks.
    """

    pages = load_pdfs(
        str(DOCUMENTS_DIR)
    )

    chunks = [
        chunk
        for chunk in split_documents(
            pages
        )
        if (
            chunk.page_content.strip()
            and is_substantive_chunk(
                chunk
            )
        )
    ]

    return chunks


def select_representative_chunks(
    chunks,
    target
):
    """
    Select chunks approximately evenly across all
    usable research papers.

    This prevents large papers from dominating
    the generated benchmark.
    """

    if not chunks:
        return []

    if target >= len(chunks):
        return chunks

    documents = {}

    for chunk in chunks:

        document_name = chunk.metadata.get(
            "document_name",
            "UNKNOWN"
        )

        documents.setdefault(
            document_name,
            []
        ).append(
            chunk
        )

    document_names = sorted(
        documents.keys()
    )

    if not document_names:
        return []

    base_count = (
        target // len(
            document_names
        )
    )

    remainder = (
        target % len(
            document_names
        )
    )

    selected = []

    for index, document_name in enumerate(
        document_names
    ):

        document_chunks = documents[
            document_name
        ]

        allocation = (
            base_count
            + (
                1
                if index < remainder
                else 0
            )
        )

        allocation = min(
            allocation,
            len(document_chunks)
        )

        if allocation <= 0:
            continue

        step = (
            len(document_chunks)
            / allocation
        )

        for selection_index in range(
            allocation
        ):

            position = int(
                selection_index * step
            )

            if position >= len(
                document_chunks
            ):

                position = (
                    len(document_chunks)
                    - 1
                )

            selected.append(
                document_chunks[
                    position
                ]
            )

    return selected


def get_category_schedule(
    start_index,
    count
):
    """
    Return the required category for each question.

    For the initial validation run, use the explicit
    CATEGORY_SCHEDULE.

    For larger runs, cycle through categories.
    """

    if count <= 0:
        return []

    schedule = []

    for index in range(
        start_index,
        start_index + count
    ):

        if index < len(
            CATEGORY_SCHEDULE
        ):

            category = (
                CATEGORY_SCHEDULE[
                    index
                ]
            )

        else:

            category = (
                CATEGORIES[
                    index % len(CATEGORIES)
                ]
            )

        schedule.append(
            category
        )

    return schedule


def main():

    print(
        "Loading documents..."
    )

    chunks = load_chunks()

    print(
        f"Usable substantive chunks: "
        f"{len(chunks)}"
    )

    existing = (
        load_existing_questions()
    )

    print(
        f"Existing candidates: "
        f"{len(existing)}"
    )

    if len(existing) >= TARGET_CANDIDATES:

        print(
            "Target already reached."
        )

        return

    remaining = (
        TARGET_CANDIDATES
        - len(existing)
    )

    selected_chunks = (
        select_representative_chunks(
            chunks,
            TARGET_CANDIDATES
        )
    )

    start_index = len(existing)

    remaining_chunks = (
        selected_chunks[
            start_index:
        ]
    )

    remaining_chunks = (
        remaining_chunks[
            :remaining
        ]
    )

    print(
        f"Remaining candidates: "
        f"{len(remaining_chunks)}"
    )

    if not remaining_chunks:
        return

    provider_name = os.getenv(
        "QUESTION_GENERATION_PROVIDER",
        "gemini"
    )

    print(
        f"Question generation provider: "
        f"{provider_name}"
    )

    llm = get_llm_provider(
        provider_name
    )

    questions = list(
        existing
    )

    used_questions = {
        question_key(
            item["question"]
        )
        for item in questions
        if (
            isinstance(
                item,
                dict
            )
            and isinstance(
                item.get(
                    "question"
                ),
                str
            )
        )
    }

    for batch_start in range(
        0,
        len(remaining_chunks),
        BATCH_SIZE
    ):

        batch = remaining_chunks[
            batch_start:
            batch_start + BATCH_SIZE
        ]

        print()

        print(
            f"Generating batch "
            f"{batch_start // BATCH_SIZE + 1} "
            f"({len(batch)} questions)..."
        )

        batch_categories = (
            get_category_schedule(
                start_index + batch_start,
                len(batch)
            )
        )

        print(
            "Required categories: "
            + ", ".join(
                batch_categories
            )
        )

        try:

            generated = generate_batch(
                llm,
                batch,
                batch_categories
            )

        except Exception as exc:

            print(
                "Generation failed:"
            )

            print(
                exc
            )

            print(
                "Saving progress before exit."
            )

            save_questions(
                questions
            )

            break

        expected_ids = set(
            range(
                1,
                len(batch) + 1
            )
        )

        valid = validate_generated(
            generated,
            expected_ids,
            batch_categories
        )

        added = 0

        for item in valid:

            source_id = item[
                "source_id"
            ]

            document = batch[
                source_id - 1
            ]

            key = question_key(
                item["question"]
            )

            if key in used_questions:
                continue

            question_number = (
                len(questions) + 1
            )

            question = attach_metadata(
                item,
                document,
                f"candidate_"
                f"{question_number:03d}"
            )

            questions.append(
                question
            )

            used_questions.add(
                key
            )

            added += 1

        save_questions(
            questions
        )

        print(
            f"Added {added} questions."
        )

        print(
            f"Progress: "
            f"{len(questions)}/"
            f"{TARGET_CANDIDATES}"
        )

        if (
            len(questions)
            >= TARGET_CANDIDATES
        ):

            break

        time.sleep(1)

    print()

    print(
        f"Saved {len(questions)} "
        f"candidates to "
        f"{OUTPUT_FILE}"
    )

    print()

    print(
        "Category distribution:"
    )

    counts = {}

    for question in questions:

        category = question.get(
            "category",
            "unknown"
        )

        counts[category] = (
            counts.get(
                category,
                0
            ) + 1
        )

    for category in CATEGORIES:

        print(
            f"{category:<15}"
            f"{counts.get(category, 0)}"
        )


if __name__ == "__main__":
    main()