from parsers.models.base_parser import BaseParser
from parsers.models.exceptions import InvalidAgentError
from data_processing.file_loaders import ler_texto
from data_processing.chunker import construir_documentos_pai_de_texto
from data_processing.vector_ops import get_parent_document_retriever, delete_file_from_retriever


class TXTAgent(BaseParser):
    def __init__(self, file):
        super().__init__(file)

        extension = file.filename.split(".")[-1].lower()
        if extension != "txt":
            raise InvalidAgentError(self, extension)

        self.file_stream = file.file
        self.filename = file.filename

    def process(self):
        try:
            self.file_stream.seek(0)
            texto = ler_texto(self.file_stream)

        except Exception as e:
            print(f"Erro ao carregar {self.filename}: {e}")
            return {
                "status": "error",
                "message": str(e),
                "pages_processed": 0
            }

        if not texto.strip():
            return {
                "status": "error",
                "message": "arquivo TXT vazio",
                "pages_processed": 0,
            }

        retriever = get_parent_document_retriever()

        try:
            delete_file_from_retriever(retriever, self.filename)
        except Exception as e:
            print(f"Erro ao limpar registros anteriores de {self.filename}: {e}")

        documentos_pai = construir_documentos_pai_de_texto(texto, self.filename)

        batch_size = 4
        for i in range(0, len(documentos_pai), batch_size):
            retriever.add_documents(documentos_pai[i:i + batch_size])

        self.docs_with_metadata = documentos_pai

        return {
            "status": "success",
            "message": "documento TXT indexado com sucesso",
            "pages_processed": len(documentos_pai),
            "parent_documents": len(documentos_pai),
        }

    def __repr__(self):
        return super().__repr__() + " (TXT Agent)"
