"""
Validacao AO VIVO do diferencial #5, fatia deterministica (norma citada no
fundamento do parecer e ausente da auditoria), com Ollama real, pelo mesmo
gerador SSE que a tela consome. Mesmo acervo isolado e mesma preparacao de
`tools/validar_vigencia.py` (ver o texto daquele modulo).

Resultado conhecido de antemao no corpus sintetico: o edital (art. 5o) e o
contrato (clausula quinta) remetem a Lei no 14.133/2021, e o edital (art. 1o,
§ 1o) as NBC TA 200 e 240 -- nenhuma delas e documento do acervo. A Resolucao
1.203/2009 remete a 1.599/2020, que E documento do acervo.

Conferido pela ESTRUTURA do parecer. O gatilho depende do trecho que o MODELO
escolhe citar: quando ele nao cita o trecho com a remissao, o cenario diz isso
(nao e falha do sistema), e a conferencia "toda remissao conferida virou achado"
continua valendo.

    python -m tools.validar_ceticismo [--so S1,S3] [--saida resultado.json]
"""

import argparse
import asyncio
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tools.validar_vigencia import (  # noqa: E402
    ANTIGA, CONTRATO, EDITAL, NOVA, TODOS, _c, _recusar_acervo_real, consultar, fontes, texto_cita,
)


def sem_lastro(p):
    return [d for d in (p or {}).get("desvios_materiais", []) if d["tipo"] == "NORMA_CITADA_AUSENTE"]


def bases_conferidas(p):
    return [e for e in (p or {}).get("base_normativa", []) if e["verificacao"]["situacao"] in ("conferido", "local_corrigido")]


def base_cita(p, padrao):
    return any(re.search(padrao, (e["verificacao"].get("trecho_localizado") or e["trecho_citado"]), re.I) for e in bases_conferidas(p))


def achado_sobre(p, padrao):
    return [d for d in sem_lastro(p) if re.search(padrao, d.get("trecho_citado") or d["descricao"], re.I)]


def _desvio_localizado(d):
    return bool(d) and d[0]["verificacao"]["situacao"] in ("conferido", "local_corrigido") and len(d[0]["verificacao"]["coordenadas"]) > 0


def cenario_lei(p, f, padrao_resposta):
    cita = base_cita(p, r"14\.?133")
    d = achado_sobre(p, r"14\.?133")
    return [
        _c("o registro de normas estava disponível e foi gravado no parecer",
           (p.get("normas_do_acervo") or {}).get("arquivos_no_registro", 0) > 0),
        _c("[modelo] a Base Normativa cita um trecho conferido que remete à Lei 14.133/2021", cita),
        _c("se o fundamento remete à Lei, o sistema a aponta UMA vez", (len(d) == 1) if cita else not d,
           str([x.get("trecho_citado") for x in sem_lastro(p)])),
        _c("a citação está localizada no documento, com coordenadas para o PDF", _desvio_localizado(d) if cita else True,
           str(d[0]["verificacao"] if d else "")),
        _c("a descrição diz que não consta nesta auditoria", (not cita) or (bool(d) and "não consta nesta auditoria" in d[0]["descricao"])),
        _c("[texto] a conclusão continua respondendo a pergunta", texto_cita(f, padrao_resposta)),
    ]


def cenario_nbc(p, f):
    cita = base_cita(p, r"NBC\s+TA\s+2[04]0")
    d200, d240 = achado_sobre(p, r"NBC TA 200"), achado_sobre(p, r"NBC TA 240")
    return [
        _c("[modelo] a Base Normativa cita o trecho conferido com as NBC", cita),
        _c("as duas NBC citadas e ausentes viram um achado cada", (len(d200) == 1 and len(d240) == 1) if cita else True,
           str([x.get("trecho_citado") for x in sem_lastro(p)])),
        _c("[texto] a conclusão cita as NBC TA 200 e 240", texto_cita(f, r"NBC\s*TA\s*200") and texto_cita(f, r"NBC\s*TA\s*240")),
    ]


def cenario_revogacao_com_sucessora(p, f):
    return [
        _c("a 1.599/2020 está na auditoria: nenhum achado sobre ela", not achado_sobre(p, r"1\.?599")),
        _c("o desvio de vigência do #2 continua", any(d["tipo"] == "NORMA_FORA_DE_VIGENCIA" for d in p["desvios_materiais"])),
    ]


def cenario_so_a_antiga(p, f):
    return [
        _c("só a 1203 no recorte", set(fontes(f)) == {ANTIGA}, str(fontes(f))),
        _c("a 1.599 fica no desvio de vigência, sem achado duplicado", not achado_sobre(p, r"1\.?599")
           and any(d["tipo"] == "NORMA_FORA_DE_VIGENCIA" and "não consta no acervo" in d["descricao"] for d in p["desvios_materiais"])),
    ]


def cenario_sem_remissao(p, f):
    return [
        _c("fundamento sem remissão a norma: nenhum achado", not sem_lastro(p)),
        _c("[texto] a conclusão cita 31/12/2025", texto_cita(f, r"31/12/2025|31 de dezembro de 2025")),
    ]


def cenario_fora(p, f):
    return [
        _c("abstenção ou citação inexistente, como antes", p["estado"] == "ABSTENCAO" or any(d["tipo"] == "CITACAO_INEXISTENTE" for d in p["desvios_materiais"])),
        _c("nenhum achado de norma citada fora do acervo", not sem_lastro(p)),
    ]


CENARIOS = {
    "S1": ("Quais sanções o edital do pregão 12/2024 prevê para o descumprimento das obrigações?", TODOS,
           lambda p, f: cenario_lei(p, f, r"155.*163|163.*155")),
    "S2": ("Qual percentual de garantia de execução o contrato 045/2024 exige?", TODOS,
           lambda p, f: cenario_lei(p, f, r"5\s*%|cinco por cento")),
    "S3": ("Quais Normas Brasileiras de Contabilidade o edital do pregão eletrônico 12/2024 exige que sejam observadas?",
           TODOS, cenario_nbc),
    "S4": ("A Resolução CFC nº 1.203/2009 ainda está em vigor?", TODOS, cenario_revogacao_com_sucessora),
    "S5": ("A Resolução CFC nº 1.203/2009 ainda está em vigor?", [ANTIGA], cenario_so_a_antiga),
    "S6": ("Qual é o prazo de vigência do contrato 045/2024?", TODOS, cenario_sem_remissao),
    "S7": ("O que a Resolução CFC nº 9.999/2099 determina sobre o rodízio de auditores?", TODOS, cenario_fora),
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
            print(f"      {'ok ' if c['ok'] else 'ERR'} {c['conferencia']}" + (f"   <{c['detalhe']}>" if c["detalhe"] and not c["ok"] else ""), flush=True)
        for d in sem_lastro(parecer):
            print(f"      -> achado: {d.get('trecho_citado')!r} em {d.get('arquivo')} p.{d.get('pagina')} "
                  f"({d['verificacao']['situacao']}, {len(d['verificacao']['coordenadas'])} faixa(s))", flush=True)
        resultados.append({
            "id": cid, "pergunta": pergunta, "t": r["t"], "estrutura_ok": ok, "conferencias": conferencias,
            "fontes": fontes(final), "base": [(e["arquivo"], e["pagina"], e["verificacao"]["situacao"], e["trecho_citado"])
                                              for e in parecer.get("base_normativa", [])],
            "desvios": [{k: d.get(k) for k in ("tipo", "origem", "arquivo", "pagina", "descricao", "trecho_citado")}
                        | {"situacao": d["verificacao"]["situacao"], "caixas": len(d["verificacao"]["coordenadas"])}
                        for d in parecer.get("desvios_materiais", [])],
            "normas_do_acervo": parecer.get("normas_do_acervo"), "resposta": final.get("answer"),
            "query_id": final.get("query_id"),
        })

    if consultas.get("S1"):
        rel = reexecutar_consulta(consultas["S1"], modo="mesmo_contexto")
        mantem = "Norma citada fora do acervo" in rel.resposta_reexecutada
        print(f"\n[reexecução de S1, mesmo contexto] {rel.status_determinismo}  similaridade {rel.taxa_similaridade}  "
              f"mantém o achado: {mantem}", flush=True)
        resultados.append({"id": "S1-reexecucao", "status": rel.status_determinismo,
                           "similaridade": rel.taxa_similaridade, "mantem_o_achado": mantem})

    if saida:
        with open(saida, "w", encoding="utf-8") as f:
            json.dump(resultados, f, ensure_ascii=False, indent=2)
        print(f"\nresultado gravado em {saida}")
    estrutura = [r for r in resultados if "estrutura_ok" in r]
    print(f"\nestrutura: {sum(r['estrutura_ok'] for r in estrutura)}/{len(estrutura)} cenários")
    return 0 if all(r["estrutura_ok"] for r in estrutura) else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--so", help="cenários a rodar, separados por vírgula (ex.: S1,S3); padrão: todos")
    ap.add_argument("--saida", help="grava o resultado completo neste JSON")
    args = ap.parse_args()
    _recusar_acervo_real()
    ids = [c.strip().upper() for c in args.so.split(",")] if args.so else list(CENARIOS)
    sys.exit(asyncio.run(executar(ids, args.saida)))


if __name__ == "__main__":
    main()
