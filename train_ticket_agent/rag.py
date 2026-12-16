"""Hugging Face hosted embeddings and LangChain retrieval for the FAQ."""

import re
from pathlib import Path

from langchain_core.documents import Document
from langchain_core.vectorstores import InMemoryVectorStore
from langchain_openai import OpenAIEmbeddings


def build_faq_retriever(embedding_model: str, hf_token: str):
    faq_path = Path(__file__).resolve().parent.parent / "data" / "train_ticket_faq.md"
    if not faq_path.is_file():
        raise FileNotFoundError(f"FAQ knowledge file was not found: {faq_path}")

    text = faq_path.read_text(encoding="utf-8")
    sections = re.split(r"(?m)^## ", text)
    documents: list[Document] = []
    for section in sections[1:]:
        heading, separator, body = section.partition("\n")
        content = body.strip()
        if separator and content:
            documents.append(
                Document(
                    page_content=f"{heading.strip()}\n{content}",
                    metadata={"source": faq_path.name, "topic": heading.strip()},
                )
            )

    if not documents:
        raise ValueError(f"No FAQ sections were found in {faq_path}")

    embeddings = OpenAIEmbeddings(
        model=embedding_model,
        base_url="https://router.huggingface.co/v1",
        api_key=hf_token,
        check_embedding_ctx_length=False,
    )
    vector_store = InMemoryVectorStore(embedding=embeddings)
    vector_store.add_documents(documents=documents)
    return vector_store.as_retriever(search_kwargs={"k": 3})
