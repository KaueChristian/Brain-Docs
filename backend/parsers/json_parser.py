import os
import time
import json

from parsers.models.base_parser import BaseParser
from parsers.models.exceptions import InvalidAgentError
from data_processing.file_loaders import load_json
from langchain_community.docstore.document import Document
from data_processing.chunker import inject_audit_metadata
from data_processing.vector_ops import get_parent_document_retriever, get_vector_store
from core.config import settings


class JSONAgent(BaseParser):
    def __init__(self, file):
        super().__init__(file)

        extension = file.filename.split(".")[-1].lower()
        if extension != "json":
            raise InvalidAgentError(self, extension)

        self.file_stream = file.file
        self.filename = file.filename

    def process(self, verificar=None):
        docs = []

        try:
            self.file_stream.seek(0)
            docs = load_json(self.file_stream)

        except Exception as e:
            print(f"Erro ao carregar {self.filename}: {e}")
            return {
                "status": "error",
                "message": "JSON inválido",
                "pages_processed": 0
            }

        docs = [
            d for d in docs
            if d.page_content and d.page_content.strip()
        ]

        docs_with_metadata = inject_audit_metadata(docs)

        retriever = get_parent_document_retriever()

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

        batch_size = 5
        total_batches = (len(docs_with_metadata) + batch_size - 1) // batch_size

        for i in range(0, len(docs_with_metadata), batch_size):
            batch = docs_with_metadata[i:i + batch_size]
            current_batch_num = (i // batch_size) + 1

            retriever.add_documents(batch)

            if current_batch_num < total_batches:
                time.sleep(0.2)

        self.docs_with_metadata = docs_with_metadata

        return {
            "status": "success",
            "message": "documento JSON indexado com sucesso",
            "pages_processed": len(docs_with_metadata)
        }

    def __repr__(self):
        return super().__repr__() + " (JSON Parser)"
