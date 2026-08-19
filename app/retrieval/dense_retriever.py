from hashlib import sha256

from langchain_chroma import Chroma

from app.embeddings.embedder import get_embedding_model


PERSIST_DIRECTORY = "data/chroma"
COLLECTION_NAME = "adaptive_rag_dense"

from hashlib import sha256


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
    delete_stale=False
):

    embedding_model = get_embedding_model()

    kwargs = {
        "collection_name": collection_name,
        "embedding_function": embedding_model
    }

    if persist_directory:
        kwargs["persist_directory"] = persist_directory

    vector_store = Chroma(**kwargs)

    ids = document_ids(documents)

    sync_vector_store(
        vector_store,
        documents=documents,
        ids=ids,
        delete_stale=delete_stale
    )

    return vector_store


def get_retriever(vector_store, k=5):

    return vector_store.as_retriever(
        search_type="similarity",
        search_kwargs={
            "k": k
        }
    )

def retrieve_with_scores(vector_store, query, k=5):

    results = vector_store.similarity_search_with_score(
        query,
        k=k
    )

    return results
