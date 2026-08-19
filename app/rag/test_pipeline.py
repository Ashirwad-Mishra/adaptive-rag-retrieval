from dotenv import load_dotenv

from app.ingestion.pdf_loader import load_pdf
from app.chunking.text_splitter import split_documents
from app.rag.pipeline import RAGPipeline
from app.evaluation.logger import log_run


load_dotenv()


documents = load_pdf(
    "data/documents/3777378.pdf"
)

chunks = split_documents(documents)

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

    print("\n===== SOURCES =====")

    for i, source in enumerate(
        result["sources"]
    ):

        print(
            f"{i + 1}. "
            f"Page {source['page']} "
            f"| Score: {source['score']:.4f}"
        )

    print(
        f"\nRetrieval latency: "
        f"{result['retrieval_latency_ms']} ms"
    )

    print(
        f"Generation latency: "
        f"{result['generation_latency_ms']} ms"
    )

    print(
        f"Total latency: "
        f"{result['total_latency_ms']} ms"
    )