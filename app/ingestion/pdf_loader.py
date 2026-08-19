from pathlib import Path

from langchain_community.document_loaders import PyMuPDFLoader


SUPPORTED_EXTENSIONS = {".pdf"}


def load_pdf(file_path: str):

    path = Path(file_path)

    if not path.exists():
        raise FileNotFoundError(
            f"PDF file not found: {file_path}"
        )

    loader = PyMuPDFLoader(str(path))

    documents = loader.load()

    for document in documents:
        document.metadata["document_name"] = path.name
        document.metadata["source"] = str(path)
        if "page" in document.metadata:
            document.metadata["page_number"] = (
                int(document.metadata["page"]) + 1
            )

    return documents


def load_pdfs(directory_path: str = "data/documents"):

    directory = Path(directory_path)

    if not directory.exists():
        raise FileNotFoundError(
            f"Document directory not found: {directory_path}"
        )

    pdf_paths = sorted(
        path
        for path in directory.iterdir()
        if path.is_file()
        and path.suffix.lower() in SUPPORTED_EXTENSIONS
    )

    if not pdf_paths:
        raise FileNotFoundError(
            f"No supported documents found in: {directory_path}"
        )

    documents = []

    for path in pdf_paths:
        documents.extend(
            load_pdf(str(path))
        )

    return documents
