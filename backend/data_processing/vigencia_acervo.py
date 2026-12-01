"""
Vigencia temporal sobre o ACERVO (diferencial #2): a situacao de cada documento
que entrou no contexto e a escolha da versao da norma que estava em vigor.

`vigencia.py` decide a situacao de UM documento a partir dos metadados. Aqui
entra o que depende do indice:

- o registro de normas do acervo -- qual arquivo E a Resolucao 1.599/2020 --,
  para saber se a norma que revogou a recuperada esta na base e, estando, desde
  quando vale (e o inicio de vigencia dela que fecha a vigencia da antiga);
- a selecao da versao: quando a busca devolve uma norma que ja nao estava em
  vigor na data da transacao e a que a substituiu esta no acervo, a busca e
  refeita nela e o que ela traz entra NA FRENTE do contexto. Sem isso o
  parecer so poderia dizer "esta revogada" -- com a sucessora na base, o
  sistema aplica a versao certa.

O registro e derivado do que o indice ja guarda (metadados do primeiro
documento-pai de cada arquivo e o comeco do texto dele): nao exige reindexar e
vale para os documentos que ja estavam la. So a data da revogacao e a
identidade da norma sao calculadas aqui, a partir do cabecalho; o resto e o
metadado gravado.

Documento de fora do recorte da auditoria (REC-9) nao e sucessora de ninguem:
a norma que revogou outra so conta se esta na auditoria.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import Any, Callable, Collection, Dict, List, Optional, Tuple

from data_processing.metadata_extractor import extrair_vigencia
from data_processing.vigencia import (
    AINDA_NAO_VIGENTE,
    REVOGADO,
    ChaveNorma,
    ContextoVigencia,
    DataReferencia,
    ItemVigencia,
    avaliar_documento,
    chave_norma,
    identidade_do_documento,
    mesma_norma,
    trecho_da_vigencia,
)

# Quanto do começo do primeiro pai vale como "cabeçalho" do documento.
CABECALHO_CHARS = 2000
_RE_MARCADOR = re.compile(r"---\s*\[Documento:[^\]]*\]\s*---")


@dataclass
class ArquivoDoAcervo:
    nome: str
    meta: Dict[str, Any]
    identidade: Optional[ChaveNorma]


_cache: Dict[str, Any] = {"carimbo": None, "registro": {}}


def _docstore():
    from data_processing import vector_ops
    return vector_ops._store


def _carimbo(pasta: str) -> Tuple[int, int]:
    """Muda quando um documento-pai entra, sai ou é regravado: invalida o registro sem depender de quem indexou."""
    try:
        entradas = [e for e in os.scandir(pasta) if e.name.endswith(".json")]
    except FileNotFoundError:
        return 0, 0
    return len(entradas), max((e.stat().st_mtime_ns for e in entradas), default=0)


def _montar_registro(docstore) -> Dict[str, ArquivoDoAcervo]:
    primeiros: Dict[str, Any] = {}
    itens = docstore.todos_itens() if hasattr(docstore, "todos_itens") else [
        (chave, docstore.mget([chave])[0]) for chave in list(docstore.yield_keys())
    ]
    for _, doc in itens:
        meta = (doc.metadata if doc else None) or {}
        nome = meta.get("nome_arquivo")
        if not nome:
            continue
        try:
            pagina = int(meta.get("pagina_inicial") or meta.get("pagina") or 10 ** 9)
        except (TypeError, ValueError):
            pagina = 10 ** 9
        if nome not in primeiros or pagina < primeiros[nome][0]:
            primeiros[nome] = (pagina, doc)

    registro: Dict[str, ArquivoDoAcervo] = {}
    for nome, (_, doc) in primeiros.items():
        meta = dict(doc.metadata or {})
        cabecalho = _RE_MARCADOR.sub("", doc.page_content or "")[:CABECALHO_CHARS].strip()
        # Documento indexado antes de a data da revogação ser gravada: recalcula
        # só esse campo, do cabeçalho (é onde o aviso de revogação está).
        if meta.get("status_vigencia") == REVOGADO and "data_revogacao" not in meta:
            meta["data_revogacao"] = extrair_vigencia(cabecalho).get("data_revogacao", "")
        registro[nome] = ArquivoDoAcervo(
            nome=nome, meta=meta,
            identidade=identidade_do_documento(nome, cabecalho, str(meta.get("tipo_documento") or "")),
        )
    return registro


def _carimbo_docstore(docstore):
    """REC-5: usa `docstore.versao` em O(1) em vez de `os.scandir` O(n) a cada consulta."""
    if hasattr(docstore, "versao"):
        return ("v", id(docstore), docstore.versao)
    return _carimbo(docstore.path)


def _registro() -> Dict[str, ArquivoDoAcervo]:
    docstore = _docstore()
    carimbo = _carimbo_docstore(docstore)
    if _cache["carimbo"] != carimbo:
        _cache["registro"] = _montar_registro(docstore)
        _cache["carimbo"] = carimbo
    return _cache["registro"]


def _no_recorte(nome: str, escopo: Optional[Collection[str]]) -> bool:
    return escopo is None or nome in escopo


def _meta_do_documento(doc) -> Dict[str, Any]:
    meta = getattr(doc, "metadata", None)
    return meta if isinstance(meta, dict) else {}


def _texto_do_documento(doc) -> str:
    texto = getattr(doc, "page_content", "")
    return texto if isinstance(texto, str) else ""


def pais_do_arquivo(nome: str) -> List[Any]:
    """
    Documentos-pai de um arquivo no docstore, ordenados pela página inicial.

    Usado como fallback para localizar a cláusula de vigência/revogação em
    documentos longos (multi-pai) quando o trecho que evidencia a vigência
    (ex.: Cláusula Terceira, pág. 4) está em um documento-pai diferente do
    trecho recuperado pela pergunta (ex.: Cláusula Oitava, pág. 6).
    """
    try:
        docstore = _docstore()
        itens = docstore.todos_itens() if hasattr(docstore, "todos_itens") else [
            (chave, docstore.mget([chave])[0]) for chave in list(docstore.yield_keys())
        ]
    except Exception:
        return []
    achados = []
    for _, doc in itens:
        meta = _meta_do_documento(doc)
        if meta.get("nome_arquivo") != nome:
            continue
        try:
            pag = int(meta.get("pagina_inicial") or meta.get("pagina") or 10 ** 9)
        except (TypeError, ValueError):
            pag = 10 ** 9
        achados.append((pag, doc))
    achados.sort(key=lambda par: par[0])
    return [doc for _, doc in achados]


def avaliar_documentos(
    docs, ref: DataReferencia, escopo: Optional[Collection[str]] = None,
    versoes: Optional[List[Dict[str, Any]]] = None,
) -> ContextoVigencia:
    """
    A situação, na data de referência, de cada ARQUIVO presente em `docs` (os
    documentos que entram, ou entrariam, no contexto), na ordem em que aparecem.
    """
    registro = _registro()
    textos: Dict[str, List[str]] = {}
    metas: Dict[str, Dict[str, Any]] = {}
    for doc in docs:
        meta = _meta_do_documento(doc)
        nome = meta.get("nome_arquivo")
        if not isinstance(nome, str) or not nome:
            continue
        textos.setdefault(nome, []).append(_texto_do_documento(doc))
        metas.setdefault(nome, meta)

    itens: List[ItemVigencia] = []
    for nome, meta_doc in metas.items():
        info = registro.get(nome)
        # O que o registro sabe (inclusive a data da revogação recalculada) sob o
        # que o próprio documento recuperado traz.
        meta = {**(info.meta if info else {}), **meta_doc}
        sucessora: Optional[Tuple[str, Dict[str, Any]]] = None
        revogado_por = str(meta.get("revogado_por") or "")
        if revogado_por:
            chave = chave_norma(revogado_por)
            for outro in registro.values():
                if outro.nome != nome and _no_recorte(outro.nome, escopo) and mesma_norma(outro.identidade, chave):
                    sucessora = (outro.nome, outro.meta)
                    break
        antecessora: Optional[str] = None
        if info and info.identidade:
            for outro in registro.values():
                if (outro.nome != nome and _no_recorte(outro.nome, escopo)
                        and mesma_norma(chave_norma(str(outro.meta.get("revogado_por") or "")), info.identidade)):
                    antecessora = outro.nome
                    break
        item = avaliar_documento(nome, meta, ref, sucessora=sucessora, antecessora=antecessora)
        item.identidade = list(info.identidade) if info and info.identidade else None
        if item.achado:
            trecho = trecho_da_vigencia("\n".join(textos[nome]), item)
            if not trecho:
                # Documento longo (multi-pai): a cláusula de vigência pode estar em
                # outro documento-pai do mesmo arquivo que não entrou na busca da pergunta.
                for pai in pais_do_arquivo(nome):
                    trecho = trecho_da_vigencia(_texto_do_documento(pai), item)
                    if trecho:
                        break
            item.trecho = trecho
        itens.append(item)

    return ContextoVigencia(
        data_referencia=ref.iso, origem=ref.origem, nota=ref.nota,
        itens=itens, versoes=list(versoes or []),
    )


def normas_do_acervo(escopo: Optional[Collection[str]] = None):
    """
    Diferencial #5: quais normas a auditoria tem como documento próprio (e quais
    o acervo tem fora dela), a partir do mesmo registro do #2. Falha não vira
    "o acervo não tem nada": o resultado diz que o registro não está disponível,
    e a verificação de citações sem lastro não conclui nada.
    """
    from data_processing.ceticismo import NormasDoAcervo

    try:
        registro = _registro()
    except Exception as e:
        print(f"[ceticismo] FALHA ao ler o registro de normas: {type(e).__name__}: {e}")
        return NormasDoAcervo(com_recorte=escopo is not None, erro=f"{type(e).__name__}: {e}")
    dentro = {n: list(a.identidade) for n, a in registro.items() if a.identidade and _no_recorte(n, escopo)}
    fora = {n: list(a.identidade) for n, a in registro.items() if a.identidade and not _no_recorte(n, escopo)}
    return NormasDoAcervo(da_auditoria=dentro, de_fora=fora, arquivos_no_registro=len(registro),
                          com_recorte=escopo is not None)


def avaliar_documentos_seguro(
    docs, ref: DataReferencia, escopo: Optional[Collection[str]] = None,
    versoes: Optional[List[Dict[str, Any]]] = None,
) -> ContextoVigencia:
    """
    `avaliar_documentos` que não derruba a consulta: se a verificação falhar, o
    resultado diz que a vigência NÃO foi conferida (e o parecer repete isso) em
    vez de seguir como se os documentos estivessem em vigor — a lição do
    `rank_bm25` ausente (§6, 11/09): falha de uma camada não pode virar silêncio.
    """
    try:
        return avaliar_documentos(docs, ref, escopo, versoes)
    except Exception as e:
        print(f"[vigencia] FALHA ao conferir a vigência dos documentos: {type(e).__name__}: {e}")
        return ContextoVigencia(
            data_referencia=ref.iso, origem=ref.origem, nota=ref.nota,
            versoes=list(versoes or []), erro=f"{type(e).__name__}: {e}",
        )


def aplicar_versao_vigente(
    rec,
    ref: DataReferencia,
    escopo: Optional[Collection[str]],
    buscar: Callable[..., Any],
    search_query: str,
    pergunta: str,
):
    """
    Põe NA FRENTE do contexto a norma que estava em vigor quando a recuperada não estava.

    - recuperou uma norma REVOGADA na data de referência e a que a revogou está
      no acervo: busca a mesma pergunta só nela;
    - recuperou uma norma que AINDA NÃO VIGORAVA e a que ela revoga está no
      acervo: busca na anterior.

    Não tira nada do que foi recuperado: a norma fora de vigência continua
    visível (e sinalizada), porque sumir com ela em silêncio esconderia ao
    auditor o que o acervo tinha. `buscar` é `recuperar_documentos`, passado por
    quem chama para a busca ser a mesma da consulta (e dos testes).
    """
    if not getattr(rec, "docs", None):
        return rec
    try:
        contexto = avaliar_documentos(rec.docs, ref, escopo)
        ja_presentes = {_meta_do_documento(d).get("nome_arquivo") for d in rec.docs}
        for item in contexto.itens:
            if item.situacao == REVOGADO and item.sucessora:
                alvo, relacao = item.sucessora, "revogada"
            elif item.situacao == AINDA_NAO_VIGENTE and item.antecessora:
                alvo, relacao = item.antecessora, "ainda_nao_vigente"
            else:
                continue
            if alvo in ja_presentes:
                continue
            achados = list(buscar(search_query, filter_query=pergunta, escopo={alvo}).docs)
            rec.docs = achados + list(rec.docs)
            ja_presentes.add(alvo)
            rec.versoes.append({
                "substitui": item.arquivo, "em_vigor": alvo, "motivo": relacao,
                "trechos_trazidos": len(achados),
            })
    except Exception as e:
        # A busca em si já deu certo; só a troca de versão falhou. O dossiê registra.
        print(f"[vigencia] DEGRADAÇÃO: versão em vigor indisponível ({type(e).__name__}: {e})")
        rec.degradacoes.append(f"versão em vigor indisponível ({type(e).__name__}: {e})")
    return rec
