import json
from langchain_community.docstore.document import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader

from data_processing.ocr_pipeline import extract_text_from_pdf

def load_pdf(file_like) -> list:
    """
    Delega a leitura do PDF para o pipeline condicional (PyPDF para nativos, docTR para escaneados).
    """
    return extract_text_from_pdf(file_like)

def load_txt(file_like) -> list:
    content = file_like.read()

    if isinstance(content, bytes):
        content = content.decode("utf-8", errors="ignore")

    if not content.strip():
        return []

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=1000,
        chunk_overlap=100
    )

    chunks = splitter.split_text(content)

    return [
        Document(
            page_content=chunk,
            metadata={"chunk": i}
        )
        for i, chunk in enumerate(chunks)
    ]

def load_json(file_like):
    content = file_like.read()
    
    docs = []

    def recurse(obj, path=""):
        if isinstance(obj, dict):
            for k, v in obj.items():
                recurse(v, f"{path}.{k}" if path else k)

        elif isinstance(obj, list):
            for i, item in enumerate(obj):
                recurse(item, f"{path}[{i}]")

        else:
            content = f"{path}: {obj}"
            docs.append(
                Document(
                    page_content=content,
                    metadata={"path": path}
                )
            )

    recurse(content)
    return docs