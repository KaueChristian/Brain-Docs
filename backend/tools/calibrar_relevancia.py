"""
Calibra os limiares de relevância da recuperação (REC-2) no acervo REAL.

Para cada pergunta, roda `recuperar_documentos` (a mesma busca da consulta) e
mostra, de cada documento-pai candidato, as duas medidas que decidem se ele
entra no contexto:

  - `sim_densa`: cosseno do melhor filho com a pergunta (busca densa);
  - `cobertura_lexica`: fração do peso (IDF) das palavras de conteúdo da
    pergunta presente no pai (BM25);
  - `relevancia` = sim_densa + RELEVANCE_LEXICAL_WEIGHT * cobertura_lexica, a
    medida que decide (>= RELEVANCE_MIN_SCORE entra no contexto).

Dois grupos de pergunta:

  - as 13 do gabarito (`tools/comparar_modelos.GABARITO`), que têm resposta no
    acervo — para cada uma, marca o pai que contém a página do fato. Esse pai
    PRECISA passar no limiar; se não passar, o limiar está alto demais;
  - perguntas claramente fora do acervo (culinária, esporte, saúde...). NENHUM
    candidato delas deve passar; se passar, o limiar está baixo demais e o
    sistema chamaria o modelo com trechos que não têm nada a ver;
  - perguntas dentro do acervo sem gabarito de página (o material didático de
    auditoria e o documento do próprio projeto). O melhor candidato delas
    PRECISA passar; se não passar, o sistema se absteria de algo que sabe.

Não chama o LLM (só embeddings). Uso, a partir de backend/:
    python -m tools.calibrar_relevancia
    python -m tools.calibrar_relevancia --json saida.json
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

FORA_DO_ACERVO = [
    "Qual é a receita de um bolo de cenoura com cobertura de chocolate?",
    "Quem venceu a Copa do Mundo de futebol de 2002?",
    "Como faço para trocar o óleo do motor de um carro?",
    "Qual é a capital da Austrália?",
    "Quais são os sintomas da dengue e como tratá-la?",
    "Como configurar uma rede Wi-Fi doméstica com senha segura?",
    "Qual a melhor época do ano para plantar tomate?",
    "Quantos jogadores tem um time de vôlei em quadra?",
]

DENTRO_DO_ACERVO = [
    "O que é ceticismo profissional na auditoria?",
    "Quais são as etapas do planejamento de uma auditoria?",
    "O que são papéis de trabalho do auditor?",
    "Quais tipos de opinião o auditor pode emitir no relatório?",
    "O que é risco de auditoria e quais são seus componentes?",
    "Como o Brain-Docs garante a reprodutibilidade das consultas?",
    # perguntas em tom de conversa (10/11: as duas primeiras se abstinham antes
    # de verbos de pedido entrarem na lista de palavras vazias)
    "explica pra mim o que tem no Edital pregão, quantas paginas tem?",
    "resuma o contrato",
    "me fala sobre a resolução do CFC",
]


def _contem_fato(candidato, alvo) -> bool:
    from data_processing.vector_ops import _paginas_do_documento
    if not alvo:
        return False
    meta = candidato.doc.metadata or {}
    return meta.get("nome_arquivo", "").upper() == alvo[0].upper() and alvo[1] in _paginas_do_documento(meta)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--json", help="grava as medidas brutas neste arquivo")
    args = ap.parse_args()

    from core.config import settings
    from data_processing.vector_ops import recuperar_documentos
    from tools.comparar_modelos import GABARITO

    print(f"limiar atual: relevancia = sim_densa + {settings.RELEVANCE_LEXICAL_WEIGHT} * cobertura_lexica"
          f" >= {settings.RELEVANCE_MIN_SCORE}\n")

    registros = []
    perguntas = [(i["id"], i["q"], i.get("pagina"), "gabarito") for i in GABARITO]
    perguntas += [(f"fora_{n}", q, None, "fora") for n, q in enumerate(FORA_DO_ACERVO, 1)]
    perguntas += [(f"dentro_{n}", q, None, "dentro") for n, q in enumerate(DENTRO_DO_ACERVO, 1)]

    for pid, pergunta, alvo, grupo in perguntas:
        rec = recuperar_documentos(pergunta)
        print(f"[{grupo}] {pid}: {pergunta}")
        for c in rec.candidatos[:12]:
            r = c.resumo()
            fato = _contem_fato(c, alvo)
            print(f"   {'FATO' if fato else '    '} {'OK ' if c.pertinente else '-- '} "
                  f"rel={r['relevancia']:<7} sim={r['sim_densa'] if r['sim_densa'] is not None else '  -  '!s:<7} "
                  f"cob={r['cobertura_lexica']:<6} bm25={r['bm25']:<7} {r['arquivo']} p.{r['paginas']}")
            registros.append({"id": pid, "grupo": grupo, "fato": fato, **r})
        print(f"   -> {len(rec.docs)} pertinente(s){'  ' + '; '.join(rec.degradacoes) if rec.degradacoes else ''}\n")

    def melhor_por_pergunta(grupo, so_fato=False):
        melhores = {}
        for r in registros:
            if r["grupo"] == grupo and (r["fato"] or not so_fato):
                melhores[r["id"]] = max(melhores.get(r["id"], -1.0), r["relevancia"])
        return melhores

    fatos = melhor_por_pergunta("gabarito", so_fato=True)
    fora = melhor_por_pergunta("fora")
    dentro = melhor_por_pergunta("dentro")
    limiar = settings.RELEVANCE_MIN_SCORE
    print("=== resumo (relevância do MELHOR candidato de cada pergunta) ===")
    print(f"gabarito, pai com o fato: min {min(fatos.values()):.4f}  "
          f"passaram {sum(v >= limiar for v in fatos.values())}/{len(fatos)}  "
          f"{sorted(round(v, 3) for v in fatos.values())}")
    print(f"dentro do acervo (sem gabarito): min {min(dentro.values()):.4f}  "
          f"passaram {sum(v >= limiar for v in dentro.values())}/{len(dentro)}  "
          f"{sorted(round(v, 3) for v in dentro.values())}")
    print(f"fora do acervo: max {max(fora.values()):.4f}  "
          f"abstiveram {sum(v < limiar for v in fora.values())}/{len(fora)}  "
          f"{sorted(round(v, 3) for v in fora.values())}")

    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(registros, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
