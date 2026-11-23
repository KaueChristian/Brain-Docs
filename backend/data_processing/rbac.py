"""
Controle de Acesso Baseado em Papéis (RBAC) via Metadados (GOV-4, Fase 5).

Por que RBAC via metadados no modelo desktop local monousuário (GOV-2 removido em
14/09/2026):
- mesmo sem servidor multiusuário ou tela de login, uma auditoria mistura
  documentos públicos (editais, leis, resoluções), internos (contratos,
  relatórios) e sigilosos/restritos (folhas de pagamento, dossiês com dados
  pessoais LGPD, documentos marcados como confidenciais);
- o perfil ativo na consulta (`leitor`, `auditor_junior`, `auditor_senior`,
  `administrador`) determina quais níveis podem entrar na busca densa
  (Metadata Filtering nativo do ChromaDB), na busca lexical (BM25), no filtro
  de página, nas análises determinísticas (#1, #4, #5), no agente tabular e no
  leitor de PDF (`GET /api/documents/file` -> HTTP 403).

Regras de segurança:
- fail-closed: um documento sem `nivel_acesso` gravado (legado anterior à
  Etapa 7) é tratado como `restrito` (visível apenas ao `administrador` até
  ser classificado via `PATCH /api/documents/classificacao`), garantindo
  coerência exata entre o Metadata Filtering nativo do ChromaDB, BM25,
  análises e leitor de PDF;
- perfil inválido é recusado explicitamente (`ValueError` -> HTTP 422), nunca
  degradado para administrador;
- perfil ausente (`None`) mantém compatibilidade com clientes legados, dossiês
  antigos e ferramentas de medição.
"""

from __future__ import annotations

import json
import os
import re
from typing import Any, Collection, Dict, FrozenSet, List, Optional, Tuple

from core.audit_logger import registrar_evento
from core.config import settings
from parsers.models.base_parser import nome_de_arquivo_seguro

PUBLICO = "publico"
INTERNO = "interno"
CONFIDENCIAL = "confidencial"
RESTRITO = "restrito"

NIVEIS_ACESSO: Tuple[str, ...] = (PUBLICO, INTERNO, CONFIDENCIAL, RESTRITO)
ORDEM_NIVEL: Dict[str, int] = {n: i for i, n in enumerate(NIVEIS_ACESSO)}

# Hierarquia de perfis -> níveis de documento permitidos.
PERFIS_ACESSO: Dict[str, FrozenSet[str]] = {
    "leitor": frozenset({PUBLICO}),
    "auditor_junior": frozenset({PUBLICO, INTERNO}),
    "auditor_senior": frozenset({PUBLICO, INTERNO, CONFIDENCIAL}),
    "administrador": frozenset({PUBLICO, INTERNO, CONFIDENCIAL, RESTRITO}),
}

PERFIL_ADMIN = "administrador"

DESCRICAO_PERFIL: Dict[str, str] = {
    "leitor": "Somente documentos públicos (normas, editais, leis)",
    "auditor_junior": "Documentos públicos e de uso interno",
    "auditor_senior": "Documentos públicos, internos e confidenciais",
    "administrador": "Acesso integral (incluindo documentos restritos)",
}

# Tipos documentais intrinsecamente públicos (quando não há marcação de sigilo nem PII).
_TIPOS_PUBLICOS = frozenset({
    "lei",
    "decreto",
    "resolucao",
    "portaria",
    "edital",
    "acordao",
    "norma_tecnica",
    "instrucao_normativa",
})

# Marcações explícitas de sigilo no cabeçalho ou corpo inicial do documento.
_RE_RESTRITO = re.compile(
    r"\b(?:ultrassecr[eê]t[oa]|acesso\s+restrito|sigilo\s+fiscal|sigilo\s+banc[aá]rio|"
    r"estritamente\s+confidencial|segredo\s+de\s+justi[cç]a)\b",
    re.IGNORECASE,
)
_RE_CONFIDENCIAL = re.compile(
    r"\b(?:confidencial|sigilos[oa]|uso\s+restrito|documento\s+restrito|"
    r"reservad[oa]\s+[aà]\s+auditoria|folha\s+de\s+pagamento)\b",
    re.IGNORECASE,
)

_ARQUIVO_CLASSIFICACAO_PLANILHAS = ".classificacao_rbac.json"


def validar_nivel(nivel: Optional[str]) -> Optional[str]:
    """Valida e normaliza um nível de acesso; None/vazio -> None."""
    if nivel is None or str(nivel).strip() == "":
        return None
    limpo = str(nivel).strip().lower()
    if limpo not in ORDEM_NIVEL:
        raise ValueError(
            f"nivel_acesso inválido: {nivel!r}. Valores aceitos: {', '.join(NIVEIS_ACESSO)}."
        )
    return limpo


def validar_perfil(perfil: Optional[str]) -> Optional[str]:
    """Valida e normaliza um perfil RBAC; None/vazio -> None (sem restrição adicional)."""
    if perfil is None or str(perfil).strip() == "":
        return None
    limpo = str(perfil).strip().lower()
    if limpo not in PERFIS_ACESSO:
        raise ValueError(
            f"perfil_acesso inválido: {perfil!r}. Perfis aceitos: {', '.join(PERFIS_ACESSO)}."
        )
    return limpo


def niveis_permitidos(perfil: Optional[str]) -> Optional[FrozenSet[str]]:
    """Níveis permitidos para `perfil`; None quando nenhum perfil foi imposto."""
    validado = validar_perfil(perfil)
    if validado is None:
        return None
    return PERFIS_ACESSO[validado]


def nivel_padrao() -> str:
    cfg = str(getattr(settings, "RBAC_DEFAULT_LEVEL", INTERNO) or INTERNO).strip().lower()
    return cfg if cfg in ORDEM_NIVEL else INTERNO


def classificar_nivel_acesso(
    texto: str,
    tipo_documento: str = "",
    qtd_pii: int = 0,
    nivel_explicito: Optional[str] = None,
    filename: str = "",
) -> str:
    """
    Determina o `nivel_acesso` de um documento na ingestão de forma determinística.

    Ordem de precedência:
    1. escolha explícita informada no upload (`nivel_explicito`);
    2. marcações de sigilo no nome do arquivo ou início do texto (`restrito` > `confidencial`);
    3. presença de dados pessoais mascarados pela camada LGPD (`qtd_pii > 0` -> `confidencial`);
    4. tipo documental público (`lei`, `edital`, `resolucao`... -> `publico`);
    5. padrão seguro (`interno`).
    """
    explicito = validar_nivel(nivel_explicito)
    if explicito is not None:
        return explicito

    amostra = f"{filename}\n{(texto or '')[:8000]}"
    if _RE_RESTRITO.search(amostra):
        return RESTRITO
    if _RE_CONFIDENCIAL.search(amostra):
        return CONFIDENCIAL
    if qtd_pii and qtd_pii > 0:
        return CONFIDENCIAL
    if (tipo_documento or "").strip().lower() in _TIPOS_PUBLICOS:
        return PUBLICO
    return nivel_padrao()


def nivel_do_documento(meta: Optional[Dict[str, Any]]) -> str:
    """Nível efetivo do documento a partir dos metadados (fail-closed: ausente -> `restrito`)."""
    raw = (meta or {}).get("nivel_acesso")
    if isinstance(raw, str) and raw.strip().lower() in ORDEM_NIVEL:
        return raw.strip().lower()
    return RESTRITO


def documento_permitido(meta: Optional[Dict[str, Any]], perfil: Optional[str]) -> bool:
    """True se o perfil pode ler um documento com estes metadados."""
    permitidos = niveis_permitidos(perfil)
    if permitidos is None:
        return True
    return nivel_do_documento(meta) in permitidos


def filtro_chroma(
    escopo: Optional[Collection[str]] = None,
    perfil: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """
    Monta a cláusula `where` nativa do ChromaDB combinando recorte de auditoria
    (REC-9) e Metadata Filtering RBAC (GOV-4).

    Para `administrador` (que acessa todos os 4 níveis) ou `None`, o filtro
    `nivel_acesso` é omitido para que documentos legados anteriores à Etapa 7
    continuem acessíveis a administradores. Para perfis restritos (`leitor`,
    `auditor_junior`, `auditor_senior`), o filtro nativo `nivel_acesso $in ...`
    é sempre aplicado no ChromaDB (fail-closed: legado sem tag nunca vaza).
    """
    clausulas: List[Dict[str, Any]] = []
    if escopo is not None:
        clausulas.append({"nome_arquivo": {"$in": sorted(escopo)}})

    validado = validar_perfil(perfil)
    if validado is not None and validado != PERFIL_ADMIN:
        permitidos = sorted(PERFIS_ACESSO[validado])
        clausulas.append({"nivel_acesso": {"$in": permitidos}})

    if not clausulas:
        return None
    if len(clausulas) == 1:
        return clausulas[0]
    return {"$and": clausulas}


# --- Classificação de planilhas (CSV/JSON) -----------------------------------


def _caminho_classificacao_planilhas() -> str:
    return os.path.join(settings.STRUCTURED_DATA_DIR, _ARQUIVO_CLASSIFICACAO_PLANILHAS)


def _ler_classificacoes_planilhas() -> Dict[str, str]:
    caminho = _caminho_classificacao_planilhas()
    if not os.path.isfile(caminho):
        return {}
    try:
        with open(caminho, "r", encoding="utf-8") as f:
            dados = json.load(f)
        if isinstance(dados, dict):
            return {
                str(k): str(v).lower()
                for k, v in dados.items()
                if isinstance(v, str) and v.lower() in ORDEM_NIVEL
            }
    except (OSError, ValueError):
        pass
    return {}


def _gravar_classificacoes_planilhas(mapa: Dict[str, str]) -> None:
    os.makedirs(settings.STRUCTURED_DATA_DIR, exist_ok=True)
    caminho = _caminho_classificacao_planilhas()
    with open(caminho, "w", encoding="utf-8") as f:
        json.dump(mapa, f, ensure_ascii=False, indent=2, sort_keys=True)


def nivel_da_planilha(filename: str) -> str:
    seguro = nome_de_arquivo_seguro(filename)
    mapa = _ler_classificacoes_planilhas()
    return mapa.get(filename) or mapa.get(seguro) or nivel_padrao()


def definir_nivel_planilha(filename: str, nivel: str) -> str:
    validado = validar_nivel(nivel)
    if validado is None:
        raise ValueError("nivel_acesso obrigatório.")
    seguro = nome_de_arquivo_seguro(filename)
    mapa = _ler_classificacoes_planilhas()
    mapa[seguro] = validado
    _gravar_classificacoes_planilhas(mapa)
    return validado


def remover_nivel_planilha(filename: str) -> None:
    seguro = nome_de_arquivo_seguro(filename)
    mapa = _ler_classificacoes_planilhas()
    alterou = False
    for chave in (filename, seguro):
        if chave in mapa:
            del mapa[chave]
            alterou = True
    if alterou:
        _gravar_classificacoes_planilhas(mapa)


def planilha_permitida(filename: str, perfil: Optional[str]) -> bool:
    permitidos = niveis_permitidos(perfil)
    if permitidos is None:
        return True
    return nivel_da_planilha(filename) in permitidos


# --- Consulta e reclassificação em tempo real (sem reindexar) ----------------


def nivel_do_arquivo_no_acervo(filename: str, docstore=None) -> Optional[str]:
    """
    Nível de acesso atual de `filename` (busca no docstore em memória ou nas
    planilhas). None se o documento não estiver indexado/carregado.
    """
    from data_processing import vector_ops

    ds = docstore if docstore is not None else vector_ops._store
    docs = ds.documentos_do_arquivo(filename) if hasattr(ds, "documentos_do_arquivo") else []
    if docs:
        return nivel_do_documento(docs[0][1].metadata)

    # Planilha estruturada
    seguro = nome_de_arquivo_seguro(filename)
    caminho_planilha = os.path.join(settings.STRUCTURED_DATA_DIR, seguro)
    if os.path.isfile(caminho_planilha):
        return nivel_da_planilha(seguro)
    return None


def listar_classificacoes(
    nomes: Optional[Collection[str]] = None,
    docstore=None,
) -> Dict[str, str]:
    """Mapa `{nome_arquivo: nivel_acesso}` dos documentos do acervo (ou dos pedidos em `nomes`)."""
    from data_processing import vector_ops

    ds = docstore if docstore is not None else vector_ops._store
    alvos = set(nomes) if nomes is not None else set(ds.arquivos())
    if nomes is None and os.path.isdir(settings.STRUCTURED_DATA_DIR):
        for arq in os.listdir(settings.STRUCTURED_DATA_DIR):
            if arq.endswith((".csv", ".json")) and arq != _ARQUIVO_CLASSIFICACAO_PLANILHAS:
                alvos.add(arq)

    resultado: Dict[str, str] = {}
    for nome in sorted(alvos):
        nivel = nivel_do_arquivo_no_acervo(nome, docstore=ds)
        resultado[nome] = nivel if nivel is not None else nivel_padrao()
    return resultado


def atualizar_classificacao_documento(
    filename: str,
    novo_nivel: str,
    vectorstore=None,
    docstore=None,
) -> Dict[str, Any]:
    """
    Atualiza `nivel_acesso` de um documento JÁ indexado (ou planilha) sem
    precisar reindexar embeddings:
    1. atualiza todos os pais no `parent_store` (e índice em memória);
    2. atualiza todos os metadados dos filhos no ChromaDB (`_collection.update`);
    3. atualiza o registro de planilhas se o arquivo for CSV/JSON;
    4. invalida o cache do BM25 e registra o evento no log estruturado.
    """
    from data_processing import vector_ops

    nivel = validar_nivel(novo_nivel)
    if nivel is None:
        raise ValueError("nivel_acesso obrigatório.")

    ds = docstore if docstore is not None else vector_ops._store
    vs = vectorstore if vectorstore is not None else vector_ops.get_vector_store()

    pais_atualizados = 0
    fatias_atualizadas = 0
    nivel_anterior: Optional[str] = None

    # 1. Documentos-pai (PDF/TXT)
    itens = ds.documentos_do_arquivo(filename) if hasattr(ds, "documentos_do_arquivo") else []
    if itens:
        nivel_anterior = nivel_do_documento(itens[0][1].metadata)
        novos_pares = []
        for chave, doc in itens:
            meta = dict(doc.metadata or {})
            meta["nivel_acesso"] = nivel
            doc.metadata = meta
            novos_pares.append((chave, doc))
        ds.mset(novos_pares)
        pais_atualizados = len(novos_pares)

        # 2. Fatias filhas no ChromaDB (atualiza só o metadado, sem re-embedar)
        achados = vs.get(where={"nome_arquivo": filename}, include=["metadatas"])
        ids = achados.get("ids") or []
        metas = achados.get("metadatas") or []
        if ids:
            novas_metas = [{**(m or {}), "nivel_acesso": nivel} for m in metas]
            vs._collection.update(ids=ids, metadatas=novas_metas)
            fatias_atualizadas = len(ids)

        vector_ops.invalidate_bm25_cache()

    # 3. Planilha (CSV/JSON)
    planilha_atualizada = False
    seguro = nome_de_arquivo_seguro(filename)
    caminho_planilha = os.path.join(settings.STRUCTURED_DATA_DIR, seguro)
    if os.path.isfile(caminho_planilha):
        if nivel_anterior is None:
            nivel_anterior = nivel_da_planilha(seguro)
        definir_nivel_planilha(seguro, nivel)
        planilha_atualizada = True

    if pais_atualizados == 0 and not planilha_atualizada:
        raise FileNotFoundError(f"Documento '{filename}' não encontrado no acervo.")

    registrar_evento(
        "RBAC_CLASSIFICATION_CHANGED",
        {
            "filename": filename,
            "nivel_anterior": nivel_anterior,
            "nivel_novo": nivel,
            "pais_atualizados": pais_atualizados,
            "fatias_atualizadas": fatias_atualizadas,
            "planilha_atualizada": planilha_atualizada,
        },
        level="SECURITY",
    )

    return {
        "filename": filename,
        "nivel_anterior": nivel_anterior,
        "nivel_acesso": nivel,
        "pais_atualizados": pais_atualizados,
        "fatias_atualizadas": fatias_atualizadas,
        "planilha_atualizada": planilha_atualizada,
    }
