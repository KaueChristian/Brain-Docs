"""
A síntese do parecer parte do zero, na consulta E na reexecução (04/11/2026).

Medido no log do Ollama: a síntese reaproveitava 3 tokens do template de chat
deixados pela chamada anterior, e o valor deles dependia de qual requisição os
calculou desde que o modelo carregou. Bastava isso para o mesmo prompt, em
temperatura 0, render outro parecer — e a reexecução nunca reproduzia a
consulta. `isolar_sintese` manda antes da síntese um prompt cru que não começa
pelo template; estes testes garantem a forma dessa chamada e a ORDEM
"isolar -> sintetizar" nos três caminhos que sintetizam.
"""
from unittest.mock import MagicMock, patch

import httpx
from fastapi.testclient import TestClient

from ai_engine import llm_client
from core.config import settings
from data_processing.reproducibility import (
    DossieConsulta,
    ParametrosExecucao,
    reexecutar_consulta,
    salvar_dossie,
)
from main import app
from tests.apoio import parecer_json, recuperacao

client = TestClient(app)


def test_isolar_sintese_manda_prompt_cru_sem_o_template_de_chat():
    with patch.object(llm_client.httpx, "post") as post:
        post.return_value = MagicMock(raise_for_status=lambda: None)
        assert llm_client.isolar_sintese() is True

    url = post.call_args.args[0]
    corpo = post.call_args.kwargs["json"]
    assert url.endswith("/api/generate")
    assert corpo["raw"] is True  # sem template: nada em comum com a síntese
    assert not corpo["prompt"].startswith("<|im_start|>")
    assert corpo["model"] == settings.OLLAMA_LLM_MODEL
    # Mesmo num_ctx do get_llm(): outro valor faria o Ollama recarregar o modelo.
    assert corpo["options"]["num_ctx"] == settings.OLLAMA_NUM_CTX
    assert corpo["options"]["num_predict"] == 1


def test_isolar_sintese_com_ollama_fora_do_ar_nao_derruba_a_consulta():
    with patch.object(llm_client.httpx, "post", side_effect=httpx.ConnectError("recusada")):
        assert llm_client.isolar_sintese() is False


def _gravador(ordem):
    return lambda *_a, **_k: ordem.append("isolar") or True


def test_reexecucao_isola_a_sintese_antes_de_reenviar_e_nao_chama_o_modelo_a_mais():
    dossie = DossieConsulta(
        pergunta_original="Qual o prazo?",
        destination="SEMANTIC",
        reasoning_roteamento="r",
        parametros=ParametrosExecucao(
            llm_model="qwen2.5:7b", embedding_model="nomic-embed-text",
            num_ctx=16384, num_predict=1536, system_prompt_sha256="sha_p",
        ),
        system_prompt="PROMPT GRAVADO",
        resposta="ok",
    )
    qid = salvar_dossie(dossie)
    ordem = []
    llm = MagicMock()
    llm.invoke.side_effect = lambda *_a, **_k: ordem.append("sintese") or MagicMock(content="ok", response_metadata={})

    with patch("data_processing.reproducibility.isolar_sintese", _gravador(ordem)):
        reexecutar_consulta(qid, modo="mesmo_contexto", llm=llm)

    assert ordem == ["isolar", "sintese"]
    # A chamada de descarte antiga ("Responda apenas: ok") passava pelo modelo de
    # chat e deixava o template no cache; não deve mais existir.
    assert llm.invoke.call_count == 1


def _llm_semantic(ordem):
    llm = MagicMock()
    decisao = MagicMock(destination="SEMANTIC", reasoning="documental")
    llm.with_structured_output.return_value.invoke.return_value = decisao
    llm.invoke.side_effect = lambda *_a, **_k: (
        ordem.append("sintese") or MagicMock(content="## Parecer\nok", response_metadata={})
    )

    def stream(*_a, **_k):
        ordem.append("sintese")
        yield MagicMock(content="## Parecer\nok", response_metadata={})

    llm.stream.side_effect = stream
    return llm


def _doc():
    return MagicMock(page_content="O prazo de vigência é até 31/12/2025.", metadata={"nome_arquivo": "a.pdf", "pagina": 1})


def test_chat_isola_a_sintese_antes_de_redigir():
    ordem = []
    with patch("api.routes.get_llm", return_value=_llm_semantic(ordem)), patch(
        "api.routes.recuperar_documentos", return_value=recuperacao(_doc())
    ), patch("api.routes.isolar_sintese", _gravador(ordem)):
        res = client.post("/api/chat", json={"question": "Qual o prazo?"})

    assert res.status_code == 200
    assert ordem == ["isolar", "sintese"]


def test_chat_stream_isola_a_sintese_antes_de_redigir():
    ordem = []
    with patch("api.routes.get_llm", return_value=_llm_semantic(ordem)), patch(
        "api.routes.recuperar_documentos", return_value=recuperacao(_doc())
    ), patch("api.routes.isolar_sintese", _gravador(ordem)):
        res = client.post("/api/chat/stream", json={"question": "Qual o prazo?"})
        corpo = res.text

    assert res.status_code == 200
    assert '"type": "done"' in corpo
    assert ordem == ["isolar", "sintese"]
