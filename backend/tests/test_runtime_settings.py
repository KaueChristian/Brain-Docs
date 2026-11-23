"""Testes das configurações operacionais e perfil de atuação (`core/runtime_settings.py`)."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from ai_engine.prompts import get_hybrid_system_prompt, get_semantic_system_prompt
from core.audit_logger import listar_eventos, verificar_cadeia_logs
from core.config import settings
from core.runtime_settings import (
    carregar_configuracoes_runtime,
    padroes_de_fabrica,
)
from data_processing.chunker import construir_documentos_pai
from data_processing.ocr_pipeline import PaginaExtraida
from main import app


def test_get_settings_retorna_catalogos_e_padroes():
    r = TestClient(app).get("/api/settings")
    assert r.status_code == 200
    corpo = r.json()
    assert corpo["configuracoes"]["area_atuacao"] == "geral"
    assert corpo["configuracoes"]["estilo_parecer"] == "padrao"
    assert "licitacoes_contratos" in corpo["catalogos"]["areas_atuacao"]
    assert "compliance_lgpd" in corpo["catalogos"]["areas_atuacao"]
    assert "executivo" in corpo["catalogos"]["estilos_parecer"]
    assert corpo["catalogos"]["modos_rigor"]["padrao"]["limiar"] == 0.87
    assert corpo["padroes"]["llm_model"] == padroes_de_fabrica()["llm_model"]


def test_patch_settings_aplica_persiste_recarrega_e_registra_log():
    client = TestClient(app)
    r = client.patch(
        "/api/settings",
        json={
            "llm_model": "qwen2.5:14b",
            "num_ctx": 32768,
            "num_predict": 3072,
            "relevance_min_score": 0.92,
            "lgpd_anonymization_enabled": False,
            "rbac_default_level": "confidencial",
            "ocr_deskew": False,
            "ocr_denoise": True,
            "ocr_binarize": False,
            "area_atuacao": "licitacoes_contratos",
            "estilo_parecer": "executivo",
            "foco_profissional": "Convênios federais e TCU",
            "instrucoes_adicionais": "Destaque sempre o impacto financeiro logo na primeira frase.",
        },
    )
    assert r.status_code == 200
    cfg = r.json()["configuracoes"]
    assert cfg["llm_model"] == "qwen2.5:14b"
    assert cfg["num_ctx"] == 32768
    assert cfg["relevance_min_score"] == 0.92
    assert cfg["lgpd_anonymization_enabled"] is False
    assert cfg["rbac_default_level"] == "confidencial"
    assert cfg["ocr_deskew"] is False
    assert cfg["ocr_denoise"] is True
    assert cfg["area_atuacao"] == "licitacoes_contratos"
    assert cfg["estilo_parecer"] == "executivo"

    # Refletido em memória (`core.config.settings`) e em `/api/status`
    assert settings.OLLAMA_LLM_MODEL == "qwen2.5:14b"
    assert settings.RELEVANCE_MIN_SCORE == 0.92
    assert settings.LGPD_ANONYMIZATION_ENABLED is False
    assert settings.AUDITOR_AREA_ATUACAO == "licitacoes_contratos"

    st = client.get("/api/status").json()
    assert st["llm"] == "qwen2.5:14b"
    assert st["lgpd_anonimizacao"] is False
    assert st["area_atuacao"] == "licitacoes_contratos"
    assert st["estilo_parecer"] == "executivo"

    # Persistido no arquivo isolado e sobrevive a reload
    arq = Path(settings.RUNTIME_SETTINGS_PATH)
    assert arq.is_file()
    gravado = json.loads(arq.read_text(encoding="utf-8"))
    assert gravado["area_atuacao"] == "licitacoes_contratos"

    settings.AUDITOR_AREA_ATUACAO = "geral"
    recarregado = carregar_configuracoes_runtime()
    assert recarregado["area_atuacao"] == "licitacoes_contratos"
    assert settings.AUDITOR_AREA_ATUACAO == "licitacoes_contratos"

    # Registrado no log estruturado sem vazar o texto livre das instruções
    eventos = listar_eventos(event_type="SETTINGS_UPDATED")
    assert len(eventos) == 1
    assert "area_atuacao" in eventos[0]["payload"]["campos"]
    assert "Destaque sempre" not in json.dumps(eventos[0])
    assert verificar_cadeia_logs()["integro"] is True


def test_patch_settings_valida_limites_e_enum():
    client = TestClient(app)
    assert client.patch("/api/settings", json={"num_ctx": 512}).status_code == 422
    assert client.patch("/api/settings", json={"num_predict": 99999}).status_code == 422
    assert client.patch("/api/settings", json={"relevance_min_score": 2.5}).status_code == 422
    assert client.patch("/api/settings", json={"area_atuacao": "area_inexistente"}).status_code == 422
    assert client.patch("/api/settings", json={"estilo_parecer": "poetico"}).status_code == 422
    assert client.patch("/api/settings", json={"rbac_default_level": "secreto"}).status_code == 422
    assert client.patch("/api/settings", json={"foco_profissional": "x" * 201}).status_code == 422
    assert client.patch("/api/settings", json={"instrucoes_adicionais": "x" * 401}).status_code == 422


def test_reset_settings_restaura_fabrica_e_remove_arquivo():
    client = TestClient(app)
    client.patch(
        "/api/settings",
        json={"area_atuacao": "compliance_lgpd", "relevance_min_score": 0.78},
    )
    assert Path(settings.RUNTIME_SETTINGS_PATH).is_file()

    r = client.post("/api/settings/reset")
    assert r.status_code == 200
    cfg = r.json()["configuracoes"]
    assert cfg["area_atuacao"] == "geral"
    assert cfg["relevance_min_score"] == padroes_de_fabrica()["relevance_min_score"]
    assert not Path(settings.RUNTIME_SETTINGS_PATH).exists()
    assert len(listar_eventos(event_type="SETTINGS_RESET")) == 1


def test_prompt_permanece_inalterado_no_padrao_e_incorpora_perfil_quando_configurado():
    # No padrão: custo zero de tokens
    sem_padrao = get_semantic_system_prompt("Cláusula 1: prazo de 30 dias.", "Qual o prazo?")
    hyb_padrao = get_hybrid_system_prompt("Cláusula 1", "Total = 100", "Qual o total?")
    assert "PERFIL E DIRETRIZES DE OPERAÇÃO DO AUDITOR" not in sem_padrao
    assert "PERFIL E DIRETRIZES DE OPERAÇÃO DO AUDITOR" not in hyb_padrao

    # Configurando área, estilo e foco: injeta bloco mantendo a salvaguarda fiduciária
    r = TestClient(app).patch(
        "/api/settings",
        json={
            "area_atuacao": "contabil_financeira",
            "estilo_parecer": "detalhado",
            "foco_profissional": "Auditoria de demonstrações contábeis municipais",
            "instrucoes_adicionais": "Aponte impactos sobre controle interno.",
        },
    )
    assert r.status_code == 200

    sem_esp = get_semantic_system_prompt("Cláusula 1: prazo de 30 dias.", "Qual o prazo?")
    hyb_esp = get_hybrid_system_prompt("Cláusula 1", "Total = 100", "Qual o total?")
    for prompt in (sem_esp, hyb_esp):
        assert "PERFIL E DIRETRIZES DE OPERAÇÃO DO AUDITOR" in prompt
        assert "Auditoria Contábil e Financeira" in prompt
        assert "Técnico e detalhado" in prompt
        assert "Auditoria de demonstrações contábeis municipais" in prompt
        assert "Aponte impactos sobre controle interno." in prompt
        assert "NUNCA sobrepõem as Regras de Evidência" in prompt


def test_configuracao_lgpd_e_rbac_padrao_afetam_ingestao_em_tempo_real():
    client = TestClient(app)
    r = client.patch(
        "/api/settings",
        json={"lgpd_anonymization_enabled": False, "rbac_default_level": "restrito"},
    )
    assert r.status_code == 200

    pag = PaginaExtraida(
        numero=1,
        texto="Relatório operacional sem sigilo declarado. Contato de suporte: equipe@orgao.gov.br. " * 3,
        origem="nativo",
    )
    docs = construir_documentos_pai([pag], "relatorio_operacional.pdf")
    assert len(docs) == 1
    # Com LGPD desligado via configuração, o e-mail não foi mascarado e o nível padrão virou `restrito`.
    assert "equipe@orgao.gov.br" in docs[0].page_content
    assert docs[0].metadata["nivel_acesso"] == "restrito"
