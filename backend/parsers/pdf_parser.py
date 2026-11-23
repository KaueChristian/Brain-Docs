from core.config import settings
from parsers.models.base_parser import BaseParser
from parsers.models.exceptions import InvalidAgentError
from data_processing.ocr_pipeline import extrair_paginas
from data_processing.chunker import construir_documentos_pai
from data_processing.coord_store import salvar_coordenadas
from data_processing.ingest_control import IngestCancelled
from data_processing.ner_masking import anonimizar_paginas
from data_processing.vector_ops import get_parent_document_retriever, delete_file_from_retriever


class PDFAgent(BaseParser):
    def __init__(self, file, nivel_acesso=None):
        super().__init__(file)

        extension = file.filename.split(".")[-1].lower()
        if extension != "pdf":
            raise InvalidAgentError(self, extension)

        self.file_stream = file.file
        self.filename = file.filename
        self.nivel_acesso = nivel_acesso

    def process(self, verificar=None):
        """
        `verificar` e chamado entre as etapas e entre os lotes de indexacao e
        levanta `IngestCancelled` se o usuario cancelou. Quem captura e a rota,
        que purga o que ja entrou no indice -- aqui nao se limpa nada: a
        limpeza num lugar so evita um caminho de cancelamento esquecer de um
        dos tres stores.
        """
        verificar = verificar or (lambda: None)
        try:
            self.file_stream.seek(0)
            paginas = extrair_paginas(self.file_stream, verificar)

        except IngestCancelled:
            raise
        except Exception as e:
            print(f"Erro ao carregar {self.filename}: {e}")
            return {"status": "error", "message": str(e), "pages_processed": 0}

        if not paginas:
            return {
                "status": "error",
                "message": "nenhuma página legível encontrada no documento",
                "pages_processed": 0,
            }

        verificar()

        # GOV-4 (Fase 5): pseudo-anonimização LGPD antes de gravar coordenadas
        # e antes de fatiar/vetorizar -- garante que dados pessoais crus não
        # vazem para `coords_store`, `parent_store` nem ChromaDB, mantendo o
        # destaque visual alinhado às coordenadas originais.
        paginas, relatorio_lgpd = anonimizar_paginas(
            paginas, ativo=settings.LGPD_ANONYMIZATION_ENABLED
        )

        retriever = get_parent_document_retriever()

        # Sem try/except: se a versao anterior nao puder ser apagada, indexar
        # por cima duplicaria o arquivo no indice. A rota trata a falha.
        delete_file_from_retriever(retriever, self.filename)

        # ING-9: gravado antes da indexacao e independente dela -- o destaque
        # visual depende das caixas, nao dos vetores.
        paginas_com_coords = salvar_coordenadas(self.filename, paginas)

        documentos_pai = construir_documentos_pai(
            paginas,
            self.filename,
            metadados_extra=relatorio_lgpd.como_metadados(),
            nivel_acesso=self.nivel_acesso,
            anonimizar=False,
        )

        batch_size = 2
        for i in range(0, len(documentos_pai), batch_size):
            verificar()
            retriever.add_documents(documentos_pai[i:i + batch_size])
        verificar()

        self.docs_with_metadata = documentos_pai
        nivel_final = (documentos_pai[0].metadata or {}).get("nivel_acesso") if documentos_pai else self.nivel_acesso

        return {
            "status": "success",
            "message": "documento indexado com sucesso",
            "pages_processed": len(paginas),
            "parent_documents": len(documentos_pai),
            "pages_with_coordinates": paginas_com_coords,
            "pages_ocr": sum(1 for p in paginas if p.origem == "ocr"),
            "nivel_acesso": nivel_final,
            "lgpd_entidades_mascaradas": relatorio_lgpd.total_entidades,
            "lgpd_ocorrencias_mascaradas": relatorio_lgpd.total_ocorrencias,
        }

    def __repr__(self):
        return super().__repr__() + " (PDF Agent)"
