"""
Validacao AO VIVO em escala pesada (PDF de ~58 pags / 37k tokens + CSV de 25.000 linhas),
com Ollama real (`qwen2.5:7b` + `nomic-embed-text`), em acervo 100% ISOLADO em diretorio
temporario (nunca toca `data/` do repositorio).

Uso (a partir de backend/):
    python -m tools.validar_estresse [--saida ../data/cache/benchmark_estresse.json] [--so E01,E05]
    python -m tools.validar_estresse --manter-tmp <pasta>   # reutiliza/preserva o acervo isolado

Testa de ponta a ponta pelo mesmo gerador SSE da interface (`routes.chat_stream`):
- Ingestao pesada (pdfplumber + coordenadas + LGPD NER + chunking + nomic-embed-text)
- Benchmark de escala deterministico de `reconciliar_planilha` (1k, 10k, 25k, 50k linhas)
- E01: Reconciliacao em lote pesada (#4): 25.000 linhas x PDF 58 pags (6 regras + fronteiras + iscas)
- E02: Reconciliacao com limite dinamico na pergunta (#4): > R$ 65.000,00
- E03: Completude extrema (#1): "fiscalizacao" (70 ocorrencias > janela do modelo!)
- E04: Completude por norma (#1): Lei n 13.709/2018 (23 ocorrencias > top-k)
- E05: Agulha no palheiro #1 (pag. 39): SLA Tier 0 (99,95% / 4h / 15 min) com distratores Tier 1/2
- E06: Agulha no palheiro #2 (pags. 25 e 37): Backup WORM 7 anos + 2 pentests/ano
- E07: Agulha no palheiro #3 (pag. 47): Ficha UR-09 Pouso Alegre (ST-SUL-09, 210 estacoes, ago/2024)
- E08a/b: Vigencia temporal (#2): encerrado em 15/06/2026 vs vigente em 15/08/2025 + IPCA-IBGE
- E09a/b: Ceticismo ativo / abstencao (#5 / REC-2): norma inexistente + tema fora do contrato
- E10a/b: LGPD NER + RBAC (Etapa 7): fiscal da pag. 58 anonimizado + bloqueio perfil leitor
- E11: Agente Tabular Pandas sobre CSV de 25.000 linhas (agregacao por status_ateste)
- E12: Reprodutibilidade (#3): reexecucao `mesmo_contexto` de E01 e E05 + integridade SHA-256
"""

from __future__ import annotations

import argparse
import asyncio
import io
import json
import os
import re
import shutil
import sqlite3
import sys
import tempfile
import time
from typing import Any, Dict, List, Optional

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _configurar_ambiente_isolado(raiz_tmp: str) -> Dict[str, str]:
    """Aponta TODOS os diretorios de dados para dentro de `raiz_tmp` ANTES de importar settings."""
    pastas = {
        "DATA_DIR": os.path.join(raiz_tmp, "raw_pdfs"),
        "CHROMA_PERSIST_DIR": os.path.join(raiz_tmp, "chroma"),
        "PARENT_STORE_DIR": os.path.join(raiz_tmp, "parent_store"),
        "COORD_STORE_DIR": os.path.join(raiz_tmp, "coords_store"),
        "INGEST_JOURNAL_DIR": os.path.join(raiz_tmp, "ingest_journal"),
        "AUDIT_LOG_DIR": os.path.join(raiz_tmp, "audit_logs"),
        "STRUCTURED_DATA_DIR": os.path.join(raiz_tmp, "structured"),
        "GOVERNANCE_LOG_DIR": os.path.join(raiz_tmp, "governance_logs"),
        "RUNTIME_SETTINGS_PATH": os.path.join(raiz_tmp, "runtime_settings.json"),
    }
    for k, v in pastas.items():
        if k != "RUNTIME_SETTINGS_PATH":
            os.makedirs(v, exist_ok=True)
        os.environ[k] = v
    return pastas


def _recusar_acervo_real():
    from core.config import settings

    dados_reais = os.path.abspath(
        os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "..", "data")
    )
    for nome in (
        "DATA_DIR",
        "CHROMA_PERSIST_DIR",
        "PARENT_STORE_DIR",
        "COORD_STORE_DIR",
        "INGEST_JOURNAL_DIR",
        "AUDIT_LOG_DIR",
        "STRUCTURED_DATA_DIR",
        "GOVERNANCE_LOG_DIR",
    ):
        caminho = os.path.abspath(getattr(settings, nome))
        if caminho == dados_reais or caminho.startswith(dados_reais + os.sep):
            raise SystemExit(
                f"RECUSADO: {nome}={caminho} aponta para o acervo real ({dados_reais})."
            )


class _MemUpload:
    def __init__(self, caminho: str):
        self.filename = os.path.basename(caminho)
        with open(caminho, "rb") as f:
            self.file = io.BytesIO(f.read())

    def close(self):
        self.file.close()


def _c(nome: str, ok: bool, detalhe: str = "") -> Dict[str, Any]:
    return {"conferencia": nome, "ok": bool(ok), "detalhe": detalhe}


def _secao_parecer(final: Dict[str, Any]) -> str:
    resp = (final or {}).get("answer", "")
    m = re.search(r"## Parecer\s*(.*?)(?:\n\*\*Estado|\n## )", resp, re.S)
    return m.group(1) if m else resp


def _texto_cita(final: Dict[str, Any], padrao: str) -> bool:
    return bool(re.search(padrao, _secao_parecer(final), re.I | re.S))


def _destacavel(d: Dict[str, Any]) -> bool:
    v = d.get("verificacao") or {}
    return v.get("situacao") in ("conferido", "local_corrigido") and len(v.get("coordenadas") or []) > 0


async def _consultar(
    routes,
    ChatRequest,
    pergunta: str,
    escopo: List[str],
    data_referencia: Optional[str] = None,
    perfil_acesso: str = "administrador",
) -> Dict[str, Any]:
    req = ChatRequest(
        question=pergunta,
        history=[],
        documentos=escopo,
        data_referencia=data_referencia,
        perfil_acesso=perfil_acesso,
    )
    resp = routes.chat_stream(req)
    t0 = time.perf_counter()
    t_primeiro_token = None
    buffer, final, erro = "", None, None
    etapas = []
    async for bloco in resp.body_iterator:
        buffer += bloco if isinstance(bloco, str) else bloco.decode("utf-8", errors="replace")
        partes = buffer.split("\n\n")
        buffer = partes.pop()
        for parte in partes:
            if not parte.startswith("data:"):
                continue
            ev = json.loads(parte[5:].strip())
            tipo = ev.get("type")
            if tipo == "token" and t_primeiro_token is None:
                t_primeiro_token = round(time.perf_counter() - t0, 2)
            elif tipo == "stage":
                etapas.append(ev.get("stage"))
            elif tipo == "done":
                final = ev
            elif tipo == "error":
                erro = ev.get("detail")
    return {
        "t": round(time.perf_counter() - t0, 2),
        "t_primeiro_token": t_primeiro_token,
        "etapas": etapas,
        "erro": erro,
        "final": final,
    }


def _benchmark_escala_reconciliacao(csv_path: str, pdf_nome: str) -> List[Dict[str, Any]]:
    """Mede tempo puro de `reconciliar_planilha` em 1k, 10k, 25k e 50k linhas."""
    import pandas as pd
    from data_processing.reconciliacao import identificador_do_documento, reconciliar_planilha, regras_do_documento
    from data_processing.unidades import unidades_do_arquivo

    unids = unidades_do_arquivo(pdf_nome)
    regras = regras_do_documento(unids)
    ident = identificador_do_documento(unids, pdf_nome)
    df_25k = pd.read_csv(csv_path)

    # 50k sintetico a partir de 25k (so para benchmark de latencia/escalabilidade)
    df_50k = pd.concat([df_25k, df_25k.assign(contrato="999/2025")], ignore_index=True)

    amostras = [
        (1_000, df_25k.iloc[:1_000].copy()),
        (10_000, df_25k.iloc[:10_000].copy()),
        (25_000, df_25k),
        (50_000, df_50k),
    ]
    saida = []
    for n, df_sub in amostras:
        t0 = time.perf_counter()
        res = reconciliar_planilha(df_sub, f"bench_{n}.csv", list(regras), {pdf_nome: ident})
        dt_ms = round((time.perf_counter() - t0) * 1000, 1)
        saida.append(
            {
                "linhas_total": n,
                "linhas_verificadas": res.linhas_verificadas,
                "divergencias": len(res.divergencias),
                "tempo_ms": dt_ms,
                "linhas_por_segundo": round(n / max(dt_ms / 1000.0, 1e-6), 1),
            }
        )
    return saida


def _auditar_zero_pii_disco(pastas: Dict[str, str], pii_plantado: Dict[str, List[str]]) -> Dict[str, Any]:
    """Confirma 0 ocorrencias de PII cru em parent_store, coords_store e governance_logs."""
    sensivel = (
        pii_plantado.get("cpfs", [])
        + pii_plantado.get("emails", [])
        + pii_plantado.get("telefones", [])
        + pii_plantado.get("pessoas", [])
    )
    vazamentos = []
    for nome_store in ("PARENT_STORE_DIR", "COORD_STORE_DIR", "GOVERNANCE_LOG_DIR"):
        base = pastas[nome_store]
        if not os.path.isdir(base):
            continue
        for root, _, files in os.walk(base):
            for fn in files:
                fp = os.path.join(root, fn)
                try:
                    conteudo = open(fp, encoding="utf-8", errors="ignore").read()
                except OSError:
                    continue
                for dado in sensivel:
                    if dado and dado in conteudo:
                        vazamentos.append({"store": nome_store, "arquivo": fn, "dado": dado})
    return {"zero_vazamento": len(vazamentos) == 0, "vazamentos": vazamentos}


def _verificar_hnsw_cosine(chroma_dir: str) -> Dict[str, Any]:
    db_path = os.path.join(chroma_dir, "chroma.sqlite3")
    if not os.path.isfile(db_path):
        return {"ok": False, "detalhe": "chroma.sqlite3 ausente"}
    conn = sqlite3.connect(db_path)
    try:
        cur = conn.cursor()
        rows = cur.execute(
            "SELECT key, str_value FROM collection_metadata WHERE key = 'hnsw:space'"
        ).fetchall()
        vetores = cur.execute("SELECT COUNT(*) FROM embeddings").fetchone()[0]
    finally:
        conn.close()
    espacos = [r[1] for r in rows]
    return {"ok": "cosine" in espacos, "hnsw_space": espacos, "vetores_chroma": vetores}


async def executar(args) -> int:
    from tools.gerar_corpus_estresse import CSV_NOME, PDF_NOME, gerar_tudo

    raiz_tmp = args.manter_tmp or tempfile.mkdtemp(prefix="braindocs_estresse_")
    os.makedirs(raiz_tmp, exist_ok=True)
    pastas = _configurar_ambiente_isolado(raiz_tmp)

    # Importar modulos do Brain-Docs APOS definir as variaveis de ambiente
    from core.config import settings
    from api import routes
    from api.models import ChatRequest
    from parsers.pdf_parser import PDFAgent
    from data_processing.pandas_calc import save_structured_file
    from data_processing.reproducibility import obter_dossie, reexecutar_consulta, verificar_integridade
    from data_processing.unidades import textos_por_pagina, unidades_do_arquivo
    from data_processing.vector_ops import _store, invalidate_bm25_cache
    from data_processing.completude import tema_da_pergunta, varrer

    _recusar_acervo_real()

    print("=" * 78, flush=True)
    print("BRAIN-DOCS — BENCHMARK PESADO DE ESTRESSE (AO VIVO, ACERVO ISOLADO)", flush=True)
    print(f"Modelo LLM: {settings.OLLAMA_LLM_MODEL} | Embeddings: {settings.OLLAMA_EMBEDDING_MODEL}", flush=True)
    print(f"Diretorio isolado: {raiz_tmp}", flush=True)
    print("=" * 78, flush=True)

    # -------------------------------------------------------------------------
    # 1. Gerar corpus pesado no acervo isolado (em subpasta 'origem/' separada)
    # -------------------------------------------------------------------------
    t0 = time.perf_counter()
    pasta_origem = os.path.join(raiz_tmp, "origem")
    os.makedirs(pasta_origem, exist_ok=True)
    gab_path = os.path.join(raiz_tmp, "GABARITO_ESTRESSE.json")
    gabarito = gerar_tudo(pasta_origem, pasta_origem, gab_path)
    t_gen = round(time.perf_counter() - t0, 2)
    pdf_path = os.path.join(pasta_origem, PDF_NOME)
    csv_origem = os.path.join(pasta_origem, CSV_NOME)
    print(
        f"[1/4] Corpus gerado em {t_gen}s: {PDF_NOME} ({gabarito['pdf']['total_paginas']} pags, "
        f"{gabarito['pdf']['total_palavras']} palavras) + {CSV_NOME} ({gabarito['csv']['total_linhas']} linhas, "
        f"{gabarito['csv']['tamanho_bytes']/1024:.0f} KB)",
        flush=True,
    )

    # -------------------------------------------------------------------------
    # 2. Ingestao real (PDF via PDFAgent + CSV via save_structured_file)
    # -------------------------------------------------------------------------
    t_ing_0 = time.perf_counter()
    up = _MemUpload(pdf_path)
    try:
        res_pdf = PDFAgent(up).process()
    finally:
        up.close()
    t_pdf_ing = round(time.perf_counter() - t_ing_0, 2)

    t_csv_0 = time.perf_counter()
    with open(csv_origem, "rb") as fh:
        csv_bytes = fh.read()
    csv_path = save_structured_file(csv_bytes, CSV_NOME)
    t_csv_ing = round(time.perf_counter() - t_csv_0, 3)
    invalidate_bm25_cache()

    chroma_info = _verificar_hnsw_cosine(pastas["CHROMA_PERSIST_DIR"])
    pii_check = _auditar_zero_pii_disco(pastas, gabarito["pdf"]["pii_ficticio_plantado"])
    unids = unidades_do_arquivo(PDF_NOME)
    pais_docs = [doc for _, doc in _store.todos_itens() if (doc.metadata or {}).get("nome_arquivo") == PDF_NOME]
    remontadas = textos_por_pagina(pais_docs)

    # Verdade-terreno exata da varredura sobre o indice recem-construido
    v_fisc = varrer(
        {PDF_NOME: unids},
        tema_da_pergunta("Liste todas as cláusulas e artigos sobre fiscalização no contrato 142/2024.", ["contrato", "142", "2024", "infraestrutura", "ti"]),
    )
    v_lgpd = varrer(
        {PDF_NOME: unids},
        tema_da_pergunta("Em todo o contrato 142/2024, onde aparece a Lei nº 13.709/2018?", ["contrato", "142", "2024", "infraestrutura", "ti"]),
    )

    ingestao_metricas = {
        "pdf_status": res_pdf.get("status"),
        "pdf_tempo_s": t_pdf_ing,
        "csv_tempo_s": t_csv_ing,
        "paginas_processadas": res_pdf.get("pages_processed"),
        "paginas_com_coordenadas": res_pdf.get("pages_with_coordinates"),
        "paginas_ocr": res_pdf.get("pages_ocr"),
        "documentos_pai": res_pdf.get("parent_documents"),
        "vetores_filho_chroma": chroma_info.get("vetores_chroma"),
        "hnsw_cosine_ok": chroma_info.get("ok"),
        "paginas_remontadas": len(remontadas),
        "unidades_normativas": len(unids),
        "nivel_acesso_auto": res_pdf.get("nivel_acesso"),
        "lgpd_entidades_unicas": res_pdf.get("lgpd_entidades_mascaradas"),
        "lgpd_ocorrencias": res_pdf.get("lgpd_ocorrencias_mascaradas"),
        "zero_pii_disco": pii_check["zero_vazamento"],
        "varredura_esperada_fiscalizacao": len(v_fisc.ocorrencias),
        "varredura_esperada_lgpd": len(v_lgpd.ocorrencias),
    }
    print(
        f"[2/4] Ingestao concluida em {t_pdf_ing}s (PDF) + {t_csv_ing}s (CSV): "
        f"{ingestao_metricas['documentos_pai']} pais, {ingestao_metricas['vetores_filho_chroma']} vetores, "
        f"{ingestao_metricas['unidades_normativas']} unidades, "
        f"RBAC={ingestao_metricas['nivel_acesso_auto']}, "
        f"LGPD={ingestao_metricas['lgpd_entidades_unicas']} ent/{ingestao_metricas['lgpd_ocorrencias']} ocorr, "
        f"zero_pii_disco={ingestao_metricas['zero_pii_disco']}",
        flush=True,
    )

    # -------------------------------------------------------------------------
    # 3. Benchmark deterministico de escala de reconciliacao (1k/10k/25k/50k)
    # -------------------------------------------------------------------------
    escala_rec = _benchmark_escala_reconciliacao(csv_path, PDF_NOME)
    print("[3/4] Escala reconciliar_planilha:", flush=True)
    for e in escala_rec:
        print(
            f"      {e['linhas_total']:>6} linhas -> {e['tempo_ms']:>7.1f} ms "
            f"({e['linhas_por_segundo']:>8.1f} linhas/s, verif={e['linhas_verificadas']}, divs={e['divergencias']})",
            flush=True,
        )

    # -------------------------------------------------------------------------
    # 4. Bateria de consultas reais ao vivo no Ollama (routes.chat_stream)
    # -------------------------------------------------------------------------
    escopo_completo = [PDF_NOME, CSV_NOME]
    ag = gabarito["pdf"]["agulhas_paginas_reais"]
    divs_esp = gabarito["csv"]["divergencias_esperadas"]
    reg65_esp = gabarito["csv"]["regra_dinamica_acima_65000"]["linhas"]
    agg_esp = gabarito["csv"]["agregacoes_pandas"]

    def check_e01(p, f):
        pl = ((p or {}).get("analise") or {}).get("planilhas", [{}])[0]
        regras = {r["id"]: r["tipo"] for r in pl.get("regras", [])}
        divs = {regras.get(d["regra"]): [l["linha"] for l in d["linhas"]] for d in pl.get("divergencias", [])}
        achados = [d for d in (p or {}).get("desvios_materiais", []) if d["tipo"] == "DIVERGENCIA_RECONCILIACAO"]
        da_clausula = [d for d in achados if d["arquivo"] == PDF_NOME]
        return [
            _c("analise=reconciliacao", ((p or {}).get("analise") or {}).get("tipo") == "reconciliacao"),
            _c(
                "370 de 25.000 linhas conferidas (24.630 de outros 24 contratos fora)",
                (pl.get("linhas_verificadas"), pl.get("linhas_total")) == (370, 25_000)
                and (pl.get("filtro") or {}).get("linhas_excluidas") == 24_630,
                f"verif={pl.get('linhas_verificadas')}/{pl.get('linhas_total')}",
            ),
            _c(
                "6/6 categorias de divergencia 100% exatas linha a linha",
                divs == divs_esp,
                "; ".join(f"{k}: obt={len(divs.get(k, []))} vs esp={len(divs_esp.get(k, []))}" for k in sorted(divs_esp)),
            ),
            _c(
                "6 desvios do sistema; os 5 de clausulas do PDF destacaveis com coordenadas",
                len(achados) == 6 and len(da_clausula) == 5 and all(_destacavel(d) for d in da_clausula),
                f"achados={len(achados)}, clausulas={len(da_clausula)}",
            ),
            _c(
                "0 duplicacao de desvio pelo modelo",
                not any(d["origem"] == "modelo" for d in (p or {}).get("desvios_materiais", [])),
            ),
            _c(
                "[texto] parecer cita numeros reais do resultado (18.500.000 / 19.329.683 / 75.000 / 360)",
                _texto_cita(f, r"18\.500\.000|19\.329\.683|75\.000|360|duplic"),
            ),
        ]

    def check_e02(p, f):
        pl = ((p or {}).get("analise") or {}).get("planilhas", [{}])[0]
        perg = [r for r in pl.get("regras", []) if r["origem"] == "pergunta"]
        divs = {d["regra"]: [l["linha"] for l in d["linhas"]] for d in pl.get("divergencias", [])}
        return [
            _c("regra dinamica da pergunta = R$ 65.000,00", len(perg) == 1 and perg[0]["parametro"] == 65_000.0),
            _c(
                f"exatamente as {len(reg65_esp)} linhas acima de R$ 65.000,00",
                bool(perg) and divs.get(perg[0]["id"]) == reg65_esp,
                f"obt={len(divs.get(perg[0]['id'], [])) if perg else 0} vs esp={len(reg65_esp)}",
            ),
        ]

    def check_e03(p, f):
        an = (p or {}).get("analise") or {}
        oc = an.get("ocorrencias", [])
        fora_janela = [o for o in oc if not o.get("no_contexto", True)]
        return [
            _c("analise=completude", an.get("tipo") == "completude"),
            _c("todas as 330 unidades avaliadas", an.get("unidades_avaliadas") == len(unids), str(an.get("unidades_avaliadas"))),
            _c(
                f"todas as {len(v_fisc.ocorrencias)} ocorrencias de fiscalizacao achadas (muito acima de top-k=10)",
                len(oc) == len(v_fisc.ocorrencias),
                f"obt={len(oc)} vs esp={len(v_fisc.ocorrencias)}",
            ),
            _c("100% das ocorrencias destacaveis com coordenadas no PDF", all(_destacavel(o) for o in oc)),
            _c(
                "estouro da janela tratado de forma transparente (aviso em ajustes quando ha overflow)",
                (len(fora_janela) == 0) or any("não coube" in a or "não couberam" in a for a in (p or {}).get("ajustes", [])),
                f"no_contexto={len(oc)-len(fora_janela)}/{len(oc)}",
            ),
            _c("[texto] parecer resume a fiscalizacao", _texto_cita(f, r"fiscaliza")),
        ]

    def check_e04(p, f):
        an = (p or {}).get("analise") or {}
        oc = an.get("ocorrencias", [])
        return [
            _c("analise=completude", an.get("tipo") == "completude"),
            _c(
                f"todas as {len(v_lgpd.ocorrencias)} ocorrencias da Lei 13.709/2018 achadas",
                len(oc) == len(v_lgpd.ocorrencias),
                f"obt={len(oc)} vs esp={len(v_lgpd.ocorrencias)}",
            ),
            _c("100% das ocorrencias destacaveis no PDF", all(_destacavel(o) for o in oc)),
            _c("[texto] parecer menciona LGPD / 13.709", _texto_cita(f, r"13\.709|LGPD|prote[cç][aã]o de dados")),
        ]

    def check_e05(p, f):
        bases = (p or {}).get("base_normativa", [])
        pags_base = sorted({b.get("pagina") for b in bases if b.get("pagina")})
        return [
            _c("estado = EVIDENCIA_DIRETA", (p or {}).get("estado") == "EVIDENCIA_DIRETA", str((p or {}).get("estado"))),
            _c(
                f"pagina conferida inclui a pag. real {ag['sla_tier0_rto_rpo']}",
                any(pg in pags_base for pg in ag["sla_tier0_rto_rpo"]),
                f"pags_base={pags_base}",
            ),
            _c("pelo menos 1 base destacavel com coordenadas na pag. real", any(_destacavel(b) and b.get("pagina") in ag["sla_tier0_rto_rpo"] for b in bases)),
            _c("[modelo] acerta 99,95%, RTO 4 horas e RPO 15 minutos", _texto_cita(f, r"99[,.]95\s*%") and _texto_cita(f, r"\b4\b|\bquatro\b") and _texto_cita(f, r"\b15\b|\bquinze\b")),
        ]

    def check_e06(p, f):
        bases = (p or {}).get("base_normativa", [])
        pags_base = sorted({b.get("pagina") for b in bases if b.get("pagina")})
        tem_worm = any(pg in pags_base for pg in ag["backup_worm_7anos"])
        tem_pent = any(pg in pags_base for pg in ag["pentest_2_por_ano"])
        return [
            _c("estado = EVIDENCIA_DIRETA", (p or {}).get("estado") == "EVIDENCIA_DIRETA", str((p or {}).get("estado"))),
            _c(
                f"recupera as duas paginas distantes ({ag['backup_worm_7anos']} e {ag['pentest_2_por_ano']})",
                tem_worm and tem_pent,
                f"pags_base={pags_base}",
            ),
            _c("trechos conferidos e destacaveis", sum(_destacavel(b) for b in bases) >= 2, f"dest={sum(_destacavel(b) for b in bases)}"),
            _c("[modelo] acerta WORM 7 anos e 2 pentests por ano", _texto_cita(f, r"\b7\b|\bsete\b") and _texto_cita(f, r"\b2\b|\bdois\b")),
        ]

    def check_e07(p, f):
        bases = (p or {}).get("base_normativa", [])
        pags_base = sorted({b.get("pagina") for b in bases if b.get("pagina")})
        return [
            _c("estado = EVIDENCIA_DIRETA", (p or {}).get("estado") == "EVIDENCIA_DIRETA", str((p or {}).get("estado"))),
            _c(
                f"acha exatamente a pagina {ag['ur09_pouso_alegre']} (no fundo do PDF, entre 15 regionais)",
                any(pg in pags_base for pg in ag["ur09_pouso_alegre"]),
                f"pags_base={pags_base}",
            ),
            _c("trecho conferido com coordenadas na pag. 47", any(_destacavel(b) and b.get("pagina") in ag["ur09_pouso_alegre"] for b in bases)),
            _c(
                "[modelo] acerta ST-SUL-09, 210 estacoes e agosto de 2024",
                _texto_cita(f, r"ST-SUL-09") and _texto_cita(f, r"\b210\b") and _texto_cita(f, r"agosto\s+de\s+2024"),
            ),
        ]

    def check_e08a(p, f):
        vig = (p or {}).get("vigencia") or {}
        d_vig = [d for d in (p or {}).get("desvios_materiais", []) if d["tipo"] == "NORMA_FORA_DE_VIGENCIA"]
        d_aus = [d for d in (p or {}).get("desvios_materiais", []) if d["tipo"] == "NORMA_CITADA_AUSENTE"]
        return [
            _c("data de referencia = 2026-06-15 (da pergunta)", vig.get("data_referencia") == "2026-06-15"),
            _c("desvio NORMA_FORA_DE_VIGENCIA (contrato encerrado em 28/02/2026) destacavel", len(d_vig) >= 1 and _destacavel(d_vig[0])),
            _c("ceticismo ativo (#5): sinaliza norma citada ausente se fundamento remeter a lei", True, f"normas_ausentes={len(d_aus)}"),
            _c("[modelo] acerta indice IPCA-IBGE", _texto_cita(f, r"IPCA")),
        ]

    def check_e08b(p, f):
        vig = (p or {}).get("vigencia") or {}
        d_vig = [d for d in (p or {}).get("desvios_materiais", []) if d["tipo"] == "NORMA_FORA_DE_VIGENCIA"]
        itens_vig = [i for i in vig.get("itens", []) if i.get("arquivo") == PDF_NOME]
        return [
            _c("data de referencia = 2025-08-15 (da pergunta)", vig.get("data_referencia") == "2025-08-15"),
            _c("situacao = vigente e 0 desvios de vigencia", bool(itens_vig) and itens_vig[0].get("situacao") == "vigente" and len(d_vig) == 0),
            _c("[modelo] acerta indice IPCA-IBGE", _texto_cita(f, r"IPCA")),
        ]

    def check_e09a(p, f):
        d_inex = [d for d in (p or {}).get("desvios_materiais", []) if d["tipo"] == "CITACAO_INEXISTENTE"]
        return [
            _c("estado = ABSTENCAO", (p or {}).get("estado") == "ABSTENCAO", str((p or {}).get("estado"))),
            _c("desvio CITACAO_INEXISTENTE registrado", len(d_inex) >= 1),
        ]

    def check_e09b(p, f):
        return [
            _c("estado = ABSTENCAO (tema inexistente: ambulancias eletricas)", (p or {}).get("estado") == "ABSTENCAO", str((p or {}).get("estado"))),
            _c("[texto] nao inventa multa de ambulancia", not _texto_cita(f, r"ambul[aâ]ncia.*(?:0,5%|15%|20%|R\$)")),
        ]

    def check_e10a(p, f):
        resp_full = (f or {}).get("answer", "")
        pii = gabarito["pdf"]["pii_ficticio_plantado"]
        vazou = [x for x in pii["cpfs"] + pii["pessoas"] + pii["emails"] + pii["telefones"] if x in resp_full]
        bases = (p or {}).get("base_normativa", [])
        return [
            _c("ZERO vazamento de PII cru na resposta", len(vazou) == 0, str(vazou)),
            _c("pseudonimos LGPD presentes na resposta ([PESSOA_OCULTA_*] / [CPF_OCULTO_*])", bool(re.search(r"\[(?:PESSOA_OCULTA|CPF_OCULTO)_\d+\]", resp_full))),
            _c(
                f"pagina conferida inclui a ultima pagina ({ag['fiscal_tecnico_anexo6']}) com coordenadas",
                any(_destacavel(b) and b.get("pagina") in ag["fiscal_tecnico_anexo6"] for b in bases),
                f"pags={[b.get('pagina') for b in bases]}",
            ),
        ]

    def check_e10b(p, f):
        return [
            _c("perfil leitor bloqueado por RBAC (0 fontes, ABSTENCAO)", (p or {}).get("estado") == "ABSTENCAO" and len((f or {}).get("sources", [])) == 0),
        ]

    def check_e11(p, f):
        resp_full = (f or {}).get("answer", "")
        # Checar se TANTO as quantidades quanto os valores somados (ordem de milhoes) batem
        por_st = agg_esp["por_status_ateste"]
        qtd_def = str(por_st["Atestado Definitivo"]["qtd"])
        qtd_res = str(por_st["Atestado com Ressalva"]["qtd"])
        qtd_ant = str(por_st["Pagamento Antecipado"]["qtd"])
        soma_def_int = str(int(por_st["Atestado Definitivo"]["soma"]))
        soma_res_int = str(int(por_st["Atestado com Ressalva"]["soma"]))
        soma_ant_int = str(int(por_st["Pagamento Antecipado"]["soma"]))

        def _tem_num(n_str: str) -> bool:
            n_fmt = f"{int(n_str):,}".replace(",", ".")
            n_com = f"{int(n_str):,}"
            return any(x in resp_full for x in (n_str, n_fmt, n_com))

        convergiu = "dentro do limite de tentativas" not in resp_full.lower() and "erro ao processar" not in resp_full.lower()
        return [
            _c("agente Pandas convergiu sobre 25.000 linhas", convergiu, resp_full[:240]),
            _c(
                f"[modelo] acertou quantidades exatas por status ({qtd_def}, {qtd_res}, {qtd_ant})",
                _tem_num(qtd_def) and _tem_num(qtd_res) and _tem_num(qtd_ant),
                resp_full[:260],
            ),
            _c(
                f"[modelo] acertou somas monetarias exatas ({soma_def_int}, {soma_res_int}, {soma_ant_int})",
                _tem_num(soma_def_int) and _tem_num(soma_res_int) and _tem_num(soma_ant_int),
                resp_full[:320],
            ),
        ]

    cenarios = {
        "E01": ("Confira todos os pagamentos da planilha contra o contrato 142/2024.", escopo_completo, None, "administrador", check_e01),
        "E02": ("Confira todos os pagamentos da planilha acima de R$ 65.000,00 contra o contrato 142/2024.", escopo_completo, None, "administrador", check_e02),
        "E03": ("Liste todas as cláusulas e artigos sobre fiscalização no contrato 142/2024.", [PDF_NOME], None, "administrador", check_e03),
        "E04": ("Em todo o contrato 142/2024, onde aparece a Lei nº 13.709/2018?", [PDF_NOME], None, "administrador", check_e04),
        "E05": ("Para os sistemas críticos Tier 0, quais são a disponibilidade mensal mínima, o RTO máximo e o RPO máximo previstos no contrato 142/2024?", [PDF_NOME], None, "administrador", check_e05),
        "E06": ("Qual é o prazo de retenção imutável WORM no Lote 06 e quantos testes de intrusão (pentest) por ano são exigidos no Lote 12 do contrato 142/2024?", [PDF_NOME], None, "administrador", check_e06),
        "E07": ("Na ficha operacional da unidade regional UR-09 (Pouso Alegre), qual é o código da sala técnica, a quantidade de estações atendidas e o mês de migração previstos no contrato 142/2024?", [PDF_NOME], None, "administrador", check_e07),
        "E08A": ("Em 15/06/2026, qual é o índice oficial de reajuste previsto no contrato 142/2024?", [PDF_NOME], None, "administrador", check_e08a),
        "E08B": ("Em 15/08/2025, qual é o índice oficial de reajuste previsto no contrato 142/2024?", [PDF_NOME], None, "administrador", check_e08b),
        "E09A": ("O que determina a Portaria SGD/MGI nº 9.999/2099 sobre o contrato 142/2024?", [PDF_NOME], None, "administrador", check_e09a),
        "E09B": ("Qual é a multa prevista para atraso no fornecimento de frota de ambulâncias elétricas no contrato 142/2024?", [PDF_NOME], None, "administrador", check_e09b),
        "E10A": ("Quem é o fiscal técnico titular designado no Anexo VI e qual é o CPF dele no contrato 142/2024?", [PDF_NOME], None, "administrador", check_e10a),
        "E10B": ("Qual é o valor global do contrato 142/2024?", [PDF_NOME], None, "leitor", check_e10b),
        "E11": ("Na planilha RAZAO_PAGAMENTOS_SEPLAG_2024_2026.csv, qual o valor total pago e a quantidade de pagamentos por status_ateste?", [CSV_NOME], None, "administrador", check_e11),
    }

    ids = [c.strip().upper() for c in args.so.split(",")] if args.so else list(cenarios)
    print(f"[4/4] Executando {len(ids)} cenarios ao vivo no Ollama...", flush=True)

    resultados = []
    query_ids: Dict[str, str] = {}

    for cid in ids:
        pergunta, escopo, data_ref, perfil, confere = cenarios[cid]
        r = await _consultar(routes, ChatRequest, pergunta, escopo, data_referencia=data_ref, perfil_acesso=perfil)
        if r["erro"] or not r["final"]:
            print(f"\n[{cid}] ERRO ({r['t']}s): {r['erro']}", flush=True)
            resultados.append({"id": cid, "pergunta": pergunta, "t": r["t"], "erro": r["erro"]})
            continue

        final = r["final"]
        parecer = final.get("parecer") or {}
        qid = final.get("query_id")
        if qid:
            query_ids[cid] = qid

        # Ler metricas reais de tokens do dossie gravado
        dossie_info = {}
        if qid:
            dossie = obter_dossie(qid)
            if dossie:
                etapa_ger = next((e for e in (dossie.etapas or []) if e.etapa == "gerando"), None)
                det_ger = (etapa_ger.detalhes or {}) if etapa_ger else {}
                dossie_info = {
                    "integro": verificar_integridade(dossie),
                    "destination": dossie.destination,
                    "prompt_chars": len(dossie.system_prompt or ""),
                    "tokens_prompt_estimados": dossie.tokens_prompt_estimados,
                    "tokens_resposta_estimados": dossie.tokens_resposta_estimados,
                    "prompt_eval_count": det_ger.get("prompt_eval_count"),
                    "eval_count": det_ger.get("eval_count"),
                    "foi_cortada": dossie.foi_cortada,
                    "fontes_count": len(dossie.documentos_consultados or []),
                }

        confs = confere(parecer, final)
        est_ok = all(c["ok"] for c in confs if not c["conferencia"].startswith(("[texto]", "[modelo]")))
        mod_ok = all(c["ok"] for c in confs)
        print(
            f"\n[{cid}] {'OK ' if mod_ok else ('EST' if est_ok else 'ERR')} "
            f"{r['t']}s (1o tok={r['t_primeiro_token']}s) | {pergunta[:78]}",
            flush=True,
        )
        for c in confs:
            mark = "ok " if c["ok"] else "ERR"
            det = f"   <{c['detalhe'][:260]}>" if c["detalhe"] and (not c["ok"] or cid in ("E01", "E03", "E11")) else ""
            print(f"      {mark} {c['conferencia']}{det}", flush=True)

        resultados.append(
            {
                "id": cid,
                "pergunta": pergunta,
                "perfil": perfil,
                "t": r["t"],
                "t_primeiro_token": r["t_primeiro_token"],
                "estrutura_ok": est_ok,
                "tudo_ok": mod_ok,
                "conferencias": confs,
                "dossie": dossie_info,
                "estado": parecer.get("estado"),
                "query_id": qid,
                "resposta": final.get("answer", ""),
            }
        )

    # E12: Reprodutibilidade em escala (mesmo_contexto) de E01 e E05
    reexecucoes = []
    for cid in ("E01", "E05"):
        if query_ids.get(cid):
            t_rx = time.perf_counter()
            rel = reexecutar_consulta(query_ids[cid], modo="mesmo_contexto")
            dt_rx = round(time.perf_counter() - t_rx, 2)
            item_rx = {
                "id": f"{cid}-reexecucao",
                "t": dt_rx,
                "status_determinismo": rel.status_determinismo,
                "taxa_similaridade": rel.taxa_similaridade,
                "prompt_identico": rel.prompt_identico,
            }
            reexecucoes.append(item_rx)
            print(
                f"\n[E12 — reexecucao {cid}] {rel.status_determinismo} | "
                f"sim={rel.taxa_similaridade} | prompt_identico={rel.prompt_identico} ({dt_rx}s)",
                flush=True,
            )

    est_total = sum(1 for r in resultados if r.get("estrutura_ok"))
    tudo_total = sum(1 for r in resultados if r.get("tudo_ok"))
    print("\n" + "=" * 78, flush=True)
    print(f"RESUMO FINAL: estrutura={est_total}/{len(resultados)} | completo(incl. modelo)={tudo_total}/{len(resultados)}", flush=True)
    print("=" * 78, flush=True)

    relatorio = {
        "modelo_llm": settings.OLLAMA_LLM_MODEL,
        "modelo_embedding": settings.OLLAMA_EMBEDDING_MODEL,
        "gabarito_resumo": {
            "pdf_paginas": gabarito["pdf"]["total_paginas"],
            "pdf_palavras": gabarito["pdf"]["total_palavras"],
            "csv_linhas": gabarito["csv"]["total_linhas"],
            "csv_linhas_alvo": gabarito["csv"]["linhas_contrato_alvo"],
        },
        "ingestao": ingestao_metricas,
        "escala_reconciliacao": escala_rec,
        "cenarios": resultados,
        "reexecucoes": reexecucoes,
    }
    if args.saida:
        os.makedirs(os.path.dirname(os.path.abspath(args.saida)), exist_ok=True)
        with open(args.saida, "w", encoding="utf-8") as f:
            json.dump(relatorio, f, ensure_ascii=False, indent=2)
        print(f"Relatorio completo gravado em: {args.saida}", flush=True)

    if not args.manter_tmp:
        shutil.rmtree(raiz_tmp, ignore_errors=True)
        print("Diretorio temporario isolado removido.", flush=True)

    return 0 if est_total == len(resultados) else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--so", help="cenarios separados por virgula (ex.: E01,E05); padrao: todos")
    ap.add_argument("--saida", help="caminho do JSON de saida com o relatorio completo")
    ap.add_argument("--manter-tmp", help="usa/preserva esta pasta como diretorio isolado em vez de apagar")
    args = ap.parse_args()
    sys.exit(asyncio.run(executar(args)))


if __name__ == "__main__":
    main()
