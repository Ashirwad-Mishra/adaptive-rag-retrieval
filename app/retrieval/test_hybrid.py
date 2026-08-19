from app.retrieval.corpus import build_corpus


corpus = build_corpus(
    collection_name="adaptive_rag_hybrid_smoke"
)

print("Pages:", len(corpus["pages"]))
print("Chunks:", len(corpus["chunks"]))

retriever = corpus["hybrid"]


query = input(
    "\nEnter your question: "
)


results = retriever.retrieve(
    query,
    k=5
)


print("\n===== HYBRID RESULTS =====")


for i, result in enumerate(
    results
):

    document = result["document"]

    print(
        f"\n--- Result {i + 1} ---"
    )

    print(
        "RRF Score:",
        result["score"]
    )

    print("\nPage:")

    print(
        document.metadata.get(
            "page"
        )
    )

    print("\nContent:")

    print(
        document.page_content[:700]
    )
