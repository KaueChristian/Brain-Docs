"""
Rotina administrativa de Direito ao Esquecimento / Eliminação LGPD (GOV-4, Fase 5).

Atende ao Art. 18, VI da LGPD (Lei nº 13.709/2018) e ao requisito da Fase 5:
- eliminação em lote por lista de documentos (`filenames`) e/ou por IDs de
  documento/vetores (`doc_ids`) no ChromaDB e no `parent_store`;
- cancelamento seguro de indexações em curso antes de eliminar;
- limpeza em TODOS os repositórios locais: ChromaDB, `parent_store`,
  `coords_store`, cópia em `DATA_DIR` / `STRUCTURED_DATA_DIR`, diário de
  ingestão, tabela de classificação RBAC de planilhas e, quando solicitado
  (`incluir_dossies=True`), os dossiês de reprodutibilidade em `AUDIT_LOG_DIR`
  (JSON somente leitura + índice SQLite) que contenham trechos do documento;
- verificação pós-eliminação (`verificacao_zero_residuo`) confirmando que
  nenhum vetor, pai, coordenada ou arquivo restou;
- emissão de Certificado de Eliminação LGPD com selo SHA-256, gravado no log
  estruturado encadeado (`core/audit_logger.py`) sem reter dados pessoais crus.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import stat
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set

from core.audit_logger import registrar_evento
from core.config import settings
from data_processing import coord_store, ingest_control
from data_processing.document_ops import _localizar_copia, remover_documento
from data_processing.rbac import remover_nivel_planilha
from data_processing import vector_ops
from parsers.models.base_parser import nome_de_arquivo_seguro


def _dossie_referencia_arquivos(dados: Dict[str, Any], alvos: Set[str]) -> bool:
    for doc in dados.get("documentos_consultados") or []:
        fname = (doc or {}).get("filename")
        if fname and (fname in alvos or nome_de_arquivo_seguro(fname) in alvos):
            return True
    for nome in dados.get("escopo") or []:
        if nome and (nome in alvos or nome_de_arquivo_seguro(nome) in alvos):
            return True
    return False


def _purgar_dossies_dos_arquivos(filenames: Sequence[str]) -> List[str]:
    """
    Remove dossiês em `AUDIT_LOG_DIR` (JSON somente leitura + índice SQLite)
    que contenham evidências ou escopo de qualquer arquivo em `filenames`.
    """
    if not filenames:
        return []
    log_dir = Path(settings.AUDIT_LOG_DIR)
    if not log_dir.is_dir():
        return []

    alvos = set(filenames) | {nome_de_arquivo_seguro(n) for n in filenames}
    removidos: List[str] = []

    for arq in sorted(log_dir.glob("*.json")):
        try:
            with open(arq, "r", encoding="utf-8") as f:
                dados = json.load(f)
        except (OSError, ValueError):
            continue
        if not isinstance(dados, dict) or not _dossie_referencia_arquivos(dados, alvos):
            continue
        qid = str(dados.get("query_id") or arq.stem)
        try:
            # Os dossiês são marcados como somente leitura (Etapa 2): no Windows
            # é preciso restaurar permissão de escrita antes de remover.
            os.chmod(arq, stat.S_IWRITE | stat.S_IREAD)
        except OSError:
            pass
        os.remove(arq)
        removidos.append(qid)

    db_path = log_dir / "reproducibility.sqlite3"
    if removidos and db_path.is_file():
        with sqlite3.connect(db_path) as conn:
            for qid in removidos:
                conn.execute("DELETE FROM audit_logs WHERE query_id = ?", (qid,))
            conn.commit()

    return removidos


def _purgar_por_doc_ids(doc_ids: Sequence[str], vs, ds) -> Dict[str, int]:
    """Remove um lote específico de vetores/pais pelo `doc_id` (ou ID direto do vetor)."""
    limpos = sorted({str(d).strip() for d in doc_ids if d and str(d).strip()})
    if not limpos:
        return {"fatias": 0, "pais": 0}

    ids_vetores: Set[str] = set()
    por_pai = vs.get(where={"doc_id": {"$in": limpos}})
    ids_vetores.update(por_pai.get("ids") or [])

    # Caso algum ID passado seja diretamente um ID de vetor filho no Chroma:
    diretos = vs.get(ids=limpos)
    ids_vetores.update(diretos.get("ids") or [])

    if ids_vetores:
        vs.delete(ids=sorted(ids_vetores))

    pais_existentes = [k for k, doc in zip(limpos, ds.mget(limpos)) if doc is not None]
    if pais_existentes:
        ds.mdelete(pais_existentes)

    if ids_vetores or pais_existentes:
        vector_ops.invalidate_bm25_cache()

    return {"fatias": len(ids_vetores), "pais": len(pais_existentes)}


def _verificar_zero_residuo(
    filenames: Sequence[str],
    doc_ids: Sequence[str],
    incluir_dossies: bool,
    vs,
    ds,
) -> bool:
    """Confirma após a eliminação que nenhum rastro permaneceu em nenhum store."""
    for nome in filenames:
        if vs.get(where={"nome_arquivo": nome}).get("ids"):
            return False
        if vector_ops._pais_do_arquivo(ds, nome):
            return False
        if os.path.isdir(coord_store._dir_arquivo(nome)):
            return False
        if _localizar_copia(settings.DATA_DIR, nome) is not None:
            return False
        if _localizar_copia(settings.STRUCTURED_DATA_DIR, nome) is not None:
            return False

    if doc_ids:
        limpos = sorted({str(d).strip() for d in doc_ids if d and str(d).strip()})
        if limpos:
            if vs.get(where={"doc_id": {"$in": limpos}}).get("ids"):
                return False
            if vs.get(ids=limpos).get("ids"):
                return False
            if any(doc is not None for doc in ds.mget(limpos)):
                return False

    if incluir_dossies and filenames:
        log_dir = Path(settings.AUDIT_LOG_DIR)
        if log_dir.is_dir():
            alvos = set(filenames) | {nome_de_arquivo_seguro(n) for n in filenames}
            for arq in log_dir.glob("*.json"):
                try:
                    with open(arq, "r", encoding="utf-8") as f:
                        dados = json.load(f)
                    if isinstance(dados, dict) and _dossie_referencia_arquivos(dados, alvos):
                        return False
                except (OSError, ValueError):
                    continue

    return True


def executar_direito_esquecimento(
    *,
    filenames: Optional[Sequence[str]] = None,
    doc_ids: Optional[Sequence[str]] = None,
    motivo: str = "",
    incluir_dossies: bool = True,
    vectorstore=None,
    docstore=None,
) -> Dict[str, Any]:
    """
    Executa a eliminação LGPD em lote e devolve o Certificado de Eliminação.
    """
    alvos_arquivos = sorted({str(f).strip() for f in (filenames or []) if f and str(f).strip()})
    alvos_ids = sorted({str(d).strip() for d in (doc_ids or []) if d and str(d).strip()})
    if not alvos_arquivos and not alvos_ids:
        raise ValueError("Informe ao menos um documento (`filenames`) ou ID (`doc_ids`) para eliminação.")

    vs = vectorstore if vectorstore is not None else vector_ops.get_vector_store()
    ds = docstore if docstore is not None else vector_ops._store

    total_fatias = 0
    total_pais = 0
    total_arquivos_originais = 0
    total_planilhas = 0
    canceladas: List[str] = []

    for nome in alvos_arquivos:
        if ingest_control.solicitar_cancelamento(nome):
            canceladas.append(nome)
        with ingest_control.exclusivo(nome, settings.INGEST_CANCEL_TIMEOUT):
            rel = remover_documento(nome, vectorstore=vs, docstore=ds)
            ingest_control.limpar_diario(nome)
            remover_nivel_planilha(nome)
            total_fatias += int(rel.get("fatias", 0))
            total_pais += int(rel.get("pais", 0))
            total_arquivos_originais += 1 if rel.get("arquivo_original") else 0
            total_planilhas += 1 if rel.get("planilha") else 0

    if alvos_ids:
        rel_ids = _purgar_por_doc_ids(alvos_ids, vs, ds)
        total_fatias += rel_ids["fatias"]
        total_pais += rel_ids["pais"]

    dossies_removidos = _purgar_dossies_dos_arquivos(alvos_arquivos) if incluir_dossies else []

    zero_residuo = _verificar_zero_residuo(alvos_arquivos, alvos_ids, incluir_dossies, vs, ds)

    certificado_sem_hash = {
        "certificado_id": str(uuid.uuid4()),
        "timestamp_iso": datetime.now(timezone.utc).isoformat(),
        "motivo": (motivo or "").strip() or "Solicitação de eliminação LGPD (Art. 18, VI)",
        "documentos_alvo": alvos_arquivos,
        "doc_ids_alvo": alvos_ids,
        "incluir_dossies": bool(incluir_dossies),
        "indexacoes_canceladas": canceladas,
        "eliminados": {
            "fatias": total_fatias,
            "pais": total_pais,
            "arquivos_originais": total_arquivos_originais,
            "planilhas": total_planilhas,
            "dossies": len(dossies_removidos),
        },
        "dossies_eliminados": dossies_removidos,
        "verificacao_zero_residuo": zero_residuo,
    }
    canonico = json.dumps(certificado_sem_hash, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    certificado = {
        **certificado_sem_hash,
        "certificado_sha256": hashlib.sha256(canonico.encode("utf-8")).hexdigest(),
    }

    registrar_evento("RIGHT_TO_ERASURE", certificado, level="SECURITY")
    return certificado
