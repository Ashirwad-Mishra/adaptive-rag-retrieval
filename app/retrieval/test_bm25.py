from app.retrieval.bm25_retriever import BM25Retriever
from app.retrieval.corpus import build_corpus


corpus = build_corpus(
    collection_name="adaptive_rag_bm25_smoke"
)

print("Pages:", len(corpus["pages"]))
print("Chunks:", len(corpus["chunks"]))

retriever = BM25Retriever(corpus["chunks"])

query = input("\nEnter your question: ")

results = retriever.retrieve(
    query,
    k=5
)

print("\n===== BM25 RESULTS =====")

for i, result in enumerate(results):

    document = result["document"]
    score = result["score"]

    print(f"\n--- Result {i + 1} ---")

    print("Score:", score)

    print("\nContent:")
    print(document.page_content[:700])

    print("\nMetadata:")
    print(document.metadata)
