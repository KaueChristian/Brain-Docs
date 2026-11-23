"""
Configurações operacionais e perfil de atuação em tempo de execução.

Permite que as telas de Perfil do Auditor e Configurações ajustem de forma real
e persistente (em `settings.RUNTIME_SETTINGS_PATH`) como o Brain-Docs opera:
- área de atuação e foco profissional (especializa terminologia e ênfase no
  prompt sem alterar as regras fiduciárias nem a verificação determinística);
- estilo de redação do parecer (`padrao`, `executivo`, `detalhado`) e
  diretrizes adicionais opcionais;
- rigor de relevância / limiar de abstenção (`RELEVANCE_MIN_SCORE`);
- modelo LLM local (`OLLAMA_LLM_MODEL`), janela (`OLLAMA_NUM_CTX`) e teto de
  resposta (`OLLAMA_NUM_PREDICT`);
- controles de ingestão e privacidade (`LGPD_ANONYMIZATION_ENABLED`,
  `RBAC_DEFAULT_LEVEL`, pré-processamento OCR `OCR_DESKEW`/`OCR_DENOISE`/`OCR_BINARIZE`).

Quando todas as preferências de prompt estão no padrão (`area_atuacao="geral"`,
`estilo_parecer="padrao"`, `foco_profissional=""`, `instrucoes_adicionais=""`),
o prompt enviado ao modelo permanece 100% idêntico ao calibrado do sistema.
"""

from __future__ import annotations

import json
import os
import tempfile
import threading
from pathlib import Path
from typing import Any, Dict

from core.audit_logger import registrar_evento
from core.config import settings
from data_processing.rbac import NIVEIS_ACESSO

_lock = threading.RLock()

# Catálogo de áreas de atuação profissional (fonte única para backend e UI).
AREAS_ATUACAO: Dict[str, Dict[str, str]] = {
    "geral": {
        "rotulo": "Auditoria Geral",
        "resumo": "Modo padrão do Brain-Docs, sem especialização adicional de domínio.",
        "diretriz_prompt": "",
    },
    "contabil_financeira": {
        "rotulo": "Auditoria Contábil & Financeira",
        "resumo": "Demonstrações contábeis, materialidade, conciliações, NBC TA 200/240/500 e controles internos.",
        "diretriz_prompt": (
            "Atue com foco em Auditoria Contábil e Financeira (NBC TA 200, 240, 315 e 500): "
            "destaque impactos sobre materialidade, saldos, conciliações, reconhecimento contábil, "
            "evidência documental suficiente e eventuais fragilidades de controle interno."
        ),
    },
    "licitacoes_contratos": {
        "rotulo": "Licitações & Contratos Públicos",
        "resumo": "Lei nº 14.133/2021, editais, habilitação, fiscalização contratual, aditivos e sanções.",
        "diretriz_prompt": (
            "Atue com foco em Licitações e Contratos Públicos (como a Lei nº 14.133/2021 e normas "
            "correlatas quando presentes no contexto): enfatize prazos legais/contratuais, condições "
            "de habilitação, garantias, fiscalização, aditivos, limites financeiros e sanções administrativas."
        ),
    },
    "compliance_lgpd": {
        "rotulo": "Compliance & LGPD",
        "resumo": "Lei nº 13.709/2018 (LGPD), governança de dados pessoais, sigilo e gestão de riscos.",
        "diretriz_prompt": (
            "Atue com foco em Compliance, Governança e Proteção de Dados (LGPD — Lei nº 13.709/2018): "
            "evidencie bases legais, obrigações de sigilo, tratamento de dados pessoais, segregação "
            "de acesso, lacunas de conformidade e exposição a riscos regulatórios."
        ),
    },
    "juridico_regulatorio": {
        "rotulo": "Jurídico & Regulatório",
        "resumo": "Hierarquia normativa, vigência e revogação, obrigações contratuais e cláusulas de risco.",
        "diretriz_prompt": (
            "Atue com foco Jurídico e Regulatório: destaque interpretação literal de cláusulas e "
            "dispositivos normativos, vigência/revogação, alocação de responsabilidades, prazos "
            "decadenciais ou contratuais e hipóteses de rescisão ou penalidade."
        ),
    },
    "controladoria_interna": {
        "rotulo": "Controladoria & Auditoria Interna",
        "resumo": "Conformidade operacional, segregação de funções, políticas internas e recomendações.",
        "diretriz_prompt": (
            "Atue com foco em Controladoria e Auditoria Interna: enfatize aderência a políticas e "
            "normativos internos, segregação de funções, alçadas de aprovação, rastreabilidade de "
            "evidências e desvios operacionais relevantes."
        ),
    },
}

ESTILOS_PARECER: Dict[str, Dict[str, str]] = {
    "padrao": {
        "rotulo": "Padrão de auditoria",
        "resumo": "Equilibrado e objetivo — o formato calibrado do Brain-Docs.",
        "diretriz_prompt": "",
    },
    "executivo": {
        "rotulo": "Executivo / conciso",
        "resumo": "Síntese direta para tomada de decisão, destacando conclusão e riscos críticos.",
        "diretriz_prompt": (
            "Estilo de redação: Executivo e conciso. Vá direto à conclusão no campo 'parecer', "
            "em frases curtas e objetivas, priorizando números, prazos e impactos materiais sem prolixidade."
        ),
    },
    "detalhado": {
        "rotulo": "Técnico / detalhado",
        "resumo": "Aprofunda a fundamentação normativa, nuances de cláusulas e implicações de controle.",
        "diretriz_prompt": (
            "Estilo de redação: Técnico e detalhado. No campo 'parecer', articule claramente a "
            "conexão entre cada cláusula ou dispositivo citado, suas condições/exceções e o impacto "
            "para a conformidade auditada, mantendo fidelidade estrita ao contexto."
        ),
    },
}

MODOS_RIGOR: Dict[str, Dict[str, Any]] = {
    "rigoroso": {
        "rotulo": "Rigoroso",
        "limiar": 0.92,
        "resumo": "Exige alta aderência ao acervo; aciona abstenção mais cedo para minimizar ruído.",
    },
    "padrao": {
        "rotulo": "Calibrado (padrão)",
        "limiar": 0.87,
        "resumo": "Limiar calibrado no acervo do Brain-Docs (faixa vazia entre 0,848 e 0,897).",
    },
    "abrangente": {
        "rotulo": "Abrangente",
        "limiar": 0.78,
        "resumo": "Aceita trechos de contexto mais amplos antes de abster-se; útil em acervos heterogêneos.",
    },
}


def _snapshot_atual_settings() -> Dict[str, Any]:
    return {
        "llm_model": str(settings.OLLAMA_LLM_MODEL),
        "embedding_model": str(settings.OLLAMA_EMBEDDING_MODEL),
        "num_ctx": int(settings.OLLAMA_NUM_CTX),
        "num_predict": int(settings.OLLAMA_NUM_PREDICT),
        "relevance_min_score": round(float(settings.RELEVANCE_MIN_SCORE), 3),
        "lgpd_anonymization_enabled": bool(settings.LGPD_ANONYMIZATION_ENABLED),
        "rbac_default_level": str(settings.RBAC_DEFAULT_LEVEL),
        "ocr_deskew": bool(settings.OCR_DESKEW),
        "ocr_denoise": bool(settings.OCR_DENOISE),
        "ocr_binarize": bool(settings.OCR_BINARIZE),
        "area_atuacao": str(settings.AUDITOR_AREA_ATUACAO),
        "estilo_parecer": str(settings.AUDITOR_ESTILO_PARECER),
        "foco_profissional": str(settings.AUDITOR_FOCO_PROFISSIONAL),
        "instrucoes_adicionais": str(settings.AUDITOR_INSTRUCOES_ADICIONAIS),
    }


# Padrões de fábrica capturados antes de qualquer arquivo de override em disco.
_PADROES_FABRICA: Dict[str, Any] = _snapshot_atual_settings()

# Campos mutáveis que podem ser gravados/restaurados em runtime.
_CAMPOS_EDITAVEIS = (
    "llm_model",
    "num_ctx",
    "num_predict",
    "relevance_min_score",
    "lgpd_anonymization_enabled",
    "rbac_default_level",
    "ocr_deskew",
    "ocr_denoise",
    "ocr_binarize",
    "area_atuacao",
    "estilo_parecer",
    "foco_profissional",
    "instrucoes_adicionais",
)


def padroes_de_fabrica() -> Dict[str, Any]:
    return dict(_PADROES_FABRICA)


def _validar_e_normalizar(dados: Dict[str, Any]) -> Dict[str, Any]:
    limpo: Dict[str, Any] = {}

    if "llm_model" in dados and dados["llm_model"] is not None:
        m = str(dados["llm_model"]).strip()
        if not m or len(m) > 120:
            raise ValueError("Modelo LLM inválido (informe um nome entre 1 e 120 caracteres).")
        limpo["llm_model"] = m

    if "num_ctx" in dados and dados["num_ctx"] is not None:
        v = int(dados["num_ctx"])
        if not (4096 <= v <= 65536):
            raise ValueError("num_ctx deve estar entre 4096 e 65536 tokens.")
        limpo["num_ctx"] = v

    if "num_predict" in dados and dados["num_predict"] is not None:
        v = int(dados["num_predict"])
        if not (256 <= v <= 8192):
            raise ValueError("num_predict deve estar entre 256 e 8192 tokens.")
        limpo["num_predict"] = v

    if "relevance_min_score" in dados and dados["relevance_min_score"] is not None:
        v = round(float(dados["relevance_min_score"]), 3)
        if not (0.50 <= v <= 1.20):
            raise ValueError("relevance_min_score deve estar entre 0.50 e 1.20.")
        limpo["relevance_min_score"] = v

    for bool_key in ("lgpd_anonymization_enabled", "ocr_deskew", "ocr_denoise", "ocr_binarize"):
        if bool_key in dados and dados[bool_key] is not None:
            if not isinstance(dados[bool_key], bool):
                raise ValueError(f"Campo '{bool_key}' deve ser booleano.")
            limpo[bool_key] = dados[bool_key]

    if "rbac_default_level" in dados and dados["rbac_default_level"] is not None:
        nv = str(dados["rbac_default_level"]).strip().lower()
        if nv not in NIVEIS_ACESSO:
            raise ValueError(f"rbac_default_level inválido: {nv!r}. Permitidos: {list(NIVEIS_ACESSO)}")
        limpo["rbac_default_level"] = nv

    if "area_atuacao" in dados and dados["area_atuacao"] is not None:
        ar = str(dados["area_atuacao"]).strip().lower()
        if ar not in AREAS_ATUACAO:
            raise ValueError(f"area_atuacao inválida: {ar!r}. Permitidas: {list(AREAS_ATUACAO.keys())}")
        limpo["area_atuacao"] = ar

    if "estilo_parecer" in dados and dados["estilo_parecer"] is not None:
        es = str(dados["estilo_parecer"]).strip().lower()
        if es not in ESTILOS_PARECER:
            raise ValueError(f"estilo_parecer inválido: {es!r}. Permitidos: {list(ESTILOS_PARECER.keys())}")
        limpo["estilo_parecer"] = es

    if "foco_profissional" in dados and dados["foco_profissional"] is not None:
        txt = str(dados["foco_profissional"]).strip()
        if len(txt) > 200:
            raise ValueError("foco_profissional deve ter no máximo 200 caracteres.")
        limpo["foco_profissional"] = txt

    if "instrucoes_adicionais" in dados and dados["instrucoes_adicionais"] is not None:
        txt = str(dados["instrucoes_adicionais"]).strip()
        if len(txt) > 400:
            raise ValueError("instrucoes_adicionais deve ter no máximo 400 caracteres.")
        limpo["instrucoes_adicionais"] = txt

    return limpo


def _aplicar_em_memoria(valores: Dict[str, Any]) -> None:
    mapa = {
        "llm_model": "OLLAMA_LLM_MODEL",
        "num_ctx": "OLLAMA_NUM_CTX",
        "num_predict": "OLLAMA_NUM_PREDICT",
        "relevance_min_score": "RELEVANCE_MIN_SCORE",
        "lgpd_anonymization_enabled": "LGPD_ANONYMIZATION_ENABLED",
        "rbac_default_level": "RBAC_DEFAULT_LEVEL",
        "ocr_deskew": "OCR_DESKEW",
        "ocr_denoise": "OCR_DENOISE",
        "ocr_binarize": "OCR_BINARIZE",
        "area_atuacao": "AUDITOR_AREA_ATUACAO",
        "estilo_parecer": "AUDITOR_ESTILO_PARECER",
        "foco_profissional": "AUDITOR_FOCO_PROFISSIONAL",
        "instrucoes_adicionais": "AUDITOR_INSTRUCOES_ADICIONAIS",
    }
    for k, attr in mapa.items():
        if k in valores:
            setattr(settings, attr, valores[k])


def _gravar_atomico(caminho: Path, conteudo: Dict[str, Any]) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_path = tempfile.mkstemp(dir=str(caminho.parent), prefix=".settings-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(conteudo, f, ensure_ascii=False, indent=2)
        os.replace(temp_path, caminho)
    except BaseException:
        if os.path.exists(temp_path):
            os.remove(temp_path)
        raise


def carregar_configuracoes_runtime() -> Dict[str, Any]:
    """Lê `RUNTIME_SETTINGS_PATH` (se existir) e aplica em `core.config.settings`."""
    with _lock:
        caminho = Path(settings.RUNTIME_SETTINGS_PATH)
        if caminho.is_file():
            try:
                bruto = json.loads(caminho.read_text(encoding="utf-8"))
                if isinstance(bruto, dict):
                    validos = _validar_e_normalizar(bruto)
                    _aplicar_em_memoria(validos)
            except (OSError, ValueError) as e:
                print(f"[runtime_settings] Aviso ao carregar '{caminho}': {e}")
        return _snapshot_atual_settings()


def obter_configuracoes_runtime() -> Dict[str, Any]:
    with _lock:
        return _snapshot_atual_settings()


def atualizar_configuracoes_runtime(patch: Dict[str, Any]) -> Dict[str, Any]:
    """Valida, aplica em memória, persiste em disco e registra no log estruturado."""
    with _lock:
        antes = _snapshot_atual_settings()
        validos = _validar_e_normalizar(patch)
        if not validos:
            return antes

        _aplicar_em_memoria(validos)
        depois = _snapshot_atual_settings()

        persistir = {k: depois[k] for k in _CAMPOS_EDITAVEIS}
        _gravar_atomico(Path(settings.RUNTIME_SETTINGS_PATH), persistir)

        alterados = [k for k in validos if antes.get(k) != depois.get(k)]
        if alterados:
            # Registra chaves alteradas (sem gravar texto livre em log de segurança).
            resumo_log = {
                k: (f"<{len(str(depois[k]))} chars>" if k in ("foco_profissional", "instrucoes_adicionais") else depois[k])
                for k in alterados
            }
            registrar_evento("SETTINGS_UPDATED", {"campos": alterados, "valores": resumo_log})

        return depois


def restaurar_configuracoes_padrao() -> Dict[str, Any]:
    """Volta todas as preferências operacionais aos padrões de fábrica."""
    with _lock:
        _aplicar_em_memoria(_PADROES_FABRICA)
        caminho = Path(settings.RUNTIME_SETTINGS_PATH)
        if caminho.is_file():
            try:
                caminho.unlink()
            except OSError:
                pass
        registrar_evento("SETTINGS_RESET", {"campos": list(_CAMPOS_EDITAVEIS)})
        return _snapshot_atual_settings()


def catalogos_configuracao() -> Dict[str, Any]:
    return {
        "areas_atuacao": {
            k: {"rotulo": v["rotulo"], "resumo": v["resumo"]}
            for k, v in AREAS_ATUACAO.items()
        },
        "estilos_parecer": {
            k: {"rotulo": v["rotulo"], "resumo": v["resumo"]}
            for k, v in ESTILOS_PARECER.items()
        },
        "modos_rigor": MODOS_RIGOR,
        "niveis_acesso": list(NIVEIS_ACESSO),
    }
