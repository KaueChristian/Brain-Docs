"""
Extracao de paginas de PDF: texto + posicao geometrica das palavras.

Duas mudancas da Etapa 1 vivem aqui:

ING-1 -- a decisao de acionar OCR passa a medir LEGIBILIDADE, nao volume.
    A heuristica antiga era `len(text.strip()) <= 50`: contava caracteres. Uma
    pagina podia devolver 4.000 caracteres de lixo tipografico e passar como
    "texto nativo suficiente". Foi o que aconteceu com a pagina de sumario do
    `documento.pdf`, cujo mapa de fontes devolve nomes de glifo em vez dos
    caracteres: "MINICURRICULO DOS PROFESSORES /period.numerator/period..." no
    lugar de "MINICURRICULO DOS PROFESSORES ......... 56". Essa unica pagina
    gerou 54 dos 216 documentos-pai do arquivo -- ~25% do indice era ruido que
    nenhuma busca conseguiria usar. Agora paginas assim sao reprovadas na
    avaliacao de legibilidade e vao para o docTR, que le o que esta renderizado.

ING-9 -- as coordenadas das palavras deixam de ser descartadas.
    Sao o pre-requisito da rastreabilidade visual (PROJECT_CONTEXT.md, secao 1):
    sem elas o visualizador de PDF nao tem como destacar o trecho citado. Para
    paginas escaneadas o docTR ja calculava `word.geometry` e o codigo jogava
    fora; para paginas nativas nao havia coordenada nenhuma, porque o `pypdf`
    nao expoe posicao de texto -- por isso a extracao nativa passou a usar o
    `pdfplumber`, que devolve texto e caixa de cada palavra na mesma passada.

Todas as coordenadas sao normalizadas em 0..1 (fracao da largura/altura da
pagina), que ja e o formato do docTR e o que o frontend precisa para desenhar
overlay independente de zoom.
"""

import io
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Callable, List, Optional

import pdfplumber
import torch
from langchain_community.docstore.document import Document

from doctr.io import DocumentFile
from doctr.models import ocr_predictor

from data_processing.preprocessamento_ocr import Transformacao, preprocessar_pagina

_predictor = None

# Volume minimo de texto nativo para a pagina sequer ser avaliada (ING-1, sinal 1).
NATIVE_TEXT_THRESHOLD = 50

# Acima desta fracao de nomes de glifo, o texto nativo e considerado ilegivel.
GLYPH_ARTIFACT_MAX_RATIO = 0.10

# Portugues tem ~45% de vogais entre as letras. Muito abaixo disso indica
# codificacao quebrada (mojibake), nao idioma incomum.
MIN_VOWEL_RATIO = 0.15
VOWEL_CHECK_MIN_LETTERS = 30

# Nomes de glifo PostScript que aparecem quando o PDF tem mapa de fontes
# quebrado. A lista e fechada de proposito: um padrao generico tipo "/palavra"
# casaria com "/CF", "/2021" e caminhos de URL, gerando falso positivo.
_GLYPH_NAMES = (
    r"(?:period|comma|colon|semicolon|space|hyphen|slash|bullet|zero|one|two|three|"
    r"four|five|six|seven|eight|nine|parenleft|parenright|bracketleft|bracketright|"
    r"quotesingle|quotedbl|quoteright|quoteleft|endash|emdash|asterisk|percent|"
    r"ampersand|question|exclam|underscore|plus|equal|less|greater|at|numbersign|"
    r"dollar|fraction|guillemotleft|guillemotright|ellipsis)"
)
_GLYPH_SUFFIXES = r"(?:numerator|denominator|sc|alt|tab|oldstyle|lf|tf|sups|subs|cap|dnom)"

GLYPH_ARTIFACT_RE = re.compile(
    rf"/{_GLYPH_NAMES}(?:\.[A-Za-z0-9]+)?|/[a-z]+\.{_GLYPH_SUFFIXES}",
    re.IGNORECASE,
)

_VOWELS = set("aeiou")


@dataclass
class PalavraPosicionada:
    """Uma palavra e sua caixa delimitadora, normalizada em 0..1."""
    texto: str
    x0: float
    y0: float
    x1: float
    y1: float

    def to_dict(self) -> dict:
        return {
            "t": self.texto,
            "x0": round(self.x0, 5),
            "y0": round(self.y0, 5),
            "x1": round(self.x1, 5),
            "y1": round(self.y1, 5),
        }


@dataclass
class PaginaExtraida:
    numero: int  # 1-indexed
    texto: str
    origem: str  # "nativo" | "ocr"
    largura: float = 0.0
    altura: float = 0.0
    palavras: List[PalavraPosicionada] = field(default_factory=list)
    motivo_ocr: Optional[str] = None
    texto_nativo_cru: str = ""


def get_ocr_predictor():
    global _predictor
    if _predictor is None:
        _predictor = ocr_predictor(det_arch='db_resnet50', reco_arch='crnn_vgg16_bn', pretrained=True)
        if torch.cuda.is_available():
            print("      [OCR Pipeline] CUDA disponível! Movendo o motor docTR para a GPU.")
            _predictor.to(torch.device('cuda'))
        else:
            print("      [OCR Pipeline] CUDA não disponível. Rodando o motor docTR na CPU.")
    return _predictor


def sanitizar_texto(texto: str) -> str:
    """Remove nomes de glifo residuais e normaliza espacos em branco."""
    if not texto:
        return ""
    limpo = GLYPH_ARTIFACT_RE.sub(" ", texto)
    limpo = re.sub(r"[ \t]{2,}", " ", limpo)
    limpo = re.sub(r"\n{3,}", "\n\n", limpo)
    return limpo.strip()


def _ratio_glifos(texto: str) -> float:
    if not texto:
        return 0.0
    achados = GLYPH_ARTIFACT_RE.findall(texto)
    return len("".join(achados)) / len(texto)


def _ratio_vogais(texto: str) -> Optional[float]:
    base = unicodedata.normalize("NFKD", texto).encode("ASCII", "ignore").decode("ASCII").lower()
    letras = [c for c in base if c.isalpha()]
    if len(letras) < VOWEL_CHECK_MIN_LETTERS:
        return None
    return sum(1 for c in letras if c in _VOWELS) / len(letras)


def avaliar_legibilidade(texto: str) -> tuple[bool, Optional[str]]:
    """
    Decide se o texto nativo de uma pagina e aproveitavel (ING-1).

    Retorna (legivel, motivo_da_reprovacao).
    """
    if not texto or len(texto.strip()) <= NATIVE_TEXT_THRESHOLD:
        return False, f"texto nativo insuficiente ({len(texto.strip())} chars)"

    ratio = _ratio_glifos(texto)
    if ratio > GLYPH_ARTIFACT_MAX_RATIO:
        return False, f"lixo tipográfico: {ratio:.0%} do texto são nomes de glifo (ex: /period.numerator)"

    vogais = _ratio_vogais(texto)
    if vogais is not None and vogais < MIN_VOWEL_RATIO:
        return False, f"codificação suspeita: apenas {vogais:.0%} de vogais entre as letras"

    return True, None


def _palavras_nativas(page) -> List[PalavraPosicionada]:
    """Palavras com caixa delimitadora vindas do pdfplumber, normalizadas (ING-9)."""
    largura = float(page.width or 0)
    altura = float(page.height or 0)
    if not largura or not altura:
        return []

    palavras = []
    for w in page.extract_words(use_text_flow=False, keep_blank_chars=False):
        texto = (w.get("text") or "").strip()
        if not texto:
            continue
        palavras.append(
            PalavraPosicionada(
                texto=texto,
                x0=max(0.0, min(1.0, float(w["x0"]) / largura)),
                y0=max(0.0, min(1.0, float(w["top"]) / altura)),
                x1=max(0.0, min(1.0, float(w["x1"]) / largura)),
                y1=max(0.0, min(1.0, float(w["bottom"]) / altura)),
            )
        )
    return palavras


def _palavras_ocr(page_result, transformacao: Optional[Transformacao] = None) -> List[PalavraPosicionada]:
    """
    Palavras do docTR. `word.geometry` ja vem normalizado em 0..1 (ING-9).

    ING-2: se a pagina foi girada para corrigir a inclinacao, o docTR devolve
    as caixas no enquadramento da imagem GIRADA; `transformacao` as leva de
    volta a pagina original, que e onde o destaque sera desenhado.
    """
    palavras = []
    for block in page_result.blocks:
        for line in block.lines:
            for word in line.words:
                texto = (word.value or "").strip()
                if not texto:
                    continue
                (x0, y0), (x1, y1) = word.geometry
                if transformacao is not None:
                    x0, y0, x1, y1 = transformacao.para_original(float(x0), float(y0), float(x1), float(y1))
                palavras.append(
                    PalavraPosicionada(texto=texto, x0=float(x0), y0=float(y0), x1=float(x1), y1=float(y1))
                )
    return palavras


def _texto_ocr(page_result) -> str:
    linhas = []
    for block in page_result.blocks:
        for line in block.lines:
            linhas.append(" ".join(word.value for word in line.words))
    return "\n".join(linhas)


# Paginas por chamada ao docTR. O docTR nao pode ser interrompido no meio de uma
# chamada, entao o cancelamento so tem efeito entre lotes: um PDF escaneado de
# 200 paginas numa chamada so seria minutos sem resposta ao botao "Cancelar".
LOTE_OCR = 4


def extrair_paginas(file_stream, verificar: Optional[Callable[[], None]] = None) -> List[PaginaExtraida]:
    """
    Pipeline hibrido, avaliado pagina a pagina:

    1. `pdfplumber` extrai o texto nativo e a caixa de cada palavra.
    2. A pagina passa por `avaliar_legibilidade`. Reprovou (vazia, lixo
       tipografico ou codificacao quebrada) -> vai para o docTR.
    3. O docTR devolve texto e geometria das palavras da pagina renderizada.
    4. Se o docTR tambem nao reconhecer nada, cai de volta no texto nativo
       sanitizado como ultimo recurso; se nem isso sobrar, a pagina e descartada.

    `verificar`, quando informado, e chamado entre paginas e entre lotes de OCR e
    levanta `IngestCancelled` se o usuario cancelou a importacao.
    """
    verificar = verificar or (lambda: None)
    file_bytes = file_stream.read()
    file_stream.seek(0)

    paginas: List[PaginaExtraida] = []
    indices_para_ocr: List[int] = []

    with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
        for i, page in enumerate(pdf.pages):
            verificar()
            texto = page.extract_text() or ""
            legivel, motivo = avaliar_legibilidade(texto)

            pagina = PaginaExtraida(
                numero=i + 1,
                texto=sanitizar_texto(texto) if legivel else "",
                origem="nativo",
                largura=float(page.width or 0),
                altura=float(page.height or 0),
                palavras=_palavras_nativas(page) if legivel else [],
                motivo_ocr=None if legivel else motivo,
                texto_nativo_cru="" if legivel else texto,
            )
            if not legivel:
                indices_para_ocr.append(i)
            paginas.append(pagina)

    if indices_para_ocr:
        motivos = {}
        for i in indices_para_ocr:
            motivos.setdefault(paginas[i].motivo_ocr, []).append(i + 1)
        print(f"      [OCR Pipeline] {len(indices_para_ocr)} pagina(s) reprovada(s) na avaliação de legibilidade:")
        for motivo, pgs in motivos.items():
            amostra = ", ".join(str(p) for p in pgs[:8]) + ("..." if len(pgs) > 8 else "")
            print(f"        - páginas {amostra}: {motivo}")

        verificar()
        imagens = DocumentFile.from_pdf(file_bytes)
        predictor = get_ocr_predictor()
        paginas_ocr = []
        transformacoes = []
        for inicio in range(0, len(indices_para_ocr), LOTE_OCR):
            verificar()
            lote = indices_para_ocr[inicio:inicio + LOTE_OCR]
            # ING-2: denoise / deskew / binarizacao antes do OCR (cada um por config).
            preparadas = [preprocessar_pagina(imagens[i]) for i in lote]
            for i, (_, transf) in zip(lote, preparadas):
                if transf.passos:
                    print(f"      [OCR Pipeline] página {i + 1}: {', '.join(transf.passos)}")
            transformacoes.extend(t for _, t in preparadas)
            paginas_ocr.extend(predictor([img for img, _ in preparadas]).pages)

        for i, page_result, transf in zip(indices_para_ocr, paginas_ocr, transformacoes):
            texto_ocr = sanitizar_texto(_texto_ocr(page_result))
            if texto_ocr:
                paginas[i].texto = texto_ocr
                paginas[i].origem = "ocr"
                paginas[i].palavras = _palavras_ocr(page_result, transf)
            else:
                # Nem nativo nem OCR produziram algo legivel: aproveita o cru.
                paginas[i].texto = sanitizar_texto(paginas[i].texto_nativo_cru)

    return [p for p in paginas if p.texto.strip()]


def extract_text_from_pdf(file_stream) -> list[Document]:
    """
    Compatibilidade: devolve as paginas como Documents do LangChain, numeradas a
    partir de 1. As coordenadas nao cabem em metadado do Chroma (que so aceita
    escalares) -- quem precisa delas usa `extrair_paginas` diretamente.
    """
    return [
        Document(
            page_content=p.texto,
            metadata={
                "page": p.numero,
                "pagina": p.numero,
                "origem_texto": p.origem,
            },
        )
        for p in extrair_paginas(file_stream)
    ]
