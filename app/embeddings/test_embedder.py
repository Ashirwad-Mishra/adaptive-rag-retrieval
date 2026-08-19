from app.ingestion.pdf_loader import load_pdf
from app.chunking.text_splitter import split_documents
from app.embeddings.embedder import get_embedding_model


documents = load_pdf("data/documents/3777378.pdf")

chunks = split_documents(documents)

embedding_model = get_embedding_model()

text = chunks[0].page_content

vector = embedding_model.embed_query(text)

print("Number of chunks:", len(chunks))
print("Embedding dimensions:", len(vector))
print("First 10 values:")
print(vector[:10])