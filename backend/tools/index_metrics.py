"""
Mede o estado real do indice (ChromaDB + parent_store) contra as metricas que
motivaram a Etapa 1 do roadmap (PROJECT_CONTEXT.md, secao 5).

O `docs/VALIDATION_PROTOCOL.md` exige remedir essas metricas depois de uma
reindexacao "com um script, nao de olho" -- este e esse script. Rode antes e
depois da reindexacao e compare a saida.

Uso:
    python -m tools.index_metrics                 # texto
    python -m tools.index_metrics --json out.json # salva para comparar depois
"""

import argparse
import json
import os
import re
import sqlite3
import statistics
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.config import settings
from data_processing.coord_store import carregar_coordenadas
from data_processing.token_utils import count_tokens

# Glifos corrompidos tipicos de PDF com mapa de fontes quebrado (ING-1).
GARBAGE_GLYPH_RE = re.compile(
    r"/(?:period|comma|colon|semicolon|hyphen|space|slash|parenleft|parenright"
    r"|numerator|denominator|[a-z]+\.(?:numerator|denominator|sc|alt|tab))",
    re.IGNORECASE,
)

# Inicios de estrutura normativa (CHK-2).
NORMATIVE_START_RE = re.compile(
    r"^\s*(?:---\s*\[[^\]]*\]\s*---\s*)?"
    r"(?:CAP[IÍ]TULO|SE[CÇ][AÃ]O|T[IÍ]TULO|CL[AÁ]USULA|Art\.|Artigo|§|Par[aá]grafo|Anexo)",
    re.IGNORECASE,
)

MIN_USEFUL_CHARS = 120


def _load_parents():
    path = settings.PARENT_STORE_DIR
    if not os.path.isdir(path):
        return []
    docs = []
    for name in os.listdir(path):
        if not name.endswith(".json"):
            continue
        with open(os.path.join(path, name), "r", encoding="utf-8") as f:
            data = json.load(f)
        docs.append(
            {
                "id": name[:-5],
                "content": data.get("page_content", "") or "",
                "metadata": data.get("metadata", {}) or {},
            }
        )
    return docs


def _chroma_collections():
    db = os.path.join(settings.CHROMA_PERSIST_DIR, "chroma.sqlite3")
    if not os.path.exists(db):
        return []
    con = sqlite3.connect(db)
    try:
        rows = con.execute("SELECT id, name FROM collections").fetchall()
        out = []
        for cid, name in rows:
            meta = dict(
                con.execute(
                    "SELECT key, COALESCE(str_value, int_value, float_value) "
                    "FROM collection_metadata WHERE collection_id = ?",
                    (cid,),
                ).fetchall()
            )
            n = con.execute(
                "SELECT COUNT(*) FROM embeddings WHERE segment_id IN "
                "(SELECT id FROM segments WHERE collection = ?)",
                (cid,),
            ).fetchone()[0]
            out.append({"name": name, "vectors": n, "metadata": meta})
        return out
    finally:
        con.close()


def _garbage_ratio(text: str) -> float:
    if not text:
        return 0.0
    hits = GARBAGE_GLYPH_RE.findall(text)
    return len("".join(hits)) / len(text)


def collect() -> dict:
    parents = _load_parents()
    report = {"parent_store": settings.PARENT_STORE_DIR, "chroma": settings.CHROMA_PERSIST_DIR}

    # --- REC-1: metrica de distancia da colecao ---
    report["collections"] = _chroma_collections()

    if not parents:
        report["parents"] = {"count": 0}
        return report

    contents = [p["content"] for p in parents]
    tokens = [count_tokens(c) for c in contents]
    chars = [len(c) for c in contents]

    # --- CHK-1: tamanho do chunk-pai em tokens reais ---
    # --- CHK-3: fragmentos degenerados ---
    degenerate = [p for p in parents if len(p["content"].strip()) < MIN_USEFUL_CHARS]

    # --- CHK-2: aderencia a estrutura normativa ---
    # So os PONTOS DE CORTE contam. O primeiro documento-pai de cada arquivo
    # comeca no titulo do documento ("EDITAL DE LICITACAO Nº 12/2024"), nao num
    # artigo, e cobra-lo de comecar em "Art." mediria a diagramacao do PDF, nao
    # a escolha do separador. O que o CHK-2 quer saber e se o splitter, ao ter
    # de cortar, cortou numa fronteira normativa.
    # A ordem aqui precisa ser TOTAL, nao parcial. Ordenar so por
    # `pagina_inicial` deixa empate sempre que dois pais comecam na mesma
    # pagina (acontece quando o primeiro pai cobre so a pagina de rosto e o
    # seguinte comeca ainda dentro dela), e o desempate acaba sendo a ordem do
    # `os.listdir` -- isto e, o UUID sorteado para o arquivo no parent_store.
    # Medido: o mesmo acervo, reindexado, deu 3/3 e depois 2/3 no EDITAL sem
    # que um unico byte dos pais mudasse, porque o desempate excluiu ora a
    # pagina de rosto, ora o corte real em "CAPITULO III". Metrica que muda de
    # valor sem o dado mudar nao serve de evidencia. `pagina_final` desempata
    # na ordem do documento: (1,1) e a pagina de rosto, (1,4) e o corte.
    por_arquivo = {}
    for p in parents:
        arquivo = p["metadata"].get("nome_arquivo", "?")
        try:
            inicio = int(p["metadata"].get("pagina_inicial", p["metadata"].get("pagina", 0)))
        except (TypeError, ValueError):
            inicio = 0
        try:
            fim = int(p["metadata"].get("pagina_final", inicio))
        except (TypeError, ValueError):
            fim = inicio
        por_arquivo.setdefault(arquivo, []).append((inicio, fim, p["content"]))

    cortes = []
    cortes_por_arquivo = {}
    for arquivo, itens in por_arquivo.items():
        itens.sort(key=lambda x: (x[0], x[1]))
        do_arquivo = [c for _, _, c in itens[1:]]
        cortes.extend(do_arquivo)
        if do_arquivo:
            acertos = sum(1 for c in do_arquivo if NORMATIVE_START_RE.match(c))
            cortes_por_arquivo[arquivo] = (acertos, len(do_arquivo))

    normative_starts = sum(1 for c in cortes if NORMATIVE_START_RE.match(c))

    # --- ING-1: lixo tipografico ---
    garbage = [(p["metadata"].get("nome_arquivo", "?"), _garbage_ratio(p["content"])) for p in parents]
    dirty = [g for g in garbage if g[1] > 0.02]
    per_file_garbage = {}
    for fname, ratio in garbage:
        per_file_garbage.setdefault(fname, []).append(ratio)

    # --- ING-4 / vigencia temporal: cardinalidade dos metadados ---
    meta_keys = Counter()
    meta_values = {}
    for p in parents:
        for k, v in p["metadata"].items():
            meta_keys[k] += 1
            meta_values.setdefault(k, Counter())[str(v)] += 1

    # --- ING-9: coordenadas geometricas ---
    # Ficam em store proprio, nao no metadado: o Chroma so aceita escalar e o
    # ParentDocumentRetriever copia o metadado do pai para cada filho, o que
    # duplicaria dezenas de KB de caixas por documento dentro do indice.
    with_coords = 0
    for p in parents:
        paginas_doc = str(p["metadata"].get("paginas") or p["metadata"].get("pagina") or "")
        numeros = [int(n) for n in paginas_doc.split(",") if n.strip().isdigit()]
        if any(
            carregar_coordenadas(p["metadata"].get("nome_arquivo", ""), n) for n in numeros
        ):
            with_coords += 1

    report["parents"] = {
        "count": len(parents),
        "tokens": {
            "min": min(tokens),
            "p25": int(statistics.quantiles(tokens, n=4)[0]) if len(tokens) > 3 else min(tokens),
            "median": int(statistics.median(tokens)),
            "mean": round(statistics.mean(tokens), 1),
            "p75": int(statistics.quantiles(tokens, n=4)[2]) if len(tokens) > 3 else max(tokens),
            "max": max(tokens),
            "in_spec_1500_2000": sum(1 for t in tokens if 1500 <= t <= 2000),
        },
        "chars": {"min": min(chars), "median": int(statistics.median(chars)), "max": max(chars)},
        "degenerate_lt_%d_chars" % MIN_USEFUL_CHARS: {
            "count": len(degenerate),
            "pct": round(100 * len(degenerate) / len(parents), 1),
            "smallest": sorted((len(p["content"].strip()), p["content"].strip()[:40]) for p in degenerate)[:5],
        },
        "normative_start": {
            "count": normative_starts,
            "total_cortes": len(cortes),
            "por_arquivo": cortes_por_arquivo,
            "pct": round(100 * normative_starts / len(cortes), 1) if cortes else 0.0,
        },
        "garbage_glyphs": {
            "docs_above_2pct": len(dirty),
            "pct_of_index": round(100 * len(dirty) / len(parents), 1),
            "worst": sorted(dirty, key=lambda x: -x[1])[:5],
            "by_file": {
                f: round(100 * statistics.mean(v), 2) for f, v in sorted(per_file_garbage.items())
            },
        },
        "metadata_cardinality": {
            k: {
                "present_in": meta_keys[k],
                "distinct_values": len(meta_values[k]),
                "top": meta_values[k].most_common(3),
            }
            for k in sorted(meta_keys)
        },
        "with_coordinates": {
            "count": with_coords,
            "pct": round(100 * with_coords / len(parents), 1),
        },
    }
    return report


def render(report: dict) -> str:
    lines = []
    add = lines.append
    add("=" * 72)
    add("METRICAS DO INDICE — Brain-Docs (Etapa 1)")
    add("=" * 72)

    add("\n[REC-1] Colecoes ChromaDB e metrica de distancia")
    if not report["collections"]:
        add("  (nenhuma colecao encontrada)")
    for c in report["collections"]:
        space = c["metadata"].get("hnsw:space", "<NAO CONFIGURADO -> default l2>")
        add(f"  {c['name']:<24} vetores={c['vectors']:<7} hnsw:space={space}")

    p = report["parents"]
    if not p.get("count"):
        add("\n(parent_store vazio)")
        return "\n".join(lines)

    add(f"\n[CHK-1] Tamanho do documento-pai (tokens reais, cl100k) — n={p['count']}")
    t = p["tokens"]
    add(f"  min={t['min']}  p25={t['p25']}  mediana={t['median']}  media={t['mean']}  p75={t['p75']}  max={t['max']}")
    add(f"  dentro da especificacao (1500-2000 tokens): {t['in_spec_1500_2000']}/{p['count']}")
    add(f"  (chars: min={p['chars']['min']} mediana={p['chars']['median']} max={p['chars']['max']})")

    d = p[f"degenerate_lt_{MIN_USEFUL_CHARS}_chars"]
    add(f"\n[CHK-3] Fragmentos degenerados (< {MIN_USEFUL_CHARS} chars)")
    add(f"  {d['count']}/{p['count']} = {d['pct']}%")
    for size, preview in d["smallest"]:
        add(f"    {size:>5} chars | {preview!r}")

    n = p["normative_start"]
    add("\n[CHK-2] Pontos de corte que caem em fronteira normativa (Art./CLAUSULA/§/...)")
    add(f"  {n['count']}/{n['total_cortes']} = {n['pct']}%")
    add("  (o 1o documento-pai de cada arquivo nao entra: comeca no titulo, nao num artigo)")
    for arquivo, (acertos, total) in sorted(n.get("por_arquivo", {}).items()):
        add(f"    {acertos:>3}/{total:<3} {arquivo}")

    g = p["garbage_glyphs"]
    add("\n[ING-1] Lixo tipografico (glifos corrompidos tipo /period.numerator)")
    add(f"  documentos com >2% de lixo: {g['docs_above_2pct']}/{p['count']} = {g['pct_of_index']}%")
    for fname, ratio in g["worst"]:
        add(f"    {ratio*100:6.2f}%  {fname}")
    add("  media por arquivo:")
    for f, v in g["by_file"].items():
        add(f"    {v:6.2f}%  {f}")

    add("\n[ING-4 / vigencia] Cardinalidade dos metadados (1 valor distinto = constante simulada)")
    for k, v in p["metadata_cardinality"].items():
        flag = "  <-- CONSTANTE" if v["distinct_values"] == 1 else ""
        add(f"  {k:<22} presente_em={v['present_in']:<5} distintos={v['distinct_values']:<5}{flag}")
        add(f"      top: {v['top']}")

    c = p["with_coordinates"]
    add("\n[ING-9] Documentos-pai com coordenadas geometricas capturadas")
    add(f"  {c['count']}/{p['count']} = {c['pct']}%")

    return "\n".join(lines)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", help="salva o relatorio bruto em JSON neste caminho")
    args = ap.parse_args()

    rep = collect()
    print(render(rep))
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(rep, f, ensure_ascii=False, indent=2)
        print(f"\n[json salvo em {args.json}]")
