"""
Armazenamento das coordenadas geometricas das palavras (ING-9).

Sao o pre-requisito da rastreabilidade visual, que o PROJECT_CONTEXT.md (secao
1) define como requisito funcional formal: nao basta a resposta dizer "pagina
12 do edital", o visualizador precisa abrir naquela pagina e destacar o trecho
exato. Sem a caixa de cada palavra nao ha o que destacar.

Por que em store proprio e nao em metadado do documento: o Chroma so aceita
metadado escalar, entao as caixas teriam de virar uma string JSON -- e o
ParentDocumentRetriever copia o metadado do pai para CADA filho. Uma pagina
densa tem ~600 palavras; serializada, a lista passa de 40 KB, e ela seria
duplicada em todos os filhos daquele pai dentro do sqlite do Chroma. O indice
inflaria em ordens de grandeza para carregar dado que a busca nunca consulta.
O visualizador, por outro lado, quer exatamente o recorte que este store da:
"as caixas do arquivo X, pagina N".

Coordenadas normalizadas em 0..1 (fracao da largura/altura da pagina), como
saem do `ocr_pipeline`, para o overlay independer de zoom e DPI.
"""

import hashlib
import json
import os
import re
import shutil
import unicodedata
from typing import List, Optional

from core.config import settings


def _slug(nome_arquivo: str) -> str:
    """
    Diretorio seguro para um nome de arquivo qualquer.

    O nome vem do upload, entao nunca e usado cru como caminho: acentos sao
    reduzidos, tudo que nao for alfanumerico vira "_", e um hash curto do nome
    original preserva a unicidade que a normalizacao poderia colidir.
    """
    base = os.path.basename(nome_arquivo or "desconhecido")
    ascii_base = unicodedata.normalize("NFKD", base).encode("ASCII", "ignore").decode("ASCII")
    limpo = re.sub(r"[^A-Za-z0-9._-]+", "_", ascii_base).strip("._-") or "arquivo"
    digest = hashlib.sha1(base.encode("utf-8")).hexdigest()[:10]
    return f"{limpo[:60]}__{digest}"


def _dir_arquivo(nome_arquivo: str) -> str:
    return os.path.join(settings.COORD_STORE_DIR, _slug(nome_arquivo))


def salvar_coordenadas(nome_arquivo: str, paginas) -> int:
    """Grava um JSON por pagina. Devolve quantas paginas tinham coordenadas."""
    destino = _dir_arquivo(nome_arquivo)
    os.makedirs(destino, exist_ok=True)

    gravadas = 0
    for pagina in paginas:
        if not pagina.palavras:
            continue
        payload = {
            "arquivo": nome_arquivo,
            "pagina": pagina.numero,
            "origem": pagina.origem,
            "largura": pagina.largura,
            "altura": pagina.altura,
            "palavras": [p.to_dict() for p in pagina.palavras],
        }
        with open(os.path.join(destino, f"{pagina.numero}.json"), "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False)
        gravadas += 1
    return gravadas


def carregar_coordenadas(nome_arquivo: str, pagina: int) -> Optional[dict]:
    caminho = os.path.join(_dir_arquivo(nome_arquivo), f"{int(pagina)}.json")
    if not os.path.exists(caminho):
        return None
    with open(caminho, "r", encoding="utf-8") as f:
        return json.load(f)


def remover_coordenadas(nome_arquivo: str) -> None:
    """Chamado na reindexacao do arquivo, junto com a limpeza de vetores."""
    destino = _dir_arquivo(nome_arquivo)
    if os.path.isdir(destino):
        shutil.rmtree(destino, ignore_errors=True)


def _normalizar(texto: str) -> str:
    base = unicodedata.normalize("NFKD", texto).encode("ASCII", "ignore").decode("ASCII").lower()
    return re.sub(r"[^a-z0-9]+", "", base)


def localizar_trecho(nome_arquivo: str, pagina: int, trecho: str) -> List[dict]:
    """
    Caixas das palavras que compoem `trecho` naquela pagina.

    E a operacao que a Etapa 4 vai pedir ao responder uma citacao. Fica aqui
    porque tambem e o unico jeito honesto de validar o ING-9: se as coordenadas
    gravadas estiverem erradas ou fora de ordem, uma busca por uma frase
    conhecida da pagina nao acha nada ou devolve caixa em lugar absurdo.

    A comparacao ignora acento, caixa e pontuacao, porque o trecho citado pelo
    LLM raramente reproduz a pontuacao exata do PDF.
    """
    dados = carregar_coordenadas(nome_arquivo, pagina)
    if not dados or not trecho:
        return []

    palavras = dados["palavras"]
    alvo = _normalizar(trecho)
    if not alvo:
        return []

    normalizadas = [_normalizar(p["t"]) for p in palavras]

    for inicio in range(len(palavras)):
        if not normalizadas[inicio] or not alvo.startswith(normalizadas[inicio]):
            continue
        acumulado = ""
        for fim in range(inicio, len(palavras)):
            acumulado += normalizadas[fim]
            if not alvo.startswith(acumulado):
                break
            if acumulado == alvo:
                return palavras[inicio:fim + 1]
    return []


def caixas_do_trecho(nome_arquivo: str, pagina: int, trecho: str) -> List[dict]:
    """
    Caixas das palavras que cobrem `trecho` na pagina, procurando o trecho como
    SUBSEQUENCIA da pagina inteira normalizada (sem acento, caixa, pontuacao e
    espacos).

    Diferente de `localizar_trecho`, aceita trecho que comeca ou termina no meio
    de uma "palavra" do PDF -- o caso de "045/2024", que o PDF tem como uma
    palavra so e a citacao conferida pode cortar em "2024". E o que a
    verificacao das citacoes (PRM-3, `ai_engine/parecer.py`) usa para achar as
    coordenadas do trecho que ela localizou no texto.
    """
    dados = carregar_coordenadas(nome_arquivo, pagina)
    if not dados or not trecho:
        return []
    alvo = _normalizar(trecho)
    if not alvo:
        return []

    palavras = dados["palavras"]
    pedacos, dono = [], []
    for i, p in enumerate(palavras):
        n = _normalizar(p["t"])
        pedacos.append(n)
        dono.extend([i] * len(n))
    pagina_inteira = "".join(pedacos)

    pos = pagina_inteira.find(alvo)
    if pos < 0:
        return []
    return palavras[dono[pos]:dono[pos + len(alvo) - 1] + 1]


def agrupar_em_linhas(caixas: List[dict], tolerancia: float = 0.006) -> List[dict]:
    """
    Funde caixas de palavras vizinhas numa caixa por linha.

    Destacar palavra a palavra deixa o retangulo picotado; o visualizador quer
    uma faixa por linha do trecho citado.
    """
    if not caixas:
        return []

    linhas: List[List[dict]] = []
    for caixa in caixas:
        centro = (caixa["y0"] + caixa["y1"]) / 2
        for linha in linhas:
            ref = linha[0]
            if ref["y0"] - tolerancia <= centro <= ref["y1"] + tolerancia:
                linha.append(caixa)
                break
        else:
            linhas.append([caixa])

    return [
        {
            "x0": min(c["x0"] for c in linha),
            "y0": min(c["y0"] for c in linha),
            "x1": max(c["x1"] for c in linha),
            "y1": max(c["y1"] for c in linha),
        }
        for linha in linhas
    ]
