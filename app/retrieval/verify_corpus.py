import json

from app.retrieval.corpus import (
    EXPERIMENT_COLLECTION_NAME,
    EXPERIMENT_PERSIST_DIRECTORY,
    build_corpus,
    corpus_counts,
)


def verify_corpus():
    corpus = build_corpus(
        collection_name=EXPERIMENT_COLLECTION_NAME,
        persist_directory=EXPERIMENT_PERSIST_DIRECTORY
    )
    counts = corpus_counts(corpus)

    report = {
        "collection_name": corpus["collection_name"],
        "persist_directory": corpus["persist_directory"],
        **counts,
    }

    print(json.dumps(report, indent=4))
    return report


if __name__ == "__main__":
    verify_corpus()
