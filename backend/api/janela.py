"""
Janela de contexto: histórico limitado (CTX-2) e orçamento contado (CTX-1).

Até a Etapa 3 o histórico chegava da tela inteiro — a conversa toda, com a
pergunta atual repetida no fim (§6, `QueryTerminal.tsx`) — e ia sem limite para
o roteador, para a reescrita da pergunta e para a síntese. O contexto
documental era cortado num orçamento fixo (janela − 4.000 de reserva) que não
sabia quanto o histórico ocupava: medido em 10/09, 4 turnos já levavam a
entrada a ~6.800 tokens. Passando do `num_ctx`, o Ollama corta o INÍCIO do
prompt em silêncio — justamente as instruções e o contexto.

Aqui o histórico é preparado uma vez, na entrada da consulta, e é o MESMO para
roteador, reescrita, síntese e dossiê; e o orçamento do contexto documental
passa a ser o que sobra da janela depois de contar o resto do prompt.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from typing import List

from api.models import ChatMessage
from core.config import settings
from data_processing.token_utils import count_tokens, get_encoder

# Tokens que o template de chat acrescenta por mensagem (papel, delimitadores).
# Medido no qwen2.5 com `tools/calibrate_tokenizer.py`: ~29 tokens de envelope
# para sistema + 1 mensagem; 8 por mensagem cobre com folga.
ENVELOPE_POR_MENSAGEM = 8


def _normaliza(texto: str) -> str:
    base = unicodedata.normalize("NFKD", texto or "").encode("ASCII", "ignore").decode("ASCII").lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]+", " ", base)).strip()


_RE_SECAO = re.compile(r"^#{1,6}\s+(.+?)\s*$", re.MULTILINE)


def conclusao_do_parecer(texto: str) -> str:
    """
    Só a conclusão de um parecer anterior (o corpo da seção "Parecer"), sem a
    nota de verificação automática. As outras seções citam arquivo e página de
    um contexto que não está no prompt atual; reenviá-las convida o modelo a
    citar, nesta consulta, um trecho que ele não leu nesta consulta.
    """
    secoes = list(_RE_SECAO.finditer(texto or ""))
    corpo = texto or ""
    for i, m in enumerate(secoes):
        if _normaliza(m.group(1)) == "parecer":
            fim = secoes[i + 1].start() if i + 1 < len(secoes) else len(corpo)
            corpo = corpo[m.end():fim]
            break
    linhas = [ln for ln in corpo.splitlines() if not ln.lstrip().startswith(">")]
    return "\n".join(linhas).strip()


def _cortar_em_tokens(texto: str, limite: int) -> str:
    enc = get_encoder()
    ids = enc.encode(texto, disallowed_special=())
    if len(ids) <= limite:
        return texto
    return enc.decode(ids[:limite]).rstrip() + " […]"


def tokens_da_mensagem(texto: str) -> int:
    return count_tokens(texto) + ENVELOPE_POR_MENSAGEM


@dataclass
class HistoricoPreparado:
    mensagens: List[ChatMessage]
    recebidas: int
    tokens: int
    duplicata_removida: bool = False
    pareceres_resumidos: int = 0
    descartadas: int = 0
    avisos: List[str] = field(default_factory=list)

    def resumo(self) -> dict:
        return {
            "recebidas": self.recebidas,
            "enviadas": len(self.mensagens),
            "descartadas_por_limite": self.descartadas,
            "pareceres_reduzidos_a_conclusao": self.pareceres_resumidos,
            "pergunta_repetida_removida": self.duplicata_removida,
            "tokens": self.tokens,
            "limite_tokens": settings.HISTORY_TOKEN_BUDGET,
            "limite_mensagens": settings.HISTORY_MAX_MESSAGES,
        }


def preparar_historico(history: List[ChatMessage] | None, question: str) -> HistoricoPreparado:
    """
    O histórico que vai ao modelo nesta consulta (CTX-2):

    1. sem a pergunta atual repetida no fim (a tela a mandava duas vezes);
    2. parecer anterior reduzido à conclusão, com teto de tokens;
    3. só as mensagens mais recentes, até `HISTORY_MAX_MESSAGES` e
       `HISTORY_TOKEN_BUDGET`, começando sempre por uma pergunta (uma resposta
       sem a pergunta dela não ajuda a reescrever nada).
    """
    recebidas = list(history or [])
    msgs = [m for m in recebidas if (m.content or "").strip()]

    duplicata = False
    if msgs and msgs[-1].role == "user" and _normaliza(msgs[-1].content) == _normaliza(question):
        msgs = msgs[:-1]
        duplicata = True

    resumidas = 0
    compactas: List[ChatMessage] = []
    for m in msgs:
        if m.role == "ai":
            conclusao = _cortar_em_tokens(conclusao_do_parecer(m.content), settings.HISTORY_AI_MAX_TOKENS)
            if conclusao != m.content.strip():
                resumidas += 1
            compactas.append(ChatMessage(role="ai", content=conclusao or m.content.strip()))
        else:
            compactas.append(ChatMessage(role="user", content=_cortar_em_tokens(m.content.strip(), settings.HISTORY_AI_MAX_TOKENS)))

    escolhidas: List[ChatMessage] = []
    total = 0
    for m in reversed(compactas):
        custo = tokens_da_mensagem(m.content)
        if len(escolhidas) >= settings.HISTORY_MAX_MESSAGES or total + custo > settings.HISTORY_TOKEN_BUDGET:
            break
        escolhidas.insert(0, m)
        total += custo
    while escolhidas and escolhidas[0].role != "user":
        total -= tokens_da_mensagem(escolhidas[0].content)
        escolhidas.pop(0)

    return HistoricoPreparado(
        mensagens=escolhidas, recebidas=len(recebidas), tokens=total,
        duplicata_removida=duplicata, pareceres_resumidos=resumidas,
        descartadas=len(compactas) - len(escolhidas),
    )


def limite_de_entrada() -> int:
    """Tokens (do modelo) que a entrada pode ocupar: a janela menos a resposta e a margem."""
    return settings.OLLAMA_NUM_CTX - settings.OLLAMA_NUM_PREDICT - settings.CONTEXT_SAFETY_MARGIN


def tokens_do_prompt(system_content: str, historico: List[ChatMessage], question: str) -> int:
    """Estimativa em cl100k de tudo o que a síntese envia (sistema + histórico + pergunta)."""
    return (
        tokens_da_mensagem(system_content)
        + sum(tokens_da_mensagem(m.content) for m in historico)
        + tokens_da_mensagem(question)
    )


def orcamento_do_contexto(system_sem_contexto: str, historico: List[ChatMessage], question: str) -> int:
    """
    Tokens (cl100k) disponíveis para o contexto documental (CTX-1).

    entrada × viés do tokenizador <= num_ctx − num_predict − margem, onde a
    entrada é o prompt de sistema SEM os documentos + histórico + pergunta +
    os documentos. O que sobra para os documentos é o orçamento. O viés existe
    porque a conta é feita em cl100k e o qwen tokeniza mais (dígito a dígito).
    """
    fixos = tokens_do_prompt(system_sem_contexto, historico, question)
    return max(0, int(limite_de_entrada() / settings.TOKENIZER_BIAS_FACTOR) - fixos)


def conferir_janela(system_content: str, historico: List[ChatMessage], question: str) -> dict:
    """Conta final do prompt montado, para o dossiê e para o aviso no log."""
    estimado = tokens_do_prompt(system_content, historico, question)
    projetado = int(estimado * settings.TOKENIZER_BIAS_FACTOR)
    cabe = projetado <= limite_de_entrada()
    if not cabe:
        # Só ASCII e Latin-1 no log: o console do Windows (cp1252) não codifica
        # "−" (U+2212) e o print derrubaria a consulta (pego pelo teste).
        print(
            f"[janela] ATENCAO: prompt projetado em {projetado} tokens do modelo, acima do limite de "
            f"entrada {limite_de_entrada()} (num_ctx {settings.OLLAMA_NUM_CTX} - resposta "
            f"{settings.OLLAMA_NUM_PREDICT} - margem {settings.CONTEXT_SAFETY_MARGIN})."
        )
    return {
        "tokens_estimados_cl100k": estimado,
        "tokens_projetados_modelo": projetado,
        "limite_entrada": limite_de_entrada(),
        "num_ctx": settings.OLLAMA_NUM_CTX,
        "num_predict": settings.OLLAMA_NUM_PREDICT,
        "cabe_na_janela": cabe,
    }
