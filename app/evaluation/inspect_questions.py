import json
from collections import Counter
from pathlib import Path


INPUT_FILE = Path(
    "data/evaluation/candidate_questions.json"
)


def main():

    if not INPUT_FILE.exists():

        print(
            f"File not found: {INPUT_FILE}"
        )

        print(
            "No candidate questions have been generated yet."
        )

        return

    with INPUT_FILE.open(
        "r",
        encoding="utf-8"
    ) as file:

        questions = json.load(file)

    print(
        f"Total questions: {len(questions)}"
    )

    print()
    print("Questions per document:")

    document_counts = Counter(
        question.get(
            "document",
            "UNKNOWN"
        )
        for question in questions
    )

    for document, count in sorted(
        document_counts.items()
    ):

        print(
            f"{document:<45} {count}"
        )

    print()
    print("Questions per category:")

    category_counts = Counter(
        question.get(
            "category",
            "UNKNOWN"
        )
        for question in questions
    )

    for category, count in sorted(
        category_counts.items()
    ):

        print(
            f"{category:<15} {count}"
        )

    print()
    print("Duplicate questions:")

    seen = set()
    duplicates = []

    for question in questions:

        text = question.get(
            "question",
            ""
        )

        normalized = " ".join(
            text.lower().split()
        )

        if normalized in seen:

            duplicates.append(
                text
            )

        else:

            seen.add(
                normalized
            )

    if duplicates:

        for question in duplicates:

            print(
                f"- {question}"
            )

    else:

        print("None")

    print()
    print("Metadata validation:")

    missing_document = 0
    missing_page = 0
    missing_chunk = 0
    missing_evidence = 0

    for question in questions:

        if not question.get(
            "document"
        ):
            missing_document += 1

        if not question.get(
            "relevant_pages"
        ):
            missing_page += 1

        if not question.get(
            "chunk_id"
        ):
            missing_chunk += 1

        if not question.get(
            "evidence"
        ):
            missing_evidence += 1

    print(
        f"Missing document: {missing_document}"
    )

    print(
        f"Missing page: {missing_page}"
    )

    print(
        f"Missing chunk ID: {missing_chunk}"
    )

    print(
        f"Missing evidence: {missing_evidence}"
    )


if __name__ == "__main__":
    main()