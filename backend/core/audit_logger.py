"""
Log estruturado de governança e auditoria com cadeia SHA-256 (GOV-4, Fase 5).

Complementa os dossiês probatórios de consulta (`data_processing/reproducibility.py`,
Etapa 2) registrando, em formato JSON Lines (`events.jsonl`) via módulo `logging`
nativo do Python, todo evento do ciclo de vida do sistema:

- ingestão concluída / cancelada / falha (com contagem LGPD mascarada e classificação RBAC);
- consulta executada (vinculada ao `query_id`, perfil RBAC e documentos bloqueados);
- acesso negado por RBAC (consulta ou tentativa de abrir PDF restrito);
- alteração de classificação RBAC de um documento;
- remoção de documento e rotina administrativa de Direito ao Esquecimento (LGPD);
- reconciliação de órfãos entre ChromaDB, docstore e coordenadas (REC-7).

Integridade: cada linha carrega `seq`, `prev_hash` (SHA-256 da linha anterior,
ou 64 zeros na origem) e `entry_hash` (SHA-256 canônico do registro). Editar,
remover ou reordenar qualquer linha quebra `verificar_cadeia_logs()`.

Regra de privacidade: o log registra apenas metadados operacionais (nomes de
arquivo, contagens, tipos de entidade mascarada, hashes e IDs) — nunca texto
de documentos nem dados pessoais crus.
"""

from __future__ import annotations

import hashlib
import json
import logging
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from core.config import settings

GENESIS_HASH = "0" * 64
ARQUIVO_EVENTOS = "events.jsonl"

_lock = threading.Lock()
_logger = logging.getLogger("brain_docs.governance")
_logger.setLevel(logging.INFO)
_logger.propagate = False


def _caminho_eventos() -> Path:
    pasta = Path(settings.GOVERNANCE_LOG_DIR)
    pasta.mkdir(parents=True, exist_ok=True)
    return pasta / ARQUIVO_EVENTOS


def _calcular_hash_entrada(registro_sem_hash: Dict[str, Any]) -> str:
    canonico = json.dumps(
        registro_sem_hash,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonico.encode("utf-8")).hexdigest()


def _ultimo_elo(caminho: Path) -> tuple[int, str]:
    """Lê o último `seq` e `entry_hash` gravados em `caminho`."""
    if not caminho.exists() or caminho.stat().st_size == 0:
        return 0, GENESIS_HASH
    ultima_linha = ""
    with open(caminho, "r", encoding="utf-8") as f:
        for linha in f:
            s = linha.strip()
            if s:
                ultima_linha = s
    if not ultima_linha:
        return 0, GENESIS_HASH
    dados = json.loads(ultima_linha)
    return int(dados.get("seq", 0)), str(dados.get("entry_hash", GENESIS_HASH))


def _garantir_handler(caminho: Path) -> None:
    """Mantém o FileHandler do `logging` apontado para o arquivo atual (suporta troca em testes)."""
    alvo = str(caminho.resolve())
    for h in list(_logger.handlers):
        if isinstance(h, logging.FileHandler) and str(Path(h.baseFilename).resolve()) == alvo:
            return
        _logger.removeHandler(h)
        try:
            h.close()
        except Exception:
            pass
    handler = logging.FileHandler(alvo, mode="a", encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(message)s"))
    _logger.addHandler(handler)


def _fechar_handlers() -> None:
    for h in list(_logger.handlers):
        _logger.removeHandler(h)
        try:
            h.close()
        except Exception:
            pass


def registrar_evento(
    event_type: str,
    payload: Optional[Dict[str, Any]] = None,
    level: str = "INFO",
) -> Optional[Dict[str, Any]]:
    """
    Grava um evento estruturado encadeado no log de governança.

    Falha de disco não derruba a requisição chamadora (mesma política de
    `_registrar_dossie` em §7): registra aviso no stderr e devolve None.
    """
    nivel = (level or "INFO").upper()
    if nivel not in ("INFO", "WARNING", "SECURITY", "ERROR"):
        nivel = "INFO"

    try:
        with _lock:
            caminho = _caminho_eventos()
            seq_ant, prev_hash = _ultimo_elo(caminho)
            base = {
                "seq": seq_ant + 1,
                "timestamp_iso": datetime.now(timezone.utc).isoformat(),
                "event_type": event_type,
                "level": nivel,
                "payload": payload if payload is not None else {},
                "prev_hash": prev_hash,
            }
            entry_hash = _calcular_hash_entrada(base)
            registro = {**base, "entry_hash": entry_hash}

            _garantir_handler(caminho)
            linha = json.dumps(registro, ensure_ascii=False, separators=(",", ":"))
            _logger.info(linha)
            for h in _logger.handlers:
                h.flush()
            return registro
    except Exception as e:
        print(f"[audit_logger] FALHA ao gravar evento '{event_type}': {e}")
        return None


def listar_eventos(
    limit: int = 100,
    event_type: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Devolve os eventos mais recentes primeiro (filtrável por `event_type`)."""
    with _lock:
        caminho = _caminho_eventos()
        if not caminho.exists():
            return []
        eventos: List[Dict[str, Any]] = []
        with open(caminho, "r", encoding="utf-8") as f:
            for linha in f:
                s = linha.strip()
                if not s:
                    continue
                try:
                    ev = json.loads(s)
                except ValueError:
                    continue
                if event_type and ev.get("event_type") != event_type:
                    continue
                eventos.append(ev)
        eventos.reverse()
        return eventos[: max(1, limit)]


def verificar_cadeia_logs() -> Dict[str, Any]:
    """
    Percorre o arquivo de log do início ao fim conferindo sequência, `prev_hash`
    e `entry_hash` de cada entrada. Detecta edição, exclusão ou reordenação.
    """
    with _lock:
        caminho = _caminho_eventos()
        if not caminho.exists() or caminho.stat().st_size == 0:
            return {
                "integro": True,
                "total": 0,
                "ultimo_hash": GENESIS_HASH,
                "erro": None,
                "sequencia_falha": None,
            }

        prev_esperado = GENESIS_HASH
        seq_esperado = 1
        total = 0

        with open(caminho, "r", encoding="utf-8") as f:
            for num_linha, linha in enumerate(f, start=1):
                s = linha.strip()
                if not s:
                    continue
                try:
                    ev = json.loads(s)
                except ValueError as e:
                    return {
                        "integro": False,
                        "total": total,
                        "ultimo_hash": prev_esperado,
                        "erro": f"Linha {num_linha} não é JSON válido: {e}",
                        "sequencia_falha": seq_esperado,
                    }

                if ev.get("seq") != seq_esperado:
                    return {
                        "integro": False,
                        "total": total,
                        "ultimo_hash": prev_esperado,
                        "erro": f"Sequência quebrada na linha {num_linha}: esperado {seq_esperado}, encontrado {ev.get('seq')}.",
                        "sequencia_falha": seq_esperado,
                    }

                if ev.get("prev_hash") != prev_esperado:
                    return {
                        "integro": False,
                        "total": total,
                        "ultimo_hash": prev_esperado,
                        "erro": f"Encadeamento quebrado na sequência {seq_esperado}: prev_hash não confere.",
                        "sequencia_falha": seq_esperado,
                    }

                hash_gravado = ev.get("entry_hash")
                sem_hash = {k: v for k, v in ev.items() if k != "entry_hash"}
                hash_calculado = _calcular_hash_entrada(sem_hash)
                if hash_gravado != hash_calculado:
                    return {
                        "integro": False,
                        "total": total,
                        "ultimo_hash": prev_esperado,
                        "erro": f"Conteúdo adulterado na sequência {seq_esperado}: entry_hash não confere.",
                        "sequencia_falha": seq_esperado,
                    }

                prev_esperado = hash_calculado
                seq_esperado += 1
                total += 1

        return {
            "integro": True,
            "total": total,
            "ultimo_hash": prev_esperado,
            "erro": None,
            "sequencia_falha": None,
        }
