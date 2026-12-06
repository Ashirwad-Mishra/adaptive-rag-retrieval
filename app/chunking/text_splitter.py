from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.research_config import CHUNK_OVERLAP, CHUNK_SIZE


def split_documents(documents):

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP
    )

    chunks = splitter.split_documents(documents)

    for index, chunk in enumerate(chunks):
        document_name = chunk.metadata.get(
            "document_name"
        )
        source = chunk.metadata.get("source", "")
        page = chunk.metadata.get("page")
        page_number = chunk.metadata.get(
            "page_number",
            int(page) + 1 if page is not None else None
        )

        chunk.metadata["source"] = source
        chunk.metadata["document_name"] = (
            document_name
            or source.split("/")[-1].split("\\")[-1]
        )
        chunk.metadata["page_number"] = page_number
        chunk.metadata["chunk_index"] = index
        chunk.metadata["chunk_id"] = (
            f"{chunk.metadata['document_name']}:"
            f"p{page_number}:c{index}"
        )

    return chunks
