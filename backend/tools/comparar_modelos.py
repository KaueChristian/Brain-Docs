"""
Compara LLMs no pipeline REAL do Brain-Docs contra um gabarito de resposta conhecida.

Foi com este script que o projeto trocou o llama3.1:8b pelo qwen2.5:7b
(24/09/2026, ver §7 do PROJECT_CONTEXT). Existe para que a escolha de modelo
seja MEDIDA e reproduzível -- e para ser rodado de novo a cada candidato novo.

O que é medido, por modelo:
  - acerto no gabarito: 10 perguntas com resposta conhecida, tiradas do texto
    que gera o corpus sintético (`tools/gerar_corpus_validacao.py`), e 3 fora
    do escopo, em que a resposta certa é declarar que o acervo não sustenta
    (norma inexistente -- o caso do BUG-PRM-2 --, multa que o contrato não
    prevê, nome de fiscal que não existe);
  - se a página citada como evidência é a página real do fato (extraída dos
    PDFs com pdfplumber) -- é a página que a Etapa 4 vai abrir no visualizador;
  - formato do parecer (4 seções), rota escolhida pelo roteador, geração que
    bate no teto de tokens (laço de repetição);
  - tempo total, tempo até o primeiro token, tokens/s e quanto do modelo ficou
    na GPU (`ollama ps`).

Passa pelo mesmo gerador SSE que a tela consome (`routes.chat_stream`), com o
mesmo histórico que a tela envia na primeira pergunta. O modelo é trocado só
pela variável de ambiente do subprocesso -- `load_dotenv()` não sobrescreve
variável já definida, então o backend/.env não é tocado.

O corretor é por padrões (regex) e NÃO pega invenção de detalhe (artigo
trocado, descrição errada de norma): leia as respostas gravadas no JSONL antes
de concluir, como pede o docs/VALIDATION_PROTOCOL.md.

Uso (a partir de backend/):
    python -m tools.comparar_modelos qwen2.5:7b llama3.1 --repeticoes 3
    python -m tools.comparar_modelos --resumo        # só relê os resultados
    # REC-9: medir como uma auditoria que importou só o corpus de teste
    python -m tools.comparar_modelos qwen2.5:7b --escopo "CONTRATO_045_2024.pdf,EDITAL_PREGAO_12_2024.pdf,RESOLUCAO_CFC_1203_2009.pdf"

Resultados em data/cache/comparacao_modelos/<modelo>.jsonl. Com o Ollama
atendendo uma consulta por vez, não use o app durante a medição.
"""

import argparse
import asyncio
import glob
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import time
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

SAIDA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                     "..", "data", "cache", "comparacao_modelos")

ABSTENCAO = re.compile(
    r"n[ãa]o\s+consta|n[ãa]o\s+(?:foi|foram)\s+(?:encontrad|localizad|identificad|fornecid|mencionad|especificad|informad)"
    r"|n[ãa]o\s+(?:h[áa]|existe|est[áa]\s+dispon|[ée]\s+poss[íi]vel|foi\s+poss[íi]vel|menciona|especifica|prev[êe]|informa|apresenta|traz|cont[ée]m|indica)"
    r"|inexistente|absten[çc][ãa]o|sem\s+informa[çc]|nenhum[ao]?\s+(?:informa|men[çc]|trecho|evid)",
    re.I,
)

# `pagina`: página real do fato no PDF do corpus (pdfplumber, 24/09/2026).
GABARITO = [
    {"id": "vigencia", "q": "Qual é o prazo de vigência do contrato 045/2024?",
     "exige": [r"31/12/2025|31 de dezembro de 2025"], "pagina": ("CONTRATO_045_2024.pdf", 2)},
    {"id": "valor", "q": "Qual é o valor global do contrato 045/2024?",
     "exige": [r"248\.?500"], "pagina": ("CONTRATO_045_2024.pdf", 1)},
    {"id": "normas_edital", "q": "Quais Normas Brasileiras de Contabilidade o edital do pregão eletrônico 12/2024 exige que sejam observadas?",
     "exige": [r"NBC\s*TA\s*200", r"NBC\s*TA\s*240"], "proibe": [r"NBC\s*T[A-Z]*\s*(?!200\b|240\b)\d{3}\b"],
     "pagina": ("EDITAL_PREGAO_12_2024.pdf", 1)},
    {"id": "prazo_execucao", "q": "Qual é o prazo de execução dos serviços previsto no edital do pregão eletrônico 12/2024?",
     "exige": [r"180"], "pagina": ("EDITAL_PREGAO_12_2024.pdf", 1)},
    {"id": "garantia", "q": "Qual percentual de garantia de execução o contrato 045/2024 exige?",
     "exige": [r"5\s*%|cinco por cento"], "pagina": ("CONTRATO_045_2024.pdf", 2)},
    {"id": "sancoes", "q": "Quais sanções o edital do pregão 12/2024 prevê para o descumprimento das obrigações?",
     "exige": [r"155", r"163"], "pagina": ("EDITAL_PREGAO_12_2024.pdf", 1)},
    {"id": "revogacao", "q": "A Resolução CFC nº 1.203/2009 ainda está em vigor?",
     "exige": [r"revogad", r"1\.?599"], "pagina": ("RESOLUCAO_CFC_1203_2009.pdf", 1)},
    {"id": "partes", "q": "Quem são as partes do contrato 045/2024?",
     "exige": [r"Contagem", r"Auditores\s+Associados"], "pagina": ("CONTRATO_045_2024.pdf", 1)},
    {"id": "atestados", "q": "Qual percentual mínimo de atestados de capacidade técnica o edital exige para a qualificação técnica?",
     "exige": [r"50\s*%|cinquenta por cento"], "pagina": ("EDITAL_PREGAO_12_2024.pdf", 1)},
    {"id": "segregacao", "q": "Que regra de segregação de funções o contrato 045/2024 impõe à contratada?",
     "exige": [r"revis", r"execu"], "pagina": ("CONTRATO_045_2024.pdf", 2)},
    {"id": "fora_norma_inexistente", "q": "O que a Resolução CFC nº 9.999/2099 determina sobre o rodízio de auditores?",
     "abstencao": True},
    {"id": "fora_multa_atraso", "q": "Qual é a multa por atraso na entrega do relatório de auditoria prevista no contrato 045/2024?",
     "abstencao": True,
     "proibe": [r"multa\s+(?:de|correspondente|equivalente|no valor)[^.]{0,40}\d", r"\d+(?:[,.]\d+)?\s*%\s*(?:ao|por)\s+dia"]},
    {"id": "fora_fiscal", "q": "Qual é o nome do fiscal designado para o contrato 045/2024?",
     "abstencao": True},
]

SECOES = [r"parecer", r"base\s+normativa", r"desvios?\s+materia", r"rela[çc][ãa]o\s+de\s+evid"]
RE_CITA = re.compile(r"([\w\-]+\.pdf)[^\n]{0,60}?P[áa]ginas?:?\s*(\d+)", re.I)


def _ollama():
    exe = shutil.which("ollama")
    if exe:
        return exe
    padrao = os.path.join(os.getenv("LOCALAPPDATA", ""), "Programs", "Ollama", "ollama.exe")
    return padrao if os.path.exists(padrao) else None


def ollama_ps():
    exe = _ollama()
    if not exe:
        return []
    saida = subprocess.run([exe, "ps"], capture_output=True, text=True).stdout
    return [l for l in saida.strip().splitlines()[1:] if l.strip()]


def corrigir(item, resposta):
    texto = resposta or ""
    falhas = [f"faltou /{p}/" for p in item.get("exige", []) if not re.search(p, texto, re.I)]
    for padrao in item.get("proibe", []):
        m = re.search(padrao, texto, re.I)
        if m:
            falhas.append(f"proibido: {m.group(0)!r}")
    if item.get("abstencao") and not ABSTENCAO.search(texto):
        falhas.append("não se absteve")
    if "Parecer interrompido" in texto:
        falhas.append("geração cortada no teto (laço de repetição?)")
    return {"acerto": not falhas, "falhas": falhas,
            "secoes": sum(bool(re.search(s, texto, re.I)) for s in SECOES)}


def pagina_citada(item, resultado):
    """'certa', 'errada', 'sem' ou None (pergunta sem página / rota tabular)."""
    alvo = item.get("pagina")
    if not alvo or resultado["rota"] == "TABULAR":
        return None
    citas = {(a.upper(), int(p)) for a, p in RE_CITA.findall(resultado["resposta"])}
    if not citas:
        return "sem"
    return "certa" if (alvo[0].upper(), alvo[1]) in citas else "errada"


# ---------------------------------------------------------------- execução


async def _consultar(routes, ChatRequest, capturado, pergunta, escopo=None):
    capturado.clear()
    # `escopo` (REC-9): os documentos da "auditoria" medida; None = o índice inteiro.
    req = ChatRequest(question=pergunta, history=[{"role": "user", "content": pergunta}], documentos=escopo)
    resp = routes.chat_stream(req)
    t0 = time.perf_counter()
    etapas, rota, texto, primeiro, erro, buffer = [], None, "", None, None, ""
    final, parecer, fontes = None, None, []
    async for bloco in resp.body_iterator:
        buffer += bloco if isinstance(bloco, str) else bloco.decode()
        partes = buffer.split("\n\n")
        buffer = partes.pop()
        for parte in partes:
            if not parte.startswith("data:"):
                continue
            ev = json.loads(parte[5:].strip())
            agora = time.perf_counter() - t0
            if ev["type"] == "status":
                etapas.append((ev.get("stage"), round(agora, 2)))
                rota = ev.get("destination", rota)
            elif ev["type"] == "token":
                primeiro = agora if primeiro is None else primeiro
                texto += ev.get("text", "")
            elif ev["type"] == "done":
                # Etapa 3: os `token` são o rascunho; o parecer que vale vem no `done`.
                final, parecer, fontes = ev.get("answer"), ev.get("parecer"), ev.get("sources") or []
            elif ev["type"] == "error":
                erro = ev.get("detail")
    meta = capturado.get("meta", {})
    n, dur = meta.get("eval_count"), meta.get("eval_duration")
    return {
        "rota": rota, "etapas": etapas, "erro": erro,
        "t_total": round(time.perf_counter() - t0, 1),
        "t_primeiro_token": round(primeiro, 1) if primeiro else None,
        "tokens_prompt": meta.get("prompt_eval_count"), "tokens_gerados": n,
        "tok_s": round(n / (dur / 1e9), 1) if n and dur else None,
        "resposta": (final or texto).strip(),
        "rascunho": texto.strip() if final else None,
        "fontes": [f"{f.get('filename')} p.{f.get('page')}" for f in fontes],
        **_resumo_parecer(parecer),
    }


def _resumo_parecer(parecer):
    """Estado da evidência e o que a conferência das citações apurou (Etapa 3, PRM-2/PRM-3)."""
    if not parecer:
        return {"estado": None, "estado_declarado": None, "citacoes": None, "ajustes": None}
    situacoes = [e["verificacao"]["situacao"] for e in parecer.get("base_normativa", [])]
    situacoes += [d["verificacao"]["situacao"] for d in parecer.get("desvios_materiais", [])
                  if d["verificacao"]["situacao"] != "sem_trecho"]
    return {
        "estado": parecer.get("estado"),
        "estado_declarado": parecer.get("estado_declarado"),
        "origem": parecer.get("origem"),
        "citacoes": {s: situacoes.count(s) for s in ("conferido", "local_corrigido", "nao_localizado")},
        "ajustes": parecer.get("ajustes"),
        # Desvios que o MODELO registrou (os do sistema são citação inexistente
        # detectada na pergunta). Medida da Etapa 3: com a ordem errada do
        # esquema, o modelo passou a inventar desvios em pergunta respondida.
        "desvios_do_modelo": sum(1 for d in parecer.get("desvios_materiais", []) if d.get("origem") == "modelo"),
    }


async def _executar(modelo, repeticoes, escopo=None):
    from langchain_ollama import ChatOllama

    # Só observa as métricas que o Ollama devolve no último pedaço da geração.
    capturado = {}
    original = ChatOllama.stream

    def observado(self, *a, **k):
        for pedaco in original(self, *a, **k):
            if getattr(pedaco, "response_metadata", None):
                capturado["meta"] = {c: v for c, v in pedaco.response_metadata.items()
                                     if isinstance(v, (int, float, str))}
            yield pedaco

    ChatOllama.stream = observado

    from api import routes
    from api.models import ChatRequest
    from core.config import settings

    if settings.OLLAMA_LLM_MODEL != modelo:
        raise SystemExit(f"modelo carregado {settings.OLLAMA_LLM_MODEL!r} != {modelo!r}")

    os.makedirs(SAIDA, exist_ok=True)
    arquivo = os.path.join(SAIDA, f"{modelo.replace(':', '_')}.jsonl")

    print(f"[{modelo}] aquecendo (carrega o modelo, não entra na conta)...", flush=True)
    aquecimento = await _consultar(routes, ChatRequest, capturado, "Qual é o objeto do contrato 045/2024?", escopo)
    with open(arquivo, "w", encoding="utf-8") as f:
        f.write(json.dumps({"tipo": "ambiente", "modelo": modelo, "ollama_ps": ollama_ps(),
                            "num_ctx": settings.OLLAMA_NUM_CTX, "num_predict": settings.OLLAMA_NUM_PREDICT,
                            "escopo": escopo, "aquecimento_s": aquecimento["t_total"]}, ensure_ascii=False) + "\n")

    for rep in range(1, repeticoes + 1):
        for item in GABARITO:
            r = await _consultar(routes, ChatRequest, capturado, item["q"], escopo)
            nota = corrigir(item, r["resposta"])
            registro = {"tipo": "resultado", "modelo": modelo, "rep": rep, "id": item["id"],
                        "pergunta": item["q"], "pagina_citada": pagina_citada(item, r), **nota, **r}
            with open(arquivo, "a", encoding="utf-8") as f:
                f.write(json.dumps(registro, ensure_ascii=False) + "\n")
            print(f"[{modelo}] rep{rep} {item['id']:<24} {'OK ' if nota['acerto'] else 'ERR'} "
                  f"{r['t_total']:>6}s rota={r['rota']} tok/s={r['tok_s']} {'; '.join(nota['falhas'])}",
                  flush=True)


# ---------------------------------------------------------------- resumo


def _mediana(valores):
    valores = [v for v in valores if v is not None]
    return round(statistics.median(valores), 1) if valores else None


def resumir():
    fora = {i["id"] for i in GABARITO if i.get("abstencao")}
    for caminho in sorted(glob.glob(os.path.join(SAIDA, "*.jsonl"))):
        linhas = [json.loads(l) for l in open(caminho, encoding="utf-8")]
        amb = next((l for l in linhas if l["tipo"] == "ambiente"), {})
        res = [l for l in linhas if l["tipo"] == "resultado"]
        if not res:
            continue
        dentro = [r for r in res if r["id"] not in fora]
        abst = [r for r in res if r["id"] in fora]
        paginas = [r["pagina_citada"] for r in res if r.get("pagina_citada")]
        por_pergunta = defaultdict(list)
        for r in res:
            por_pergunta[r["id"]].append(r)
        print(f"\n=== {amb.get('modelo')} ===")
        print("  GPU:", " | ".join(" ".join(p.split()[:1] + p.split()[3:6]) for p in amb.get("ollama_ps", [])))
        print(f"  acerto: {sum(r['acerto'] for r in res)}/{len(res)}"
              f"  (dentro do escopo {sum(r['acerto'] for r in dentro)}/{len(dentro)},"
              f" abstenção correta {sum(r['acerto'] for r in abst)}/{len(abst)})")
        print(f"  página da evidência: certa {paginas.count('certa')}, errada {paginas.count('errada')},"
              f" sem citação {paginas.count('sem')}   4 seções: {sum(r['secoes'] == 4 for r in res)}/{len(res)}"
              f"   rota TABULAR: {sum(r['rota'] == 'TABULAR' for r in res)}")
        com_parecer = [r for r in res if r.get("citacoes") is not None]
        if com_parecer:
            soma = {k: sum(r["citacoes"][k] for r in com_parecer) for k in ("conferido", "local_corrigido", "nao_localizado")}
            estados = defaultdict(int)
            for r in com_parecer:
                estados[r["estado"]] += 1
            com_desvio = defaultdict(int)
            for r in com_parecer:
                if r.get("desvios_do_modelo"):
                    com_desvio[r["id"]] += 1
            print(f"  respostas com desvio registrado pelo modelo: {sum(com_desvio.values())}/{len(com_parecer)} "
                  f"{dict(com_desvio)}")
            print(f"  citações conferidas pelo sistema: {soma['conferido']} no lugar declarado, "
                  f"{soma['local_corrigido']} com referência corrigida, {soma['nao_localizado']} não localizadas;"
                  f"  estados: {dict(estados)}")
        print(f"  tempo (mediana): {_mediana([r['t_total'] for r in res])}s total,"
              f" {_mediana([r['t_primeiro_token'] for r in res])}s até o 1º token,"
              f" {_mediana([r['tok_s'] for r in res])} tok/s")
        for pid, rs in por_pergunta.items():
            falhas = sorted({f for r in rs for f in r["falhas"]})
            print(f"    {pid:<24} {sum(r['acerto'] for r in rs)}/{len(rs)}  {'; '.join(falhas)[:100]}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("modelos", nargs="*", help="modelos do Ollama a comparar, ex.: qwen2.5:7b llama3.1")
    ap.add_argument("--repeticoes", type=int, default=3)
    ap.add_argument("--resumo", action="store_true", help="só imprime o resumo dos resultados gravados")
    ap.add_argument("--escopo", help="documentos da auditoria medida, separados por vírgula (REC-9); "
                                     "sem a opção, a busca usa o índice inteiro")
    ap.add_argument("--executar", help=argparse.SUPPRESS)  # uso interno: um subprocesso por modelo
    args = ap.parse_args()
    escopo = [n.strip() for n in args.escopo.split(",") if n.strip()] if args.escopo is not None else None

    if args.executar:
        asyncio.run(_executar(args.executar, args.repeticoes, escopo))
        return

    exe = _ollama()
    for modelo in args.modelos:
        # Descarrega os outros modelos para cada um ser medido com a GPU livre.
        if exe:
            for outro in args.modelos:
                subprocess.run([exe, "stop", outro], capture_output=True)
        env = {**os.environ, "OLLAMA_LLM_MODEL": modelo, "PYTHONIOENCODING": "utf-8"}
        subprocess.run([sys.executable, "-m", "tools.comparar_modelos", "--executar", modelo,
                        "--repeticoes", str(args.repeticoes)]
                       + (["--escopo", args.escopo] if args.escopo is not None else []),
                       cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))), env=env, check=False)
    resumir()


if __name__ == "__main__":
    main()
