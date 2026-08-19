import json
from pathlib import Path


QUESTIONS_FILE = Path(
    "data/evaluation/questions.json"
)

OUTPUT_FILE = Path(
    "data/evaluation/categorized_questions.json"
)


def categorize(question):

    text = question["question"].lower().strip()

    # -------------------------
    # Comparative / benefits
    # -------------------------

    if any(
        phrase in text
        for phrase in [
            "advantage",
            "advantages",
            "benefit",
            "benefits",
            "compare",
            "comparison",
            "difference",
            "versus",
            "vs"
        ]
    ):
        return "comparative"

    # -------------------------
    # Causal
    # -------------------------

    if any(
        phrase in text
        for phrase in [
            "why",
            "reason",
            "cause"
        ]
    ):
        return "causal"

    # -------------------------
    # Procedural / mechanism
    # -------------------------

    if any(
        phrase in text
        for phrase in [
            "how does",
            "how can",
            "how is",
            "how are",
            "how"
        ]
    ):
        return "procedural"

    # -------------------------
    # Definition
    # -------------------------

    if any(
        phrase in text
        for phrase in [
            "what is",
            "what's",
            "define",
            "definition"
        ]
    ):
        return "definition"

    # -------------------------
    # Factual / listing
    # -------------------------

    if any(
        phrase in text
        for phrase in [
            "what are",
            "which",
            "list",
            "name",
            "how many"
        ]
    ):
        return "factual"

    # -------------------------
    # Conceptual
    # -------------------------

    return "conceptual"


def load_questions():

    with QUESTIONS_FILE.open(
        "r",
        encoding="utf-8"
    ) as file:

        return json.load(file)


def main():

    questions = load_questions()

    categorized = []

    for question in questions:

        item = dict(question)

        item["category"] = categorize(
            question
        )

        categorized.append(item)

    OUTPUT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with OUTPUT_FILE.open(
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            categorized,
            file,
            indent=4
        )

    print(
        f"Saved {len(categorized)} questions to "
        f"{OUTPUT_FILE}"
    )

    print("\nCategories:")

    counts = {}

    for item in categorized:

        category = item["category"]

        counts[category] = (
            counts.get(category, 0) + 1
        )

    for category, count in counts.items():

        print(
            f"{category:<15} {count}"
        )


if __name__ == "__main__":
    main()