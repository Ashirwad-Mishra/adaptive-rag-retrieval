import json
from collections import defaultdict
from pathlib import Path


INPUT_FILE = Path(
    "data/evaluation/candidate_questions.json"
)

OUTPUT_FILE = Path(
    "data/evaluation/adaptive_questions.json"
)

TRAIN_RATIO = 0.70


def stratified_split(candidates):
    """
    Deterministically split candidates into train/test
    while keeping category distributions approximately
    balanced.
    """

    by_category = defaultdict(list)

    for candidate in candidates:
        category = candidate.get(
            "category",
            "unknown"
        )

        by_category[category].append(
            candidate
        )

    train = []
    test = []

    for category in sorted(
        by_category.keys()
    ):

        items = by_category[category]

        # Deterministic ordering.
        items = sorted(
            items,
            key=lambda item: item.get(
                "id",
                ""
            )
        )

        train_count = int(
            len(items) * TRAIN_RATIO
        )

        # Ensure every category has at least
        # one training example when possible.
        if len(items) > 1:
            train_count = max(
                1,
                train_count
            )

        # Also ensure at least one test example
        # when the category has enough examples.
        if len(items) > 2:
            train_count = min(
                train_count,
                len(items) - 1
            )

        train.extend(
            items[:train_count]
        )

        test.extend(
            items[train_count:]
        )

    return train, test


def convert_candidate(
    candidate,
    split
):
    document = candidate.get(
        "document"
    )

    question = candidate.get(
        "question"
    )

    category = candidate.get(
        "category"
    )

    chunk_id = candidate.get(
        "chunk_id"
    )

    pages = candidate.get(
        "relevant_pages",
        []
    )

    evidence = candidate.get(
        "evidence",
        ""
    )

    if not document:
        raise ValueError(
            f"{candidate.get('id')} has no document."
        )

    if not question:
        raise ValueError(
            f"{candidate.get('id')} has no question."
        )

    if not category:
        raise ValueError(
            f"{candidate.get('id')} has no category."
        )

    if not chunk_id:
        raise ValueError(
            f"{candidate.get('id')} has no chunk ID."
        )

    if not pages:
        raise ValueError(
            f"{candidate.get('id')} has no relevant page."
        )

    formatted_pages = []

    for page in pages:

        formatted_pages.append(
            {
                "document": document,
                "page": int(page)
            }
        )

    return {
        "id": candidate.get(
            "id"
        ),
        "split": split,
        "category": category,
        "question": question,
        "relevant_documents": [
            document
        ],
        "relevant_pages": formatted_pages,
        "relevant_chunks": [
            chunk_id
        ],
        "evidence": evidence
    }


def prepare_dataset():

    with INPUT_FILE.open(
        "r",
        encoding="utf-8"
    ) as file:

        candidates = json.load(
            file
        )

    if not isinstance(
        candidates,
        list
    ):

        raise ValueError(
            "candidate_questions.json "
            "must contain a JSON list."
        )

    if len(candidates) < 10:

        raise ValueError(
            "Not enough candidate questions "
            "to create a train/test split."
        )

    train_candidates, test_candidates = (
        stratified_split(
            candidates
        )
    )

    train_questions = [
        convert_candidate(
            candidate,
            "train"
        )
        for candidate in train_candidates
    ]

    test_questions = [
        convert_candidate(
            candidate,
            "test"
        )
        for candidate in test_candidates
    ]

    evaluation_questions = (
        train_questions
        + test_questions
    )

    OUTPUT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with OUTPUT_FILE.open(
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            evaluation_questions,
            file,
            indent=4,
            ensure_ascii=False
        )

    print(
        f"Prepared {len(evaluation_questions)} "
        f"evaluation questions."
    )

    print(
        f"Training questions: "
        f"{len(train_questions)}"
    )

    print(
        f"Test questions: "
        f"{len(test_questions)}"
    )

    print(
        f"Saved to: {OUTPUT_FILE}"
    )

    print()
    print(
        "Training distribution:"
    )

    train_counts = defaultdict(int)

    for question in train_questions:
        train_counts[
            question["category"]
        ] += 1

    for category in sorted(
        train_counts
    ):
        print(
            f"  {category:<15}"
            f"{train_counts[category]}"
        )

    print()
    print(
        "Test distribution:"
    )

    test_counts = defaultdict(int)

    for question in test_questions:
        test_counts[
            question["category"]
        ] += 1

    for category in sorted(
        test_counts
    ):
        print(
            f"  {category:<15}"
            f"{test_counts[category]}"
        )


if __name__ == "__main__":
    prepare_dataset()