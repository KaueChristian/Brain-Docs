"""
Validação end-to-end ao vivo da Etapa 7 (Onda 3 remanescente):
  - GOV-4: Pseudo-anonimização LGPD determinística + mascaramento em coords_store,
           RBAC por metadados (ChromaDB Metadata Filtering + BM25 + /api/documents/file 403),
           reclassificação em tempo real sem reindexar,
           Direito ao Esquecimento em lote (com Certificado SHA-256 e zero resíduo),
           Log estruturado encadeado (JSONL + cadeia SHA-256 + detecção de adulteração).
  - REC-5: Índice em memória no PersistentDocStore (sem varredura O(n) em disco).
  - REC-7: Pais órfãos excluídos do BM25 + reconciliação via API.
  - ING-5: Páginas lógicas via \\f e rastreamento linha_inicial/linha_final em TXT.
  - ING-7: Contenção contra path traversal em planilhas estruturadas.

Executa contra um servidor `uvicorn` REAL e um `Ollama` REAL (`qwen2.5:7b` +
`nomic-embed-text`), sempre em um diretório temporário isolado — NUNCA grava
nem modifica `data/` do repositório nem `%APPDATA%\\Brain-Docs`.

Uso:
    .\\venv\\Scripts\\python.exe backend/tools/validar_etapa7.py [--port 8007] [--keep-temp]
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


# ---------------------------------------------------------------------------
# Geração de documentos sintéticos controlados (gabarito conhecido)
# ---------------------------------------------------------------------------

PII_CRUS = [
    "123.456.789-01",
    "12345678901",
    "4.567.890",
    "carlos.nogueira@empresa-exemplo.com.br",
    "99876-5432",
    "Carlos Henrique Nogueira",
]


def _gerar_pdf(caminho: Path, paginas: List[List[str]]) -> None:
    styles = getSampleStyleSheet()
    body = ParagraphStyle(
        "Corpo",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=11,
        leading=15,
        spaceAfter=10,
    )
    story = []
    for idx, paragrafos in enumerate(paginas):
        if idx > 0:
            story.append(PageBreak())
        for texto in paragrafos:
            story.append(Paragraph(texto, body))
    doc = SimpleDocTemplate(
        str(caminho),
        pagesize=A4,
        leftMargin=2 * cm,
        rightMargin=2 * cm,
        topMargin=2 * cm,
        bottomMargin=2 * cm,
    )
    doc.build(story)


def _criar_corpus_sintetico(pasta: Path) -> Dict[str, Path]:
    pasta.mkdir(parents=True, exist_ok=True)

    termo_pdf = pasta / "TERMO_CONFIDENCIAL_LGPD.pdf"
    _gerar_pdf(
        termo_pdf,
        [
            [
                "TERMO DE ADESAO E SIGILO TECNICO - PROCESSO INTERNO 2026/088",
                (
                    "Contratado: Carlos Henrique Nogueira, brasileiro, consultor tecnico, "
                    "portador do CPF nº 123.456.789-01 e RG 4.567.890 SSP/GO, "
                    "e-mail carlos.nogueira@empresa-exemplo.com.br, "
                    "telefone (62) 99876-5432, domiciliado em Goiania/GO."
                ),
                (
                    "Clausula 3a: O valor global da consultoria tecnica especializada e de "
                    "R$ 48.500,00 (quarenta e oito mil e quinhentos reais), com vigencia de "
                    "12 meses contados a partir de 01/03/2026."
                ),
            ],
            [
                "TERMO DE ADESAO E SIGILO TECNICO - CONTINUACAO",
                (
                    "Clausula 6a: O contratado Carlos Henrique Nogueira, inscrito no "
                    "CPF 12345678901, obriga-se a manter sigilo absoluto sobre os papeis "
                    "de trabalho produzidos durante a auditoria."
                ),
                (
                    "Clausula 7a: A multa por rescisao antecipada imotivada e fixada em "
                    "15% (quinze por cento) sobre o saldo remanescente do contrato."
                ),
            ],
        ],
    )

    edital_pdf = pasta / "EDITAL_PUBLICO_2026.pdf"
    _gerar_pdf(
        edital_pdf,
        [
            [
                "EDITAL DE PREGAO ELETRONICO Nº 042/2026 - MUNICIPIO DE GOIANIA",
                (
                    "A Secretaria Municipal de Educacao torna publico o presente Edital "
                    "de Licitacao nos termos da Lei nº 14.133/2021."
                ),
                (
                    "Art. 1o Objeto: Aquisicao de equipamentos de informatica para "
                    "laboratorios escolares municipais. O valor maximo estimado e de "
                    "R$ 250.000,00 (duzentos e cinquenta mil reais)."
                ),
                (
                    "Art. 2o O prazo de entrega dos equipamentos e de 30 (trinta) dias "
                    "corridos apos a emissao da nota de empenho."
                ),
            ]
        ],
    )

    memorial_txt = pasta / "MEMORIAL_DESCRITIVO.txt"
    memorial_txt.write_text(
        (
            "MEMORIAL DESCRITIVO - LOTE 1\n"
            "Especificacao tecnica: fornecimento de 50 notebooks corporativos com garantia "
            "on-site de 36 meses e suporte telefonico em horario comercial.\n"
            "\f"
            "CRONOGRAMA FISICO-FINANCEIRO\n"
            "A entrega da primeira parcela de equipamentos ocorre em 15 dias uteis apos a "
            "assinatura da ordem de fornecimento pela fiscalizacao do contrato.\n"
            "\f"
            "CONDICOES DE RECEBIMENTO DEFINITIVO\n"
            "O termo de recebimento definitivo sera emitido pela comissao tecnica em ate "
            "10 dias uteis apos a conclusao dos testes de aceitacao.\n"
        ),
        encoding="utf-8",
    )

    csv_file = pasta / "planilha_custos.csv"
    csv_file.write_text(
        "item,quantidade,valor_unitario\nNotebook,50,4200.00\nMonitor,50,800.00\n",
        encoding="utf-8",
    )

    return {
        "termo": termo_pdf,
        "edital": edital_pdf,
        "memorial": memorial_txt,
        "csv": csv_file,
    }


# ---------------------------------------------------------------------------
# Helpers HTTP sem dependências externas
# ---------------------------------------------------------------------------


def _http_json(
    method: str,
    url: str,
    payload: Optional[Dict[str, Any]] = None,
    headers: Optional[Dict[str, str]] = None,
    timeout: float = 240.0,
) -> Tuple[int, Any]:
    body = None
    req_headers = dict(headers or {})
    if payload is not None:
        body = json.dumps(payload).encode("utf-8")
        req_headers.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=body, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
            ctype = resp.headers.get("Content-Type", "")
            if "application/json" in ctype:
                return resp.status, json.loads(raw.decode("utf-8"))
            return resp.status, raw
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            return e.code, json.loads(raw.decode("utf-8"))
        except Exception:
            return e.code, raw.decode("utf-8", errors="replace")


def _http_multipart_upload(
    url: str,
    file_path: Path,
    upload_filename: Optional[str] = None,
    fields: Optional[Dict[str, str]] = None,
    timeout: float = 240.0,
) -> Tuple[int, Any]:
    boundary = "----BrainDocsEtapa7Boundary987654"
    parts: List[bytes] = []
    for k, v in (fields or {}).items():
        parts.append(
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="{k}"\r\n\r\n'
            f"{v}\r\n".encode("utf-8")
        )
    fname = upload_filename or file_path.name
    data = file_path.read_bytes()
    parts.append(
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="files"; filename="{fname}"\r\n'
        f"Content-Type: application/octet-stream\r\n\r\n".encode("utf-8")
        + data
        + b"\r\n"
    )
    parts.append(f"--{boundary}--\r\n".encode("utf-8"))
    body = b"".join(parts)

    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            return e.code, json.loads(raw.decode("utf-8"))
        except Exception:
            return e.code, raw.decode("utf-8", errors="replace")


def _checar_ollama() -> Dict[str, Any]:
    code, body = _http_json("GET", "http://localhost:11434/api/tags", timeout=10.0)
    if code != 200 or not isinstance(body, dict):
        raise RuntimeError(f"Ollama indisponível em localhost:11434 (HTTP {code}): {body}")
    modelos = [m.get("name", "") for m in body.get("models", [])]
    tem_llm = any(m.startswith("qwen2.5:7b") for m in modelos)
    tem_emb = any(m.startswith("nomic-embed-text") for m in modelos)
    if not tem_llm or not tem_emb:
        raise RuntimeError(f"Modelos obrigatórios ausentes no Ollama. Disponíveis: {modelos}")
    return {"modelos": modelos}


def _esperar_servidor(base_url: str, timeout: float = 45.0) -> Dict[str, Any]:
    inicio = time.time()
    ultimo_erro = ""
    while time.time() - inicio < timeout:
        try:
            code, body = _http_json("GET", f"{base_url}/api/status", timeout=5.0)
            if code == 200 and isinstance(body, dict):
                return body
            ultimo_erro = f"HTTP {code}: {body}"
        except Exception as e:
            ultimo_erro = str(e)
        time.sleep(0.5)
    raise RuntimeError(f"Servidor uvicorn não respondeu em {timeout}s: {ultimo_erro}")


def _buscar_vazamento_pii_em_pasta(pasta: Path) -> List[str]:
    vazamentos: List[str] = []
    if not pasta.exists():
        return vazamentos
    for arq in pasta.rglob("*"):
        if not arq.is_file():
            continue
        if arq.suffix.lower() not in {".json", ".jsonl", ".txt"}:
            continue
        try:
            conteudo = arq.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for pii in PII_CRUS:
            if pii in conteudo:
                vazamentos.append(f"{arq.relative_to(pasta)} contém {pii!r}")
    return vazamentos


def _assert(cond: bool, msg: str) -> None:
    if not cond:
        raise AssertionError(f"FALHA DE VALIDAÇÃO: {msg}")


# ---------------------------------------------------------------------------
# Fluxo principal de validação ao vivo
# ---------------------------------------------------------------------------


def executar_validacao(port: int, keep_temp: bool) -> int:
    print("=== VALIDAÇÃO AO VIVO — ETAPA 7 (GOV-4, REC-5, REC-7, ING-5, ING-7) ===")
    ollama_info = _checar_ollama()
    print(f"[OK] Ollama ativo com modelos: {', '.join(ollama_info['modelos'])}")

    tmp_root = Path(tempfile.mkdtemp(prefix="braindocs_val_etapa7_"))
    print(f"[INFO] Diretório temporário isolado: {tmp_root}")

    dirs = {
        "DATA_DIR": tmp_root / "raw_pdfs",
        "CHROMA_PERSIST_DIR": tmp_root / "chromadb_store",
        "PARENT_STORE_DIR": tmp_root / "parent_store",
        "COORD_STORE_DIR": tmp_root / "coords_store",
        "STRUCTURED_DATA_DIR": tmp_root / "structured",
        "INGEST_JOURNAL_DIR": tmp_root / "ingest_journal",
        "AUDIT_LOG_DIR": tmp_root / "audit_logs",
        "GOVERNANCE_LOG_DIR": tmp_root / "governance_logs",
    }
    for d in dirs.values():
        d.mkdir(parents=True, exist_ok=True)

    corpus = _criar_corpus_sintetico(tmp_root / "corpus_src")
    base_url = f"http://127.0.0.1:{port}"

    env = os.environ.copy()
    for k, v in dirs.items():
        env[k] = str(v)
    env["PYTHONUTF8"] = "1"

    server_log = tmp_root / "uvicorn.log"
    log_fp = open(server_log, "w", encoding="utf-8")
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
        ],
        cwd=str(BACKEND_DIR),
        env=env,
        stdout=log_fp,
        stderr=subprocess.STDOUT,
    )

    try:
        status0 = _esperar_servidor(base_url)
        print(
            f"[OK] uvicorn real em {base_url} | llm={status0.get('llm')} "
            f"| lgpd_anonimizacao={status0.get('lgpd_anonimizacao')} "
            f"| perfis_rbac={status0.get('perfis_rbac')}"
        )
        _assert(status0.get("lgpd_anonimizacao") is True, "lgpd_anonimizacao deve ser True")
        _assert("leitor" in (status0.get("perfis_rbac") or []), "perfis_rbac deve incluir leitor")

        # ------------------------------------------------------------------
        # 1. INGESTÃO + LGPD NER + AUTO-CLASSIFICAÇÃO + ING-5 + ING-7
        # ------------------------------------------------------------------
        print("\n--- 1. Ingestão, LGPD NER, ING-5 (TXT \\f) e ING-7 (CSV path traversal) ---")
        code, r_termo_wrap = _http_multipart_upload(f"{base_url}/api/ingest", corpus["termo"])
        print(f"Upload TERMO_CONFIDENCIAL_LGPD.pdf -> HTTP {code} | {json.dumps(r_termo_wrap, ensure_ascii=False)}")
        _assert(code == 200 and r_termo_wrap.get("results"), f"Upload termo falhou: {code} {r_termo_wrap}")
        r_termo = r_termo_wrap["results"][0]
        _assert(r_termo.get("status") == "success", f"Status termo != success: {r_termo}")
        _assert(r_termo.get("nivel_acesso") == "confidencial", f"Esperado nivel_acesso=confidencial, veio {r_termo.get('nivel_acesso')}")
        _assert(int(r_termo.get("lgpd_entidades_mascaradas", 0)) >= 5, f"Esperado >=5 entidades únicas (CPF, RG, email, tel, pessoa), veio {r_termo}")
        _assert(int(r_termo.get("lgpd_ocorrencias_mascaradas", 0)) >= 7, f"Esperado >=7 ocorrências (CPF e pessoa nas 2 páginas), veio {r_termo}")

        # Conferir ZERO PII cru nos stores persistidos (parent_store, coords_store, governance_logs)
        for label, pasta_check in [
            ("parent_store", dirs["PARENT_STORE_DIR"]),
            ("coords_store", dirs["COORD_STORE_DIR"]),
            ("governance_logs", dirs["GOVERNANCE_LOG_DIR"]),
        ]:
            vaz = _buscar_vazamento_pii_em_pasta(pasta_check)
            _assert(not vaz, f"Vazamento de PII cru em {label}: {vaz}")
        print("[OK] Zero PII cru em parent_store, coords_store e governance_logs.")

        # Confirmar que pseudônimos canônicos estão presentes em parent_store E coords_store
        parent_blob = "\n".join(
            p.read_text(encoding="utf-8") for p in dirs["PARENT_STORE_DIR"].glob("*.json")
        )
        coord_blob = "\n".join(
            p.read_text(encoding="utf-8") for p in dirs["COORD_STORE_DIR"].rglob("*.json")
        )
        for token in ("[CPF_OCULTO_1]", "[PESSOA_OCULTA_1]", "[EMAIL_OCULTO_1]", "[TELEFONE_OCULTO_1]", "[RG_OCULTO_1]"):
            _assert(token in parent_blob, f"Token {token} ausente em parent_store")
            _assert(token in coord_blob, f"Token {token} ausente em coords_store")
        # E verificar que o CPF sem pontuação na página 2 compartilhou o MESMO token [CPF_OCULTO_1] (não criou [CPF_OCULTO_2])
        _assert("[CPF_OCULTO_2]" not in parent_blob, "CPF na pág. 2 deveria reutilizar [CPF_OCULTO_1]")
        print("[OK] Pseudônimos canônicos consistentes entre páginas e presentes em coords_store.")

        code, r_edital_wrap = _http_multipart_upload(f"{base_url}/api/ingest", corpus["edital"])
        r_edital = (r_edital_wrap.get("results") or [{}])[0] if isinstance(r_edital_wrap, dict) else {}
        print(f"Upload EDITAL_PUBLICO_2026.pdf -> HTTP {code} | nivel={r_edital.get('nivel_acesso')}")
        _assert(code == 200 and r_edital.get("nivel_acesso") == "publico", f"Esperado edital publico: {r_edital_wrap}")

        code, r_txt_wrap = _http_multipart_upload(f"{base_url}/api/ingest", corpus["memorial"])
        r_txt = (r_txt_wrap.get("results") or [{}])[0] if isinstance(r_txt_wrap, dict) else {}
        print(f"Upload MEMORIAL_DESCRITIVO.txt -> HTTP {code} | pages_processed={r_txt.get('pages_processed')} | nivel={r_txt.get('nivel_acesso')}")
        _assert(code == 200 and r_txt.get("pages_processed") == 3, f"ING-5 esperado 3 páginas lógicas: {r_txt_wrap}")
        txt_parents = [
            json.loads(p.read_text(encoding="utf-8"))
            for p in dirs["PARENT_STORE_DIR"].glob("*.json")
            if json.loads(p.read_text(encoding="utf-8")).get("metadata", {}).get("nome_arquivo") == "MEMORIAL_DESCRITIVO.txt"
        ]
        _assert(txt_parents and all(d["metadata"].get("paginacao_txt") == "form_feed" for d in txt_parents), "Metadado paginacao_txt != form_feed")
        _assert(all(d["metadata"].get("linha_inicial", 0) >= 1 and d["metadata"].get("linha_final", 0) >= d["metadata"].get("linha_inicial", 0) for d in txt_parents), "Metadados de linha ausentes no TXT")
        print(f"[OK] ING-5 verificado: 3 páginas \\f, paginacao_txt=form_feed, linhas={[(d['metadata']['linha_inicial'], d['metadata']['linha_final']) for d in txt_parents]}")

        code, r_csv = _http_multipart_upload(
            f"{base_url}/api/ingest",
            corpus["csv"],
            upload_filename="../../evil_escape.csv",
        )
        print(f"Upload ../../evil_escape.csv -> HTTP {code} | {json.dumps(r_csv, ensure_ascii=False)}")
        _assert(code == 200, f"Upload CSV falhou: {code} {r_csv}")
        _assert(not (tmp_root / "evil_escape.csv").exists(), "ING-7 FALHOU: CSV escapou para tmp_root!")
        _assert(not (tmp_root.parent / "evil_escape.csv").exists(), "ING-7 FALHOU: CSV escapou para parent!")
        _assert((dirs["STRUCTURED_DATA_DIR"] / "evil_escape.csv").is_file(), "CSV seguro não foi gravado em STRUCTURED_DATA_DIR")
        print("[OK] ING-7 verificado: path traversal bloqueado e arquivo contido em STRUCTURED_DATA_DIR.")

        # ------------------------------------------------------------------
        # 2. RBAC EM /api/documents/file E /api/chat (BLOQUEIO + PERMISSÃO)
        # ------------------------------------------------------------------
        print("\n--- 2. RBAC: bloqueio HTTP 403, bloqueio em /api/chat e acesso autorizado ---")
        for perfil, arq, esperado in [
            ("leitor", "TERMO_CONFIDENCIAL_LGPD.pdf", 403),
            ("auditor_junior", "TERMO_CONFIDENCIAL_LGPD.pdf", 403),
            ("auditor_senior", "TERMO_CONFIDENCIAL_LGPD.pdf", 200),
            ("leitor", "EDITAL_PUBLICO_2026.pdf", 200),
        ]:
            qs = urllib.parse.urlencode({"filename": arq, "perfil_acesso": perfil})
            code, _ = _http_json("GET", f"{base_url}/api/documents/file?{qs}")
            print(f"GET /api/documents/file ({arq}, perfil={perfil}) -> HTTP {code} (esperado {esperado})")
            _assert(code == esperado, f"Esperado HTTP {esperado}, veio {code}")

        # Chat bloqueado com escopo explícito para perfil leitor
        code, r_bloq_escopo = _http_json(
            "POST",
            f"{base_url}/api/chat",
            {
                "question": "Qual o valor global da consultoria e a multa por rescisao?",
                "documentos": ["TERMO_CONFIDENCIAL_LGPD.pdf"],
                "perfil_acesso": "leitor",
            },
        )
        print(
            f"POST /api/chat (leitor, escopo confidencial) -> HTTP {code} | "
            f"sources={len(r_bloq_escopo.get('sources', []))} | "
            f"answer={r_bloq_escopo.get('answer', '')[:140]!r}"
        )
        _assert(code == 200, f"Erro inesperado: {code} {r_bloq_escopo}")
        _assert(len(r_bloq_escopo.get("sources", [])) == 0, "Leitor não pode receber fontes de doc confidencial")
        _assert("48.500" not in r_bloq_escopo.get("answer", ""), "Vazamento de valor confidencial para leitor!")
        _assert("acesso" in r_bloq_escopo.get("answer", "").lower() or "perfil" in r_bloq_escopo.get("answer", "").lower(), "Resposta de bloqueio deve explicar restrição de perfil")

        # Chat bloqueado SEM escopo explícito (Chroma Metadata Filtering + BM25 RBAC)
        code, r_bloq_global = _http_json(
            "POST",
            f"{base_url}/api/chat",
            {
                "question": "Qual o valor global da consultoria tecnica e a multa por rescisao no TERMO_CONFIDENCIAL_LGPD.pdf?",
                "perfil_acesso": "leitor",
            },
        )
        print(
            f"POST /api/chat (leitor, sem escopo, perguntando sobre confidencial) -> HTTP {code} | "
            f"sources={[s['filename'] for s in r_bloq_global.get('sources', [])]} | "
            f"answer={r_bloq_global.get('answer', '')[:140]!r}"
        )
        _assert(code == 200, f"Erro inesperado: {code}")
        _assert(
            all(s["filename"] != "TERMO_CONFIDENCIAL_LGPD.pdf" for s in r_bloq_global.get("sources", [])),
            "TERMO_CONFIDENCIAL_LGPD.pdf vazou nas fontes do leitor!",
        )
        _assert("48.500" not in r_bloq_global.get("answer", ""), "Valor confidencial vazou na resposta global do leitor!")

        # Chat autorizado para leitor no edital público (Ollama REAL)
        code, r_pub = _http_json(
            "POST",
            f"{base_url}/api/chat",
            {
                "question": "Qual o valor maximo estimado e o prazo de entrega no EDITAL_PUBLICO_2026.pdf?",
                "perfil_acesso": "leitor",
            },
        )
        print(
            f"POST /api/chat (leitor, edital publico) -> HTTP {code} | query_id={r_pub.get('query_id')} | "
            f"sources={[s['filename'] for s in r_pub.get('sources', [])]} | "
            f"answer={r_pub.get('answer', '')[:180]!r}"
        )
        _assert(code == 200, f"Chat público falhou: {code} {r_pub}")
        _assert("250.000" in r_pub.get("answer", ""), f"Ollama não citou R$ 250.000,00: {r_pub.get('answer')}")
        _assert("30" in r_pub.get("answer", ""), f"Ollama não citou 30 dias: {r_pub.get('answer')}")

        # ------------------------------------------------------------------
        # 3. OLLAMA REAL EM DOC ANONIMIZADO + COORDENADAS + REPRODUTIBILIDADE + TXT PAG 2
        # ------------------------------------------------------------------
        print("\n--- 3. Ollama real em doc anonimizado, coordenadas visuais, reprodutibilidade e TXT pág. 2 ---")
        code, r_sen = _http_json(
            "POST",
            f"{base_url}/api/chat",
            {
                "question": (
                    "No TERMO_CONFIDENCIAL_LGPD.pdf, qual e o valor global da consultoria, "
                    "qual e o percentual da multa por rescisao e como aparecem o nome e o CPF do contratado?"
                ),
                "documentos": ["TERMO_CONFIDENCIAL_LGPD.pdf"],
                "perfil_acesso": "auditor_senior",
            },
        )
        ans_sen = r_sen.get("answer", "")
        qid_sen = r_sen.get("query_id")
        print(f"POST /api/chat (auditor_senior, termo LGPD) -> HTTP {code} | query_id={qid_sen}")
        print(f"  Resposta: {ans_sen[:420]!r}")
        _assert(code == 200 and qid_sen, f"Chat auditor_senior falhou: {code} {r_sen}")
        _assert("48.500" in ans_sen, f"Esperado 48.500 na resposta: {ans_sen}")
        _assert("15%" in ans_sen or "15" in ans_sen, f"Esperado 15% na resposta: {ans_sen}")
        _assert(
            "CPF_OCULTO_1" in ans_sen or "PESSOA_OCULTA_1" in ans_sen,
            f"Esperado pseudônimo LGPD ([CPF_OCULTO_1] ou [PESSOA_OCULTA_1]) na resposta: {ans_sen}",
        )
        for pii in PII_CRUS:
            _assert(pii not in ans_sen, f"PII cru {pii!r} vazou na resposta do LLM!")

        # Conferir que coordenadas visuais (Etapa 4) localizaram citações no PDF anonimizado
        parecer = r_sen.get("parecer") or {}
        evs = parecer.get("base_normativa") or []
        evs_localizadas = [
            e for e in evs
            if (e.get("verificacao") or {}).get("coordenadas")
        ]
        print(f"  Evidências na base_normativa: {len(evs)} | com caixas visuais localizadas: {len(evs_localizadas)}")
        _assert(len(evs_localizadas) >= 1, f"Esperada ao menos 1 evidência com caixas visuais localizadas: {evs}")

        # Conferir dossiê + perfil_acesso gravado + reexecução determinística
        code, dossie_json = _http_json("GET", f"{base_url}/api/reproducibility/{qid_sen}")
        _assert(code == 200 and dossie_json.get("integridade_ok") is True, f"Dossiê não íntegro: {dossie_json}")
        _assert(dossie_json.get("perfil_acesso") == "auditor_senior", f"perfil_acesso não selado no dossiê: {dossie_json.get('perfil_acesso')}")

        code, reexec = _http_json(
            "POST",
            f"{base_url}/api/reproducibility/{qid_sen}/reexecute",
            {"modo": "mesmo_contexto"},
        )
        print(
            f"  Reexecução (mesmo_contexto) -> HTTP {code} | "
            f"status_determinismo={reexec.get('status_determinismo')} | "
            f"taxa_similaridade={reexec.get('taxa_similaridade')} | "
            f"respostas_identicas={reexec.get('respostas_identicas')}"
        )
        _assert(
            code == 200
            and reexec.get("status_determinismo") == "determinismo_estrito"
            and reexec.get("respostas_identicas") is True,
            f"Reexecução não determinística: {reexec}",
        )

        # ING-5: busca pela página 2 do TXT multi-página
        code, r_txt_q = _http_json(
            "POST",
            f"{base_url}/api/chat",
            {
                "question": "O que diz a pagina 2 do MEMORIAL_DESCRITIVO.txt sobre a entrega da primeira parcela?",
                "documentos": ["MEMORIAL_DESCRITIVO.txt"],
                "perfil_acesso": "auditor_junior",
            },
        )
        print(f"POST /api/chat (TXT pág 2) -> HTTP {code} | answer={r_txt_q.get('answer', '')[:200]!r}")
        _assert(code == 200 and "15" in r_txt_q.get("answer", ""), f"Esperado '15 dias uteis' na pág 2 do TXT: {r_txt_q}")

        # ------------------------------------------------------------------
        # 4. RECLASSIFICAÇÃO RBAC SEM REINDEXAR
        # ------------------------------------------------------------------
        print("\n--- 4. Reclassificação RBAC em tempo real sem reindexar ---")
        code, r_patch = _http_json(
            "PATCH",
            f"{base_url}/api/documents/classificacao",
            {"filename": "TERMO_CONFIDENCIAL_LGPD.pdf", "nivel_acesso": "publico"},
        )
        print(f"PATCH classificacao (confidencial -> publico) -> HTTP {code} | {r_patch}")
        _assert(code == 200 and r_patch.get("nivel_acesso") == "publico", f"PATCH falhou: {code} {r_patch}")

        qs_leitor = urllib.parse.urlencode({"filename": "TERMO_CONFIDENCIAL_LGPD.pdf", "perfil_acesso": "leitor"})
        code, _ = _http_json("GET", f"{base_url}/api/documents/file?{qs_leitor}")
        print(f"GET /api/documents/file (leitor após virar publico) -> HTTP {code} (esperado 200)")
        _assert(code == 200, f"Esperado HTTP 200 após reclassificar para publico, veio {code}")

        # Reverter para confidencial e confirmar volta do 403
        code, _ = _http_json(
            "PATCH",
            f"{base_url}/api/documents/classificacao",
            {"filename": "TERMO_CONFIDENCIAL_LGPD.pdf", "nivel_acesso": "confidencial"},
        )
        _assert(code == 200, "Falha ao reverter classificação")
        code, _ = _http_json("GET", f"{base_url}/api/documents/file?{qs_leitor}")
        print(f"GET /api/documents/file (leitor após voltar a confidencial) -> HTTP {code} (esperado 403)")
        _assert(code == 403, f"Esperado HTTP 403 após reverter para confidencial, veio {code}")

        # ------------------------------------------------------------------
        # 5. REC-7: ÓRFÃO IGNORADO PELO BM25 + RECONCILIAÇÃO VIA API
        # ------------------------------------------------------------------
        print("\n--- 5. REC-7: pai órfão ignorado pelo BM25 e reconciliado via API ---")
        orfao_path = dirs["PARENT_STORE_DIR"] / "orfao-fantasma-etapa7.json"
        orfao_path.write_text(
            json.dumps(
                {
                    "page_content": "XYLOPHONE_ORFAO_999 clausula fantasma que nunca deve aparecer no BM25.",
                    "metadata": {
                        "nome_arquivo": "ORFAO_FANTASMA.pdf",
                        "pagina": 1,
                        "paginas": "1",
                        "nivel_acesso": "publico",
                    },
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        code, r_orfao_q = _http_json(
            "POST",
            f"{base_url}/api/chat",
            {
                "question": "O que diz o documento sobre XYLOPHONE_ORFAO_999?",
                "perfil_acesso": "administrador",
            },
        )
        _assert(
            all(s["filename"] != "ORFAO_FANTASMA.pdf" for s in r_orfao_q.get("sources", [])),
            f"REC-7 FALHOU: pai órfão foi recuperado: {r_orfao_q.get('sources')}",
        )
        print("[OK] BM25 ignorou pai órfão plantado em parent_store.")

        code, r_rec = _http_json("POST", f"{base_url}/api/governance/reconcile-orphans")
        print(f"POST /api/governance/reconcile-orphans -> HTTP {code} | {r_rec}")
        _assert(code == 200 and r_rec.get("pais_orfaos_removidos") == 1, f"Reconciliação esperada=1: {r_rec}")
        _assert(not orfao_path.exists(), "Arquivo do pai órfão não foi removido do disco")

        # ------------------------------------------------------------------
        # 6. DIREITO AO ESQUECIMENTO EM LOTE + CERTIFICADO SHA-256 + ZERO RESÍDUO
        # ------------------------------------------------------------------
        print("\n--- 6. Direito ao Esquecimento (LGPD Art. 18, VI) ---")
        code, cert = _http_json(
            "POST",
            f"{base_url}/api/governance/erasure",
            {
                "filenames": ["TERMO_CONFIDENCIAL_LGPD.pdf"],
                "motivo": "Validacao ao vivo Art. 18, VI LGPD",
                "incluir_dossies": True,
            },
        )
        print(f"POST /api/governance/erasure -> HTTP {code} | {json.dumps(cert, ensure_ascii=False)}")
        _assert(code == 200, f"Erasure falhou: {code} {cert}")
        _assert(cert.get("verificacao_zero_residuo") is True, f"verificacao_zero_residuo != True: {cert}")
        _assert(len(cert.get("certificado_sha256", "")) == 64, "certificado_sha256 inválido")
        elim = cert.get("eliminados") or {}
        _assert(elim.get("fatias", 0) > 0 and elim.get("pais", 0) > 0, f"Esperado fatias/pais > 0: {elim}")
        _assert(elim.get("arquivos_originais") == 1, f"Esperado 1 arquivo original removido: {elim}")
        _assert(elim.get("dossies", 0) >= 1, f"Esperado ao menos 1 dossiê removido: {elim}")

        # Edital público intacto; termo apagado retorna 404
        qs_ed = urllib.parse.urlencode({"filename": "EDITAL_PUBLICO_2026.pdf", "perfil_acesso": "leitor"})
        code_ed, _ = _http_json("GET", f"{base_url}/api/documents/file?{qs_ed}")
        _assert(code_ed == 200, f"Edital público foi afetado indevidamente! HTTP {code_ed}")

        qs_tm = urllib.parse.urlencode({"filename": "TERMO_CONFIDENCIAL_LGPD.pdf", "perfil_acesso": "administrador"})
        code_tm, _ = _http_json("GET", f"{base_url}/api/documents/file?{qs_tm}")
        _assert(code_tm == 404, f"Documento apagado ainda retornou HTTP {code_tm}")

        # Reconsulta após eliminação -> abstém-se
        code, r_pos = _http_json(
            "POST",
            f"{base_url}/api/chat",
            {
                "question": "Qual o valor global da consultoria no TERMO_CONFIDENCIAL_LGPD.pdf?",
                "perfil_acesso": "administrador",
            },
        )
        _assert(
            all(s["filename"] != "TERMO_CONFIDENCIAL_LGPD.pdf" for s in r_pos.get("sources", [])),
            "Documento eliminado ainda apareceu em consulta!",
        )
        print("[OK] Eliminação LGPD confirmada: zero resíduo, dossiê purgado, certificado emitido, edital intacto.")

        # ------------------------------------------------------------------
        # 7. LOG ESTRUTURADO ENCADEADO + DETECÇÃO DE ADULTERAÇÃO
        # ------------------------------------------------------------------
        print("\n--- 7. Log estruturado encadeado (SHA-256) e detecção de adulteração ---")
        code, r_logs = _http_json("GET", f"{base_url}/api/governance/logs?limit=200")
        _assert(code == 200, f"GET /api/governance/logs falhou: {code}")
        cadeia = r_logs.get("cadeia") or {}
        tipos_vistos = {ev.get("event_type") for ev in r_logs.get("items", [])}
        print(f"Eventos no log: {cadeia.get('total')} | integro={cadeia.get('integro')} | tipos={sorted(tipos_vistos)}")
        _assert(cadeia.get("integro") is True, f"Cadeia de governança não está íntegra: {cadeia}")
        for esperado in (
            "INGEST_COMPLETED",
            "RBAC_ACCESS_DENIED",
            "RBAC_CLASSIFICATION_CHANGED",
            "QUERY_EXECUTED",
            "ORPHANS_RECONCILED",
            "RIGHT_TO_ERASURE",
        ):
            _assert(esperado in tipos_vistos, f"Tipo de evento obrigatório ausente no log: {esperado}")

        vaz_final = _buscar_vazamento_pii_em_pasta(dirs["GOVERNANCE_LOG_DIR"])
        _assert(not vaz_final, f"PII cru encontrado no log de governança: {vaz_final}")

        # Testar detecção de adulteração em cópia isolada do events.jsonl
        from core import audit_logger
        from core.config import settings

        copia_log_dir = tmp_root / "tamper_test"
        copia_log_dir.mkdir(parents=True, exist_ok=True)
        src_log = dirs["GOVERNANCE_LOG_DIR"] / "events.jsonl"
        dst_log = copia_log_dir / "events.jsonl"
        linhas = src_log.read_text(encoding="utf-8").splitlines()
        _assert(len(linhas) >= 3, "Log precisa ter ao menos 3 linhas para teste de adulteração")
        ev1 = json.loads(linhas[1])
        ev1["payload"]["adulterado"] = True
        linhas[1] = json.dumps(ev1, ensure_ascii=False)
        dst_log.write_text("\n".join(linhas) + "\n", encoding="utf-8")

        orig_dir = settings.GOVERNANCE_LOG_DIR
        try:
            settings.GOVERNANCE_LOG_DIR = str(copia_log_dir)
            check_tamper = audit_logger.verificar_cadeia_logs()
        finally:
            settings.GOVERNANCE_LOG_DIR = orig_dir

        print(f"Teste de adulteração em cópia: integro={check_tamper['integro']} | erro={check_tamper['erro']}")
        _assert(check_tamper["integro"] is False, "Adulteração no log não foi detectada!")

        print("\n=== TODAS AS 7 VERIFICAÇÕES AO VIVO DA ETAPA 7 PASSARAM COM SUCESSO ===")
        return 0

    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)
        log_fp.close()
        if not keep_temp:
            shutil.rmtree(tmp_root, ignore_errors=True)
            print(f"[CLEANUP] Diretório temporário removido: {tmp_root}")
        else:
            print(f"[INFO] Diretório temporário mantido (--keep-temp): {tmp_root}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Validação ao vivo da Etapa 7 do Brain-Docs")
    parser.add_argument("--port", type=int, default=8007, help="Porta local para o uvicorn isolado")
    parser.add_argument("--keep-temp", action="store_true", help="Mantém o diretório temporário após encerrar")
    args = parser.parse_args()
    sys.exit(executar_validacao(port=args.port, keep_temp=args.keep_temp))


if __name__ == "__main__":
    main()
