import os
import time

from backend.parsers.models.base_parser import BaseParser
from parsers.models.exceptions import InvalidAgentError
from data_processing.file_loaders import load_pdf
from data_processing.chunker import inject_audit_metadata
from data_processing.vector_ops import get_parent_document_retriever, get_vector_store
from core.config import settings


class PDFAgent(BaseParser):
    def __init__(self, file):
        super().__init__(file)

        extension = file.filename.split(".")[-1].lower()
        if extension != "pdf":
            raise InvalidAgentError(self, extension)

        self.file_stream = file.file
        self.filename = file.filename

    def process(self):
        docs = []

        try:
            self.file_stream.seek(0)
            docs = load_pdf(self.file_stream)

            if len(docs) > 100:
                docs = docs[:100]

        except Exception as e:
            print(f"Erro ao carregar {self.filename}: {e}")
            return {"status": "error", "message": str(e), "pages_processed": 0}

        # Processamento
        docs = [
            d for d in docs
            if hasattr(d, "page_content") and d.page_content and d.page_content.strip()
        ]

        docs_with_metadata = inject_audit_metadata(docs)

        retriever = get_parent_document_retriever()

        # Reset do repositório
        try:
            collection_count = (
                len(retriever.vectorstore.get()["ids"])
                if hasattr(retriever.vectorstore, "get")
                else 0
            )

            if collection_count > 0:
                retriever.vectorstore.delete_collection()
                retriever.vectorstore = get_vector_store()

                if os.path.exists(settings.PARENT_STORE_DIR):
                    for file_name in os.listdir(settings.PARENT_STORE_DIR):
                        if file_name.endswith(".json"):
                            os.remove(os.path.join(settings.PARENT_STORE_DIR, file_name))
        except Exception:
            pass

        # Indexação
        batch_size = 2
        total_batches = (len(docs_with_metadata) + batch_size - 1) // batch_size

        for i in range(0, len(docs_with_metadata), batch_size):
            batch = docs_with_metadata[i:i + batch_size]
            current_batch_num = (i // batch_size) + 1

            retriever.add_documents(batch)

            if current_batch_num < total_batches:
                time.sleep(1)

        self.docs_with_metadata = docs_with_metadata

        return {
            "status": "success",
            "message": "documento indexado com sucesso",
            "pages_processed": len(docs_with_metadata)
        }

    def __repr__(self):
        return super().__repr__() + " (PDF Agent)"
