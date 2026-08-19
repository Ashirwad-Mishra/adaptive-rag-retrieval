from app.retrieval.corpus import build_corpus


corpus = build_corpus(
    collection_name="adaptive_rag_dense_smoke"
)

print("Pages:", len(corpus["pages"]))
print("Chunks:", len(corpus["chunks"]))

vector_store = corpus["vector_store"]

query = input("\nEnter your question: ")

results = vector_store.similarity_search_with_score(
    query,
    k=5
)

print("\n===== RETRIEVED CHUNKS =====")

for i, (document, score) in enumerate(results):

    print(f"\n--- Result {i + 1} ---")

    print("Score:", score)

    print("\nContent:")
    print(document.page_content[:700])

    print("\nMetadata:")
    print(document.metadata)
