"""
Diferencial #5, fatia determinística — norma citada no fundamento do parecer e
ausente da auditoria.

O que precisa valer:
- só o trecho da Base Normativa que o código CONFERIU no documento dispara o
  achado (trecho inventado não prova remissão nenhuma);
- "no acervo" é na AUDITORIA; a norma que está em outra auditoria é dita;
- uma vez por norma, nunca o próprio documento, nunca o que outro guarda-corpo
  já apontou (a norma da pergunta, a norma revogadora do #2);
- sem registro de normas, nada é concluído;
- a citação é localizada e destacável no PDF, e a reexecução confere contra o
  mesmo acervo gravado.
"""
import json
from datetime import date
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from langchain_core.documents import Document

from ai_engine.parecer import ItemBaseModelo, ParecerModelo, TrechoContexto, renderizar_markdown, verificar_parecer
from data_processing import vigencia_acervo
from data_processing.ceticismo import CitacaoSemLastro, NormasDoAcervo, citacoes_sem_lastro, descrever_sem_lastro
from data_processing.metadata_extractor import extrair_metadados_documento
from data_processing.reproducibility import obter_dossie, reexecutar_consulta
from data_processing.vector_ops import PersistentDocStore
from data_processing.vigencia import (
    DataReferencia, chave_norma, chaves_citadas, identidade_do_documento, normas_no_texto,
)
from main import app
from tests.apoio import parecer_json, recuperacao

REGISTRO_REAL = vigencia_acervo._registro

EDITAL = "EDITAL_PREGAO_12_2024.pdf"
ANTIGA = "RESOLUCAO_CFC_1203_2009.pdf"
NOVA = "RESOLUCAO_CFC_1599_2020.pdf"
CONTRATO = "CONTRATO_045_2024.pdf"

TEXTOS = {
    EDITAL: ("EDITAL DE LICITAÇÃO - PREGÃO ELETRÔNICO Nº 12/2024\n"
             "A UNIÃO FEDERAL torna público, nos termos da Lei nº 14.133, de 1º de abril de 2021.\n"
             "Art. 5º O descumprimento sujeitará o contratado às sanções previstas nos artigos 155 a 163 da "
             "Lei nº 14.133/2021, assegurados o contraditório e a ampla defesa.\n"),
    ANTIGA: ("RESOLUÇÃO CFC Nº 1.203/2009\n"
             "Aprova a NBC TA 200. Revogada pela Resolução CFC nº 1.599/2020, publicada em 15 de março de 2020.\n"
             "Art. 1º Fica aprovada a NBC TA 200.\nArt. 3º Esta Resolução entra em vigor em 1º de janeiro de 2010."),
    NOVA: ("RESOLUÇÃO CFC Nº 1.599/2020\n"
           "Aprova a NBC TA 200 (R1) e revoga a Resolução CFC nº 1.203/2009. Publicada em 15 de março de 2020.\n"
           "Art. 5º Esta Resolução entra em vigor em 1º de abril de 2020."),
    CONTRATO: ("CONTRATO ADMINISTRATIVO Nº 045/2024\n"
               "CLÁUSULA QUINTA - DA GARANTIA. Garantia de 5% em uma das modalidades do art. 96 da Lei nº 14.133/2021.\n"),
}


def _doc(nome, pagina=1):
    texto = TEXTOS[nome]
    meta = extrair_metadados_documento(texto, nome)
    meta.update({"nome_arquivo": nome, "pagina": pagina, "pagina_inicial": pagina, "pagina_final": pagina})
    return Document(page_content=f"--- [Documento: {nome} | Página: {pagina}] ---\n{texto}", metadata=meta)


def _trecho(nome):
    d = _doc(nome)
    return TrechoContexto(arquivo=nome, conteudo=d.page_content, pagina_inicial=1, pagina_final=1)


@pytest.fixture
def acervo(tmp_path, monkeypatch):
    store = PersistentDocStore(str(tmp_path / "pais"))
    store.mset([(f"pai{i}", _doc(n)) for i, n in enumerate(TEXTOS)])
    monkeypatch.setattr(vigencia_acervo, "_docstore", lambda: store)
    monkeypatch.setattr(vigencia_acervo, "_registro", REGISTRO_REAL)
    monkeypatch.setitem(vigencia_acervo._cache, "carimbo", None)
    return store


def _normas(**k):
    base = {"da_auditoria": {}, "de_fora": {}, "arquivos_no_registro": 4, "com_recorte": True}
    base.update(k)
    return NormasDoAcervo(**base)


# ---------------------------------------------------------------- reconhecimento


def test_nbc_e_reconhecida_e_tem_identidade_propria():
    assert chave_norma("conforme a NBC TA 200 (R1)") == ("nbc", "ta200", "")
    assert chaves_citadas("NBC TA 200 e NBC TA 240 e a Lei nº 14.133/2021") == [
        ("nbc", "ta200", ""), ("nbc", "ta240", ""), ("lei", "14133", "2021")]
    assert identidade_do_documento("x.pdf", "NBC TA 240 - Responsabilidade do auditor", "norma_tecnica") == ("nbc", "ta240", "")
    # caixa-baixa não é sigla de NBC
    assert chaves_citadas("a nbc ta 200") == []


def test_posicao_da_citacao_no_texto():
    texto = "sanções dos artigos 155 a 163 da Lei nº 14.133/2021, assegurados"
    ((ini, fim, chave),) = normas_no_texto(texto)
    assert texto[ini:fim] == "Lei nº 14.133/2021" and chave == ("lei", "14133", "2021")


# ---------------------------------------------------------------- citações sem lastro


def test_norma_citada_que_a_auditoria_nao_tem_e_apontada():
    (c,) = citacoes_sem_lastro([(EDITAL, 1, "sanções dos artigos 155 a 163 da Lei nº 14.133/2021")], _normas())
    assert (c.arquivo, c.pagina, c.citacao, c.chave) == (EDITAL, 1, "Lei nº 14.133/2021", ("lei", "14133", "2021"))


def test_norma_que_a_auditoria_tem_nao_e_apontada():
    normas = _normas(da_auditoria={NOVA: ["resolucao", "1599", "2020"]})
    assert citacoes_sem_lastro([(ANTIGA, 1, "Revogada pela Resolução CFC nº 1.599/2020.")], normas) == []


def test_o_documento_citando_a_si_mesmo_nao_conta():
    normas = _normas(da_auditoria={ANTIGA: ["resolucao", "1203", "2009"]})
    assert citacoes_sem_lastro([(ANTIGA, 1, "RESOLUÇÃO CFC Nº 1.203/2009 aprova")], normas) == []


def test_mesma_norma_citada_duas_vezes_vira_um_achado():
    achados = citacoes_sem_lastro([
        (EDITAL, 1, "nos termos da Lei nº 14.133, de 1º de abril de 2021"),
        (EDITAL, 2, "artigos 155 a 163 da Lei nº 14.133/2021"),
    ], _normas())
    assert [c.citacao for c in achados] == ["Lei nº 14.133"]


def test_texto_que_so_parece_norma_nao_e_citacao():
    # o reconhecedor casa "Lei em 2020" (órgão "em", número 2020); sem nº, ano ou milhar não é citação
    assert citacoes_sem_lastro([(EDITAL, 1, "a Lei em 2020 mudou; a Portaria 5 também")], _normas()) == []


def test_o_que_outro_guarda_corpo_ja_apontou_nao_se_repete():
    trecho = [(ANTIGA, 1, "Revogada pela Resolução CFC nº 1.599/2020.")]
    assert citacoes_sem_lastro(trecho, _normas(), ja_apontadas=[chave_norma("Resolução CFC nº 1.599/2020"), None]) == []


def test_norma_de_outra_auditoria_e_dita():
    normas = _normas(de_fora={"LEI_14133.pdf": ["lei", "14133", "2021"]})
    (c,) = citacoes_sem_lastro([(EDITAL, 1, "art. 96 da Lei nº 14.133/2021")], normas)
    assert c.em_outra_auditoria == "LEI_14133.pdf"
    texto = descrever_sem_lastro(c, com_recorte=True)
    assert "não consta nesta auditoria" in texto and 'está no acervo como "LEI_14133.pdf"' in texto


def test_artigo_concorda_com_o_tipo_da_norma():
    dec = CitacaoSemLastro(EDITAL, 1, "Decreto nº 11.462/2023", ("decreto", "11462", "2023"))
    assert "remete ao Decreto nº 11.462/2023" in descrever_sem_lastro(dec, com_recorte=False)
    assert "não consta no acervo" in descrever_sem_lastro(dec, com_recorte=False)


def test_sem_registro_de_normas_nada_e_concluido():
    trecho = [(EDITAL, 1, "Lei nº 14.133/2021")]
    assert citacoes_sem_lastro(trecho, _normas(arquivos_no_registro=0)) == []
    assert citacoes_sem_lastro(trecho, _normas(erro="disco")) == []


def test_normas_do_acervo_serializa_e_volta():
    n = _normas(da_auditoria={NOVA: ["resolucao", "1599", "2020"]}, erro="")
    assert NormasDoAcervo.de_dict(json.loads(json.dumps(n.como_dict()))) == n
    assert NormasDoAcervo.de_dict(None) is None


def test_normas_do_acervo_separa_a_auditoria_do_resto(acervo):
    n = vigencia_acervo.normas_do_acervo({EDITAL, ANTIGA})
    assert n.da_auditoria == {ANTIGA: ["resolucao", "1203", "2009"]}
    assert n.de_fora == {NOVA: ["resolucao", "1599", "2020"]}
    assert n.arquivos_no_registro == 4 and n.com_recorte
    # contrato e edital não têm identidade normativa
    assert vigencia_acervo.normas_do_acervo(None).da_auditoria.keys() == {ANTIGA, NOVA}


def test_falha_no_registro_vira_aviso_e_nao_conclusao(monkeypatch):
    monkeypatch.setattr(vigencia_acervo, "_registro", MagicMock(side_effect=OSError("disco")))
    n = vigencia_acervo.normas_do_acervo({EDITAL})
    assert not n.disponivel and "disco" in n.erro
    p = verificar_parecer(_modelo_citando(EDITAL, "artigos 155 a 163 da Lei nº 14.133/2021"), [_trecho(EDITAL)], normas=n)
    assert not [d for d in p.desvios_materiais if d.tipo == "NORMA_CITADA_AUSENTE"]
    assert any("NÃO conferidas contra o acervo" in a for a in p.ajustes)


# ---------------------------------------------------------------- o parecer


def _modelo_citando(arquivo, trecho, pagina=1):
    return ParecerModelo(parecer="Sanções da lei.", estado="EVIDENCIA_DIRETA", base_normativa=[
        ItemBaseModelo(arquivo=arquivo, pagina=pagina, trecho_citado=trecho, fundamento="sanções")])


def test_fundamento_conferido_que_remete_a_lei_ausente_vira_desvio_localizado():
    p = verificar_parecer(_modelo_citando(EDITAL, "às sanções previstas nos artigos 155 a 163 da Lei nº 14.133/2021"),
                          [_trecho(EDITAL)], normas=_normas())
    (d,) = [d for d in p.desvios_materiais if d.tipo == "NORMA_CITADA_AUSENTE"]
    assert d.origem == "sistema" and (d.arquivo, d.pagina) == (EDITAL, 1)
    assert d.trecho_citado == "Lei nº 14.133/2021" and d.verificacao.situacao == "conferido"
    assert "não consta nesta auditoria" in d.descricao
    assert p.normas_do_acervo["arquivos_no_registro"] == 4
    md = renderizar_markdown(p)
    assert "**Norma citada fora do acervo:**" in md and "trecho conferido no documento" in md


def test_citacao_e_destacada_no_fundamento_e_nao_na_primeira_ocorrencia_do_documento(tmp_path, monkeypatch):
    """Validação ao vivo (S2): o contrato cita a Lei no cabeçalho (p. 1) e na cláusula da garantia (p. 2)."""
    from core.config import settings
    from data_processing import coord_store
    from data_processing.ocr_pipeline import PalavraPosicionada

    monkeypatch.setattr(settings, "COORD_STORE_DIR", str(tmp_path / "coords"))
    p1 = "CONTRATO Nº 045/2024 com fundamento na Lei nº 14.133/2021 e no edital."
    p2 = "Será exigida garantia de 5% em uma das modalidades previstas no art. 96 da Lei nº 14.133/2021, a ser apresentada."

    class Pag:
        origem, largura, altura = "nativo", 600, 800

    paginas = []
    for numero, texto, y in ((1, p1, 0.2), (2, p2, 0.6)):
        pag = Pag()
        pag.numero = numero
        pag.palavras = [PalavraPosicionada(t, 0.05 + 0.04 * i, y, 0.08 + 0.04 * i, y + 0.02) for i, t in enumerate(texto.split())]
        paginas.append(pag)
    coord_store.salvar_coordenadas(CONTRATO, paginas)
    contexto = [TrechoContexto(arquivo=CONTRATO, pagina_inicial=1, pagina_final=2, conteudo=(
        f"--- [Documento: {CONTRATO} | Página: 1] ---\n{p1}\n--- [Documento: {CONTRATO} | Página: 2] ---\n{p2}"))]
    p = verificar_parecer(_modelo_citando(CONTRATO, "garantia de 5% em uma das modalidades previstas no art. 96 da Lei nº 14.133/2021", 2),
                          contexto, normas=_normas())
    (d,) = [d for d in p.desvios_materiais if d.tipo == "NORMA_CITADA_AUSENTE"]
    assert d.pagina == 2 and d.verificacao.situacao == "conferido"
    assert d.verificacao.coordenadas and {c.pagina for c in d.verificacao.coordenadas} == {2}


def test_fundamento_que_o_codigo_nao_conferiu_nao_dispara():
    p = verificar_parecer(_modelo_citando(EDITAL, "texto inventado que cita a Lei nº 8.666/1993 do nada"),
                          [_trecho(EDITAL)], normas=_normas())
    assert not [d for d in p.desvios_materiais if d.tipo == "NORMA_CITADA_AUSENTE"]


def test_sem_normas_informadas_nada_muda():
    p = verificar_parecer(_modelo_citando(EDITAL, "artigos 155 a 163 da Lei nº 14.133/2021"), [_trecho(EDITAL)])
    assert p.desvios_materiais == [] and p.normas_do_acervo is None


def test_norma_da_pergunta_nao_vira_dois_achados():
    """A norma que a pergunta cita e o contexto não tem já é "citação inexistente" (BUG-PRM-2)."""
    p = verificar_parecer(_modelo_citando(EDITAL, "artigos 155 a 163 da Lei nº 14.133/2021"), [_trecho(EDITAL)],
                          referencias_nao_evidenciadas=["Lei 14.133/2021"], normas=_normas())
    tipos = [d.tipo for d in p.desvios_materiais]
    assert tipos.count("CITACAO_INEXISTENTE") == 1 and "NORMA_CITADA_AUSENTE" not in tipos


def test_norma_revogadora_ja_dita_pelo_desvio_de_vigencia_nao_se_repete(acervo):
    """Auditoria só com a 1.203: o #2 já diz que a 1.599 'não consta no acervo'."""
    ctx = vigencia_acervo.avaliar_documentos([_doc(ANTIGA)], DataReferencia(date(2021, 5, 1), "pergunta"), escopo={ANTIGA})
    p = verificar_parecer(_modelo_citando(ANTIGA, "Revogada pela Resolução CFC nº 1.599/2020, publicada em 15 de março de 2020"),
                          [_trecho(ANTIGA)], pergunta="Em 01/05/2021 a Resolução CFC nº 1.203/2009 valia?",
                          vigencia=ctx, normas=vigencia_acervo.normas_do_acervo({ANTIGA}))
    tipos = [d.tipo for d in p.desvios_materiais]
    assert tipos == ["NORMA_FORA_DE_VIGENCIA"]


def test_nbc_citada_pela_resolucao_e_apontada_quando_o_texto_dela_nao_esta(acervo):
    p = verificar_parecer(_modelo_citando(ANTIGA, "Art. 1º Fica aprovada a NBC TA 200"), [_trecho(ANTIGA)],
                          normas=vigencia_acervo.normas_do_acervo({ANTIGA, NOVA}))
    (d,) = [d for d in p.desvios_materiais if d.tipo == "NORMA_CITADA_AUSENTE"]
    assert d.trecho_citado == "NBC TA 200"


# ---------------------------------------------------------------- a rota e a reexecução


def _llm(json_saida):
    llm = MagicMock()
    llm.with_structured_output.return_value.invoke.return_value = MagicMock(destination="SEMANTIC", reasoning="texto")
    llm.invoke.return_value = MagicMock(content=json_saida, response_metadata={})
    llm.stream.return_value = iter([MagicMock(content=json_saida, response_metadata={"done_reason": "stop"})])
    return llm


@pytest.mark.parametrize("rota", ["/api/chat", "/api/chat/stream"])
def test_rota_grava_o_achado_e_o_acervo_contra_o_qual_conferiu(acervo, rota):
    llm = _llm(parecer_json("O edital remete às sanções da Lei.", base=[
        (EDITAL, 1, "às sanções previstas nos artigos 155 a 163 da Lei nº 14.133/2021", "sanções")]))
    with patch("api.routes.get_llm", return_value=llm), \
         patch("api.routes.get_condensed_question", return_value="sanções"), \
         patch("api.routes.recuperar_documentos", return_value=recuperacao(_doc(EDITAL))):
        res = TestClient(app).post(rota, json={"question": "Quais sanções o edital prevê?", "documentos": [EDITAL, CONTRATO]})
    final = res.json() if rota == "/api/chat" else [json.loads(l[6:]) for l in res.text.split("\n\n") if l.startswith("data: ")][-1]
    (d,) = [d for d in final["parecer"]["desvios_materiais"] if d["tipo"] == "NORMA_CITADA_AUSENTE"]
    assert d["trecho_citado"] == "Lei nº 14.133/2021"
    assert final["parecer"]["normas_do_acervo"]["de_fora"].keys() == {ANTIGA, NOVA}
    gravado = obter_dossie(final["query_id"]).parecer_estruturado
    assert gravado["normas_do_acervo"] == final["parecer"]["normas_do_acervo"]


def test_reexecucao_confere_contra_o_acervo_gravado_mesmo_se_o_acervo_mudou(acervo, monkeypatch):
    llm = _llm(parecer_json("Sanções.", base=[(EDITAL, 1, "às sanções previstas nos artigos 155 a 163 da Lei nº 14.133/2021", "s")]))
    with patch("api.routes.get_llm", return_value=llm), \
         patch("api.routes.get_condensed_question", return_value="sanções"), \
         patch("api.routes.recuperar_documentos", return_value=recuperacao(_doc(EDITAL))):
        qid = TestClient(app).post("/api/chat", json={"question": "Quais sanções?", "documentos": [EDITAL]}).json()["query_id"]
    # o acervo "ganha" a Lei depois: a reexecução no mesmo contexto continua conferindo contra o acervo da consulta
    monkeypatch.setattr(vigencia_acervo, "_registro", lambda: {})
    rel = reexecutar_consulta(qid, modo="mesmo_contexto", llm=llm)
    assert rel.respostas_identicas and "Norma citada fora do acervo" in rel.resposta_reexecutada
