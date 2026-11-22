"""
Peças comuns aos testes das análises do acervo (diferenciais #1, #4 e #5).

O índice dos testes é montado com o MESMO texto do corpus sintético da
validação ao vivo (`tools/gerar_corpus_validacao.py`) e pela MESMA construção
de documentos-pai da ingestão (`chunker.construir_documentos_pai`): o gabarito
dos testes e o da validação são o mesmo, e o texto passa pelo fatiamento real
(pais sobrepostos, marcadores de página) que a remontagem das páginas precisa
desfazer.
"""
import json
import os
from unittest.mock import MagicMock

from data_processing import unidades, vigencia_acervo
from data_processing.chunker import construir_documentos_pai
from data_processing.ocr_pipeline import PaginaExtraida
from data_processing.vector_ops import PersistentDocStore
from tools.gerar_corpus_validacao import CORPUS, PAGAMENTOS, PLANILHA_PAGAMENTOS

REGISTRO_REAL = vigencia_acervo._registro

EDITAL = "EDITAL_PREGAO_12_2024.pdf"
CONTRATO = "CONTRATO_045_2024.pdf"
ANTIGA = "RESOLUCAO_CFC_1203_2009.pdf"
NOVA = "RESOLUCAO_CFC_1599_2020.pdf"
MODELO = "MODELO_RELATORIO_AUDITORIA.pdf"
RELATORIO = "RELATORIO_AUDITORIA_2024.pdf"
PLANILHA = PLANILHA_PAGAMENTOS


def paginas_do_corpus(nome: str):
    """As páginas como o PDF do gerador as tem: um parágrafo por linha, quebra de página no meio."""
    blocos = CORPUS[nome]
    meio = len(blocos) // 2 + 1
    return [PaginaExtraida(numero=1, texto="\n".join(blocos[:meio]), origem="nativo"),
            PaginaExtraida(numero=2, texto="\n".join(blocos[meio:]), origem="nativo")]


def pais_do_corpus(nome: str):
    return construir_documentos_pai(paginas_do_corpus(nome), nome)


def montar_indice(tmp_path, monkeypatch, nomes, planilha: bool = False):
    """Índice (docstore) só com estes documentos do corpus; a planilha de pagamentos na pasta de dados."""
    store = PersistentDocStore(str(tmp_path / "pais_analise"))
    for nome in nomes:
        store.mset([(f"{os.path.splitext(nome)[0]}-{i}", d) for i, d in enumerate(pais_do_corpus(nome))])
    monkeypatch.setattr(unidades, "_docstore", lambda: store)
    monkeypatch.setitem(unidades._cache, "carimbo", None)
    monkeypatch.setattr(vigencia_acervo, "_docstore", lambda: store)
    monkeypatch.setattr(vigencia_acervo, "_registro", REGISTRO_REAL)
    monkeypatch.setitem(vigencia_acervo._cache, "carimbo", None)
    if planilha:
        from core.config import settings
        from tools.gerar_corpus_validacao import gerar_planilha

        os.makedirs(settings.STRUCTURED_DATA_DIR, exist_ok=True)
        gerar_planilha(os.path.join(settings.STRUCTURED_DATA_DIR, PLANILHA))
    return store


def llm_falso(saida: dict):
    """Modelo que responde `saida` (JSON) e que registra se foi chamado para rotear."""
    texto = json.dumps(saida, ensure_ascii=False)
    llm = MagicMock()
    llm.with_structured_output.return_value.invoke.return_value = MagicMock(destination="SEMANTIC", reasoning="texto")
    llm.invoke.return_value = MagicMock(content=texto, response_metadata={})
    llm.stream.side_effect = lambda *a, **k: iter([MagicMock(content=texto, response_metadata={"done_reason": "stop"})])
    return llm


def saida_modelo(parecer="Conclusão.", estado="EVIDENCIA_DIRETA", base=(), desvios=(), **extras):
    return {
        **extras,
        "base_normativa": [{"arquivo": a, "pagina": p, "trecho_citado": t, "fundamento": f} for a, p, t, f in base],
        "desvios_materiais": [{"tipo": tp, "descricao": d, "arquivo": a, "pagina": p, "trecho_citado": t}
                              for tp, d, a, p, t in desvios],
        "parecer": parecer, "estado": estado, "lacuna": "",
    }


def eventos_sse(texto: str):
    return [json.loads(linha[6:]) for linha in texto.split("\n\n") if linha.startswith("data: ")]


__all__ = ["PAGAMENTOS"]
