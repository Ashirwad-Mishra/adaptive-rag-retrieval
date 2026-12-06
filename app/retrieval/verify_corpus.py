import json

from app.retrieval.corpus import build_corpus


def verify_corpus():

    corpus = build_corpus(
        documents_dir="data/documents",
        collection_name="adaptive_rag_experiment",
        persist_directory="data/chroma"
    )

    pages = corpus["pages"]
    chunks = corpus["chunks"]

    pdf_sources = {
        page.metadata.get("source")
        for page in pages
    }

    chunk_documents = {
        chunk.metadata.get("document_name")
        for chunk in chunks
    }

    skipped_documents = sorted(
        pdf_source.split("\\")[-1]
        for pdf_source in pdf_sources
        if pdf_source.split("\\")[-1] not in chunk_documents
    )

    chunks_per_document = {}

    for chunk in chunks:

        document_name = chunk.metadata.get(
            "document_name",
            "UNKNOWN"
        )

        chunks_per_document[document_name] = (
            chunks_per_document.get(document_name, 0) + 1
        )

    report = {
        "total_pdf_count": len(pdf_sources),
        "usable_pdf_count": len(chunk_documents),
        "extracted_page_count": len(pages),
        "chunk_count": len(chunks),
        "indexed_vector_count": (
            corpus["vector_store"]._collection.count()
        ),
        "chunks_per_document": chunks_per_document,
        "skipped_documents": skipped_documents
    }

    print(
        json.dumps(
            report,
            indent=4
        )
    )


if __name__ == "__main__":
    verify_corpus()