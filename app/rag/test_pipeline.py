from dotenv import load_dotenv

from app.chunking.text_splitter import split_documents
from app.ingestion.pdf_loader import load_pdfs
from app.rag.pipeline import RAGPipeline
from app.evaluation.logger import log_run


load_dotenv()


pages = load_pdfs(
    "data/documents"
)

chunks = [
    chunk
    for chunk in split_documents(pages)
    if chunk.page_content.strip()
]

print("Pages:", len(pages))
print("Chunks:", len(chunks))

rag = RAGPipeline(
    documents=chunks,
    provider_name="gemini",
    k=5
)


while True:

    question = input(
        "\nAsk a question (or type 'exit'): "
    )

    if question.lower() == "exit":
        break

    result = rag.query(question)

    log_run(result)

    print("\n===== ANSWER =====")
    print(result["answer"])

    print("\n===== ADAPTIVE ROUTING =====")
    print(
        "Selected strategy:",
        result["retriever"]
    )
    print(
        "Final strategy:",
        result["final_retriever"]
    )
    print(
        "Evidence check:",
        result["evidence_check"]
    )
    print(
        "Adaptation triggered:",
        result["adaptation_triggered"]
    )
    print(
        "Retrieval attempts:",
        result["retrieval_attempts"]
    )

    if result["escalation_reason"]:
        print(
            "Escalation reason:",
            result["escalation_reason"]
        )

    print("\n===== SOURCES =====")

    for i, source in enumerate(
        result["sources"]
    ):

        print(
            f"{i + 1}. "
            f"{source.get('document_name')} "
            f"| Page {source['page']} "
            f"| Score: {source['score']:.4f}"
        )

    print(
        f"\nRouting latency: "
        f"{result['routing_latency_ms']} ms"
    )

    print(
        f"\nRetrieval latency: "
        f"{result['retrieval_latency_ms']} ms"
    )

    print(
        f"Evidence check latency: "
        f"{result['evidence_check_latency_ms']} ms"
    )

    print(
        f"Generation latency: "
        f"{result['generation_latency_ms']} ms"
    )

    print(
        f"Total latency: "
        f"{result['total_latency_ms']} ms"
    )
