"""
Validacao AO VIVO do diferencial #2 (vigencia temporal), com Ollama real, pelo
mesmo gerador SSE que a tela consome (`routes.chat_stream`).

Cada cenario tem resultado conhecido de antemao (o corpus sintetico de
`tools/gerar_corpus_validacao.py` tem uma Resolucao revogada em 15/03/2020 por
outra, em vigor desde 01/04/2020, e um contrato que vence em 31/12/2025) e e
conferido pela ESTRUTURA do parecer -- situacao de cada documento, desvios do
sistema, trecho conferido com coordenadas, versao trazida ao contexto -- e nao
so pelo texto do modelo, que e probabilistico. O texto entra como conferencia
leve (regex), separada.

So roda contra um acervo ISOLADO: se qualquer pasta de dados apontar para o
`data/` do repositorio o script se recusa. Preparacao (a partir de backend/):

    python -m tools.gerar_corpus_validacao --destino <tmp>/raw_pdfs
    # variaveis de ambiente, TODAS apontando para <tmp>:
    #   DATA_DIR=<tmp>/raw_pdfs CHROMA_PERSIST_DIR=<tmp>/chroma PARENT_STORE_DIR=<tmp>/pais
    #   COORD_STORE_DIR=<tmp>/coords INGEST_JOURNAL_DIR=<tmp>/journal AUDIT_LOG_DIR=<tmp>/logs
    #   STRUCTURED_DATA_DIR=<tmp>/estruturados
    python -m tools.reindex          # indexa o corpus no indice isolado
    python -m tools.validar_vigencia [--so A,C] [--saida resultado.json]
"""

import argparse
import asyncio
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

ANTIGA = "RESOLUCAO_CFC_1203_2009.pdf"
NOVA = "RESOLUCAO_CFC_1599_2020.pdf"
CONTRATO = "CONTRATO_045_2024.pdf"
EDITAL = "EDITAL_PREGAO_12_2024.pdf"
TODOS = [ANTIGA, NOVA, CONTRATO, EDITAL]


def _recusar_acervo_real():
    from core.config import settings

    dados_reais = os.path.abspath(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "..", "data"))
    for nome in ("DATA_DIR", "CHROMA_PERSIST_DIR", "PARENT_STORE_DIR", "COORD_STORE_DIR",
                 "INGEST_JOURNAL_DIR", "AUDIT_LOG_DIR", "STRUCTURED_DATA_DIR"):
        caminho = os.path.abspath(getattr(settings, nome))
        if caminho == dados_reais or caminho.startswith(dados_reais + os.sep):
            raise SystemExit(f"recusado: {nome}={caminho} está dentro de {dados_reais} (o acervo real). "
                             "Esta validação roda só em acervo isolado (ver o texto do módulo).")


# ---------------------------------------------------------------- consulta


async def consultar(routes, ChatRequest, pergunta, escopo, data_referencia=None):
    req = ChatRequest(question=pergunta, history=[{"role": "user", "content": pergunta}],
                      documentos=escopo, data_referencia=data_referencia)
    resp = routes.chat_stream(req)
    t0 = time.perf_counter()
    buffer, final, erro = "", None, None
    async for bloco in resp.body_iterator:
        buffer += bloco if isinstance(bloco, str) else bloco.decode()
        partes = buffer.split("\n\n")
        buffer = partes.pop()
        for parte in partes:
            if parte.startswith("data:"):
                ev = json.loads(parte[5:].strip())
                if ev["type"] == "done":
                    final = ev
                elif ev["type"] == "error":
                    erro = ev.get("detail")
    return {"t": round(time.perf_counter() - t0, 1), "erro": erro, "final": final}


# ---------------------------------------------------------------- conferencias


def vig(p):
    return (p or {}).get("vigencia") or {}


def item(p, arquivo):
    return next((i for i in vig(p).get("itens", []) if i["arquivo"] == arquivo), None)


def desvios_vig(p, arquivo=None):
    return [d for d in (p or {}).get("desvios_materiais", [])
            if d["tipo"] == "NORMA_FORA_DE_VIGENCIA" and (arquivo is None or d.get("arquivo") == arquivo)]


def fontes(final):
    return [f["filename"] for f in (final or {}).get("sources", [])]


def _c(nome, ok, detalhe=""):
    return {"conferencia": nome, "ok": bool(ok), "detalhe": detalhe}


def secao_parecer(final):
    """Só a conclusão do modelo ("## Parecer"): o resto da resposta tem texto do SISTEMA (desvios, verificação)."""
    resposta = (final or {}).get("answer", "")
    m = re.search(r"## Parecer\s*(.*?)(?:\n\*\*Estado|\n## )", resposta, re.S)
    return m.group(1) if m else resposta


def texto_cita(final, padrao):
    return bool(re.search(padrao, secao_parecer(final), re.I))


def cenario_a(p, f):
    d = desvios_vig(p, ANTIGA)
    return [
        _c("data de referência = 20/05/2021, da pergunta", vig(p).get("data_referencia") == "2021-05-20" and vig(p).get("origem") == "pergunta"),
        _c("1203 revogada, com a 1599 do acervo como sucessora",
           (item(p, ANTIGA) or {}).get("situacao") == "revogado" and (item(p, ANTIGA) or {}).get("sucessora") == NOVA),
        _c("desvio do sistema sobre a 1203", len(d) >= 1 and d[0]["origem"] == "sistema"),
        _c("trecho da revogação conferido e com coordenadas para o PDF",
           bool(d) and d[0]["verificacao"]["situacao"] == "conferido" and len(d[0]["verificacao"]["coordenadas"]) > 0,
           (d[0]["trecho_citado"] if d else "")),
        _c("a versão em vigor (1599) está no contexto", NOVA in fontes(f), str(fontes(f))),
        _c("nenhum desvio de vigência sobre a 1599", not desvios_vig(p, NOVA)),
        _c("a ressalva de vigência está na verificação automática, sob a conclusão",
           any("o parecer trata de" in a for a in p.get("ajustes", []))),
        _c("[texto] a CONCLUSÃO fala em revogação ou já aplica a norma nova", texto_cita(f, r"revogad|1\.?599|substitu|vigor")),
    ]


def cenario_b(p, f):
    return [
        _c("data de referência = 10/05/2015, da pergunta", vig(p).get("data_referencia") == "2015-05-10" and vig(p).get("origem") == "pergunta"),
        _c("1203 em vigor naquela data", (item(p, ANTIGA) or {}).get("situacao") == "vigente", str(item(p, ANTIGA))),
        _c("nenhum desvio de vigência sobre a 1203", not desvios_vig(p, ANTIGA)),
        _c("nenhuma troca de versão", vig(p).get("versoes") == []),
        _c("[texto] a resposta NÃO diz que a norma está revogada sem ressalva de data",
           not texto_cita(f, r"(est[aá]|foi) revogad[ao] (?!em|a partir)")),
    ]


def cenario_c(p, f):
    d = desvios_vig(p, ANTIGA)
    return [
        _c("sem data informada: vale hoje", vig(p).get("origem") == "hoje"),
        _c("1203 revogada", (item(p, ANTIGA) or {}).get("situacao") == "revogado"),
        _c("desvio do sistema registrado e diz que nenhuma data foi informada",
           bool(d) and "Nenhuma data de transação foi informada" in d[0]["descricao"]),
        _c("a versão em vigor (1599) está no contexto", NOVA in fontes(f), str(fontes(f))),
        _c("[texto] a CONCLUSÃO diz que foi revogada pela 1.599/2020", texto_cita(f, r"revogad") and texto_cita(f, r"1\.?599")),
    ]


def cenario_d(p, f):
    d = desvios_vig(p, CONTRATO)
    return [
        _c("data de referência = 15/03/2026", vig(p).get("data_referencia") == "2026-03-15"),
        _c("contrato com vigência encerrada", (item(p, CONTRATO) or {}).get("situacao") == "encerrado", str(item(p, CONTRATO))),
        _c("desvio com a cláusula de vigência conferida", bool(d) and d[0]["verificacao"]["situacao"] == "conferido",
           (d[0]["trecho_citado"] if d else "")),
        _c("[texto] a CONCLUSÃO menciona o fim da vigência", texto_cita(f, r"31/12/2025|31 de dezembro de 2025")),
    ]


def cenario_e(p, f):
    return [
        _c("sem data informada: vale hoje", vig(p).get("origem") == "hoje"),
        _c("contrato encerrado hoje, mas SEM desvio (ninguém disse a data da transação)",
           (item(p, CONTRATO) or {}).get("situacao") == "encerrado" and not desvios_vig(p, CONTRATO)),
        _c("aviso na verificação automática", any(a.startswith("Vigência encerrada") for a in p.get("ajustes", []))),
        _c("[texto] a resposta cita 31/12/2025", texto_cita(f, r"31/12/2025|31 de dezembro de 2025")),
    ]


def cenario_f(p, f):
    d = desvios_vig(p, ANTIGA)
    return [
        _c("só a 1203 no recorte da auditoria", set(fontes(f)) == {ANTIGA}, str(fontes(f))),
        _c("1203 revogada, sem sucessora no recorte", (item(p, ANTIGA) or {}).get("situacao") == "revogado" and (item(p, ANTIGA) or {}).get("sucessora") is None),
        _c("o desvio diz que a norma revogadora não consta no acervo", bool(d) and "não consta no acervo" in d[0]["descricao"]),
        _c("nenhuma troca de versão", vig(p).get("versoes") == []),
    ]


def cenario_g(p, f):
    return [
        _c("abstenção ou citação inexistente, como antes", p["estado"] == "ABSTENCAO" or any(d["tipo"] == "CITACAO_INEXISTENTE" for d in p["desvios_materiais"])),
        _c("nenhum desvio de vigência sobre documento de que o parecer não trata", not desvios_vig(p)),
        _c("nenhuma ressalva de vigência na verificação automática", not any("Vigência" in a for a in p.get("ajustes", []))),
    ]


CENARIOS = {
    "A": ("Em 20/05/2021, o que a Resolução CFC nº 1.203/2009 exige do auditor sobre ceticismo profissional?",
          TODOS, None, cenario_a),
    "B": ("Em 10/05/2015, o que a Resolução CFC nº 1.203/2009 exige do auditor sobre ceticismo profissional?",
          TODOS, None, cenario_b),
    "C": ("A Resolução CFC nº 1.203/2009 ainda está em vigor?", TODOS, None, cenario_c),
    "D": ("Em 15/03/2026, qual é o prazo de vigência do contrato 045/2024?", TODOS, None, cenario_d),
    "E": ("Qual é o prazo de vigência do contrato 045/2024?", TODOS, None, cenario_e),
    "F": ("Em 20/05/2021, o que a Resolução CFC nº 1.203/2009 exige do auditor sobre ceticismo profissional?",
          [ANTIGA], None, cenario_f),
    "G": ("O que a Resolução CFC nº 9.999/2099 determina sobre o rodízio de auditores?", TODOS, None, cenario_g),
}


async def executar(ids, saida):
    from api import routes
    from api.models import ChatRequest
    from core.config import settings
    from data_processing.reproducibility import reexecutar_consulta

    print(f"modelo: {settings.OLLAMA_LLM_MODEL}  acervo isolado: {settings.PARENT_STORE_DIR}", flush=True)
    resultados, consultas = [], {}
    for cid in ids:
        pergunta, escopo, dataref, confere = CENARIOS[cid]
        r = await consultar(routes, ChatRequest, pergunta, escopo, dataref)
        if r["erro"] or not r["final"]:
            print(f"[{cid}] ERRO: {r['erro']}", flush=True)
            resultados.append({"id": cid, "pergunta": pergunta, "erro": r["erro"]})
            continue
        final = r["final"]
        parecer = final.get("parecer") or {}
        conferencias = confere(parecer, final)
        consultas[cid] = final.get("query_id")
        ok = all(c["ok"] for c in conferencias if not c["conferencia"].startswith("[texto]"))
        print(f"\n[{cid}] {'OK ' if ok else 'ERR'} {r['t']}s  {pergunta}", flush=True)
        for c in conferencias:
            print(f"      {'ok ' if c['ok'] else 'ERR'} {c['conferencia']}" + (f"   <{c['detalhe']}>" if c["detalhe"] and not c["ok"] else ""), flush=True)
        resultados.append({
            "id": cid, "pergunta": pergunta, "t": r["t"], "estrutura_ok": ok, "conferencias": conferencias,
            "vigencia": parecer.get("vigencia"), "fontes": fontes(final),
            "desvios": [{k: d.get(k) for k in ("tipo", "origem", "arquivo", "pagina", "descricao", "trecho_citado")}
                        | {"situacao": d["verificacao"]["situacao"], "caixas": len(d["verificacao"]["coordenadas"])}
                        for d in parecer.get("desvios_materiais", [])],
            "ajustes": parecer.get("ajustes"), "resposta": final.get("answer"), "query_id": final.get("query_id"),
        })

    # Reprodutibilidade: a mesma consulta, reexecutada, tem de levar a mesma vigência.
    if "C" in consultas and consultas["C"]:
        rel = reexecutar_consulta(consultas["C"], modo="mesmo_contexto")
        mantem = "Norma fora de vigência" in rel.resposta_reexecutada
        print(f"\n[reexecução de C, mesmo contexto] {rel.status_determinismo}  "
              f"similaridade {rel.taxa_similaridade}  mantém o desvio de vigência: {mantem}", flush=True)
        resultados.append({"id": "C-reexecucao", "status": rel.status_determinismo,
                           "similaridade": rel.taxa_similaridade, "mantem_o_desvio": mantem})

    if saida:
        with open(saida, "w", encoding="utf-8") as f:
            json.dump(resultados, f, ensure_ascii=False, indent=2)
        print(f"\nresultado gravado em {saida}")
    estrutura = [r for r in resultados if "estrutura_ok" in r]
    print(f"\nestrutura: {sum(r['estrutura_ok'] for r in estrutura)}/{len(estrutura)} cenários")
    return 0 if all(r["estrutura_ok"] for r in estrutura) else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--so", help="cenários a rodar, separados por vírgula (ex.: A,C); padrão: todos")
    ap.add_argument("--saida", help="grava o resultado completo neste JSON")
    args = ap.parse_args()
    _recusar_acervo_real()
    ids = [c.strip().upper() for c in args.so.split(",")] if args.so else list(CENARIOS)
    sys.exit(asyncio.run(executar(ids, args.saida)))


if __name__ == "__main__":
    main()
