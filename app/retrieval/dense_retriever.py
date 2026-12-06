from hashlib import sha256

from app.research_config import RETRIEVAL_K


PERSIST_DIRECTORY = "data/chroma"
COLLECTION_NAME = "adaptive_rag_dense"


def document_id(document):

    source = document.metadata.get("source", "")
    page = document.metadata.get(
        "page_number",
        document.metadata.get("page", "")
    )
    chunk_id = document.metadata.get("chunk_id", "")

    raw = f"{source}|{page}|{chunk_id}"

    return sha256(
        raw.encode("utf-8")
    ).hexdigest()


def _document_id(document):
    source = document.metadata.get("source", "")
    page = document.metadata.get(
        "page_number",
        document.metadata.get("page", "")
    )
    chunk_id = document.metadata.get("chunk_id", "")

    raw = f"{source}|{page}|{chunk_id}"

    return sha256(raw.encode("utf-8")).hexdigest()


def document_ids(documents):
    return [
        _document_id(document)
        for document in documents
    ]


def indexed_count(vector_store):
    return vector_store._collection.count()


def indexed_ids(vector_store):
    return set(
        vector_store.get(
            include=[]
        ).get("ids", [])
    )


def sync_vector_store(
    vector_store,
    documents,
    ids,
    delete_stale=False
):
    existing_ids = indexed_ids(vector_store)
    desired_ids = set(ids)

    stale_ids = existing_ids - desired_ids
    if delete_stale and stale_ids:
        vector_store.delete(
            ids=sorted(stale_ids)
        )
        existing_ids = indexed_ids(vector_store)

    missing = [
        (document, doc_id)
        for document, doc_id in zip(documents, ids)
        if doc_id not in existing_ids
    ]

    if missing:
        vector_store.add_documents(
            documents=[
                document
                for document, _ in missing
            ],
            ids=[
                doc_id
                for _, doc_id in missing
            ]
        )

    return {
        "existing_count": len(existing_ids),
        "missing_added": len(missing),
        "stale_deleted": len(stale_ids)
        if delete_stale
        else 0,
        "indexed_count": indexed_count(vector_store),
    }


def create_vector_store(
    documents,
    persist_directory=PERSIST_DIRECTORY,
    collection_name=COLLECTION_NAME,
    delete_stale=False,
    *,
    use_existing_index: bool = False,
    local_revision: str | None = None,
):
    from chromadb.config import Settings
    from langchain_chroma import Chroma

    from app.embeddings.embedder import get_embedding_model

    if use_existing_index and not persist_directory:
        raise ValueError("An existing index requires a persistence directory")
    embedding_model = get_embedding_model(local_revision)

    kwargs = {
        "collection_name": collection_name,
        "embedding_function": embedding_model,
    }

    if persist_directory:
        kwargs["persist_directory"] = persist_directory
    if use_existing_index:
        kwargs["client_settings"] = Settings(anonymized_telemetry=False)
        kwargs["create_collection_if_not_exists"] = False

    vector_store = Chroma(**kwargs)

    ids = document_ids(documents)
    if use_existing_index:
        try:
            saved = vector_store.get(include=["documents"])
            indexed_text = dict(zip(saved["ids"], saved["documents"], strict=True))
            expected_text = {
                doc_id: document.page_content
                for doc_id, document in zip(ids, documents, strict=True)
            }
            if indexed_text != expected_text:
                raise ValueError(
                    "The saved Chroma collection does not match the corpus"
                )
        except BaseException:
            vector_store._client.close()
            raise
        return vector_store

    sync_vector_store(
        vector_store,
        documents=documents,
        ids=ids,
        delete_stale=delete_stale
    )

    return vector_store


def get_retriever(vector_store, k: int = RETRIEVAL_K):

    return vector_store.as_retriever(
        search_type="similarity",
        search_kwargs={
            "k": k
        }
    )

def retrieve_with_scores(vector_store, query, k: int = RETRIEVAL_K):

    results = vector_store.similarity_search_with_score(
        query,
        k=k
    )

    return results
