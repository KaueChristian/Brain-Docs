"""
Módulo de Reprodutibilidade e Log de Auditoria — Diferencial #3.

Implementa o rastreamento determinístico completo de cada consulta realizada no
Brain-Docs, gravando:
1. Entrada original e contexto de conversa;
2. Rota de execução e parâmetros exatos do modelo (temperatura, teto, janelas);
3. Trechos documentais consultados com hash SHA-256 de integridade;
4. O prompt de sistema EXATO entregue ao modelo (contexto incluído);
5. Resposta gerada e métricas de tempo por etapa;
6. Capacidade de reexecução comparativa para prova de determinismo (mesmo contexto)
   ou detecção de mudança de acervo (acervo atual).

Garantias e limites do "selo" (`dossie_sha256`):
- o dossiê é gravado uma única vez (criação exclusiva, arquivo somente leitura);
  tentar gravar o mesmo `query_id` de novo é recusado;
- o selo cobre TODOS os campos do dossiê e é conferido em toda leitura que
  alimenta laudo, API ou reexecução;
- o selo detecta edição acidental ou ingênua. Quem editar o JSON E recalcular o
  hash não é detectado — não há chave secreta nem encadeamento entre registros.
"""

from __future__ import annotations

import difflib
import hashlib
import json
import os
import re
import sqlite3
import stat
import time
import uuid
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional, Union

from pydantic import BaseModel, Field

from ai_engine.llm_client import isolar_sintese
from core.config import settings
from data_processing.token_utils import count_tokens
from data_processing.vigencia import ContextoVigencia, data_de_referencia
from data_processing.ceticismo import NormasDoAcervo
from data_processing.vigencia_acervo import aplicar_versao_vigente


class DossieAdulterado(Exception):
    """O conteúdo do dossiê não confere com o selo SHA-256 gravado."""


class DossieJaExiste(Exception):
    """Já existe um dossiê com este `query_id`; dossiês não são sobrescritos."""


class ReexecucaoImpossivel(Exception):
    """A consulta registrada não permite a reexecução pedida."""


class DocumentoConsultado(BaseModel):
    """Registro de um trecho que entrou no contexto entregue ao modelo."""
    filename: str
    page: Optional[Union[int, str]] = None
    pagina_inicial: Optional[int] = None
    pagina_final: Optional[int] = None
    content_sha256: str
    content_preview: str
    content: str


class EtapaExecucao(BaseModel):
    """Métrica de tempo e detalhe de cada estágio da consulta."""
    etapa: str
    duracao_ms: int
    detalhes: Optional[Dict[str, Any]] = None


class ParametrosExecucao(BaseModel):
    """Configurações técnicas congeladas no momento da consulta."""
    llm_model: str
    embedding_model: str
    temperature: float = 0.0
    num_ctx: int
    num_predict: int
    system_prompt_sha256: str
    # Digest do modelo no Ollama (prova de "mesmo modelo", não só mesmo nome).
    # None quando o Ollama não respondeu a tempo — registrar a ausência é
    # melhor que inventar um valor.
    llm_digest: Optional[str] = None
    # Etapa 3 (PRM-3): o JSON Schema a que a saída do modelo foi restrita.
    # None = saída em markdown livre (dossiês anteriores à Etapa 3). A
    # reexecução usa ESTE esquema, não o do código atual.
    formato_saida: Optional[Dict[str, Any]] = None


class DossieConsulta(BaseModel):
    """
    Dossiê probatório completo de uma consulta.
    Garante a rastreabilidade exigida para auditoria independente.
    """
    query_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    timestamp_iso: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    pergunta_original: str
    historico: List[Dict[str, str]] = Field(default_factory=list)
    pergunta_condensada: Optional[str] = None
    destination: Literal["SEMANTIC", "TABULAR", "HYBRID"]
    reasoning_roteamento: str
    parametros: ParametrosExecucao
    documentos_consultados: List[DocumentoConsultado] = Field(default_factory=list)
    # Prompt de sistema exato (já com o contexto e o resultado do Pandas).
    # Vazio quando a consulta não chamou o modelo de síntese (TABULAR, abstenção).
    system_prompt: str = ""
    resposta: str
    foi_cortada: bool = False
    etapas: List[EtapaExecucao] = Field(default_factory=list)
    tempo_total_ms: int = 0
    tokens_prompt_estimados: int = 0
    tokens_resposta_estimados: int = 0
    dossie_sha256: Optional[str] = None
    # Etapa 3 (PRM-3): o que o modelo devolveu de fato (JSON) e o parecer
    # depois da conferência das citações. `resposta` continua sendo o markdown
    # que a tela mostrou. None nos dossiês anteriores à Etapa 3.
    resposta_bruta: Optional[str] = None
    parecer_estruturado: Optional[Dict[str, Any]] = None
    # REC-9: os documentos da auditoria — o acervo que a busca PODIA consultar
    # (lista vazia = auditoria sem documentos). A reexecução usa este mesmo
    # recorte. None nos dossiês anteriores ao REC-9, cuja busca era no índice inteiro.
    escopo: Optional[List[str]] = None
    # GOV-4 (Etapa 7): perfil RBAC ativo na consulta. None = sem restrição extra
    # (dossiês anteriores à Etapa 7 ou cliente que não informou perfil).
    perfil_acesso: Optional[str] = None


# Campos criados depois do selo completo (13/10). Ausentes (None), ficam FORA do
# selo: senão todo dossiê gravado antes deles deixaria de conferir só porque o
# modelo ganhou um campo novo. Presentes, entram — apagar um deles de um dossiê
# novo muda o conteúdo selado e é detectado.
_CAMPOS_POSTERIORES = ("resposta_bruta", "parecer_estruturado", "escopo", "perfil_acesso")
_PARAMETROS_POSTERIORES = ("formato_saida",)


class RelatorioDeterminismo(BaseModel):
    """Resultado da reexecução de uma consulta comparada ao dossiê original."""
    query_id: str
    modo: Literal["mesmo_contexto", "acervo_atual"]
    timestamp_reexecucao: str
    integridade_dossie_ok: bool
    respostas_identicas: bool
    # Similaridade LEXICAL (difflib), não semântica.
    taxa_similaridade: float
    status_determinismo: Literal[
        "determinismo_estrito", "determinismo_aproximado", "divergencia_relevante"
    ]
    resposta_original: str
    resposta_reexecutada: str
    fontes_originais: List[str]
    fontes_reexecutadas: List[str]
    # None = não se aplica (mesmo_contexto reaproveita os trechos do dossiê, então
    # comparar fontes seria tautológico; TABULAR não usa trechos).
    fontes_alteradas: Optional[bool] = None
    prompt_sha256_original: str = ""
    prompt_sha256_reexecutado: Optional[str] = None
    prompt_identico: Optional[bool] = None
    # Etapa 3: a reexecução usou o mesmo formato de saída da consulta original?
    # `False` em `acervo_atual` sobre dossiê anterior à Etapa 3 (markdown livre
    # contra JSON conferido): aí a diferença é do SISTEMA, não do acervo.
    formato_identico: Optional[bool] = None
    tempo_reexecucao_ms: int


_UUID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"
)


def _calcular_sha256(texto: str) -> str:
    """Calcula o hash SHA-256 de uma string UTF-8."""
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def calcular_selo(dossie: DossieConsulta) -> str:
    """SHA-256 de todos os campos do dossiê, exceto o próprio selo (e os posteriores ausentes)."""
    corpo = dossie.model_dump(exclude={"dossie_sha256"})
    for campo in _CAMPOS_POSTERIORES:
        if corpo.get(campo) is None:
            corpo.pop(campo, None)
    for campo in _PARAMETROS_POSTERIORES:
        if corpo["parametros"].get(campo) is None:
            corpo["parametros"].pop(campo, None)
    return _calcular_sha256(
        json.dumps(corpo, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    )


def verificar_integridade(dossie: DossieConsulta) -> bool:
    """
    True se o selo confere com o conteúdo E se o hash de cada trecho confere
    com o texto do trecho. Dossiê sem selo (ou de formato anterior ao selo
    completo) não é verificável e devolve False.
    """
    if not dossie.dossie_sha256:
        return False
    for doc in dossie.documentos_consultados:
        if _calcular_sha256(doc.content) != doc.content_sha256:
            return False
    return calcular_selo(dossie) == dossie.dossie_sha256


def _get_log_dir() -> Path:
    """Retorna o diretório configurado de audit logs, criando-o se necessário."""
    caminho = Path(settings.AUDIT_LOG_DIR)
    caminho.mkdir(parents=True, exist_ok=True)
    return caminho


def _caminho_dossie(query_id: str) -> Optional[Path]:
    """
    Caminho do JSON de um dossiê, ou None se o ID não tem formato de UUID.

    O ID vem da URL; sem esta checagem `..\\x` (barra invertida no Windows)
    escapava do diretório de logs e lia um JSON qualquer de fora dele.
    """
    if not isinstance(query_id, str) or not _UUID_RE.match(query_id):
        return None
    return _get_log_dir() / f"{query_id}.json"


def _get_db_path() -> Path:
    """Retorna o caminho do banco SQLite de índice dos logs."""
    return _get_log_dir() / "reproducibility.sqlite3"


def _inicializar_db():
    """Garante que a tabela de índice SQLite existe."""
    db_path = _get_db_path()
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS audit_logs (
                query_id TEXT PRIMARY KEY,
                timestamp_iso TEXT NOT NULL,
                pergunta TEXT NOT NULL,
                destination TEXT NOT NULL,
                llm_model TEXT NOT NULL,
                total_documentos INTEGER NOT NULL,
                tempo_total_ms INTEGER NOT NULL,
                dossie_sha256 TEXT NOT NULL,
                arquivo_json TEXT NOT NULL
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_audit_timestamp ON audit_logs(timestamp_iso DESC)"
        )
        conn.commit()


def construir_documento_consultado(doc, src) -> DocumentoConsultado:
    """
    Constrói a entrada de evidência documental capturada, calculando o hash
    SHA-256 de integridade e extraindo intervalo de páginas.
    """
    conteudo = src.content or ""
    sha = _calcular_sha256(conteudo)
    preview = conteudo[:200].replace("\n", " ") + ("..." if len(conteudo) > 200 else "")

    inicio = doc.metadata.get("pagina_inicial") if hasattr(doc, "metadata") else None
    fim = doc.metadata.get("pagina_final") if hasattr(doc, "metadata") else None
    if inicio is not None:
        try:
            inicio = int(inicio)
        except (ValueError, TypeError):
            inicio = None
    if fim is not None:
        try:
            fim = int(fim)
        except (ValueError, TypeError):
            fim = None

    return DocumentoConsultado(
        filename=src.filename,
        page=src.page,
        pagina_inicial=inicio,
        pagina_final=fim,
        content_sha256=sha,
        content_preview=preview,
        content=conteudo,
    )


def salvar_dossie(dossie: DossieConsulta) -> str:
    """
    Persiste o dossiê em JSON (criação exclusiva, depois somente leitura) e o
    indexa no SQLite local. Levanta `DossieJaExiste` se o ID já foi gravado.
    """
    log_dir = _get_log_dir()
    _inicializar_db()

    if not dossie.tokens_prompt_estimados:
        texto_acumulado = dossie.pergunta_original + " " + " ".join(
            d.content for d in dossie.documentos_consultados
        )
        dossie.tokens_prompt_estimados = count_tokens(texto_acumulado)

    if not dossie.tokens_resposta_estimados and dossie.resposta:
        dossie.tokens_resposta_estimados = count_tokens(dossie.resposta)

    # O selo é calculado por último: tudo o que entra no arquivo já está definido.
    dossie.dossie_sha256 = calcular_selo(dossie)

    arquivo_json = _caminho_dossie(dossie.query_id)
    if arquivo_json is None:
        raise ValueError(f"query_id inválido (esperado UUID): {dossie.query_id!r}")

    try:
        with open(arquivo_json, "x", encoding="utf-8") as f:
            json.dump(dossie.model_dump(), f, ensure_ascii=False, indent=2)
    except FileExistsError:
        raise DossieJaExiste(f"Dossiê '{dossie.query_id}' já existe e não pode ser sobrescrito.")
    try:
        os.chmod(arquivo_json, stat.S_IREAD)
    except OSError as e:
        print(f"[reproducibility] Aviso: não consegui marcar {arquivo_json.name} como somente leitura: {e}")

    try:
        with sqlite3.connect(_get_db_path()) as conn:
            conn.execute(
                """
                INSERT INTO audit_logs (
                    query_id, timestamp_iso, pergunta, destination, llm_model,
                    total_documentos, tempo_total_ms, dossie_sha256, arquivo_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    dossie.query_id,
                    dossie.timestamp_iso,
                    dossie.pergunta_original,
                    dossie.destination,
                    dossie.parametros.llm_model,
                    len(dossie.documentos_consultados),
                    dossie.tempo_total_ms,
                    dossie.dossie_sha256,
                    str(arquivo_json),
                ),
            )
            conn.commit()
    except Exception as e:
        # O JSON é a fonte de verdade; o SQLite é só índice de listagem.
        print(f"[reproducibility] Aviso: Falha ao registrar no SQLite: {e}")

    return dossie.query_id


def obter_dossie(query_id: str) -> Optional[DossieConsulta]:
    """Recupera um dossiê persistido pelo seu ID (None se não existe ou o ID é inválido)."""
    arquivo_json = _caminho_dossie(query_id)
    if arquivo_json is None or not arquivo_json.exists():
        return None
    try:
        with open(arquivo_json, "r", encoding="utf-8") as f:
            return DossieConsulta(**json.load(f))
    except Exception as e:
        print(f"[reproducibility] Erro ao ler dossiê {query_id}: {e}")
        return None


def listar_dossies(limite: int = 50, offset: int = 0) -> List[Dict[str, Any]]:
    """Lista resumida de dossiês gravados, ordenados cronologicamente (mais recente primeiro)."""
    _inicializar_db()
    with sqlite3.connect(_get_db_path()) as conn:
        conn.row_factory = sqlite3.Row
        cursor = conn.execute(
            """
            SELECT query_id, timestamp_iso, pergunta, destination, llm_model,
                   total_documentos, tempo_total_ms, dossie_sha256
            FROM audit_logs
            ORDER BY timestamp_iso DESC
            LIMIT ? OFFSET ?
            """,
            (limite, offset),
        )
        return [dict(row) for row in cursor.fetchall()]


def contar_dossies() -> int:
    """Total de dossiês indexados (independe da página pedida em `listar_dossies`)."""
    _inicializar_db()
    with sqlite3.connect(_get_db_path()) as conn:
        return conn.execute("SELECT COUNT(*) FROM audit_logs").fetchone()[0]


def exportar_dossie_markdown(query_id: str) -> Optional[str]:
    """Gera um laudo probatório em Markdown pronto para auditoria externa."""
    dossie = obter_dossie(query_id)
    if not dossie:
        return None

    integro = verificar_integridade(dossie)
    situacao = (
        "ÍNTEGRO — o conteúdo confere com o selo"
        if integro
        else "NÃO VERIFICÁVEL — o conteúdo NÃO confere com o selo (adulterado ou de formato anterior ao selo completo)"
    )

    fontes_md = []
    for i, doc in enumerate(dossie.documentos_consultados, 1):
        pag = (
            f"Páginas {doc.pagina_inicial}-{doc.pagina_final}"
            if doc.pagina_inicial and doc.pagina_final and doc.pagina_final > doc.pagina_inicial
            else f"Página {doc.page}"
        )
        fontes_md.append(
            f"### Evidência {i}: `{doc.filename}` ({pag})\n"
            f"- **SHA-256 do trecho:** `{doc.content_sha256}`\n"
            f"- **Prévia do conteúdo:**\n> {doc.content_preview}\n"
        )

    fontes_bloco = "\n".join(fontes_md) if fontes_md else "_Nenhum documento consultado (rota tabular pura ou abstenção inicial)._"

    etapas_md = "\n".join(
        f"- `{e.etapa}`: {e.duracao_ms} ms" for e in dossie.etapas
    ) or "_Não registradas._"

    return f"""# Dossiê de Reprodutibilidade de Auditoria (Brain-Docs)

**ID da Consulta:** `{dossie.query_id}`
**Data/Hora (UTC):** `{dossie.timestamp_iso}`
**Selo de Integridade (SHA-256 do Dossiê):** `{dossie.dossie_sha256}`
**Verificação do selo:** {situacao}

---

## 1. Parâmetros e Ambiente de Execução
- **Modelo LLM:** `{dossie.parametros.llm_model}` (digest: `{dossie.parametros.llm_digest or "não registrado"}`)
- **Modelo de Embeddings:** `{dossie.parametros.embedding_model}`
- **Temperatura:** `{dossie.parametros.temperature}`
- **Janela de Contexto (`num_ctx`):** `{dossie.parametros.num_ctx}` tokens
- **Teto de Resposta (`num_predict`):** `{dossie.parametros.num_predict}` tokens
- **Hash do Prompt de Sistema:** `{dossie.parametros.system_prompt_sha256 or "n/a (o modelo de síntese não foi chamado)"}`

---

## 2. Consulta e Roteamento
- **Pergunta Original:** {dossie.pergunta_original}
- **Pergunta Reformulada:** {dossie.pergunta_condensada or "_Nenhuma (idêntica à original)_"}
- **Rota Selecionada:** `{dossie.destination}`
- **Justificativa do Roteador:** {dossie.reasoning_roteamento}

---

## 3. Evidências Documentais Capturadas
{fontes_bloco}

---

## 4. Parecer Emitido pelo Modelo
{dossie.resposta}

---

## 5. Métricas de Execução
- **Tempo Total:** {dossie.tempo_total_ms} ms
- **Tokens Estimados no Prompt:** {dossie.tokens_prompt_estimados}
- **Tokens Estimados na Resposta:** {dossie.tokens_resposta_estimados}
- **Geração Cortada por Teto (`num_predict`):** {"Sim" if dossie.foi_cortada else "Não"}
- **Tempos por Etapa:**
{etapas_md}
"""


def _comparar_textos(texto1: str, texto2: str) -> float:
    """Taxa de similaridade LEXICAL entre dois textos (0.0 a 1.0)."""
    return difflib.SequenceMatcher(None, texto1.strip(), texto2.strip()).ratio()


def _nome_fonte(filename: str, page) -> str:
    return f"{filename} (p. {page})"


_MARCA_CALCULO = "CONTEXTO — RESULTADO DO PROCESSAMENTO PANDAS (PLANILHA):\n"


def _resultado_calculo_do_prompt(system_prompt: str) -> str:
    """O resultado do Pandas como entrou no prompt HYBRID (o dossiê guarda o prompt inteiro)."""
    i = (system_prompt or "").rfind(_MARCA_CALCULO)
    return system_prompt[i + len(_MARCA_CALCULO):] if i >= 0 else ""


def _dia_da_consulta(dossie: DossieConsulta) -> date:
    """O dia (no fuso local, o mesmo de `date.today()` na consulta) em que o dossiê foi gravado."""
    try:
        return datetime.fromisoformat(dossie.timestamp_iso).astimezone().date()
    except ValueError:
        return date.today()


def _contexto_do_dossie(dossie: DossieConsulta):
    """Os trechos que a consulta original entregou ao modelo, para conferir as citações refeitas."""
    from ai_engine.parecer import TrechoContexto
    from ai_engine.prompts import ARQUIVO_CALCULO

    contexto = [
        TrechoContexto(arquivo=d.filename, conteudo=d.content,
                       pagina_inicial=d.pagina_inicial, pagina_final=d.pagina_final)
        for d in dossie.documentos_consultados
    ]
    if dossie.destination == "HYBRID":
        calculo = _resultado_calculo_do_prompt(dossie.system_prompt)
        if calculo:
            contexto.append(TrechoContexto(arquivo=ARQUIVO_CALCULO, conteudo=calculo))
    return contexto


def reexecutar_consulta(
    query_id: str,
    modo: Literal["mesmo_contexto", "acervo_atual"] = "mesmo_contexto",
    llm=None,
) -> RelatorioDeterminismo:
    """
    Reexecuta uma consulta registrada e afere determinismo e divergências.

    - `mesmo_contexto`: reenvia ao modelo o prompt de sistema EXATO gravado no
      dossiê (mesmo contexto, mesmo resultado do Pandas no HYBRID), no MESMO
      formato de saída (o esquema gravado; markdown livre nos dossiês
      anteriores à Etapa 3). Atesta o determinismo do modelo. Consulta que não
      chamou o modelo de síntese (TABULAR, abstenção por falta de documentos)
      não tem o que reenviar: levanta `ReexecucaoImpossivel`.
    - `acervo_atual`: refaz a busca no acervo de hoje com o pipeline de HOJE
      (limiar de relevância, orçamento contado, saída estruturada);
      `prompt_identico`/`fontes_alteradas` dizem se o acervo mudou a base da
      resposta e `formato_identico` diz se o próprio sistema mudou.
    - TABULAR: o "contexto" são as planilhas carregadas; os dois modos reexecutam
      o agente Pandas e comparam a resposta.

    Levanta `ValueError` (dossiê inexistente) e `DossieAdulterado` (selo não confere).
    """
    # Importações tardias: `api.routes` importa este módulo, e estes auxiliares
    # de montagem da conversa só existem lá.
    from api.models import ChatMessage
    from api.routes import (
        _aviso_corte,
        _foi_cortada,
        _mensagens,
        montar_prompt_sintese,
        parecer_de_abstencao,
        parecer_de_auditoria_vazia,
    )
    from ai_engine.llm_client import get_llm
    from ai_engine.parecer import SCHEMA_PARECER, sintetizar
    from data_processing.pandas_calc import run_tabular_query

    dossie = obter_dossie(query_id)
    if not dossie:
        raise ValueError(f"Dossiê com ID '{query_id}' não encontrado.")
    if not verificar_integridade(dossie):
        raise DossieAdulterado(
            f"O dossiê '{query_id}' não confere com o selo SHA-256 gravado; "
            "a reexecução foi recusada para não comparar contra um registro adulterado."
        )

    historico_objs = [
        ChatMessage(role="ai" if h.get("role") == "ai" else "user", content=h.get("content", ""))
        for h in dossie.historico
    ]
    fontes_originais = [
        _nome_fonte(d.filename, d.page) for d in dossie.documentos_consultados
    ]
    prompt_orig = dossie.parametros.system_prompt_sha256
    formato_orig = dossie.parametros.formato_saida
    refs_orig = list((dossie.parecer_estruturado or {}).get("referencias_nao_evidenciadas") or [])
    # REC-9: o mesmo recorte da consulta original (None = índice inteiro, dossiê anterior).
    escopo = None if dossie.escopo is None else set(dossie.escopo)
    perfil = dossie.perfil_acesso

    def _modelo():
        nonlocal llm
        if llm is None:
            llm = get_llm(temperature=dossie.parametros.temperature)
        return llm

    def _texto(res) -> str:
        conteudo = res.content if hasattr(res, "content") else str(res)
        return conteudo if isinstance(conteudo, str) else str(conteudo)

    def _invocar_livre(system_prompt: str) -> str:
        """Dossiê anterior à Etapa 3: o modelo respondia em markdown livre."""
        # O que estiver no cache de prompt do Ollama muda a redação mesmo com
        # temperatura 0 e prompt idêntico (13/10: o mesmo prompt logo depois dele
        # mesmo; 04/11: os 3 tokens do template reaproveitados da chamada
        # anterior). A consulta original também isola a síntese (ver
        # `routes.py`), então as duas são calculadas do mesmo estado: do zero.
        isolar_sintese()
        res = _modelo().invoke(_mensagens(system_prompt, dossie.pergunta_original, historico_objs))
        return _texto(res).strip() + (_aviso_corte() if _foi_cortada(res) else "")

    def _invocar_estruturado(system_prompt: str, contexto, refs, formato, vigencia=None, normas=None, analise=None) -> str:
        isolar_sintese()  # idem
        res = sintetizar(
            _modelo(), _mensagens(system_prompt, dossie.pergunta_original, historico_objs),
            contexto, refs, _aviso_corte(), formato=formato, pergunta=dossie.pergunta_original,
            vigencia=vigencia, normas=normas, analise=analise,
        )
        return res.markdown

    # Diferenciais #1, #4 e #5: a análise do acervo que a consulta fez (varredura,
    # exigências, reconciliação, comparação), com o resultado gravado.
    analise_gravada = (dossie.parecer_estruturado or {}).get("analise")

    inicio_t = time.perf_counter()
    fontes_reexecutadas: List[str] = []
    fontes_alteradas: Optional[bool] = None
    prompt_novo: Optional[str] = None
    prompt_identico: Optional[bool] = None
    formato_identico: Optional[bool] = None

    if dossie.destination == "TABULAR":
        resposta_reexecutada = (
            run_tabular_query(dossie.pergunta_original, historico_objs, escopo, perfil_acesso=perfil)["answer"]
            if perfil is not None
            else run_tabular_query(dossie.pergunta_original, historico_objs, escopo)["answer"]
        )

    elif modo == "mesmo_contexto":
        if not dossie.system_prompt:
            raise ReexecucaoImpossivel(
                "Esta consulta não chamou o modelo de síntese (abstenção por falta de "
                "documentos), então não há prompt gravado para reenviar. "
                "Use o modo 'acervo_atual'."
            )
        fontes_reexecutadas = list(fontes_originais)
        prompt_novo = _calcular_sha256(dossie.system_prompt)
        prompt_identico = prompt_novo == prompt_orig
        formato_identico = True
        if formato_orig:
            from ai_engine.analises import contexto_extra

            resposta_reexecutada = _invocar_estruturado(
                dossie.system_prompt, _contexto_do_dossie(dossie) + contexto_extra(analise_gravada), refs_orig, formato_orig,
                # Diferencial #2: a vigência apurada na consulta original, gravada no parecer.
                vigencia=ContextoVigencia.de_dict((dossie.parecer_estruturado or {}).get("vigencia")),
                # Diferencial #5: o mesmo acervo contra o qual as citações foram conferidas.
                normas=NormasDoAcervo.de_dict((dossie.parecer_estruturado or {}).get("normas_do_acervo")),
                # Diferenciais #1, #4 e #5: a análise confere contra o resultado GRAVADO, não o de hoje.
                analise=analise_gravada,
            )
        else:
            resposta_reexecutada = _invocar_livre(dossie.system_prompt)

    else:  # acervo_atual: o pipeline de hoje sobre o acervo de hoje
        from data_processing.vector_ops import recuperar_documentos

        # Registro do pipeline estruturado = tem parecer estruturado (inclusive a
        # abstenção emitida pelo sistema, que não chamou o modelo e por isso não
        # tem esquema gravado); se o modelo foi chamado, o esquema tem de ser o de hoje.
        formato_identico = dossie.parecer_estruturado is not None and (
            formato_orig is None or formato_orig == SCHEMA_PARECER
        )
        query_busca = dossie.pergunta_condensada or dossie.pergunta_original
        # Diferencial #2: a mesma data de referência da consulta original. Sem ela
        # gravada (dossiê anterior à verificação), "hoje" é o dia da consulta:
        # reexecutar meses depois não pode mudar a vigência que o sistema apuraria.
        vigencia_orig = ContextoVigencia.de_dict((dossie.parecer_estruturado or {}).get("vigencia"))
        ref = vigencia_orig.referencia if vigencia_orig else data_de_referencia(
            dossie.pergunta_original, hoje=_dia_da_consulta(dossie),
        )
        analise = None
        if analise_gravada and not (escopo is not None and not escopo):
            from ai_engine.analises import papeis_escolhidos_de, preparar_analise

            # A mesma análise, refeita sobre o acervo de hoje, com os papéis que o auditor tinha escolhido.
            analise = (
                preparar_analise(dossie.pergunta_original, escopo, papeis_escolhidos_de(analise_gravada), perfil_acesso=perfil)
                if perfil is not None
                else preparar_analise(dossie.pergunta_original, escopo, papeis_escolhidos_de(analise_gravada))
            )
        if analise is not None:
            from api.routes import parecer_da_analise_sem_modelo

            if analise.sem_modelo is not None:
                resposta_reexecutada, _ = parecer_da_analise_sem_modelo(analise)
                fontes_alteradas = bool(fontes_originais)
                prompt_identico = not prompt_orig
                formato_identico = formato_orig is None
            else:
                prompt = montar_prompt_sintese(
                    analise.destination, dossie.pergunta_original, historico_objs, analise.documentos,
                    ref=ref, escopo=escopo, analise=analise,
                )
                fontes_reexecutadas = [_nome_fonte(s.filename, s.page) for s in prompt.sources]
                fontes_alteradas = set(fontes_originais) != set(fontes_reexecutadas)
                prompt_novo = _calcular_sha256(prompt.system_content)
                prompt_identico = prompt_novo == prompt_orig
                formato_identico = formato_orig == (analise.formato or SCHEMA_PARECER)
                resposta_reexecutada = _invocar_estruturado(
                    prompt.system_content, prompt.contexto, prompt.refs, analise.formato or SCHEMA_PARECER,
                    vigencia=prompt.vigencia, normas=prompt.normas, analise=analise.dados,
                )
            rec = None
        elif escopo is not None and not escopo:
            rec = None
        else:
            if perfil is not None:
                buscar_com_perfil = lambda sq, filter_query=None, escopo=None: recuperar_documentos(
                    sq, filter_query=filter_query, escopo=escopo, perfil_acesso=perfil
                )
                rec = recuperar_documentos(query_busca, filter_query=dossie.pergunta_original, escopo=escopo, perfil_acesso=perfil)
                rec = aplicar_versao_vigente(rec, ref, escopo, buscar_com_perfil, query_busca, dossie.pergunta_original)
            else:
                rec = recuperar_documentos(query_busca, filter_query=dossie.pergunta_original, escopo=escopo)
                rec = aplicar_versao_vigente(rec, ref, escopo, recuperar_documentos, query_busca, dossie.pergunta_original)

        if analise is not None:
            pass  # já refeita acima
        elif rec is None:
            # Auditoria sem documentos (REC-9): a consulta original nem buscou.
            resposta_reexecutada, _ = parecer_de_auditoria_vazia(dossie.pergunta_original)
            fontes_alteradas = bool(fontes_originais)
            prompt_identico = not prompt_orig
        elif rec.abstencao and dossie.destination == "SEMANTIC":
            if perfil is not None and rec.bloqueados_rbac and not rec.candidatos:
                from api.routes import parecer_de_bloqueio_rbac
                resposta_reexecutada, _ = parecer_de_bloqueio_rbac(dossie.pergunta_original, perfil, rec.bloqueados_rbac)
            else:
                resposta_reexecutada, _ = parecer_de_abstencao(dossie.pergunta_original)
            fontes_alteradas = bool(fontes_originais)
            prompt_identico = not prompt_orig
        else:
            resultado_pandas = None
            if dossie.destination == "HYBRID":
                resultado_pandas = (
                    run_tabular_query(dossie.pergunta_original, historico_objs, escopo, perfil_acesso=perfil)["answer"]
                    if perfil is not None
                    else run_tabular_query(dossie.pergunta_original, historico_objs, escopo)["answer"]
                )
            prompt = montar_prompt_sintese(
                dossie.destination, dossie.pergunta_original, historico_objs, rec.docs, resultado_pandas,
                ref=ref, escopo=escopo, versoes=rec.versoes,
            )
            fontes_reexecutadas = [_nome_fonte(s.filename, s.page) for s in prompt.sources]
            fontes_alteradas = set(fontes_originais) != set(fontes_reexecutadas)
            prompt_novo = _calcular_sha256(prompt.system_content)
            prompt_identico = prompt_novo == prompt_orig
            resposta_reexecutada = _invocar_estruturado(
                prompt.system_content, prompt.contexto, prompt.refs, SCHEMA_PARECER,
                vigencia=prompt.vigencia, normas=prompt.normas,
            )

    duracao_ms = int((time.perf_counter() - inicio_t) * 1000)

    resp_orig = dossie.resposta.strip()
    resp_novo = resposta_reexecutada.strip()
    identicas = resp_orig == resp_novo
    taxa_sim = _comparar_textos(resp_orig, resp_novo)

    if identicas:
        status = "determinismo_estrito"
    elif taxa_sim >= 0.90:
        status = "determinismo_aproximado"
    else:
        status = "divergencia_relevante"

    return RelatorioDeterminismo(
        query_id=dossie.query_id,
        modo=modo,
        timestamp_reexecucao=datetime.now(timezone.utc).isoformat(),
        integridade_dossie_ok=True,
        respostas_identicas=identicas,
        taxa_similaridade=round(taxa_sim, 4),
        status_determinismo=status,
        resposta_original=dossie.resposta,
        resposta_reexecutada=resposta_reexecutada,
        fontes_originais=fontes_originais,
        fontes_reexecutadas=fontes_reexecutadas,
        fontes_alteradas=fontes_alteradas,
        prompt_sha256_original=prompt_orig,
        prompt_sha256_reexecutado=prompt_novo,
        prompt_identico=prompt_identico,
        formato_identico=formato_identico,
        tempo_reexecucao_ms=duracao_ms,
    )
