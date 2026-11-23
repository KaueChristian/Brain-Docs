# -*- coding: utf-8 -*-
"""Diagramas de arquitetura e de fluxo do sistema (figuras 1 a 6)."""
from diag_base import *  # noqa: F401,F403

# ------------------------------------------------------------------ 1. arquitetura em camadas
H_ARQ = 352


def arquitetura(c, w, h):
    moldura(c, 2, 2, w - 4, h - 4, "Computador do auditor — execução 100% local (nenhum dado sai da máquina)")
    xa, wa = 10, 120
    xb, wb = 172, 138
    xc, wc = 348, 94
    top = h - 30
    rotulo(c, xa + wa / 2, top, "Aplicativo desktop (Electron)", 7.8, bold=True, cor=black)
    rotulo(c, xb + wb / 2, top, "Backend (FastAPI · 127.0.0.1:8000)", 7.8, bold=True, cor=black)
    rotulo(c, xc + wc / 2, top, "Serviços locais", 7.8, bold=True, cor=black)

    # coluna A
    caixa(c, xa, 236, wa, 74, "React 19 + TypeScript\nTailwind 4 + shadcn\nterminal de consulta · leitor de PDF · registro e laudo", "Interface (renderer)",
          fill=VERDE_C, stroke=VERDE, size=7.4)
    caixa(c, xa, 178, wa, 40, "contextBridge:\nwindow.electron", "Preload", size=7.4)
    caixa(c, xa, 92, wa, 68, "janela · protocolo app://brain-docs · IPC de arquivos · sobe e vigia o backend", "Processo principal (Node)", size=7.4)
    cilindro(c, xa + 8, 20, wa - 16, 50, "JSON das auditorias\ne das conversas", "user_data/", size=7.4)
    seta(c, xa + wa / 2, 236, xa + wa / 2, 218, dupla=True)
    seta(c, xa + wa / 2, 178, xa + wa / 2, 160, dupla=True)
    seta(c, xa + wa / 2, 92, xa + wa / 2, 70, dupla=True)
    rotulo(c, xa + wa / 2 + 4, 81, "IPC", 6.8, align="l")

    # coluna B
    caixa(c, xb, 262, wb, 48, "/ingest · /chat/stream · /documents · /reproducibility · /governance · /settings", "API REST + SSE", size=7.4)
    caixa(c, xb, 176, wb, 70, "roteador · prompt do auditor · guarda-corpos · parecer.py (conferência das citações) · análises do acervo inteiro", "Motor de IA", size=7.4)
    caixa(c, xb, 90, wb, 70, "OCR · chunker pai–filho · metadados · busca híbrida · agente Pandas · vigência · pseudonimização · acesso por perfil", "Processamento de dados", size=7.4)
    caixa(c, xb, 22, wb, 44, "dossiê selado (SHA-256) · reexecução · log encadeado de governança", "Registro e governança", size=7.4)
    seta(c, xb + wb / 2, 262, xb + wb / 2, 246)
    seta(c, xb + wb / 2, 176, xb + wb / 2, 160)
    seta(c, xa + wa, 290, xb, 290, "HTTP+SSE", dupla=True, rot_dy=3, rot_size=6.4)
    poli(c, [(xb, 270), (xb - 9, 270), (xb - 9, 44), (xb, 44)])

    # coluna C
    caixa(c, xc, 176, wc, 70, "qwen2.5:7b (LLM)\nnomic-embed-text (embeddings)", "Ollama", fill=AZUL_C, stroke=AZUL, size=7.4)
    cilindro(c, xc, 124, wc, 42, "filhos · cosseno", "ChromaDB", size=7.4)
    cilindro(c, xc, 72, wc, 42, "parent_store · coords_store\nraw_pdfs · structured", "Arquivos em data/", size=6.8)
    cilindro(c, xc, 20, wc, 42, "dossiês + SQLite", "audit_logs/", size=7.4)
    seta(c, xb + wb, 211, xc, 211, "HTTP", dupla=True, rot_size=6.4)
    rotulo(c, (xb + wb + xc) / 2, 201, ":11434", 6.2)
    seta(c, xb + wb, 145, xc, 145, dupla=True)
    seta(c, xb + wb, 100, xc, 100, dupla=True)
    seta(c, xb + wb, 41, xc, 41)
    rotulo(c, w - 8, 8, "setas: fluxo de chamadas e de dados", 6.5, align="r", italico=True)


# ------------------------------------------------------------------ 2. pipeline de ingestão
H_ING = 516


def ingestao(c, w, h):
    xm, wm = 8, 238          # coluna principal
    xr, wr = 276, 170        # coluna das saídas
    y = h - 4
    terminal(c, xm + 40, y - 30, wm - 80, 30, "Arquivo do auditor: PDF · TXT · CSV · JSON")
    # separação por tipo
    seta(c, xm + wm / 2, y - 30, xm + wm / 2, y - 48)
    losango(c, xm + wm / 2, y - 66, 120, 36, "Tipo?")
    caixa(c, xr, y - 82, wr, 32, "CSV/JSON → data/structured/\n(agente Pandas, sem vetorizar)", size=7.4, fill=CINZA_C)
    seta(c, xm + wm / 2 + 60, y - 66, xr, y - 66, "CSV/JSON", rot_size=6.6)
    seta(c, xm + wm / 2, y - 84, xm + wm / 2, y - 100, "PDF/TXT", rot_dx=24, rot_dy=-3, rot_size=6.6)

    alt = 36
    gap = 13
    ys = y - 100
    passos = [
        ("1 · Extração por página", "pdfplumber: texto nativo e a caixa de cada palavra", VERDE_C, VERDE),
        None,  # decisão de legibilidade
        ("3 · Coordenadas", "caixas normalizadas de 0 a 1, por arquivo e página", white, black),
        ("4 · Concatenação", "páginas do arquivo unidas, com marcador --- [Documento | Página] ---", white, black),
        ("5 · Fatiamento pai–filho", "pais de 1.500–2.000 tokens em fronteiras normativas; filhos de 180 tokens", white, black),
        ("6 · Metadados por regras", "tipo, jurisdição, data e vigência — sem LLM", white, black),
        ("7 · Embeddings", "nomic-embed-text, prefixo search_document:", white, black),
        ("8 · Gravação em lotes", "filhos no ChromaDB; pais em JSON; arquivo oculto da busca até o fim", VERDE_C, VERDE),
    ]
    pos = {}
    topo = {}
    for i, p in enumerate(passos):
        if p is None:
            cy = ys - 22
            losango(c, xm + wm / 2, cy, 150, 44, "Página legível?\n(volume · lixo · codificação)", size=7.0)
            pos["dec"] = cy
            topo["dec"] = ys
            ys = ys - 44 - 24
            seta(c, xm + wm / 2, cy - 22, xm + wm / 2, ys, "sim", rot_dx=-12, rot_dy=-2, rot_size=6.6)
            continue
        tit, tx, f, s = p
        caixa(c, xm, ys - alt, wm, alt, tx, tit, fill=f, stroke=s, size=7.3)
        pos[i] = ys - alt / 2
        topo[i] = ys
        ys -= alt + gap
        if i < len(passos) - 1:
            seta(c, xm + wm / 2, ys + gap, xm + wm / 2, ys)
    cy = pos["dec"]
    # decisão -> OCR (à direita) e retorno do OCR ao fluxo, antes das coordenadas
    caixa(c, xr, cy - 31, wr, 62, "docTR em lotes de 4 páginas (cancelável); deskew com OpenCV; caixas devolvidas ao enquadramento original", "OCR (página ilegível)", fill=AMBAR_C, stroke=AMBAR, size=7.0)
    seta(c, xm + wm / 2 + 75, cy, xr, cy, "não", rot_size=6.6)
    poli(c, [(xr + 16, cy - 31), (xr + 16, topo[2] + 12), (xm + wm / 2, topo[2] + 12)])

    # armazenamento (direita)
    cilindro(c, xr + 10, pos[2] - 40 - 6, wr - 20, 40, "coords_store/\n<arquivo>/<página>.json", "", size=7.0)
    seta(c, xm + wm, pos[2] - 26, xr + 10, pos[2] - 26)
    cilindro(c, xr + 10, pos[7] - 22, wr - 20, 44, "ChromaDB (filhos, cosseno)\nparent_store/ (pais em JSON)\nraw_pdfs/ (cópia do arquivo)", "", size=7.0)
    seta(c, xm + wm, pos[7], xr + 10, pos[7])

    # nota do tudo-ou-nada
    nota(c, xr, pos[7] + 34, wr, 84, "Tudo ou nada: cancelamento, erro ou queda do processo purgam vetores, pais, coordenadas e a cópia do arquivo. Um diário de indexação marca o que está em curso e é varrido na subida do backend.", size=6.9)


# ------------------------------------------------------------------ 3. pipeline de consulta
H_CON = 520


def consulta(c, w, h):
    xs, ws = 112, 232         # espinha principal
    xl, wl = 6, 96            # esquerda (cálculo)
    xr, wr = 356, 92          # direita (abstenções)
    alt = 34
    gap = 14
    y = h - 2
    terminal(c, xs + 20, y - 30, ws - 40, 30, "Pergunta + acervo da auditoria + histórico da conversa", size=7.6)
    y -= 30
    seta(c, xs + ws / 2, y, xs + ws / 2, y - 14)
    y -= 14
    losango(c, xs + ws / 2, y - 18, 150, 36, "Auditoria sem documentos?", size=7.2)
    caixa(c, xr, y - 34, wr, 32, "Abstenção imediata\n(sem rotear nem buscar)", fill=AMBAR_C, stroke=AMBAR, size=6.9)
    seta(c, xs + ws / 2 + 75, y - 18, xr, y - 18, "sim", rot_size=6.6)
    y -= 36
    seta(c, xs + ws / 2, y, xs + ws / 2, y - gap, "não", rot_dx=10, rot_dy=-1, rot_size=6.6)
    y -= gap

    def passo(ytop, titulo, texto, fill=white, stroke=black, alt_=alt, x_=xs, w_=ws):
        caixa(c, x_, ytop - alt_, w_, alt_, texto, titulo, fill=fill, stroke=stroke, size=7.2)
        return ytop - alt_

    y = passo(y, "Condensação da pergunta", "o LLM reformula com o histórico; saneador descarta comentários do modelo")
    seta(c, xs + ws / 2, y, xs + ws / 2, y - gap); y -= gap
    y = passo(y, "Roteador (saída estruturada)", "SEMANTIC · TABULAR · HYBRID; sem planilha, TABULAR vira SEMANTIC")
    ybr = y
    # ramo esquerdo: Pandas
    caixa(c, xl, ybr - 78, wl, 72, "agente Pandas sobre as planilhas da auditoria; a conta é do código, não do modelo", "TABULAR / HYBRID", fill=CINZA_C, size=6.9)
    poli(c, [(xs + ws * 0.18, ybr), (xs + ws * 0.18, ybr - 8), (xl + wl, ybr - 8)])
    rotulo(c, xl + wl + 3, ybr - 6, "", 6)
    seta(c, xs + ws / 2, y, xs + ws / 2, y - gap); y -= gap
    y = passo(y, "Recuperação híbrida", "busca densa nos filhos (Chroma, com o filtro do acervo) + BM25 nos pais; relevância do pai = cosseno + 0,3 × cobertura lexical", alt_=48)
    seta(c, xs + ws / 2, y, xs + ws / 2, y - 12); y -= 12
    losango(c, xs + ws / 2, y - 17, 130, 34, "Algum pai ≥ 0,87?", size=7.4)
    caixa(c, xr, y - 33, wr, 32, "Abstenção do sistema\n(sem chamar o modelo)", fill=AMBAR_C, stroke=AMBAR, size=6.9)
    seta(c, xs + ws / 2 + 65, y - 17, xr, y - 17, "não", rot_size=6.6)
    y -= 34
    seta(c, xs + ws / 2, y, xs + ws / 2, y - gap, "sim", rot_dx=10, rot_dy=-1, rot_size=6.6); y -= gap
    y = passo(y, "Montagem do contexto", "orçamento da janela (16.384 tokens), histórico limitado e guarda-corpo de normas ausentes", alt_=36)
    seta(c, xs + ws / 2, y, xs + ws / 2, y - gap); y -= gap
    y = passo(y, "Síntese", "isolar_sintese() e LLM com o formato restrito ao esquema JSON (qwen2.5:7b, temperatura 0)", fill=AZUL_C, stroke=AZUL, alt_=36)
    # Pandas desce e entra na síntese
    poli(c, [(xl + wl / 2, ybr - 78), (xl + wl / 2, y + 18), (xs, y + 18)])
    seta(c, xs + ws / 2, y, xs + ws / 2, y - gap); y -= gap
    y = passo(y, "Conferência das citações (parecer.py)", "trecho localizado palavra a palavra; página e coordenadas vêm do documento", fill=VERDE_C, stroke=VERDE, alt_=36)
    seta(c, xs + ws / 2, y, xs + ws / 2, y - gap); y -= gap
    y = passo(y, "Entrega", "SSE para a tela, dossiê selado gravado e leitor aberto no trecho conferido", fill=VERDE_C, stroke=VERDE, alt_=36)
    # legenda de cores
    caixa(c, xr, 8, 12, 8, fill=AMBAR_C, stroke=AMBAR, r=1)
    rotulo(c, xr + 16, 9.5, "caminho de abstenção", 6.6, align="l")
    caixa(c, xr, 22, 12, 8, fill=AZUL_C, stroke=AZUL, r=1)
    rotulo(c, xr + 16, 23.5, "chamada ao modelo", 6.6, align="l")
    caixa(c, xr, 36, 12, 8, fill=VERDE_C, stroke=VERDE, r=1)
    rotulo(c, xr + 16, 37.5, "verificação em código", 6.6, align="l")


# ------------------------------------------------------------------ 4. Parent Document Retriever
H_PDR = 236


def pdr(c, w, h):
    x0 = 92
    larg = w - x0 - 8
    rotulo(c, x0 + larg / 2, h - 12, "Documento do acervo (páginas concatenadas, com marcador de página)", 7.6, bold=True, cor=black)
    # pais
    py, ph = h - 70, 44
    lp = larg / 3
    for i in range(3):
        caixa(c, x0 + i * lp + 2, py, lp - 4, ph, "1.500–2.000 tokens\ncortado em Capítulo · Art. · §", f"Pai {i + 1}", fill=CINZA_C, size=7.0)
    rotulo(c, x0 - 6, py + ph / 2 - 3, "parent_store", 7.2, align="r", bold=True, cor=black)
    rotulo(c, x0 - 6, py + ph / 2 - 12, "(JSON em disco)", 6.6, align="r")
    # filhos
    fy, fh = h - 138, 30
    n = 5
    lf = lp / n
    for i in range(3):
        for j in range(n):
            achado = (i == 1 and j == 2)
            caixa(c, x0 + i * lp + 2 + j * (lp - 4) / n, fy, (lp - 4) / n - 2, fh, "180" if achado else "", fill=VERDE_C if achado else white,
                  stroke=VERDE if achado else CINZA, size=6.4, lw=1.2 if achado else 0.6, r=1.5)
    rotulo(c, x0 - 6, fy + fh / 2 - 3, "ChromaDB", 7.2, align="r", bold=True, cor=black)
    rotulo(c, x0 - 6, fy + fh / 2 - 12, "(filhos + vetores)", 6.6, align="r")
    # ligação filho -> pai
    achx = x0 + 1 * lp + 2 + 2.5 * (lp - 4) / n - 1
    seta(c, achx, fy + fh, achx, py, "doc_id", rot_dx=4, rot_align="l", rot_size=6.8, cor=VERDE, lw=1.2)
    for i in range(3):
        for j in range(n):
            pass
    # pergunta -> busca
    caixa(c, 8, 12, 150, 42, "embedding da pergunta (prefixo search_query:)\nbusca por cosseno entre os filhos", "1 · Busca nos filhos", size=7.0, fill=white)
    poli(c, [(158, 33), (achx, 33), (achx, fy)], cor=VERDE, lw=1.2)
    caixa(c, 196 + 8, 12, 118, 42, "o código remove duplicatas e devolve o pai inteiro", "2 · Resolve o pai", size=7.0)
    caixa(c, 336, 12, 108, 42, "o modelo lê o pai: a cláusula vem junto do que ela rege", "3 · Contexto do LLM", size=7.0, fill=AZUL_C, stroke=AZUL)
    seta(c, 158 + 4, 33, 196 + 8, 33, dash=(2, 2))
    seta(c, 196 + 8 + 118, 33, 336, 33)
    rotulo(c, x0 + larg / 2 + 40, fy - 10, "filho: 180 tokens (sobreposição de 36) — é o que vira vetor e é achado pela busca", 6.8, cor=CINZA)


# ------------------------------------------------------------------ 5. conferência das citações
H_CONF = 262


def conferencia(c, w, h):
    # coluna 1: JSON do modelo
    caixa(c, 6, 40, 112, h - 52, "", "JSON do modelo", fill=AZUL_C, stroke=AZUL, size=7.4, valign="t")
    itens = ["base_normativa[ ]", "  arquivo · pagina", "  trecho_citado", "  fundamento", "desvios_materiais[ ]", "  tipo · descricao", "  arquivo · pagina", "  trecho_citado", "parecer · estado · lacuna"]
    yy = h - 36
    for it in itens:
        rotulo(c, 14, yy, it, 7.0, align="l", cor=black)
        yy -= 11.5
    # coluna 2: conferência
    caixa(c, 146, 40, 150, h - 52, "", "Conferência no código", fill=VERDE_C, stroke=VERDE, size=7.4, valign="t")
    regras = ["localiza o trecho, palavra a", "palavra, nos documentos que", "ENTRARAM no contexto", "(cobertura mínima de 0,75);", "", "a página vem do marcador do", "documento, não do que o", "modelo declarou;", "", "norma da pergunta ausente do", "contexto vira CITACAO_INEXISTENTE", "mesmo que o modelo esqueça."]
    yy = h - 36
    for it in regras:
        rotulo(c, 154, yy, it, 7.0, align="l", cor=black)
        yy -= 11.0
    # coluna 3: situações
    caixa(c, 324, 40, 122, h - 52, "", "Situação de cada citação", size=7.4, valign="t")
    sits = [("conferido", VERDE, VERDE_C), ("local_corrigido", VERDE, VERDE_C), ("nao_localizado", AMBAR, AMBAR_C), ("sem_trecho", CINZA, CINZA_C)]
    yy = h - 58
    for nome, st, fl in sits:
        caixa(c, 334, yy - 20, 102, 22, nome, fill=fl, stroke=st, size=7.2, r=2)
        yy -= 30
    rotulo(c, 385, 53, "coordenadas por linha, só nas duas primeiras", 6.3, cor=CINZA)
    seta(c, 118, h / 2 + 6, 146, h / 2 + 6)
    seta(c, 296, h / 2 + 6, 324, h / 2 + 6)
    # saída
    caixa(c, 6, 4, w - 12, 28, "texto do documento no lugar da cópia do modelo · coordenadas por linha · linha \"Verificação automática\" para toda correção · markdown das 4 seções montado do JSON", "Saída: parecer estruturado e conferido", fill=white, stroke=black, size=7.0, valign="m")


# ------------------------------------------------------------------ 6. dossiê e verificação
H_DOS = 300


def dossie(c, w, h):
    caixa(c, 6, 20, 190, h - 28, "", "Dossiê da consulta (<uuid>.json, somente leitura)", fill=CINZA_C, size=7.6, valign="t", align="l")
    campos = ["pergunta e histórico enviado", "rota e justificativa do roteador", "escopo (documentos da auditoria)",
              "prompt de sistema EXATO entregue ao modelo", "trechos consultados + SHA-256 de cada um",
              "parâmetros: modelo, digest, temperatura,", "   num_ctx, num_predict, formato de saída",
              "resposta, resposta bruta e parecer estruturado", "tempos por etapa", "selo SHA-256 de TODOS os campos"]
    yy = h - 46
    for i, cp in enumerate(campos):
        rotulo(c, 16, yy, cp, 7.1, align="l", cor=black, bold=(i == len(campos) - 1))
        yy -= 12.5
    # fluxo à direita
    xr, wr = 226, 220
    caixa(c, xr, h - 52, wr, 40, "criação exclusiva + arquivo somente leitura; recusa regravar o mesmo ID", "1 · Gravação única", size=7.2)
    seta(c, 196, h - 32, xr, h - 32)
    caixa(c, xr, h - 108, wr, 44, "a cada leitura, recalcula o selo: íntegro ou não confere (409 na reexecução)", "2 · Verificação do selo", size=7.2, fill=VERDE_C, stroke=VERDE)
    seta(c, xr + wr / 2, h - 52, xr + wr / 2, h - 64)
    caixa(c, xr, h - 164, wr, 44, "reenvia o prompt gravado, com a síntese isolada de qualquer cache", "3 · Reexecução (acervo atual)", size=7.2, fill=AZUL_C, stroke=AZUL)
    seta(c, xr + wr / 2, h - 108, xr + wr / 2, h - 120)
    caixa(c, xr, h - 220, wr, 44, "prompt idêntico? parecer idêntico?", "4 · Comparação", size=7.2)
    seta(c, xr + wr / 2, h - 164, xr + wr / 2, h - 176)
    des = [("Nada mudou", VERDE, VERDE_C), ("O parecer mudou", AMBAR, AMBAR_C), ("O acervo mudou", AMBAR, AMBAR_C), ("O sistema mudou", AMBAR, AMBAR_C)]
    xw = (wr - 3 * 4) / 4
    for i, (t, st, fl) in enumerate(des):
        caixa(c, xr + i * (xw + 4), 22, xw, 36, t, fill=fl, stroke=st, size=6.7, r=2)
        seta(c, xr + i * (xw + 4) + xw / 2, h - 220, xr + i * (xw + 4) + xw / 2, 58)
    rotulo(c, xr + wr / 2, 10, "desfechos mostrados ao auditor (mais \"Verificação indisponível\")", 6.5, cor=CINZA)


# ------------------------------------------------------------------ 7. análises sobre o acervo inteiro
H_ANA = 306


def analises(c, w, h):
    cx = 225
    # linha 1: pergunta -> reconhecimento -> (não) pipeline comum
    terminal(c, 8, h - 37, 112, 30, "Pergunta original do usuário", size=7.4)
    losango(c, cx, h - 22, 150, 38, "Pede o acervo inteiro?\n(reconhecido por código)", size=7.0)
    seta(c, 120, h - 22, cx - 75, h - 22)
    caixa(c, 332, h - 40, 114, 36, "pipeline comum: roteador, recuperação e limiar de relevância", fill=CINZA_C, size=6.9)
    seta(c, cx + 75, h - 22, 332, h - 22, "não", rot_size=6.6)
    # linha 2: base comum
    seta(c, cx, h - 41, cx, h - 56, "sim", rot_dx=11, rot_dy=-1, rot_size=6.6)
    caixa(c, 40, h - 98, 370, 42, "unidades do acervo (artigo, parágrafo, cláusula, seção numerada), remontadas dos pais do índice; papel de cada documento: referência ou examinado",
          "Base comum", size=7.2)
    # linha 3: as quatro análises (código)
    lanes = [("1 · Varredura", "lê toda unidade; o tema vira radicais"),
             ("5 · Exigências", "levanta toda frase de obrigação da referência"),
             ("4 · Planilha", "extrai as regras do texto e aplica a toda linha"),
             ("4 · Documento", "pareia as seções pelo título")]
    xs = [8, 118, 228, 338]
    for (tit, tx), x in zip(lanes, xs):
        caixa(c, x, h - 160, 104, 46, tx, "Código: " + tit, fill=VERDE_C, stroke=VERDE, size=6.8)
        seta(c, x + 52, h - 98, x + 52, h - 114)
        seta(c, x + 52, h - 160, x + 52, h - 176)
    # linha 4: modelo
    caixa(c, 8, h - 208, 434, 32, "uma chamada, com saída restrita ao esquema do parecer: julga o que o código levantou e redige a conclusão",
          "Modelo (qwen2.5:7b)", fill=AZUL_C, stroke=AZUL, size=7.2)
    seta(c, cx, h - 208, cx, h - 222)
    # linha 5: conferência
    caixa(c, 8, h - 262, 434, 40, "“evidenciada” só com trecho localizado no documento examinado; achados do sistema fora do esquema do modelo; desvio repetido pelo modelo descartado; contagem apurada colada à conclusão",
          "Código: conferência", fill=VERDE_C, stroke=VERDE, size=7.0)
    seta(c, cx, h - 262, cx, h - 276)
    terminal(c, 60, 6, 330, 22, "parecer com a seção da análise · desvios do sistema · dossiê selado · reexecução", size=7.0)
