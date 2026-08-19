from pprint import pprint

from app.adaptive.features import (
    query_features,
    score_features
)


queries = [
    "What is Retrieval-Augmented Generation?",
    "What are the advantages of GraphRAG?",
    "What is Graph-Based Indexing?",
    "Why can graph structures improve retrieval?",
    "What is mango?"
]


for query in queries:

    print("\n==============================")
    print("QUERY:", query)
    print("==============================")

    print("\nQuery features:")

    pprint(
        query_features(query)
    )


print("\n==============================")
print("SCORE FEATURES")
print("==============================")

scores = [
    0.91,
    0.84,
    0.73,
    0.71,
    0.65
]

pprint(
    score_features(scores)
)