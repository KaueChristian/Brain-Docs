"""
As analises deterministicas sobre o acervo da auditoria: diferenciais #1
(completude), #4 (reconciliacao em lote e comparacao com documento-modelo) e
#5 (exigencias nao evidenciadas).

Todas seguem o mesmo contrato com o resto do pipeline -- e e isso que as deixa
entrar em `/chat`, no stream, no dossie e na reexecucao sem um caminho paralelo:

1. `preparar_analise(pergunta, escopo, papeis)` reconhece o pedido NA PERGUNTA
   ORIGINAL (deterministico, como a data de referencia do #2) e faz o trabalho
   que e do codigo: varrer o acervo, levantar exigencias, aplicar regras,
   parear secoes. Devolve uma `Analise` com os documentos do contexto (as
   unidades lidas, no formato de documento-pai), o bloco de "fato apurado" do
   prompt e o esquema da saida;
2. o modelo e chamado uma vez, como em qualquer consulta, e escreve o parecer
   (no #5, tambem a avaliacao de cada exigencia);
3. `aplicar_analise(dados, ...)`, chamado por `verificar_parecer`, acrescenta
   os achados do sistema (desvios com o trecho conferido e as coordenadas, que
   o leitor de PDF destaca) e grava o resultado em `parecer.analise`.

`aplicar_analise` so depende de `dados` (um dict serializavel): a reexecucao no
mesmo contexto refaz a conferencia contra o resultado GRAVADO no dossie, como ja
faz com a vigencia (#2) e as normas do acervo (#5).

Quando nao ha o que perguntar ao modelo (nenhuma ocorrencia; a auditoria nao
tem documento de referencia), `Analise.sem_modelo` traz o parecer do proprio
sistema, como a abstencao do REC-2.
"""

from __future__ import annotations

import os
import re
from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any, Callable, Collection, Dict, List, Optional, Sequence

from langchain_core.documents import Document

from data_processing.completude import Tema, pede_completude, restringir_por_tipo, tema_da_pergunta, varrer
from data_processing.exigencias import (
    MAX_EXIGENCIAS,
    Exigencia,
    avaliacoes_do_modelo,
    esquema_avaliacoes,
    levantar_exigencias,
    pede_exigencias,
    tema_das_exigencias,
)
from data_processing.papeis import EXAMINADO, REFERENCIA, PapeisDaAuditoria, descrever_papeis, papeis_do_acervo
from data_processing.reconciliacao import (
    Regra,
    comparar_documentos,
    data_texto,
    identificador_do_documento,
    pede_comparacao,
    pede_reconciliacao,
    reais,
    reconciliar_planilha,
    regras_da_pergunta,
    regras_do_documento,
)
from data_processing.token_utils import count_tokens
from data_processing.unidades import (
    Unidade,
    arquivos_bloqueados_rbac,
    arquivos_indexados,
    documento_da_unidade,
    metadados_do_arquivo,
    palavras,
    radical,
    unidades_do_arquivo,
)

COMPLETUDE = "completude"
EXIGENCIAS = "exigencias"
RECONCILIACAO = "reconciliacao"
COMPARACAO = "comparacao"
ROTULO_ANALISE = {
    COMPLETUDE: "varredura completa do acervo",
    EXIGENCIAS: "verificação de exigências não evidenciadas",
    RECONCILIACAO: "reconciliação em lote da planilha contra o documento",
    COMPARACAO: "comparação com o documento-modelo, seção a seção",
}

# Desvios que só o sistema emite (fora do esquema do modelo, como os do #2 e do #5).
TIPO_EXIGENCIA = "EXIGENCIA_NAO_EVIDENCIADA"
TIPO_RECONCILIACAO = "DIVERGENCIA_RECONCILIACAO"
TIPO_SECAO_AUSENTE = "SECAO_AUSENTE"
TIPO_SECAO_DIVERGENTE = "SECAO_DIVERGENTE"

# O resultado da reconciliação entra no contexto como o do cálculo no HYBRID:
# citável pelo modelo, conferido pelo sistema.
ARQUIVO_RECONCILIACAO = "RESULTADO_DA_RECONCILIACAO"

# Documento examinado maior que isto não entra inteiro no contexto do #5: entram
# as unidades dele que mais partilham palavras com cada exigência.
TOKENS_EXAMINADO_INTEIRO = 4000
UNIDADES_POR_EXIGENCIA = 3


@dataclass
class Analise:
    tipo: str
    dados: Dict[str, Any]
    documentos: List[Document] = field(default_factory=list)
    bloco: str = ""
    formato: Optional[Dict[str, Any]] = None
    destination: str = "SEMANTIC"
    # Parecer do sistema quando não há o que perguntar ao modelo.
    sem_modelo: Optional[Any] = None

    @property
    def rotulo(self) -> str:
        return ROTULO_ANALISE[self.tipo]

    def resumo(self) -> Dict[str, Any]:
        """O que vai para a etapa "analisando" do dossiê."""
        d = self.dados
        resumo: Dict[str, Any] = {"tipo": self.tipo, "documentos_no_contexto": len(self.documentos),
                                  "sem_modelo": self.sem_modelo is not None}
        if self.tipo == COMPLETUDE:
            resumo.update(unidades_avaliadas=d.get("unidades_avaliadas"), ocorrencias=len(d.get("ocorrencias") or []))
        elif self.tipo == EXIGENCIAS:
            resumo.update(exigencias=len(d.get("itens") or []), nao_verificadas=len(d.get("nao_verificadas") or []))
        elif self.tipo == RECONCILIACAO:
            resumo.update(planilhas=len(d.get("planilhas") or []),
                          divergencias=sum(len(p.get("divergencias") or []) for p in d.get("planilhas") or []))
        elif self.tipo == COMPARACAO:
            c = d.get("comparacao") or {}
            resumo.update(pares=len(c.get("pares") or []), ausentes=len(c.get("ausentes") or []))
        return resumo

    def marcar_contexto(self, documentos_usados: int) -> None:
        """Quais unidades couberam na janela do modelo (`montar_contexto` corta um prefixo)."""
        if self.tipo == COMPLETUDE:
            for o in self.dados.get("ocorrencias") or []:
                o["no_contexto"] = o.get("_doc", 10 ** 9) < documentos_usados
        self.dados["documentos_no_contexto"] = documentos_usados


# ======================================================================
# Apoio
# ======================================================================


def _localizar(trecho: str, arquivo: str, pagina: Optional[int], texto_marcado: str, paginas: Sequence[int] = ()):
    """O trecho localizado DENTRO da unidade de onde ele veio: (Localizacao, arquivo, página)."""
    from ai_engine.parecer import Localizacao, TrechoContexto, localizar_citacao

    if not trecho or not texto_marcado:
        return Localizacao(situacao="sem_trecho", arquivo_declarado=arquivo), arquivo, pagina
    todas = list(paginas) or ([pagina] if pagina else [])
    ctx = [TrechoContexto(arquivo=arquivo, conteudo=texto_marcado,
                          pagina_inicial=min(todas) if todas else pagina, pagina_final=max(todas) if todas else pagina)]
    loc, arq, pag = localizar_citacao(trecho, arquivo, None, ctx)
    if loc.situacao == "local_corrigido":
        # Ninguém declarou página: o trecho foi achado onde está.
        loc = loc.model_copy(update={"situacao": "conferido", "pagina_declarada": None})
    return loc, arq or arquivo, pag or pagina


def _loc_dict(loc) -> Dict[str, Any]:
    return loc.model_dump()


def _palavras_do_nome(arquivo: str) -> List[str]:
    from data_processing.vector_ops import _palavras_normalizadas

    return _palavras_normalizadas(os.path.splitext(arquivo)[0])


def arquivos_mencionados(pergunta: str, arquivos: Collection[str]) -> List[str]:
    """TODOS os arquivos que a pergunta cita pelo nome (o REC-4 escolhe um; aqui podem ser dois)."""
    from data_processing.vector_ops import _mencao_de_arquivo, _palavras_normalizadas

    ditas = _palavras_normalizadas(pergunta)
    return [a for a in sorted(arquivos) if _mencao_de_arquivo(a, ditas, pergunta) > 0]


def _ignorar_nomes(arquivos: Sequence[str]) -> List[str]:
    return [p for a in arquivos for p in _palavras_do_nome(a)]


def _unidades(arquivos: Sequence[str]) -> Dict[str, List[Unidade]]:
    return {a: unidades_do_arquivo(a) for a in arquivos}


def _lista(nomes: Sequence[str]) -> str:
    nomes = list(nomes)
    if len(nomes) <= 1:
        return "".join(nomes)
    return ", ".join(nomes[:-1]) + " e " + nomes[-1]


def _plural(n: int, um: str, varios: str) -> str:
    return f"{n} {um if n == 1 else varios}"


def _encurtar(texto: str, limite: int = 300) -> str:
    texto = re.sub(r"\s+", " ", texto or "").strip()
    return texto if len(texto) <= limite else texto[: limite - 1].rstrip() + "…"


def _parecer_do_sistema(analise: Analise, texto: str, lacuna: str, ajustes: Optional[List[str]] = None):
    from ai_engine.parecer import ParecerVerificado

    return ParecerVerificado(
        estado="ABSTENCAO", estado_declarado=None, parecer=texto, lacuna=lacuna,
        ajustes=list(ajustes or []), origem="sistema", analise=analise.dados,
    )


def _esquema_com(extra: Dict[str, Any]) -> Dict[str, Any]:
    """O esquema do parecer com propriedades a MAIS no começo (a ordem é a da geração)."""
    from ai_engine.parecer import SCHEMA_PARECER

    esquema = deepcopy(SCHEMA_PARECER)
    esquema["properties"] = {**extra, **esquema["properties"]}
    esquema["required"] = list(extra) + list(esquema["required"])
    return esquema


def _texto_dos_arquivos(papeis: PapeisDaAuditoria, papel: str, arquivos: Sequence[str]) -> List[str]:
    return [a for a in arquivos if papeis.papel_de(a) == papel]


# ======================================================================
# Reconhecimento do pedido
# ======================================================================


def preparar_analise(
    pergunta: str,
    escopo: Optional[Collection[str]] = None,
    papeis_escolhidos: Optional[Dict[str, str]] = None,
    perfil_acesso: Optional[str] = None,
) -> Optional[Analise]:
    """
    A análise que a pergunta pede, já com o trabalho do código feito; None para
    a consulta comum. Ordem: reconciliação (precisa de planilha), comparação,
    exigências, completude — do pedido mais específico para o mais geral.
    """
    if pede_reconciliacao(pergunta):
        from data_processing.pandas_calc import get_all_dataframes

        dfs = get_all_dataframes(escopo, perfil_acesso=perfil_acesso)
        if dfs:
            return _preparar_reconciliacao(pergunta, escopo, dfs, perfil_acesso=perfil_acesso)
    if pede_comparacao(pergunta):
        analise = _preparar_comparacao(pergunta, escopo, papeis_escolhidos, perfil_acesso=perfil_acesso)
        if analise is not None:
            return analise
    if pede_exigencias(pergunta):
        return _preparar_exigencias(pergunta, escopo, papeis_escolhidos, perfil_acesso=perfil_acesso)
    if pede_completude(pergunta):
        return _preparar_completude(pergunta, escopo, perfil_acesso=perfil_acesso)
    return None


def _nao_varridos(
    escopo: Optional[Collection[str]],
    arquivos: Sequence[str],
    perfil_acesso: Optional[str] = None,
) -> List[Dict[str, str]]:
    bloqueados = set(arquivos_bloqueados_rbac(escopo, perfil_acesso))
    saida = []
    if escopo is None:
        for nome in sorted(bloqueados):
            saida.append({"arquivo": nome, "motivo": f"acesso restrito ao perfil '{perfil_acesso}' (RBAC)"})
        return saida
    for nome in sorted(set(escopo) - set(arquivos)):
        if nome in bloqueados:
            saida.append({"arquivo": nome, "motivo": f"acesso restrito ao perfil '{perfil_acesso}' (RBAC)"})
        elif nome.lower().endswith((".csv", ".json")):
            saida.append({"arquivo": nome, "motivo": "planilha de dados: não tem texto para varrer (o cálculo usa o agente de dados)"})
        else:
            saida.append({"arquivo": nome, "motivo": "sem texto no índice (ainda em indexação ou não importado)"})
    return saida


# ======================================================================
# #1 — Completude
# ======================================================================


def _preparar_completude(
    pergunta: str,
    escopo: Optional[Collection[str]],
    perfil_acesso: Optional[str] = None,
) -> Analise:
    arquivos = arquivos_indexados(escopo, perfil_acesso=perfil_acesso)
    citados = arquivos_mencionados(pergunta, arquivos)
    tema = tema_da_pergunta(pergunta, _ignorar_nomes(citados))
    if citados:
        alvo, restricao = citados, "só os documentos citados na pergunta"
    else:
        tipos = {a: str(metadados_do_arquivo(a).get("tipo_documento") or "") for a in arquivos}
        alvo, restricao = restringir_por_tipo(arquivos, tema, tipos)
    v = varrer(_unidades(alvo), tema, _nao_varridos(escopo, arquivos, perfil_acesso), restricao)

    documentos: List[Document] = []
    posicao: Dict[tuple, int] = {}
    ocorrencias = []
    for o in v.ocorrencias:
        u = o.unidade
        if u.chave not in posicao:
            posicao[u.chave] = len(documentos)
            documentos.append(documento_da_unidade(u))
        loc, arquivo, pagina = _localizar(o.trecho, u.arquivo, u.pagina, u.texto_marcado, u.paginas)
        ocorrencias.append({
            "arquivo": arquivo, "pagina": pagina, "paginas": list(u.paginas), "rotulo": u.rotulo, "unidade": u.ordem,
            "trecho": o.trecho, "termos": list(o.termos), "verificacao": _loc_dict(loc),
            "no_contexto": True, "_doc": posicao[u.chave],
        })

    dados = {
        "tipo": COMPLETUDE, "tema": tema.como_dict(), "tema_descrito": tema.descrever(), "restricao": v.restricao,
        "documentos": v.documentos, "unidades_avaliadas": v.unidades_avaliadas, "ocorrencias": ocorrencias,
        "sem_ocorrencia": v.sem_ocorrencia, "nao_varridos": v.nao_varridos,
    }
    analise = Analise(COMPLETUDE, dados, documentos)
    if not v.documentos:
        analise.sem_modelo = _parecer_do_sistema(
            analise, "A auditoria não tem documento com texto indexado para varrer; o sistema se abstém.",
            "Nenhum documento de texto da auditoria está no índice.")
        return analise
    if not ocorrencias:
        analise.sem_modelo = _parecer_do_sistema(
            analise,
            f"A varredura completa dos {v.unidades_avaliadas} dispositivos de "
            f"{_plural(len(v.documentos), 'documento', 'documentos')} ({_lista([d['arquivo'] for d in v.documentos])}) "
            f"não encontrou nenhuma ocorrência de {tema.descrever()}. Nenhum dispositivo desses documentos trata do "
            "tema nesses termos. A varredura é léxica: sinônimos que a pergunta não traz não são procurados — "
            "refaça a pergunta incluindo-os (por exemplo, \"garantia ou caução\").",
            f"Nenhum dispositivo menciona {tema.descrever()}.",
        )
        return analise
    analise.bloco = _bloco_completude(dados)
    return analise


def _bloco_completude(d: Dict[str, Any]) -> str:
    docs = d["documentos"]
    com = sorted({o["arquivo"] for o in d["ocorrencias"]})
    linhas = [
        "",
        "=========================== VARREDURA COMPLETA ===========================",
        f"O sistema leu, um por um, TODOS os {d['unidades_avaliadas']} dispositivos (artigos, parágrafos, cláusulas, "
        f"seções) de {_plural(len(docs), 'documento', 'documentos')} ({_lista([x['arquivo'] for x in docs])})"
        + (f" — {d['restricao']}" if d.get("restricao") else "")
        + f", procurando {d['tema_descrito']}.",
        f"Encontrou {_plural(len(d['ocorrencias']), 'dispositivo que trata', 'dispositivos que tratam')} do tema, em "
        f"{_lista(com)}. São os trechos do CONTEXTO abaixo.",
    ]
    if d.get("sem_ocorrencia"):
        linhas.append(f"Documentos sem NENHUMA ocorrência: {_lista(d['sem_ocorrencia'])}.")
    linhas += [
        "",
        "Isto é um fato apurado pelo sistema, não uma suposição sua. Portanto:",
        "- No \"parecer\", responda a partir desses trechos e diga quantos são. Não afirme que existem outros além deles,",
        "  nem que um documento sem ocorrência trata do tema.",
        "- A lista completa, com a página de cada ocorrência, é anexada pelo sistema ao parecer: não a repita inteira.",
        "  Em \"base_normativa\", cite os trechos que fundamentam a resposta.",
        "- Ocorrência é o dispositivo que contém os termos procurados; se algum deles não tratar de fato do tema,",
        "  diga isso no parecer.",
        "==========================================================================",
    ]
    return "\n".join(linhas)


def _secao_completude(d: Dict[str, Any]) -> List[str]:
    from ai_engine.parecer import Localizacao, _sufixo

    docs = d.get("documentos") or []
    ocorrencias = d.get("ocorrencias") or []
    com = sorted({o["arquivo"] for o in ocorrencias})
    cabeca = (f"Varredura de {d.get('unidades_avaliadas', 0)} dispositivos em "
              f"{_plural(len(docs), 'documento', 'documentos')} ({_lista([x['arquivo'] for x in docs])}), procurando "
              f"{d.get('tema_descrito', '')}" + (f" — {d['restricao']}" if d.get("restricao") else "") + ". "
              f"{_plural(len(ocorrencias), 'ocorrência', 'ocorrências')}"
              + (f" em {_plural(len(com), 'documento', 'documentos')}." if ocorrencias else "."))
    linhas = ["", "## Varredura completa", "", cabeca]
    if ocorrencias:
        linhas.append("")
    for o in ocorrencias:
        loc = Localizacao(**o["verificacao"]) if o.get("verificacao") else Localizacao(situacao="sem_trecho")
        local = f"{o['arquivo']} — Página {o['pagina']}" if o.get("pagina") else o["arquivo"]
        item = f"- {local} ({_encurtar(o.get('rotulo') or '', 60)}): “{_encurtar(o.get('trecho') or '', 260)}”"
        if o.get("termos"):
            item += f" · termos: {', '.join(o['termos'])}"
        if not o.get("no_contexto", True):
            item += " · não coube na janela do modelo"
        linhas.append(item + _sufixo(loc))
    if d.get("sem_ocorrencia"):
        linhas += ["", f"**Sem ocorrência:** {_lista(d['sem_ocorrencia'])}."]
    if d.get("nao_varridos"):
        linhas += ["", "**Não varridos:** " + "; ".join(f"{x['arquivo']} ({x['motivo']})" for x in d["nao_varridos"]) + "."]
    return linhas


def _aplicar_completude(d: Dict[str, Any], desvios, ajustes, extras, contexto) -> None:
    fora = [o for o in d.get("ocorrencias") or [] if not o.get("no_contexto", True)]
    if fora:
        ajustes.append(
            f"Varredura completa: {_plural(len(fora), 'ocorrência não coube', 'ocorrências não couberam')} na janela do "
            "modelo; o parecer foi redigido sem elas, mas elas estão na lista da varredura, com a página."
        )


# ======================================================================
# #5 — Exigências não evidenciadas
# ======================================================================


def _preparar_exigencias(pergunta: str, escopo, papeis_escolhidos, perfil_acesso: Optional[str] = None) -> Analise:
    arquivos = arquivos_indexados(escopo, perfil_acesso=perfil_acesso)
    papeis = papeis_do_acervo(arquivos, papeis_escolhidos)
    citados = arquivos_mencionados(pergunta, arquivos)
    refs_todas = papeis.de(REFERENCIA)
    exams_todos = papeis.de(EXAMINADO)
    refs = [a for a in citados if a in refs_todas] or (refs_todas if len(refs_todas) == 1 else [])
    exams = [a for a in citados if a in exams_todos] or exams_todos
    dados: Dict[str, Any] = {"tipo": EXIGENCIAS, "papeis": papeis.como_dict(), "referencias": refs,
                             "examinados": exams, "itens": [], "nao_verificadas": []}
    analise = Analise(EXIGENCIAS, dados)

    if not refs:
        if refs_todas:
            texto = ("A auditoria tem mais de um documento de referência (" + _lista(refs_todas) + ") e a pergunta não "
                     "diz contra qual conferir. Cite o documento de referência na pergunta (pelo nome) para o sistema "
                     "levantar as exigências dele.")
        else:
            texto = ("Nenhum documento desta auditoria tem o papel de referência (norma, edital ou documento-modelo), "
                     f"então não há exigência a conferir. Papéis atuais — {descrever_papeis(papeis)}. Marque o documento "
                     "de referência na lista do acervo da auditoria.")
        analise.sem_modelo = _parecer_do_sistema(analise, texto, "Falta o documento de referência da verificação.")
        return analise
    if not exams:
        analise.sem_modelo = _parecer_do_sistema(
            analise, "Nenhum documento desta auditoria tem o papel de examinado (o que se confere contra a referência). "
                     f"Papéis atuais — {descrever_papeis(papeis)}.",
            "Falta o documento examinado da verificação.")
        return analise

    tema = tema_das_exigencias(pergunta, _ignorar_nomes(citados))
    exigencias = levantar_exigencias(_unidades(refs), tema)
    dados["tema_descrito"] = "" if tema.vazio else tema.descrever()
    verificar, resto = exigencias[:MAX_EXIGENCIAS], exigencias[MAX_EXIGENCIAS:]
    dados["itens"] = [{**e.como_dict(), "resultado": None} for e in verificar]
    dados["nao_verificadas"] = [{"id": e.id, "arquivo": e.unidade.arquivo, "pagina": e.unidade.pagina,
                                 "rotulo": e.unidade.rotulo, "texto": e.texto} for e in resto]
    if not verificar:
        sobre = f" sobre {tema.descrever()}" if not tema.vazio else ""
        analise.sem_modelo = _parecer_do_sistema(
            analise, f"O sistema leu {_lista(refs)} inteiro e não encontrou nenhuma frase de obrigação{sobre} "
                     "(\"deve\", \"deverá\", \"obriga-se\", \"será exigido\"...): não há exigência a conferir.",
            "O documento de referência não traz exigência expressa" + sobre + ".")
        return analise

    # Contexto: o examinado (onde a evidência pode estar) antes das exigências
    # (que também entram, para a citação delas na Base Normativa ser conferida).
    unidades_exam = [u for a in exams for u in unidades_do_arquivo(a)]
    if sum(count_tokens(u.texto) for u in unidades_exam) > TOKENS_EXAMINADO_INTEIRO:
        unidades_exam = _unidades_proximas(verificar, unidades_exam)
    analise.documentos = ([documento_da_unidade(u) for u in unidades_exam]
                          + [documento_da_unidade(e.unidade) for e in verificar])
    analise.formato = _esquema_com({"avaliacoes": esquema_avaliacoes([e.id for e in verificar])})
    analise.bloco = _bloco_exigencias(dados, len(exigencias))
    return analise


def _unidades_proximas(exigencias: Sequence[Exigencia], unidades: Sequence[Unidade]) -> List[Unidade]:
    """As unidades do examinado que mais partilham radicais com cada exigência (determinístico)."""
    radicais = [{radical(w) for w in palavras(u.texto) if len(w) > 3} for u in unidades]
    escolhidas = set()
    for e in exigencias:
        alvo = {radical(w) for w in palavras(e.texto) if len(w) > 3}
        ordem = sorted(range(len(unidades)), key=lambda i: (-len(alvo & radicais[i]), i))
        escolhidas.update(i for i in ordem[:UNIDADES_POR_EXIGENCIA] if alvo & radicais[i])
    return [unidades[i] for i in sorted(escolhidas)]


def _bloco_exigencias(d: Dict[str, Any], total: int) -> str:
    itens = d["itens"]
    sobre = f" sobre {d['tema_descrito']}" if d.get("tema_descrito") else ""
    linhas = [
        "",
        "======================= VERIFICAÇÃO DE EXIGÊNCIAS =======================",
        f"O sistema leu inteiro o documento de referência ({_lista(d['referencias'])}) e levantou, por código, "
        f"TODAS as {total} exigências (frases de obrigação){sobre}"
        + (f"; as {len(itens)} primeiras são verificadas nesta consulta" if total > len(itens) else "") + ":",
    ]
    for it in itens:
        linhas.append(f"  {it['id']} — {it['arquivo']}, página {it['pagina']} ({_encurtar(it['rotulo'], 60)}): \"{it['texto']}\"")
    linhas += [
        f"Documento(s) EXAMINADO(S): {_lista(d['examinados'])}. Os trechos deles estão no CONTEXTO abaixo.",
        "",
        "Para CADA exigência acima, preencha um item em \"avaliacoes\" (antes de \"base_normativa\"):",
        "- \"id\": o identificador (E1, E2...);",
        "- \"situacao\": \"EVIDENCIADA\" se um trecho de um documento EXAMINADO mostra que a exigência foi cumprida;",
        "  \"NAO_EVIDENCIADA\" se nenhum trecho do examinado mostra isso; \"NAO_APLICAVEL\" só se a exigência",
        "  claramente não se dirige ao documento examinado;",
        "- \"arquivo\", \"pagina\", \"trecho_citado\": em EVIDENCIADA, a cópia LITERAL do trecho do documento EXAMINADO",
        "  que mostra o cumprimento — nunca o texto da própria exigência; nos outros casos, \"\", 0 e \"\";",
        "- \"justificativa\": uma frase dizendo por quê.",
        "O sistema confere cada trecho citado: \"EVIDENCIADA\" sem trecho localizado no documento examinado vira",
        "\"não evidenciada\". Não registre em \"desvios_materiais\" as exigências não evidenciadas: o sistema as",
        "registra a partir das suas avaliações. No \"parecer\", diga quantas exigências foram evidenciadas e quais não.",
        "==========================================================================",
    ]
    return "\n".join(linhas)


def _aplicar_exigencias(d: Dict[str, Any], desvios, ajustes, extras, contexto) -> None:
    from ai_engine.parecer import DesvioVerificado, Localizacao, _mesmo_arquivo, localizar_citacao

    avaliacoes = avaliacoes_do_modelo((extras or {}).get("avaliacoes"))
    examinados = list(d.get("examinados") or [])
    referencias = list(d.get("referencias") or [])
    ctx_exam = [t for t in contexto if any(_mesmo_arquivo(t.arquivo, a) for a in examinados)]
    contagem = {"evidenciada": 0, "nao_evidenciada": 0, "evidencia_nao_localizada": 0, "nao_aplicavel": 0, "nao_avaliada": 0}
    lacunas_do_sistema = []

    for it in d.get("itens") or []:
        a = avaliacoes.get(it["id"])
        resultado: Dict[str, Any] = {"situacao_declarada": (a or {}).get("situacao") or None,
                                     "justificativa": (a or {}).get("justificativa", "")}
        if not a or not a["situacao"]:
            resultado["situacao"] = "nao_avaliada"
        elif a["situacao"] == "EVIDENCIADA":
            loc, arquivo, pagina = (localizar_citacao(a["trecho_citado"], a["arquivo"], a["pagina"], ctx_exam)
                                    if a["trecho_citado"].strip() else (Localizacao(situacao="sem_trecho"), a["arquivo"], None))
            if loc.situacao in ("conferido", "local_corrigido"):
                resultado.update(situacao="evidenciada", arquivo=arquivo, pagina=pagina,
                                 trecho_citado=a["trecho_citado"], verificacao=loc.model_dump())
            else:
                resultado.update(situacao="evidencia_nao_localizada", arquivo=a["arquivo"] or None,
                                 trecho_citado=a["trecho_citado"], verificacao=loc.model_dump())
        elif a["situacao"] == "NAO_APLICAVEL":
            resultado["situacao"] = "nao_aplicavel"
        else:
            resultado["situacao"] = "nao_evidenciada"
        it["resultado"] = resultado
        contagem[resultado["situacao"]] += 1

        if resultado["situacao"] in ("nao_evidenciada", "evidencia_nao_localizada"):
            loc, arquivo, pagina = _localizar(it["texto"].rstrip("…"), it["arquivo"], it["pagina"],
                                              it.get("texto_marcado") or "", it.get("paginas") or [])
            onde = f"{it['arquivo']} ({_encurtar(it['rotulo'], 60)})"
            if resultado["situacao"] == "nao_evidenciada":
                motivo = (f"Nenhum trecho de {_lista(examinados)} evidencia o cumprimento"
                          + (f" (avaliação do modelo: {_encurtar(resultado['justificativa'], 220)})" if resultado["justificativa"] else "") + ".")
            else:
                motivo = (f"O modelo a deu por evidenciada, mas o trecho que citou não foi localizado em {_lista(examinados)}; "
                          "sem evidência conferida, a exigência fica como não evidenciada.")
            desvio = DesvioVerificado(
                tipo=TIPO_EXIGENCIA, descricao=f"{onde} exige: “{_encurtar(it['texto'], 240)}”. {motivo}",
                arquivo=arquivo, pagina=pagina, trecho_citado=it["texto"].rstrip("…"),
                verificacao=loc, origem="sistema",
            )
            lacunas_do_sistema.append(desvio)

    # O prompt manda o modelo não repetir as lacunas, e o 7B repete: o desvio dele
    # SEM trecho (a ausência de algo), ou a lacuna com trecho no documento de
    # referência, é a mesma ausência que a avaliação já registra. Validação ao
    # vivo, 21/11/2026: "O relatório não menciona a independência do auditor"
    # como NAO_CONFORMIDADE sem trecho, ao lado da exigência E3 não evidenciada.
    if d.get("itens"):
        repetidos = [x for x in desvios if x.origem == "modelo" and x.tipo in ("LACUNA", "NAO_CONFORMIDADE")
                     and (x.verificacao.situacao == "sem_trecho"
                          or (x.tipo == "LACUNA" and any(_mesmo_arquivo(x.arquivo or "", r) for r in referencias)))]
        for x in repetidos:
            desvios.remove(x)
        if repetidos:
            ajustes.append(f"Desvios Materiais: {_plural(len(repetidos), 'ausência apontada', 'ausências apontadas')} pelo modelo "
                           "fora da avaliação das exigências foi(ram) substituída(s) pela verificação exigência a exigência.")
    desvios.extend(lacunas_do_sistema)

    d["contagem"] = contagem
    # A conclusão em prosa pode contar diferente da própria avaliação (ao vivo:
    # "atende a quatro das oito: E1, E2, E5 e E6" com E7 também evidenciada). O
    # que vale é a contagem conferida, colada à conclusão.
    if d.get("itens"):
        por_situacao: Dict[str, List[str]] = {}
        for it in d["itens"]:
            s = (it.get("resultado") or {}).get("situacao")
            s = "nao_evidenciada" if s == "evidencia_nao_localizada" else s
            por_situacao.setdefault(s, []).append(it["id"])
        nomes = {"evidenciada": ("evidenciada", "evidenciadas"), "nao_evidenciada": ("não evidenciada", "não evidenciadas"),
                 "nao_aplicavel": ("não aplicável", "não aplicáveis"), "nao_avaliada": ("não avaliada", "não avaliadas")}
        partes = [f"{len(v)} {nomes[k][len(v) > 1]} ({', '.join(v)})" for k, v in por_situacao.items() if k in nomes]
        ajustes.insert(0, f"Exigências conferidas pelo sistema, de {len(d['itens'])}: " + "; ".join(partes)
                       + ". Se a conclusão acima contar diferente, vale esta contagem (ver \"Exigências verificadas\").")
    if contagem["nao_avaliada"]:
        ajustes.append(f"Exigências: o modelo não avaliou {_plural(contagem['nao_avaliada'], 'exigência', 'exigências')}; "
                       "o sistema não conclui nada sobre ela(s) — veja a lista em \"Exigências verificadas\".")
    if contagem["evidencia_nao_localizada"]:
        ajustes.append(f"Exigências: {_plural(contagem['evidencia_nao_localizada'], 'exigência dada', 'exigências dadas')} por "
                       "evidenciada(s) pelo modelo sem trecho localizado no documento examinado ficou(aram) como não evidenciada(s).")
    if d.get("nao_verificadas"):
        ajustes.append(f"Exigências: {_plural(len(d['nao_verificadas']), 'exigência ficou', 'exigências ficaram')} fora desta "
                       f"consulta (limite de {MAX_EXIGENCIAS} por consulta); restrinja o tema na pergunta para verificá-las.")


_ROTULO_RESULTADO = {
    "evidenciada": "Evidenciada", "nao_evidenciada": "Não evidenciada",
    "evidencia_nao_localizada": "Não evidenciada (trecho citado não localizado)",
    "nao_aplicavel": "Não aplicável", "nao_avaliada": "Não avaliada pelo modelo",
}


def _secao_exigencias(d: Dict[str, Any]) -> List[str]:
    from ai_engine.parecer import Localizacao, _sufixo

    itens = d.get("itens") or []
    if not itens and not d.get("nao_verificadas"):
        return []
    c = d.get("contagem") or {}
    sobre = f" sobre {d['tema_descrito']}" if d.get("tema_descrito") else ""
    cabeca = (f"Exigências{sobre} de {_lista(d.get('referencias') or [])}, conferidas em {_lista(d.get('examinados') or [])}")
    if c:
        partes = [f"{c.get('evidenciada', 0)} evidenciada(s)",
                  f"{c.get('nao_evidenciada', 0) + c.get('evidencia_nao_localizada', 0)} não evidenciada(s)"]
        if c.get("nao_aplicavel"):
            partes.append(f"{c['nao_aplicavel']} não aplicável(is)")
        if c.get("nao_avaliada"):
            partes.append(f"{c['nao_avaliada']} não avaliada(s)")
        cabeca += ": " + ", ".join(partes)
    linhas = ["", "## Exigências verificadas", "", cabeca + "."]
    if itens:
        linhas.append("")
    for it in itens:
        r = it.get("resultado") or {}
        situacao = r.get("situacao")
        item = (f"- {it['id']} · {it['arquivo']} — Página {it['pagina']} ({_encurtar(it['rotulo'], 50)}): "
                f"“{_encurtar(it['texto'], 220)}” — **{_ROTULO_RESULTADO.get(situacao, 'Não avaliada')}**")
        if situacao == "evidenciada":
            loc = Localizacao(**r["verificacao"])
            local = f"{r.get('arquivo')} — Página {r['pagina']}" if r.get("pagina") else r.get("arquivo")
            item += f" em {local}: “{_encurtar(loc.trecho_localizado or r.get('trecho_citado') or '', 200)}”{_sufixo(loc)}"
        elif r.get("justificativa"):
            item += f": {_encurtar(r['justificativa'], 220)}"
        linhas.append(item)
    if d.get("nao_verificadas"):
        linhas += ["", f"**Não verificadas nesta consulta (limite de {MAX_EXIGENCIAS}):** "
                   + "; ".join(f"{x['id']} ({x['arquivo']}, p. {x['pagina']}, {_encurtar(x['rotulo'], 40)})" for x in d["nao_verificadas"]) + "."]
    return linhas


# ======================================================================
# #4 — Reconciliação em lote (planilha x documento)
# ======================================================================

_ROTULO_REGRA = {
    "LIMITE_TOTAL": "Limite total", "QUANTIDADE_MAXIMA": "Quantidade de parcelas", "VALOR_DA_PARCELA": "Valor da parcela",
    "VALOR_MAXIMO": "Valor máximo por pagamento", "DATA_FINAL": "Data final", "DATA_INICIAL": "Data inicial",
    "DUPLICIDADE": "Duplicidade",
}
_ROTULO_COLUNA = {"valor": "valor", "data": "data", "id": "identificador", "contrato": "contrato"}


def _preparar_reconciliacao(pergunta: str, escopo, dfs, perfil_acesso: Optional[str] = None) -> Analise:
    arquivos = arquivos_indexados(escopo, perfil_acesso=perfil_acesso)
    planilhas = {getattr(df, "name", f"planilha_{i}"): df for i, df in enumerate(dfs)}
    citadas = arquivos_mencionados(pergunta, list(planilhas))
    alvo_planilhas = citadas or sorted(planilhas)
    citados = arquivos_mencionados(pergunta, arquivos)
    regras_por_doc: Dict[str, List[Regra]] = {}
    identificadores: Dict[str, Optional[str]] = {}
    for a in (citados or arquivos):
        unidades = unidades_do_arquivo(a)
        regras = regras_do_documento(unidades)
        if regras or a in citados:
            regras_por_doc[a] = regras
            identificadores[a] = identificador_do_documento(unidades, a)
    regras_todas = [r for a in sorted(regras_por_doc) for r in regras_por_doc[a]] + regras_da_pergunta(pergunta)

    resultados = []
    for nome in alvo_planilhas:
        copia = [Regra.de_dict(r.como_dict()) for r in regras_todas]
        resultados.append(reconciliar_planilha(planilhas[nome], nome, copia, identificadores).como_dict())

    dados = {"tipo": RECONCILIACAO, "documentos": sorted(regras_por_doc), "planilhas": resultados,
             "identificadores": identificadores}
    analise = Analise(RECONCILIACAO, dados, destination="HYBRID")
    # As unidades de onde as regras saíram + a unidade inicial (preâmbulo/cabeçalho)
    # de cada documento com regra: em documentos longos as cláusulas financeiras
    # dizem "o presente contrato" sem repetir o número ("142/2024"), o que levou
    # o 7B a declarar falsa abstenção no E02 (24/11/2026).
    vistos, docs = set(), []
    for a in sorted(regras_por_doc):
        us = unidades_do_arquivo(a)
        if us and us[0].chave not in vistos:
            vistos.add(us[0].chave)
            docs.append(documento_da_unidade(us[0]))
        for u in us:
            if any(r.texto_marcado == u.texto_marcado for r in regras_por_doc[a]) and u.chave not in vistos:
                vistos.add(u.chave)
                docs.append(documento_da_unidade(u))
    analise.documentos = docs
    dados["resultado_texto"] = texto_da_reconciliacao(dados)
    analise.bloco = _bloco_reconciliacao(dados)
    return analise


def texto_da_reconciliacao(d: Dict[str, Any]) -> str:
    """O resultado como texto: o que o modelo lê (e cita como RESULTADO_DA_RECONCILIACAO)."""
    linhas = []
    for p in d.get("planilhas") or []:
        col = p.get("colunas") or {}
        linhas.append(f"Planilha {p['planilha']}: {p['linhas_verificadas']} de {p['linhas_total']} linhas conferidas.")
        if p.get("filtro"):
            f = p["filtro"]
            linhas.append(f"Só as linhas com {f['coluna']} = {f['valor']}; {f['linhas_excluidas']} linha(s) de outro(s) documento(s) ficaram fora.")
        linhas.append("Colunas usadas: " + ", ".join(f"{_ROTULO_COLUNA.get(k, k)} = {v}" for k, v in col.items() if v) + ".")
        rn = p.get("resumo_numerico") or {}
        partes_rn = []
        if rn.get("soma_valores") is not None:
            partes_rn.append(f"soma dos {rn.get('linhas_com_valor', p['linhas_verificadas'])} pagamento(s) = {reais(rn['soma_valores'])}")
        if rn.get("data_min") and rn.get("data_max"):
            partes_rn.append(f"período = {data_texto(rn['data_min'])} a {data_texto(rn['data_max'])}")
        if partes_rn:
            linhas.append("Totais apurados nas linhas conferidas: " + "; ".join(partes_rn) + ".")
        divergentes = {x["regra"]: x for x in p.get("divergencias") or []}
        nao_aplic = {x["regra"]: x for x in p.get("nao_aplicadas") or []}
        for r in p.get("regras") or []:
            onde = f" ({r['arquivo']}, página {r['pagina']})" if r.get("arquivo") else f" ({r['origem']})"
            if r["id"] in divergentes:
                estado = "DIVERGE — " + divergentes[r["id"]]["resumo"]
            elif r["id"] in nao_aplic:
                estado = "não aplicada — " + nao_aplic[r["id"]]["motivo"]
            else:
                estado = "sem divergência (conformidade confirmada por código)"
            linhas.append(f"{r['id']} {_ROTULO_REGRA.get(r['tipo'], r['tipo'])}: {r['descricao']}{onde}: {estado}.")
        if not divergentes and p.get("linhas_verificadas", 0) > 0:
            linhas.append(
                f"Resultado geral em {p['planilha']}: TODAS as {len(p.get('regras') or [])} regra(s) foram "
                f"verificadas em 100% das {p['linhas_verificadas']} linha(s) e NENHUMA divergência foi encontrada "
                "(CONFORMIDADE TOTAL — declare estado EVIDENCIA_DIRETA confirmando a conformidade)."
            )
    return "\n".join(linhas)


def _bloco_reconciliacao(d: Dict[str, Any]) -> str:
    idents = d.get("identificadores") or {}
    docs_desc = []
    for nome in d.get("documentos") or []:
        ident = idents.get(nome)
        docs_desc.append(f"{nome} (identificador {ident})" if ident else nome)
    return "\n".join([
        "",
        "========================= RECONCILIAÇÃO EM LOTE =========================",
        "O sistema JÁ identificou o(s) documento(s) "
        + (_lista(docs_desc) if docs_desc else "(nenhum documento com regra reconhecível)")
        + ", extraiu suas regras por código e aplicou cada uma a TODAS as linhas da planilha. O resultado, calculado por código:",
        d.get("resultado_texto") or "",
        "",
        "Isto é um fato apurado pelo sistema — o documento e a planilha JÁ estão no contexto e já foram reconciliados.",
        "- NÃO declare ABSTENCAO nem afirme que o contrato/documento não consta no contexto.",
        "- O cálculo já foi feito: nunca refaça a conta nem altere os números.",
        "- No \"parecer\", use \"estado\": \"EVIDENCIA_DIRETA\" e indique de forma objetiva quais regras divergem, os valores principais e quantas linhas foram afetadas (ou confirme a conformidade se não houver divergências).",
        f"- Para citar o resultado calculado, use \"arquivo\": \"{ARQUIVO_RECONCILIACAO}\" e \"pagina\": 0.",
        "- O sistema já registra cada divergência em \"desvios_materiais\"; não as repita lá.",
        "==========================================================================",
    ])


def _aplicar_reconciliacao(d: Dict[str, Any], desvios, ajustes, extras, contexto) -> None:
    from ai_engine.parecer import DesvioVerificado, Localizacao

    for p in d.get("planilhas") or []:
        regras = {r["id"]: r for r in p.get("regras") or []}
        for div in p.get("divergencias") or []:
            r = regras.get(div["regra"]) or {}
            onde = (f"{r['arquivo']}, página {r['pagina']}, {_encurtar(r.get('rotulo') or '', 60)}" if r.get("arquivo")
                    else ("dada na pergunta" if r.get("origem") == "pergunta" else "verificação padrão do sistema"))
            descricao = (f"{p['planilha']}: {div['resumo']}. Regra {r.get('id')} — {_ROTULO_REGRA.get(r.get('tipo'), r.get('tipo'))}: "
                         f"{r.get('descricao')} ({onde}).")
            if r.get("origem") == "documento" and r.get("trecho"):
                loc, arquivo, pagina = _localizar(r["trecho"], r["arquivo"], r.get("pagina"), r.get("texto_marcado") or "")
                desvios.append(DesvioVerificado(tipo=TIPO_RECONCILIACAO, descricao=descricao, arquivo=arquivo,
                                                pagina=pagina, trecho_citado=r["trecho"], verificacao=loc, origem="sistema"))
            else:
                desvios.append(DesvioVerificado(tipo=TIPO_RECONCILIACAO, descricao=descricao, arquivo=p["planilha"],
                                                verificacao=Localizacao(situacao="sem_trecho", arquivo_declarado=p["planilha"]),
                                                origem="sistema"))
        for x in p.get("nao_aplicadas") or []:
            ajustes.append(f"Reconciliação: a regra {x['regra']} ({_ROTULO_REGRA.get(x['tipo'], x['tipo'])}) não foi aplicada a "
                           f"{p['planilha']}: {x['motivo']}.")
    if not d.get("documentos"):
        ajustes.append("Reconciliação: nenhum documento da auditoria tem regra reconhecível pelo sistema (valor global, "
                       "parcelas, vigência, valor máximo); só a verificação padrão de duplicidade foi aplicada.")
    # O modelo repete a divergência que o sistema já registrou — citando o
    # resultado, ou citando a própria cláusula da regra (ao vivo, 21/11/2026: as
    # 4 regras divergentes viraram 4 "não conformidades" com o trecho da cláusula).
    trechos_das_regras = [r.get("trecho") or "" for p in d.get("planilhas") or [] for r in p.get("regras") or []
                          if r.get("origem") == "documento"]
    repetidos = [x for x in desvios if x.origem == "modelo" and (
        (x.arquivo or "") == ARQUIVO_RECONCILIACAO
        or (x.tipo in ("NAO_CONFORMIDADE", "LACUNA") and x.verificacao.situacao == "sem_trecho")
        or any(_dentro(x, t) for t in trechos_das_regras))]
    for x in repetidos:
        desvios.remove(x)
    if repetidos:
        ajustes.append(f"Desvios Materiais: {_plural(len(repetidos), 'divergência repetida', 'divergências repetidas')} pelo modelo "
                       "a partir do resultado da reconciliação saiu(íram): o sistema já a(s) registra, com a regra e as linhas.")
    # A conclusão pode omitir uma regra (ao vivo: a duplicidade da NF-1004 ficou de
    # fora). A lista do que diverge, apurada por código, fica colada à conclusão.
    for p in d.get("planilhas") or []:
        regras = {r["id"]: r for r in p.get("regras") or []}
        divergentes = []
        for x in p.get("divergencias") or []:
            ls = x.get("linhas") or []
            if len(ls) <= 20:
                nums = ", ".join(str(l["linha"]) for l in ls)
            else:
                nums = ", ".join(str(l["linha"]) for l in ls[:20]) + f"... (+{len(ls) - 20}; total {len(ls)})"
            divergentes.append(
                f"{x['regra']} {_ROTULO_REGRA.get(regras.get(x['regra'], {}).get('tipo'), '').lower()} "
                f"(linha{'s' if len(ls) > 1 else ''} {nums})"
            )
        resumo = ("; ".join(divergentes) if divergentes else "nenhuma regra diverge")
        ajustes.insert(0, f"Reconciliação conferida pelo sistema em {p['planilha']} ({p['linhas_verificadas']} linhas): "
                          f"{resumo}. Se a conclusão acima omitir alguma, vale esta lista.")


def _palavras_normalizadas(texto: str) -> str:
    return " ".join(palavras(texto or ""))


def _dentro(desvio, texto: str) -> bool:
    """O trecho (conferido) do desvio do modelo está dentro de `texto` — é o mesmo lugar que um achado do sistema."""
    if not texto or desvio.verificacao.situacao not in ("conferido", "local_corrigido"):
        return False
    trecho = _palavras_normalizadas(desvio.verificacao.trecho_localizado or desvio.trecho_citado or "")
    alvo = _palavras_normalizadas(texto)
    return len(trecho) >= 12 and (trecho in alvo or alvo in trecho)


def _secao_reconciliacao(d: Dict[str, Any]) -> List[str]:
    linhas = ["", "## Reconciliação em lote", ""]
    for p in d.get("planilhas") or []:
        col = p.get("colunas") or {}
        cabeca = f"{p['planilha']}: {p['linhas_verificadas']} de {p['linhas_total']} linhas conferidas"
        if p.get("filtro"):
            f = p["filtro"]
            cabeca += f" ({f['coluna']} = {f['valor']}; {f['linhas_excluidas']} linha(s) de outro documento fora)"
        cabeca += ". Colunas: " + ", ".join(f"{_ROTULO_COLUNA.get(k, k)} = “{v}”" for k, v in col.items() if v) + "."
        linhas += [cabeca, ""]
        divergentes = {x["regra"]: x for x in p.get("divergencias") or []}
        nao_aplic = {x["regra"]: x for x in p.get("nao_aplicadas") or []}
        for r in p.get("regras") or []:
            onde = (f"{r['arquivo']} — Página {r['pagina']}" if r.get("arquivo")
                    else ("pergunta" if r.get("origem") == "pergunta" else "sistema"))
            item = f"- {r['id']} · {_ROTULO_REGRA.get(r['tipo'], r['tipo'])} ({onde}): {r['descricao']} — "
            if r["id"] in divergentes:
                item += f"**diverge**: {divergentes[r['id']]['resumo']}"
            elif r["id"] in nao_aplic:
                item += f"não aplicada: {nao_aplic[r['id']]['motivo']}"
            else:
                item += "sem divergência"
            linhas.append(item)
        linhas.append("")
    return linhas[:-1] if linhas and linhas[-1] == "" else linhas


# ======================================================================
# #4 — Documento x documento-modelo
# ======================================================================


def _preparar_comparacao(pergunta: str, escopo, papeis_escolhidos, perfil_acesso: Optional[str] = None) -> Optional[Analise]:
    arquivos = [a for a in arquivos_indexados(escopo, perfil_acesso=perfil_acesso)]
    papeis = papeis_do_acervo(arquivos, papeis_escolhidos)
    citados = arquivos_mencionados(pergunta, arquivos)
    candidatos = citados if len(citados) >= 2 else (arquivos if len(arquivos) == 2 else citados)
    refs = _texto_dos_arquivos(papeis, REFERENCIA, candidatos)
    exams = _texto_dos_arquivos(papeis, EXAMINADO, candidatos)
    dados: Dict[str, Any] = {"tipo": COMPARACAO, "papeis": papeis.como_dict()}
    analise = Analise(COMPARACAO, dados)
    if len(refs) == 1 and len(exams) == 1:
        modelo, examinado = refs[0], exams[0]
    elif len(candidatos) == 2 and len(refs) != 1:
        # Os dois com o mesmo papel: vale o que se declara modelo no título.
        por_titulo = [p.arquivo for p in papeis.itens if p.arquivo in candidatos and p.origem == "titulo"]
        if len(por_titulo) != 1:
            if not pede_comparacao(pergunta) or not citados:
                return None
            analise.sem_modelo = _parecer_do_sistema(
                analise, f"A pergunta compara {_lista(candidatos)}, mas os dois têm o mesmo papel na auditoria "
                         f"({descrever_papeis(papeis, candidatos)}). Marque qual deles é o documento-modelo (referência).",
                "Falta saber qual documento é o modelo.")
            return analise
        modelo = por_titulo[0]
        examinado = next(a for a in candidatos if a != modelo)
    else:
        if not citados:
            return None  # "compare" sem dois documentos determinados: segue como consulta comum
        analise.sem_modelo = _parecer_do_sistema(
            analise, "Para comparar seção a seção o sistema precisa de exatamente um documento-modelo e um examinado. "
                     f"A pergunta cita {_lista(citados) or 'nenhum documento'}; papéis: {descrever_papeis(papeis, citados or arquivos)}. "
                     "Cite os dois documentos pelo nome na pergunta.",
            "Os documentos da comparação não ficaram determinados.")
        return analise

    um, ue = unidades_do_arquivo(modelo), unidades_do_arquivo(examinado)
    c = comparar_documentos(um, ue, modelo, examinado)
    dados.update(referencia=modelo, examinado=examinado, comparacao=c.como_dict())
    vistos, docs = set(), []
    secoes = [s for p in c.pares for s in (p.modelo, p.examinado)] + c.ausentes + c.adicionais
    for s in secoes:
        for u in s.unidades:
            if u.chave not in vistos:
                vistos.add(u.chave)
                docs.append(documento_da_unidade(u))
    analise.documentos = docs
    if not c.secoes_modelo:
        analise.sem_modelo = _parecer_do_sistema(
            analise, f"O sistema não reconheceu seções (cláusulas, capítulos, seções numeradas) em {modelo}; sem elas, "
                     "não há como comparar seção a seção.", "O documento-modelo não tem seções reconhecíveis.")
        return analise
    analise.bloco = _bloco_comparacao(dados)
    return analise


def _bloco_comparacao(d: Dict[str, Any]) -> str:
    c = d["comparacao"]
    linhas = [
        "",
        "==================== COMPARAÇÃO COM O DOCUMENTO-MODELO ====================",
        f"O sistema cortou, por código, o documento-modelo ({d['referencia']}, {c['secoes_modelo']} seções) e o examinado "
        f"({d['examinado']}, {c['secoes_examinado']} seções) em seções e as pareou pelo título:",
    ]
    for p in c["pares"]:
        extra = f"; números do modelo ausentes no examinado: {', '.join(p['numeros_ausentes'])}" if p["numeros_ausentes"] else ""
        ordem = "; FORA DA ORDEM do modelo" if p["fora_de_ordem"] else ""
        linhas.append(f"  - \"{p['modelo']['titulo']}\" ↔ \"{p['examinado']['titulo']}\"{extra}{ordem}")
    for s in c["ausentes"]:
        linhas.append(f"  - \"{s['titulo']}\" (página {s['pagina']} do modelo): AUSENTE no examinado")
    for s in c["adicionais"]:
        linhas.append(f"  - \"{s['titulo']}\": só no examinado (não existe no modelo)")
    linhas += [
        "Os trechos das seções dos dois documentos estão no CONTEXTO abaixo.",
        "",
        "Isto é um fato apurado pelo sistema. Portanto:",
        "- O sistema já registra as seções ausentes e os números divergentes em \"desvios_materiais\"; não os repita.",
        "- Compare o CONTEÚDO de cada par de seções: se o examinado não diz o que a seção do modelo exige ou diz algo",
        "  diferente, registre em \"desvios_materiais\" uma \"NAO_CONFORMIDADE\" com o trecho literal do examinado.",
        "- No \"parecer\", diga se o examinado segue o modelo e o que falta ou diverge.",
        "==========================================================================",
    ]
    return "\n".join(linhas)


def _aplicar_comparacao(d: Dict[str, Any], desvios, ajustes, extras, contexto) -> None:
    from ai_engine.parecer import DesvioVerificado

    c = d.get("comparacao") or {}
    for s in c.get("ausentes") or []:
        trecho = _primeira_frase(s)
        loc, arquivo, pagina = _localizar(trecho, s["arquivo"], s.get("pagina"), s.get("texto_marcado") or "", s.get("paginas") or [])
        desvios.append(DesvioVerificado(
            tipo=TIPO_SECAO_AUSENTE,
            descricao=f"A seção \"{s['titulo']}\" do documento-modelo {d.get('referencia')} não tem correspondente em "
                      f"{d.get('examinado')}.",
            arquivo=arquivo, pagina=pagina, trecho_citado=trecho, verificacao=loc, origem="sistema"))
    for p in c.get("pares") or []:
        if not p.get("numeros_ausentes"):
            continue
        s = p["examinado"]
        trecho = _primeira_frase(s)
        loc, arquivo, pagina = _localizar(trecho, s["arquivo"], s.get("pagina"), s.get("texto_marcado") or "", s.get("paginas") or [])
        desvios.append(DesvioVerificado(
            tipo=TIPO_SECAO_DIVERGENTE,
            descricao=f"Na seção \"{s['titulo']}\" o examinado não traz {', '.join(p['numeros_ausentes'])}, que a seção "
                      f"\"{p['modelo']['titulo']}\" do documento-modelo traz.",
            arquivo=arquivo, pagina=pagina, trecho_citado=trecho, verificacao=loc, origem="sistema"))
    # O modelo repete a seção ausente (citando o título dela no modelo) e a adicional
    # (citando-a no examinado): é o mesmo achado do sistema (ao vivo, 21/11/2026).
    secoes_do_sistema = (c.get("ausentes") or []) + (c.get("adicionais") or [])
    repetidos = [x for x in desvios if x.origem == "modelo" and any(_dentro(x, s.get("texto") or "") for s in secoes_do_sistema)]
    for x in repetidos:
        desvios.remove(x)
    if repetidos:
        ajustes.append(f"Desvios Materiais: {_plural(len(repetidos), 'desvio do modelo repetia', 'desvios do modelo repetiam')} "
                       "a seção ausente ou adicional que o sistema já registra e saiu(íram).")
    fora = [p for p in c.get("pares") or [] if p.get("fora_de_ordem")]
    if fora:
        ajustes.append("Comparação: " + _plural(len(fora), "seção está", "seções estão") + " fora da ordem do documento-modelo: "
                       + "; ".join(f"\"{p['examinado']['titulo']}\"" for p in fora) + ".")
    if c.get("adicionais"):
        ajustes.append("Comparação: o examinado tem " + _plural(len(c["adicionais"]), "seção", "seções") + " que o modelo não tem: "
                       + "; ".join(f"\"{s['titulo']}\"" for s in c["adicionais"]) + ".")


def _primeira_frase(s: Dict[str, Any]) -> str:
    from data_processing.unidades import frases

    texto = s.get("texto") or ""
    corpo = texto[len(s["titulo"]):].strip() if texto.startswith(s["titulo"]) else texto
    primeira = (frases(corpo) or [corpo])[0]
    return f"{s['titulo']} {primeira}".strip()[:300]


def _secao_comparacao(d: Dict[str, Any]) -> List[str]:
    c = d.get("comparacao") or {}
    if not c:
        return []
    linhas = ["", "## Comparação com o documento-modelo", "",
              f"{d.get('examinado')} comparado a {d.get('referencia')}: {c.get('secoes_modelo')} seções no modelo, "
              f"{c.get('secoes_examinado')} no examinado; {_plural(len(c.get('pares') or []), 'par', 'pares')}, "
              f"{_plural(len(c.get('ausentes') or []), 'ausente', 'ausentes')}, "
              f"{_plural(len(c.get('adicionais') or []), 'adicional', 'adicionais')}.", ""]
    for p in c.get("pares") or []:
        item = f"- {p['modelo']['titulo']} ↔ {p['examinado']['titulo']} — texto {str(p['semelhanca_texto']).replace('.', ',')} semelhante"
        if p.get("numeros_ausentes"):
            item += f" · **números do modelo ausentes**: {', '.join(p['numeros_ausentes'])}"
        if p.get("fora_de_ordem"):
            item += " · fora da ordem do modelo"
        linhas.append(item)
    for s in c.get("ausentes") or []:
        linhas.append(f"- {s['titulo']} — **ausente no examinado**")
    for s in c.get("adicionais") or []:
        linhas.append(f"- (só no examinado) {s['titulo']} — adicional")
    return linhas


# ======================================================================
# Despacho (usado por `ai_engine/parecer.py` e pela reexecução)
# ======================================================================

_APLICAR: Dict[str, Callable] = {
    COMPLETUDE: _aplicar_completude, EXIGENCIAS: _aplicar_exigencias,
    RECONCILIACAO: _aplicar_reconciliacao, COMPARACAO: _aplicar_comparacao,
}
_SECAO: Dict[str, Callable] = {
    COMPLETUDE: _secao_completude, EXIGENCIAS: _secao_exigencias,
    RECONCILIACAO: _secao_reconciliacao, COMPARACAO: _secao_comparacao,
}


def aplicar_analise(dados: Optional[Dict[str, Any]], desvios, ajustes, extras, contexto) -> Optional[Dict[str, Any]]:
    """Os achados do sistema sobre a saída do modelo. Devolve o `dados` atualizado (uma cópia)."""
    if not isinstance(dados, dict) or dados.get("tipo") not in _APLICAR:
        return None
    dados = deepcopy(dados)
    _APLICAR[dados["tipo"]](dados, desvios, ajustes, extras, contexto)
    return limpar(dados)


def secao_da_analise(dados: Optional[Dict[str, Any]]) -> List[str]:
    if not isinstance(dados, dict) or dados.get("tipo") not in _SECAO:
        return []
    return _SECAO[dados["tipo"]](dados)


def contexto_extra(dados: Optional[Dict[str, Any]]) -> list:
    """Trechos que entram no contexto além dos documentos (o resultado da reconciliação)."""
    from ai_engine.parecer import TrechoContexto

    if isinstance(dados, dict) and dados.get("tipo") == RECONCILIACAO and dados.get("resultado_texto"):
        return [TrechoContexto(arquivo=ARQUIVO_RECONCILIACAO, conteudo=dados["resultado_texto"])]
    return []


def limpar(dados: Dict[str, Any]) -> Dict[str, Any]:
    """Tira os campos internos (prefixo `_`) antes de gravar no parecer."""
    for o in dados.get("ocorrencias") or []:
        o.pop("_doc", None)
    return dados


def papeis_escolhidos_de(dados: Optional[Dict[str, Any]]) -> Dict[str, str]:
    """Os papéis que o AUDITOR escolheu, gravados no parecer (a reexecução os reaplica)."""
    return {p["arquivo"]: p["papel"] for p in (dados or {}).get("papeis") or []
            if isinstance(p, dict) and p.get("origem") == "auditor"}


def preparar_analise_segura(pergunta: str, escopo=None, papeis_escolhidos=None, perfil_acesso: Optional[str] = None):
    """`(analise, falha)`: a falha da análise não vira consulta comum em silêncio — vira aviso no parecer."""
    try:
        return preparar_analise(pergunta, escopo, papeis_escolhidos, perfil_acesso=perfil_acesso), None
    except Exception as e:
        print(f"[analises] FALHA ao preparar a análise: {type(e).__name__}: {e}")
        return None, (f"A pergunta pede uma análise do acervo inteiro (varredura, exigências ou reconciliação), mas ela "
                      f"falhou ({type(e).__name__}: {e}). Esta resposta usa a busca comum, que NÃO é exaustiva.")
