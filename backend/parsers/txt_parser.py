from parsers.models.base_parser import BaseParser
from parsers.models.exceptions import InvalidAgentError
from data_processing.file_loaders import ler_texto
from data_processing.chunker import construir_documentos_pai_de_texto, extrair_paginas_txt
from data_processing.vector_ops import get_parent_document_retriever, delete_file_from_retriever


class TXTAgent(BaseParser):
    def __init__(self, file, nivel_acesso=None):
        super().__init__(file)

        extension = file.filename.split(".")[-1].lower()
        if extension != "txt":
            raise InvalidAgentError(self, extension)

        self.file_stream = file.file
        self.filename = file.filename
        self.nivel_acesso = nivel_acesso

    def process(self, verificar=None):
        verificar = verificar or (lambda: None)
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

        verificar()
        paginas_txt, modo_paginacao = extrair_paginas_txt(texto)
        retriever = get_parent_document_retriever()

        delete_file_from_retriever(retriever, self.filename)

        documentos_pai = construir_documentos_pai_de_texto(
            texto, self.filename, nivel_acesso=self.nivel_acesso
        )

        batch_size = 4
        for i in range(0, len(documentos_pai), batch_size):
            verificar()
            retriever.add_documents(documentos_pai[i:i + batch_size])
        verificar()

        self.docs_with_metadata = documentos_pai
        meta0 = (documentos_pai[0].metadata or {}) if documentos_pai else {}

        return {
            "status": "success",
            "message": "documento TXT indexado com sucesso",
            # ING-5: número real de páginas lógicas (quebras \f ou página 1), não contagem de chunks-pai.
            "pages_processed": len(paginas_txt),
            "parent_documents": len(documentos_pai),
            "paginacao_txt": modo_paginacao,
            "nivel_acesso": meta0.get("nivel_acesso", self.nivel_acesso),
            "lgpd_entidades_mascaradas": int(meta0.get("lgpd_entidades_mascaradas", 0) or 0),
            "lgpd_ocorrencias_mascaradas": int(meta0.get("lgpd_ocorrencias_mascaradas", 0) or 0),
        }

    def __repr__(self):
        return super().__repr__() + " (TXT Agent)"
