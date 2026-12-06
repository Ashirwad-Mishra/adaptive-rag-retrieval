from collections import Counter

from app.retrieval.bm25_retriever import BM25Retriever
from app.retrieval.dense_retriever import (
    PERSIST_DIRECTORY,
    create_vector_store,
    indexed_count,
)
from app.retrieval.hybrid_retriever import HybridRetriever


EXPERIMENT_COLLECTION_NAME = "adaptive_rag_experiment"
EXPERIMENT_PERSIST_DIRECTORY = PERSIST_DIRECTORY


def build_corpus(
    documents_dir="data/documents",
    collection_name=EXPERIMENT_COLLECTION_NAME,
    persist_directory=EXPERIMENT_PERSIST_DIRECTORY,
    *,
    use_existing_index: bool = False,
    local_revision: str | None = None,
):
    from app.chunking.text_splitter import split_documents
    from app.ingestion.pdf_loader import load_pdfs

    pages = load_pdfs(documents_dir)
    chunks = [
        chunk
        for chunk in split_documents(pages)
        if chunk.page_content.strip()
    ]

    vector_store = create_vector_store(
        chunks,
        persist_directory=persist_directory,
        collection_name=collection_name,
        delete_stale=(
            collection_name == EXPERIMENT_COLLECTION_NAME
            and not use_existing_index
        ),
        use_existing_index=use_existing_index,
        local_revision=local_revision,
    )

    bm25 = BM25Retriever(chunks)
    hybrid = HybridRetriever(
        documents=chunks,
        dense_retriever=vector_store,
    )

    return {
        "pages": pages,
        "chunks": chunks,
        "vector_store": vector_store,
        "bm25": bm25,
        "hybrid": hybrid,
        "collection_name": collection_name,
        "persist_directory": persist_directory,
    }


def corpus_counts(corpus):
    return {
        "pdf_count": len({
            page.metadata.get("document_name")
            for page in corpus["pages"]
        }),
        "page_count": len(corpus["pages"]),
        "chunk_count": len(corpus["chunks"]),
        "indexed_vector_count": indexed_count(
            corpus["vector_store"]
        ),
        "chunks_per_document": dict(
            Counter(
                chunk.metadata.get("document_name")
                for chunk in corpus["chunks"]
            )
        ),
    }
