from parsers.models.base_parser import BaseParser
from parsers.models.exceptions import InvalidAgentError
from data_processing.ocr_pipeline import extrair_paginas
from data_processing.chunker import construir_documentos_pai
from data_processing.coord_store import salvar_coordenadas
from data_processing.vector_ops import get_parent_document_retriever, delete_file_from_retriever


class PDFAgent(BaseParser):
    def __init__(self, file):
        super().__init__(file)

        extension = file.filename.split(".")[-1].lower()
        if extension != "pdf":
            raise InvalidAgentError(self, extension)

        self.file_stream = file.file
        self.filename = file.filename

    def process(self):
        try:
            self.file_stream.seek(0)
            paginas = extrair_paginas(self.file_stream)

        except Exception as e:
            print(f"Erro ao carregar {self.filename}: {e}")
            return {"status": "error", "message": str(e), "pages_processed": 0}

        if not paginas:
            return {
                "status": "error",
                "message": "nenhuma página legível encontrada no documento",
                "pages_processed": 0,
            }

        retriever = get_parent_document_retriever()

        try:
            delete_file_from_retriever(retriever, self.filename)
        except Exception as e:
            print(f"Erro ao limpar registros anteriores de {self.filename}: {e}")

        # ING-9: gravado antes da indexacao e independente dela -- o destaque
        # visual depende das caixas, nao dos vetores.
        paginas_com_coords = salvar_coordenadas(self.filename, paginas)

        documentos_pai = construir_documentos_pai(paginas, self.filename)

        batch_size = 2
        for i in range(0, len(documentos_pai), batch_size):
            retriever.add_documents(documentos_pai[i:i + batch_size])

        self.docs_with_metadata = documentos_pai

        return {
            "status": "success",
            "message": "documento indexado com sucesso",
            "pages_processed": len(paginas),
            "parent_documents": len(documentos_pai),
            "pages_with_coordinates": paginas_com_coords,
            "pages_ocr": sum(1 for p in paginas if p.origem == "ocr"),
        }

    def __repr__(self):
        return super().__repr__() + " (PDF Agent)"
