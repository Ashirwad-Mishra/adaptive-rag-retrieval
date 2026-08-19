from app.ingestion.pdf_loader import load_pdf
from app.chunking.text_splitter import split_documents


documents = load_pdf("data/documents/3777378.pdf")

chunks = split_documents(documents)

print("Pages:", len(documents))
print("Chunks:", len(chunks))

for i, chunk in enumerate(chunks[:3]):

    print(f"\n===== CHUNK {i + 1} =====")
    print(chunk.page_content[:500])
    print("\nMetadata:")
    print(chunk.metadata)