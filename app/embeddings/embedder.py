from langchain_huggingface import HuggingFaceEmbeddings

from app.research_config import EMBEDDING_MODEL


def get_embedding_model(local_revision: str | None = None) -> HuggingFaceEmbeddings:
    model_kwargs = {}
    if local_revision is not None:
        model_kwargs.update(local_files_only=True, revision=local_revision)
    return HuggingFaceEmbeddings(
        model_name=EMBEDDING_MODEL,
        model_kwargs=model_kwargs,
    )
