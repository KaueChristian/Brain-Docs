"""
Validacao AO VIVO dos diferenciais #1 (completude), #4 (reconciliacao em lote e
comparacao com documento-modelo) e #5 (exigencias nao evidenciadas), com
Ollama real, pelo mesmo gerador SSE que a tela consome. Mesmo acervo isolado e
mesma preparacao de `tools/validar_vigencia.py` -- com a planilha de pagamentos
gerada na pasta STRUCTURED_DATA_DIR:

    python -m tools.gerar_corpus_validacao --destino <tmp>/raw_pdfs --planilhas <tmp>/estruturados
    python -m tools.reindex
    python -m tools.validar_diferenciais [--so C1,E1] [--saida resultado.json]

Gabarito conhecido de antemao (ver o texto de `tools/gerar_corpus_validacao.py`):
- #1: "garantia" esta em 1 dispositivo (contrato, clausula quinta); "fiscalizacao"
  em 20 artigos do edital (6 a 25); a Lei 14.133/2021 em 5 dispositivos de 2
  documentos; "caucao" em nenhum;
- #5: das 8 exigencias do modelo, o relatorio evidencia 5 e NAO evidencia 3 (E3
  independencia, E4 principais assuntos, E8 registro no CRC);
- #4: a planilha diverge do contrato em 5 regras (linhas 4, 6-7, 8-9, 9, 9), e a
  linha 5 e de outro contrato; o relatorio nao tem a secao 3 do modelo e tem uma
  secao que o modelo nao tem.

O que e do CODIGO (varredura, lista de exigencias, regras, divergencias, secoes)
tem de bater exatamente. O que e do MODELO (o julgamento de cada exigencia, o
texto da conclusao) e medido contra o gabarito e marcado "[modelo]"/"[texto]":
nao derruba a estrutura, mas vai para o relatorio tal como saiu.
"""

import argparse
import asyncio
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tools.gerar_corpus_validacao import PLANILHA_PAGAMENTOS  # noqa: E402
from tools.validar_vigencia import ANTIGA, CONTRATO, EDITAL, NOVA, _c, _recusar_acervo_real, consultar, fontes, texto_cita  # noqa: E402

MODELO = "MODELO_RELATORIO_AUDITORIA.pdf"
RELATORIO = "RELATORIO_AUDITORIA_2024.pdf"
SEIS = [EDITAL, CONTRATO, ANTIGA, NOVA, MODELO, RELATORIO]
GABARITO_EXIGENCIAS = {"E1": "evidenciada", "E2": "evidenciada", "E3": "nao_evidenciada", "E4": "nao_evidenciada",
                       "E5": "evidenciada", "E6": "evidenciada", "E7": "evidenciada", "E8": "nao_evidenciada"}


def analise(p):
    return (p or {}).get("analise") or {}


def desvios(p, tipo):
    return [d for d in (p or {}).get("desvios_materiais", []) if d["tipo"] == tipo]


def _destacavel(d):
    return d["verificacao"]["situacao"] in ("conferido", "local_corrigido") and len(d["verificacao"]["coordenadas"]) > 0


# ---------------------------------------------------------------- #1


def cenario_garantia(p, f):
    oc = analise(p).get("ocorrencias", [])
    return [
        _c("análise de completude", analise(p).get("tipo") == "completude"),
        _c("varreu os 6 documentos inteiros", len(analise(p).get("documentos", [])) == 6, str(analise(p).get("unidades_avaliadas"))),
        _c("1 ocorrência: contrato, cláusula quinta, página 2",
           [(o["arquivo"], o["pagina"], o["rotulo"]) for o in oc] == [(CONTRATO, 2, "CLÁUSULA QUINTA - DA GARANTIA")], str(oc)),
        _c("ocorrência destacável no PDF", bool(oc) and len(oc[0]["verificacao"]["coordenadas"]) > 0),
        _c("os 5 sem ocorrência estão ditos", len(analise(p).get("sem_ocorrencia", [])) == 5),
        _c("o contexto do modelo é a ocorrência, e só ela", fontes(f) == [CONTRATO], str(fontes(f))),
        _c("[texto] a conclusão fala da garantia de 5%", texto_cita(f, r"5\s*%|cinco por cento|garantia")),
    ]


def cenario_fiscalizacao(p, f):
    oc = analise(p).get("ocorrencias", [])
    return [
        _c("20 ocorrências, todas do edital (art. 6º a 25º), não as 10 da busca comum",
           [o["rotulo"] for o in oc] == [f"Art. {n}º" for n in range(6, 26)], str([o["rotulo"] for o in oc])),
        _c("restrita ao edital (tipo citado na pergunta)", "tipo citado" in analise(p).get("restricao", "")),
        _c("todas destacáveis no PDF", all(o["verificacao"]["coordenadas"] for o in oc)),
        _c("[texto] a conclusão fala da fiscalização", texto_cita(f, r"fiscaliza")),
    ]


def cenario_lei(p, f):
    oc = analise(p).get("ocorrencias", [])
    return [
        _c("5 dispositivos em 2 documentos citam a Lei 14.133/2021",
           len(oc) == 5 and {o["arquivo"] for o in oc} == {EDITAL, CONTRATO}, str([(o["arquivo"], o["rotulo"]) for o in oc])),
        _c("\"Lei nº 14.133, de 1º de abril de 2021\" casou pela identidade", any(o["termos"] == ["Lei nº 14.133"] for o in oc)),
        _c("[texto] a conclusão cita o edital e o contrato", texto_cita(f, r"edital") and texto_cita(f, r"contrato")),
    ]


def cenario_caucao(p, f):
    return [
        _c("abstenção do sistema, sem chamar o modelo", p["estado"] == "ABSTENCAO" and p["origem"] == "sistema"),
        _c("diz que nenhum dos dispositivos menciona caução e que a varredura é léxica",
           "não encontrou nenhuma ocorrência" in p["parecer"] and "léxica" in p["parecer"]),
        _c("nenhum trecho enviado ao modelo", fontes(f) == []),
    ]


# ---------------------------------------------------------------- #5


def _cenario_exigencias(p, f, escopo_esperado):
    itens = analise(p).get("itens", [])
    res = {it["id"]: (it.get("resultado") or {}).get("situacao") for it in itens}
    achados = desvios(p, "EXIGENCIA_NAO_EVIDENCIADA")
    acertos = sum(res.get(k) == v or (v == "nao_evidenciada" and res.get(k) == "evidencia_nao_localizada")
                  for k, v in GABARITO_EXIGENCIAS.items())
    evidenciadas = [it for it in itens if (it.get("resultado") or {}).get("situacao") == "evidenciada"]
    return [
        _c("análise de exigências: referência = modelo, examinado = relatório",
           analise(p).get("referencias") == [MODELO] and analise(p).get("examinados") == [RELATORIO], str(analise(p).get("referencias"))),
        _c("as 8 exigências do modelo levantadas por código", list(res) == list(GABARITO_EXIGENCIAS), str(list(res))),
        _c("toda 'evidenciada' tem trecho localizado no RELATÓRIO",
           all(it["resultado"]["arquivo"] == RELATORIO and it["resultado"]["verificacao"]["situacao"] in ("conferido", "local_corrigido")
               for it in evidenciadas)),
        _c("cada não evidenciada vira desvio do sistema destacável no MODELO",
           len(achados) == sum(1 for v in res.values() if v in ("nao_evidenciada", "evidencia_nao_localizada"))
           and all(d["arquivo"] == MODELO and _destacavel(d) for d in achados), str([d["trecho_citado"][:40] for d in achados])),
        _c("nenhuma exigência ficou sem avaliação", "nao_avaliada" not in res.values(), str(res)),
        _c(f"[modelo] julgamento contra o gabarito: {acertos}/8", acertos == 8, str(res)),
        _c("[modelo] as 3 lacunas plantadas (E3, E4, E8) apontadas",
           all(res.get(k) in ("nao_evidenciada", "evidencia_nao_localizada") for k in ("E3", "E4", "E8")), str(res)),
        _c("[texto] a conclusão fala do que falta", texto_cita(f, r"independ|principais assuntos|CRC|registro|não (?:evidencia|atende)")),
    ]


def cenario_exigencias_todos(p, f):
    return _cenario_exigencias(p, f, SEIS)


def cenario_exigencias_par(p, f):
    return _cenario_exigencias(p, f, [MODELO, RELATORIO])


def cenario_sem_referencia_definida(p, f):
    return [
        _c("o sistema pede a referência, sem chamar o modelo",
           p["origem"] == "sistema" and "mais de um documento de referência" in p["parecer"]),
    ]


# ---------------------------------------------------------------- #4


GABARITO_PLANILHA = {"LIMITE_TOTAL": [8, 9], "QUANTIDADE_MAXIMA": [9], "DATA_FINAL": [9], "VALOR_DA_PARCELA": [4], "DUPLICIDADE": [6, 7]}


def cenario_planilha(p, f):
    (pl,) = analise(p).get("planilhas", [{}]) or [{}]
    regras = {r["id"]: r["tipo"] for r in pl.get("regras", [])}
    divs = {regras.get(d["regra"]): [l["linha"] for l in d["linhas"]] for d in pl.get("divergencias", [])}
    achados = desvios(p, "DIVERGENCIA_RECONCILIACAO")
    da_clausula = [d for d in achados if d["arquivo"] == CONTRATO]
    return [
        _c("análise de reconciliação, rota HYBRID sem o agente Pandas", analise(p).get("tipo") == "reconciliacao"),
        _c("7 de 8 linhas conferidas; a linha 5 (outro contrato) fora",
           (pl.get("linhas_verificadas"), pl.get("linhas_total")) == (7, 8) and (pl.get("filtro") or {}).get("linhas_excluidas_numeros") == [5]),
        _c("as 5 divergências plantadas, nas linhas certas", divs == GABARITO_PLANILHA, str(divs)),
        _c("5 desvios do sistema; os 4 das cláusulas destacáveis no contrato",
           len(achados) == 5 and len(da_clausula) == 4 and all(_destacavel(d) for d in da_clausula)),
        _c("[texto] a conclusão cita valores ou linhas do resultado", texto_cita(f, r"45\.000|293\.500|NF-1004|linha|15/01/2026|parcela")),
        _c("[texto] a conclusão não inventa número fora do resultado",
           not re.search(r"R\$\s*(?!45\.000|41\.416|248\.500|293\.500|45\.000,02|12\.000)\d[\d.]*,\d{2}", re.sub(r"\s+", " ", f.get("answer", "").split("## Base Normativa")[0]))),
    ]


def cenario_planilha_limite_da_pergunta(p, f):
    (pl,) = analise(p).get("planilhas", [{}]) or [{}]
    perg = [r for r in pl.get("regras", []) if r["origem"] == "pergunta"]
    divs = {d["regra"]: [l["linha"] for l in d["linhas"]] for d in pl.get("divergencias", [])}
    return [
        _c("o limite da pergunta (R$ 42.000,00) virou regra", len(perg) == 1 and perg[0]["parametro"] == 42000.0),
        _c("só a linha 4 passa dele", bool(perg) and divs.get(perg[0]["id"]) == [4], str(divs)),
    ]


def cenario_comparacao(p, f):
    c = analise(p).get("comparacao") or {}
    ausentes = desvios(p, "SECAO_AUSENTE")
    return [
        _c("análise de comparação: modelo × relatório",
           analise(p).get("tipo") == "comparacao" and (analise(p).get("referencia"), analise(p).get("examinado")) == (MODELO, RELATORIO)),
        _c("5 pares, 1 ausente (seção 3), 1 adicional (outros assuntos)",
           len(c.get("pares", [])) == 5 and [s["titulo"] for s in c.get("ausentes", [])] == ["3. PRINCIPAIS ASSUNTOS DE AUDITORIA"]
           and [s["titulo"] for s in c.get("adicionais", [])] == ["5. OUTROS ASSUNTOS"]),
        _c("a seção ausente é desvio do sistema destacável no modelo",
           len(ausentes) == 1 and ausentes[0]["arquivo"] == MODELO and _destacavel(ausentes[0])),
        _c("[modelo] desvios de conteúdo do modelo têm trecho conferido",
           all(d["verificacao"]["situacao"] in ("conferido", "local_corrigido", "sem_trecho")
               for d in p["desvios_materiais"] if d["origem"] == "modelo")),
        _c("[texto] a conclusão diz que falta a seção de principais assuntos", texto_cita(f, r"principais assuntos")),
    ]


# ---------------------------------------------------------------- regressão


def cenario_consulta_comum(p, f):
    return [
        _c("pergunta comum não vira análise", analise(p) == {}),
        _c("[texto] a conclusão cita 31/12/2025", texto_cita(f, r"31/12/2025|31 de dezembro de 2025")),
    ]


CENARIOS = {
    "C1": ("Liste todas as cláusulas que tratam de garantia em todos os documentos desta auditoria.", SEIS + [PLANILHA_PAGAMENTOS], cenario_garantia),
    "C2": ("Quais são todos os dispositivos do edital sobre fiscalização?", SEIS, cenario_fiscalizacao),
    "C3": ("Em todos os documentos, onde aparece a Lei nº 14.133/2021?", SEIS, cenario_lei),
    "C4": ("Liste todas as cláusulas sobre caução.", SEIS, cenario_caucao),
    "E1": ("O relatório de auditoria 2024 atende às exigências do modelo de relatório?", SEIS, cenario_exigencias_todos),
    "E2": ("Quais exigências do modelo não estão evidenciadas no relatório?", [MODELO, RELATORIO], cenario_exigencias_par),
    "E3": ("O contrato atende às exigências?", [EDITAL, CONTRATO, ANTIGA], cenario_sem_referencia_definida),
    "R1": ("Confira todos os pagamentos da planilha contra o contrato 045/2024.", [CONTRATO, EDITAL, PLANILHA_PAGAMENTOS], cenario_planilha),
    "R2": ("Confira todos os pagamentos da planilha acima de R$ 42.000,00 contra o contrato 045/2024.",
           [CONTRATO, PLANILHA_PAGAMENTOS], cenario_planilha_limite_da_pergunta),
    "D1": ("Compare o relatório de auditoria 2024 com o modelo de relatório, seção a seção.", SEIS, cenario_comparacao),
    "N1": ("Qual é o prazo de vigência do contrato 045/2024?", SEIS + [PLANILHA_PAGAMENTOS], cenario_consulta_comum),
}


async def executar(ids, saida):
    from api import routes
    from api.models import ChatRequest
    from core.config import settings
    from data_processing.reproducibility import reexecutar_consulta

    print(f"modelo: {settings.OLLAMA_LLM_MODEL}  acervo isolado: {settings.PARENT_STORE_DIR}", flush=True)
    resultados, consultas = [], {}
    for cid in ids:
        pergunta, escopo, confere = CENARIOS[cid]
        r = await consultar(routes, ChatRequest, pergunta, escopo)
        if r["erro"] or not r["final"]:
            print(f"[{cid}] ERRO: {r['erro']}", flush=True)
            resultados.append({"id": cid, "pergunta": pergunta, "erro": r["erro"]})
            continue
        final = r["final"]
        parecer = final.get("parecer") or {}
        conferencias = confere(parecer, final)
        consultas[cid] = final.get("query_id")
        ok = all(c["ok"] for c in conferencias if not c["conferencia"].startswith(("[texto]", "[modelo]")))
        print(f"\n[{cid}] {'OK ' if ok else 'ERR'} {r['t']}s  {pergunta}", flush=True)
        for c in conferencias:
            print(f"      {'ok ' if c['ok'] else 'ERR'} {c['conferencia']}" + (f"   <{c['detalhe'][:300]}>" if c["detalhe"] and not c["ok"] else ""), flush=True)
        resultados.append({
            "id": cid, "pergunta": pergunta, "t": r["t"], "estrutura_ok": ok, "conferencias": conferencias,
            "fontes": fontes(final), "analise": parecer.get("analise"), "estado": parecer.get("estado"),
            "desvios": [{k: d.get(k) for k in ("tipo", "origem", "arquivo", "pagina", "descricao", "trecho_citado")}
                        | {"situacao": d["verificacao"]["situacao"], "caixas": len(d["verificacao"]["coordenadas"])}
                        for d in parecer.get("desvios_materiais", [])],
            "ajustes": parecer.get("ajustes"), "resposta": final.get("answer"), "query_id": final.get("query_id"),
        })

    for cid in ("E1", "R1", "D1"):
        if consultas.get(cid):
            rel = reexecutar_consulta(consultas[cid], modo="mesmo_contexto")
            print(f"\n[reexecução de {cid}, mesmo contexto] {rel.status_determinismo}  similaridade {rel.taxa_similaridade}", flush=True)
            resultados.append({"id": f"{cid}-reexecucao", "status": rel.status_determinismo, "similaridade": rel.taxa_similaridade})

    if saida:
        with open(saida, "w", encoding="utf-8") as f:
            json.dump(resultados, f, ensure_ascii=False, indent=2)
        print(f"\nresultado gravado em {saida}")
    estrutura = [r for r in resultados if "estrutura_ok" in r]
    print(f"\nestrutura: {sum(r['estrutura_ok'] for r in estrutura)}/{len(estrutura)} cenários")
    return 0 if all(r["estrutura_ok"] for r in estrutura) else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--so", help="cenários a rodar, separados por vírgula (ex.: C1,E1); padrão: todos")
    ap.add_argument("--saida", help="grava o resultado completo neste JSON")
    args = ap.parse_args()
    _recusar_acervo_real()
    ids = [c.strip().upper() for c in args.so.split(",")] if args.so else list(CENARIOS)
    sys.exit(asyncio.run(executar(ids, args.saida)))


if __name__ == "__main__":
    main()
