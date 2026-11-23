from parsers.models.base_parser import BaseParser
from parsers.models.exceptions import InvalidAgentError
from data_processing.file_loaders import load_json
from data_processing.chunker import inject_audit_metadata
from data_processing.vector_ops import (
    delete_file_from_retriever,
    get_parent_document_retriever,
)


class JSONAgent(BaseParser):
    def __init__(self, file, nivel_acesso=None):
        super().__init__(file)

        extension = file.filename.split(".")[-1].lower()
        if extension != "json":
            raise InvalidAgentError(self, extension)

        self.file_stream = file.file
        self.filename = file.filename
        self.nivel_acesso = nivel_acesso

    def process(self, verificar=None):
        verificar = verificar or (lambda: None)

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
        if not docs:
            return {
                "status": "error",
                "message": "arquivo JSON vazio",
                "pages_processed": 0,
            }

        verificar()
        docs_with_metadata = inject_audit_metadata(
            docs, filename=self.filename, nivel_acesso=self.nivel_acesso
        )

        retriever = get_parent_document_retriever()
        # Substitui apenas este arquivo (antes o JSONAgent apagava a coleção inteira).
        delete_file_from_retriever(retriever, self.filename)

        # ING-6: removida a pausa artificial entre lotes.
        batch_size = 5
        for i in range(0, len(docs_with_metadata), batch_size):
            verificar()
            retriever.add_documents(docs_with_metadata[i:i + batch_size])
        verificar()

        self.docs_with_metadata = docs_with_metadata
        meta0 = (docs_with_metadata[0].metadata or {}) if docs_with_metadata else {}

        return {
            "status": "success",
            "message": "documento JSON indexado com sucesso",
            "pages_processed": len(docs_with_metadata),
            "nivel_acesso": meta0.get("nivel_acesso", self.nivel_acesso),
            "lgpd_entidades_mascaradas": int(meta0.get("lgpd_entidades_mascaradas", 0) or 0),
        }

    def __repr__(self):
        return super().__repr__() + " (JSON Parser)"
