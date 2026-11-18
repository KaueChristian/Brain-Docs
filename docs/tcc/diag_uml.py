# -*- coding: utf-8 -*-
"""Diagramas UML: casos de uso, sequência, estados, classes e o mapa de armazenamento."""
from diag_base import *  # noqa: F401,F403

# ------------------------------------------------------------------ casos de uso
H_UC = 478


def casos_de_uso(c, w, h):
    bx0, bx1 = 100, w - 100
    moldura(c, bx0, 4, bx1 - bx0, h - 8, "Brain-Docs", dash=None, stroke=black, size=8.5)
    cx = (bx0 + bx1) / 2
    ew, eh = 200, 25
    linhas = [
        "Criar e excluir auditorias",
        "Organizar conversas da auditoria",
        "Cancelar importação",
        "Importar documentos",
        "Indexar o documento",
        "Remover documento do acervo",
        "Consultar o acervo",
        "Conferir a citação no PDF",
        "Emitir laudo em PDF",
        "Consultar o registro da consulta",
        "Verificar se o acervo mudou",
    ]
    passo = 38
    ys = [h - 46 - i * passo for i in range(len(linhas))]
    for t, y in zip(linhas, ys):
        dest = t in ("Consultar o acervo", "Conferir a citação no PDF")
        elipse(c, cx, y, ew, eh, t, fill=VERDE_C if dest else white, stroke=VERDE if dest else black, size=7.6)

    def rel(i, j, tipo):
        """seta tracejada de i para j (elipses adjacentes), com o estereótipo ao lado"""
        ya, yb = ys[i], ys[j]
        if ya > yb:
            y1, y2 = ya - eh / 2, yb + eh / 2
        else:
            y1, y2 = ya + eh / 2, yb - eh / 2
        seta(c, cx, y1, cx, y2, dash=(3, 2), aberta=True, lw=0.8)
        rotulo(c, cx + 5, (y1 + y2) / 2 - 2, f"«{tipo}»", 6.6, align="l", italico=True)

    rel(2, 3, "extend")
    rel(3, 4, "include")
    rel(7, 6, "extend")
    rel(8, 9, "extend")
    rel(10, 9, "extend")

    ay = h / 2 - 18
    ator(c, 40, ay, "Auditor")
    for i in (0, 1, 3, 5, 6, 9):
        seta(c, 52, ay + 25, cx - ew / 2 + (6 if i in (0, 1) else 0), ys[i], lw=0.6, cor=CINZA, aberta=True)
    ator(c, w - 40, ay, "Ollama\n(modelo local)")
    for i in (4, 6, 10):
        seta(c, w - 52, ay + 25, cx + ew / 2 - (6 if i == 4 else 0), ys[i], lw=0.6, cor=CINZA, aberta=True)
    rotulo(c, 40, 8, "ator primário", 6.6, italico=True)
    rotulo(c, w - 40, 8, "ator secundário", 6.6, italico=True)


# ------------------------------------------------------------------ sequência
H_SEQ = 440


def sequencia(c, w, h):
    nomes = ["Auditor", "Interface\n(React)", "API\n(FastAPI)", "Recuperação\n(vector_ops)", "Ollama", "parecer.py", "Dossiê\n(audit_logs)"]
    n = len(nomes)
    xs = [34 + i * (w - 68) / (n - 1) for i in range(n)]
    topo = h - 4
    for x, nm in zip(xs, nomes):
        c.saveState()
        c.setDash(3, 3)
        c.setStrokeColor(CINZA)
        c.setLineWidth(0.6)
        c.line(x, topo - 30, x, 6)
        c.restoreState()
    for x, nm in zip(xs, nomes):
        caixa(c, x - 31, topo - 30, 62, 30, nm, size=7.0, fill=CINZA_C)
    # barra de ativação da API (desenhada antes das mensagens)
    c.saveState()
    c.setFillColor(white)
    c.setStrokeColor(black)
    c.setLineWidth(0.7)
    c.rect(xs[2] - 3, 20, 6, h - 86, stroke=1, fill=1)
    c.restoreState()
    msgs = [
        (0, 1, "1: digita a pergunta", False),
        (1, 2, "2: POST /chat/stream (pergunta, histórico, documentos)", False),
        (2, 4, "3: reescrever e rotear", False),
        (4, 2, "4: destino", True),
        (2, 3, "5: recuperar_documentos(escopo)", False),
        (3, 2, "6: pais pertinentes (ou nenhum)", True),
        (2, 4, "7: síntese em JSON restrito", False),
        (2, 1, "8: SSE: status e rascunho", True),
        (2, 5, "9: conferir citações", False),
        (5, 2, "10: parecer estruturado", True),
        (2, 6, "11: gravar e selar", False),
        (2, 1, "12: SSE done (parecer, fontes, query_id)", True),
        (1, 0, "13: exibe o parecer e abre o leitor", True),
    ]
    y = topo - 54
    for a, b, t, ret in msgs:
        x1, x2 = xs[a], xs[b]
        if a == 2:
            x1 += 3 if x2 > x1 else -3
        if b == 2:
            x2 += -3 if x1 < x2 else 3
        seta(c, x1, y, x2, y, dash=(3, 2) if ret else None, aberta=ret, lw=0.9)
        if (a, b) == (1, 2):
            rotulo_h(c, (x1 + x2) / 2 + 56, y + 3, t, 6.5)
        else:
            rotulo_h(c, (x1 + x2) / 2, y + 3, t, 6.5)
        y -= 29
    nota(c, w - 126, topo - 54 - 29 * 5 + 6, 120, 40, "sem pai pertinente: abstenção do sistema, sem chamar o modelo", size=6.4)


# ------------------------------------------------------------------ estados da importação
H_EST = 262


def estados(c, w, h):
    sw, sh = 70, 38

    def estado(x, y, t, tit="", fill=white, stroke=black):
        caixa(c, x, y, sw, sh, t, tit, fill=fill, stroke=stroke, r=9, size=6.9)

    y1 = h - 62
    xs = [60, 158, 256, 354]
    c.setFillColor(black)
    c.circle(16, y1 + sh / 2, 5, stroke=0, fill=1)
    estado(xs[0], y1, "", "Na fila")
    estado(xs[1], y1, "oculto da busca", "Indexando", fill=AZUL_C, stroke=AZUL)
    estado(xs[2], y1, "vetores, pais e coordenadas gravados", "Indexado", fill=VERDE_C, stroke=VERDE)
    estado(xs[3], y1, "", "Removido")
    ym = y1 + sh / 2
    seta(c, 21, ym, xs[0], ym, "importar", rot_size=6.2, rot_dy=4)
    seta(c, xs[0] + sw, ym, xs[1], ym, "inicia", rot_size=6.2, rot_dy=4)
    seta(c, xs[1] + sw, ym, xs[2], ym, "concluído", rot_size=6.2, rot_dy=4)
    seta(c, xs[2] + sw, ym, xs[3], ym, "remover", rot_size=6.2, rot_dy=4)
    # estado final depois de "Removido"
    fx = xs[3] + sw / 2
    seta(c, fx, y1, fx, y1 - 28)
    c.saveState()
    c.setLineWidth(0.9)
    c.circle(fx, y1 - 34, 6, stroke=1, fill=0)
    c.setFillColor(black)
    c.circle(fx, y1 - 34, 3.2, stroke=0, fill=1)
    c.restoreState()
    rotulo(c, fx, y1 - 52, "apaga índice, cópia e entradas", 5.8, cor=CINZA)
    rotulo(c, fx, y1 - 60, "de todas as auditorias", 5.8, cor=CINZA)

    y2 = h - 150
    xc = [30, 128, 226]
    estado(xc[0], y2, "", "Cancelando", fill=AMBAR_C, stroke=AMBAR)
    estado(xc[1], y2, "falha do parser", "Erro", fill=AMBAR_C, stroke=AMBAR)
    estado(xc[2], y2, "backend caiu", "Interrompido", fill=AMBAR_C, stroke=AMBAR)
    ix = xs[1] + sw / 2
    seta(c, ix - 18, y1, xc[0] + sw / 2, y2 + sh, "cancelar", rot_size=6.2, rot_dx=-20, rot_dy=-2)
    seta(c, ix, y1, xc[1] + sw / 2, y2 + sh, "exceção", rot_size=6.2, rot_dx=12, rot_dy=-4)
    seta(c, ix + 18, y1, xc[2] + sw / 2, y2 + sh, "kill / queda", rot_size=6.2, rot_dx=36, rot_dy=-2)
    yp = 16
    px = 128
    estado(px, yp, "índice, pais, coordenadas e cópia apagados", "Purgado", fill=CINZA_C, stroke=CINZA)
    seta(c, xc[0] + sw / 2, y2, px + 8, yp + sh, "purga", rot_size=6.2, rot_dx=-16, rot_dy=0)
    seta(c, xc[1] + sw / 2, y2, px + sw / 2, yp + sh)
    seta(c, xc[2] + sw / 2, y2, px + sw - 8, yp + sh, "na subida (diário)", rot_size=6.2, rot_dx=44, rot_dy=0)
    seta(c, px + sw, yp + sh / 2, px + sw + 36, yp + sh / 2)
    c.saveState()
    c.setLineWidth(0.9)
    fx2 = px + sw + 42
    c.circle(fx2, yp + sh / 2, 6, stroke=1, fill=0)
    c.setFillColor(black)
    c.circle(fx2, yp + sh / 2, 3.2, stroke=0, fill=1)
    c.restoreState()


# ------------------------------------------------------------------ classes (parecer estruturado)
H_CLS = 372


def _classe(c, x, y, wd, nome, attrs, estereotipo=None, fill=white, size=6.9):
    lh = 9.6
    th = 18 if not estereotipo else 26
    h_ = th + lh * len(attrs) + 5
    caixa(c, x, y, wd, h_, "", fill=fill, r=1.5)
    c.saveState()
    c.setStrokeColor(black)
    c.setLineWidth(0.7)
    c.line(x, y + h_ - th, x + wd, y + h_ - th)
    c.restoreState()
    ty = y + h_ - 12
    if estereotipo:
        rotulo(c, x + wd / 2, y + h_ - 9, f"«{estereotipo}»", 6.4, cor=black)
        ty = y + h_ - 21
    rotulo(c, x + wd / 2, ty, nome, 7.8, bold=True, cor=black)
    for i, a in enumerate(attrs):
        rotulo(c, x + 5, y + h_ - th - 9.0 - i * lh, a, size, align="l", cor=black)
    return h_


def _losango_v(c, x, y, sentido=-1, d=4.5):
    """losango preenchido (composição) com a ponta em (x, y), abrindo para baixo (sentido=-1)."""
    c.saveState()
    c.setFillColor(black)
    p = c.beginPath()
    p.moveTo(x, y)
    p.lineTo(x - d, y + sentido * d)
    p.lineTo(x, y + sentido * 2 * d)
    p.lineTo(x + d, y + sentido * d)
    p.close()
    c.drawPath(p, stroke=1, fill=1)
    c.restoreState()


def classes(c, w, h):
    yp = h - 4 - 100
    _classe(c, 6, yp, 220, "ParecerEstruturado", [
        "versao: int", "estado: Estado", "estado_declarado: Estado", "parecer: str", "lacuna: str",
        "ajustes: str[ ]", "referencias_nao_evidenciadas: str[ ]", "origem: modelo | sistema"], fill=VERDE_C)
    _classe(c, 350, yp + 30, 96, "Estado", ["EVIDENCIA_DIRETA", "APROXIMACAO_", "  FUNDAMENTADA", "ABSTENCAO"], "enumeration", size=6.2)
    top2 = yp - 40
    hb = 18 + 9.6 * 5 + 5
    hd = 18 + 9.6 * 6 + 5
    yb, yd = top2 - hb, top2 - hd
    _classe(c, 6, yb, 160, "ItemBase", ["arquivo: str", "pagina: int", "trecho_citado: str", "fundamento: str", "verificacao: Verificacao"])
    _classe(c, 190, yd, 160, "ItemDesvio", ["tipo: TipoDesvio", "descricao: str", "arquivo: str", "pagina: int", "trecho_citado: str", "verificacao: Verificacao"], fill=AMBAR_C)
    _classe(c, 362, top2 - 79, 84, "TipoDesvio", ["NAO_", " CONFORMIDADE", "LACUNA", "CITACAO_", " INEXISTENTE"], "enumeration", size=6.2)
    top3 = yd - 36
    hv = 18 + 9.6 * 7 + 5
    yv = top3 - hv
    xv = 40
    _classe(c, xv, yv, 220, "Verificacao", ["situacao: Situacao", "arquivo_declarado: str", "pagina_declarada: int", "paginas: int[ ]", "trecho_localizado: str", "cobertura: float", "coordenadas: Faixa[ ]"])
    _classe(c, 296, yv + 12, 72, "Faixa", ["pagina: int", "x0, y0: float", "x1, y1: float"])
    _classe(c, 374, yv + 4, 72, "Situacao", ["conferido", "local_corrigido", "nao_localizado", "sem_trecho"], "enumeration", size=6.0)

    def linha(x1, y1, x2, y2):
        c.saveState()
        c.setStrokeColor(black)
        c.setLineWidth(0.8)
        c.line(x1, y1, x2, y2)
        c.restoreState()

    # Parecer ◆— ItemBase e ItemDesvio
    linha(60, yp, 60, top2)
    _losango_v(c, 60, yp)
    rotulo(c, 65, yp - 12, "1", 6.4, align="l", cor=black)
    rotulo(c, 65, top2 + 4, "0..8", 6.4, align="l", cor=black)
    rotulo(c, 100, yp - 24, "base_normativa", 6.2, align="l", italico=True)
    linha(210, yp, 210, top2)
    _losango_v(c, 210, yp)
    rotulo(c, 215, yp - 12, "1", 6.4, align="l", cor=black)
    rotulo(c, 215, top2 + 4, "0..8", 6.4, align="l", cor=black)
    rotulo(c, 250, yp - 24, "desvios_materiais", 6.2, align="l", italico=True)
    # ItemBase ◆— Verificacao e ItemDesvio ◆— Verificacao
    linha(80, yb, 80, top3)
    _losango_v(c, 80, yb)
    rotulo(c, 85, yb - 12, "1", 6.4, align="l", cor=black)
    rotulo(c, 85, top3 + 4, "1", 6.4, align="l", cor=black)
    linha(240, yd, 240, top3)
    _losango_v(c, 240, yd)
    rotulo(c, 245, yd - 12, "1", 6.4, align="l", cor=black)
    rotulo(c, 245, top3 + 4, "1", 6.4, align="l", cor=black)
    # Verificacao ◆— Faixa
    ya = yv + 12 + 20
    linha(xv + 220, ya, 296, ya)
    c.saveState()
    c.setFillColor(black)
    p = c.beginPath()
    p.moveTo(xv + 220, ya)
    p.lineTo(xv + 220 + 4.5, ya + 4.5)
    p.lineTo(xv + 220 + 9, ya)
    p.lineTo(xv + 220 + 4.5, ya - 4.5)
    p.close()
    c.drawPath(p, stroke=1, fill=1)
    c.restoreState()
    rotulo(c, xv + 224, ya + 7, "1", 6.4, align="l", cor=black)
    rotulo(c, 284, ya + 7, "*", 6.8, align="r", cor=black)
    rotulo(c, 6, 3, "As enumerações à direita são os tipos dos atributos de mesmo nome.", 6.2, align="l", italico=True)


# ------------------------------------------------------------------ armazenamento
H_ARM = 316


def armazenamento(c, w, h):
    xl, wl = 4, 200
    xr, wr = 264, 184
    moldura(c, xl, 2, wl + 8, h - 4, "Backend · pasta data/ (índice, registro, cópias)", dash=None, stroke=black, size=7.6)
    moldura(c, xr - 4, 2, wr + 6, h - 4, "Perfil do usuário · data/user_data/audits/", dash=None, stroke=black, size=7.6)
    esq = [
        ("chromadb_store/", "filhos e vetores (HNSW, cosseno); metadados nome_arquivo, página e doc_id"),
        ("parent_store/", "<doc_id>.json: pais de 1.500–2.000 tokens"),
        ("coords_store/", "<arquivo>/<página>.json: caixas das palavras, de 0 a 1"),
        ("raw_pdfs/ · structured/", "cópia indexada (a que o leitor mostra) · planilhas CSV/JSON"),
        ("audit_logs/", "<uuid>.json somente leitura + reproducibility.sqlite3"),
        ("ingest_journal/", "marcas de indexações em curso (diário)"),
    ]
    dir_ = [
        ("general.json", "usuário e lista de auditorias"),
        ("<auditoria>/meta.json", "nome, data, número de documentos"),
        ("<auditoria>/docs.json", "acervo da auditoria: nome do arquivo e páginas"),
        ("<auditoria>/conversas.json", "índice das conversas: id, título, datas"),
        ("<auditoria>/conversas/<id>.json", "mensagens, parecer estruturado, trilha, fontes e queryId"),
    ]
    bh, gap = 38, 7
    ye = []
    y = h - 22 - bh
    for nome, desc in esq:
        caixa(c, xl + 6, y, wl, bh, desc, nome, size=6.8, fill=CINZA_C)
        ye.append(y + bh / 2)
        y -= bh + gap
    yd = []
    y = h - 22 - bh
    for nome, desc in dir_:
        v = "conversas/" in nome
        caixa(c, xr + 2, y, wr - 2, bh, desc, nome, size=6.8, fill=VERDE_C if v else white, stroke=VERDE if v else black)
        yd.append(y + bh / 2)
        y -= bh + gap
    xa = xl + 6 + wl
    # docs.json -> chromadb_store (o recorte da auditoria é por nome de arquivo)
    poli(c, [(xr + 2, yd[2]), (xa + 26, yd[2]), (xa + 26, ye[0]), (xa, ye[0])], dash=(3, 2), aberta=True)
    rotulo_h(c, xa + 31, (yd[2] + ye[0]) / 2, "nome do arquivo", 6.2, align="l")
    # conversa -> dossiê
    poli(c, [(xr + 2, yd[4]), (xa + 12, yd[4]), (xa + 12, ye[4]), (xa, ye[4])], dash=(3, 2), aberta=True)
    rotulo_h(c, xa + 17, (yd[4] + ye[4]) / 2 + 5, "query_id", 6.2, align="l")
