"""
Gera os ícones do aplicativo a partir da logo (`build/logo_origem.png`).

A logo é traço BRANCO sobre fundo transparente: no desktop ela some em qualquer
barra de tarefas ou pasta clara. O ícone, então, é a logo sobre uma base sólida
no verde da marca (`--primary`, #2f6a5a — contraste 6:1 com o branco), que se
lê tanto em tema claro quanto escuro do Windows.

Saídas (em `build/`, o diretório de recursos que o `electron-builder` também
procura):
  icon.ico  — 16, 20, 24, 32, 40, 48, 64, 96, 128 e 256 px, cada um desenhado
              no seu tamanho (não um tamanho só reduzido pelo Windows);
  icon.png  — 512 px;
e em `public/`:
  favicon.png — 64 px, para o modo web.

Uso (precisa do Pillow, que o venv do projeto já traz via docTR):
  venv\\Scripts\\python.exe frontend\\scripts\\gerar_icone.py
"""

import io
import os
import struct

from PIL import Image, ImageDraw

AQUI = os.path.dirname(os.path.abspath(__file__))
FRONT = os.path.dirname(AQUI)
ORIGEM = os.path.join(FRONT, "build", "logo_origem.png")

VERDE_CIMA = (53, 120, 102)    # #357866
VERDE_BAIXO = (40, 90, 76)     # #285a4c  (a marca, #2f6a5a, fica no meio)
TAMANHOS = [16, 20, 24, 32, 40, 48, 64, 96, 128, 256]
SUPER = 4  # supersampling da máscara e da logo


def logo_recortada() -> Image.Image:
    """A logo sem a margem transparente do arquivo, para centrar pelo desenho."""
    im = Image.open(ORIGEM).convert("RGBA")
    return im.crop(im.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox())


def fracao_da_logo(tamanho: int) -> float:
    # Em tamanho pequeno o traço fino se perde; a logo precisa ocupar mais.
    if tamanho <= 24:
        return 0.80
    if tamanho <= 48:
        return 0.72
    return 0.64


def base(tamanho: int) -> Image.Image:
    """Quadrado arredondado com degradê vertical sutil, antisserrilhado."""
    s = tamanho * SUPER
    margem = 0 if tamanho <= 24 else round(s * 0.03)
    raio = round((s - 2 * margem) * (0.18 if tamanho <= 24 else 0.22))

    gradiente = Image.new("RGBA", (s, s))
    d = ImageDraw.Draw(gradiente)
    for y in range(s):
        t = y / max(s - 1, 1)
        cor = tuple(round(a + (b - a) * t) for a, b in zip(VERDE_CIMA, VERDE_BAIXO))
        d.line([(0, y), (s, y)], fill=cor + (255,))

    mascara = Image.new("L", (s, s), 0)
    ImageDraw.Draw(mascara).rounded_rectangle(
        [margem, margem, s - 1 - margem, s - 1 - margem], radius=raio, fill=255
    )
    gradiente.putalpha(mascara)
    return gradiente


def desenhar(tamanho: int, logo: Image.Image) -> Image.Image:
    s = tamanho * SUPER
    tela = base(tamanho)

    # A logo é pixel art: amplia por vizinho mais próximo (bordas secas) e só
    # então reduz com filtro, em vez de esticar 120 px direto para o alvo, o
    # que borraria cada "pixel" da arte.
    alvo = round(s * fracao_da_logo(tamanho))
    w, h = logo.size
    escala = alvo / max(w, h)
    grande = logo.resize((w * 4, h * 4), Image.NEAREST).resize(
        (max(1, round(w * escala)), max(1, round(h * escala))), Image.LANCZOS
    )
    tela.alpha_composite(grande, ((s - grande.width) // 2, (s - grande.height) // 2))
    return tela.resize((tamanho, tamanho), Image.LANCZOS)


def montar_ico(imagens: list) -> bytes:
    """ICO com cada tamanho como PNG (aceito pelo Windows desde o Vista)."""
    blocos = []
    for im in imagens:
        buf = io.BytesIO()
        im.save(buf, "PNG", optimize=True)
        blocos.append((im.width, im.height, buf.getvalue()))

    cab = struct.pack("<HHH", 0, 1, len(blocos))
    offset = 6 + 16 * len(blocos)
    entradas, dados = b"", b""
    for w, h, png in blocos:
        entradas += struct.pack("<BBBBHHII", w % 256, h % 256, 0, 0, 1, 32, len(png), offset)
        dados += png
        offset += len(png)
    return cab + entradas + dados


def main() -> None:
    logo = logo_recortada()
    por_tamanho = {t: desenhar(t, logo) for t in sorted(set(TAMANHOS + [64, 512]))}

    saida_ico = os.path.join(FRONT, "build", "icon.ico")
    with open(saida_ico, "wb") as f:
        f.write(montar_ico([por_tamanho[t] for t in TAMANHOS]))

    por_tamanho[512].save(os.path.join(FRONT, "build", "icon.png"), optimize=True)
    os.makedirs(os.path.join(FRONT, "public"), exist_ok=True)
    por_tamanho[64].save(os.path.join(FRONT, "public", "favicon.png"), optimize=True)

    for t in (16, 32, 256):
        print(f"{t}px:", por_tamanho[t].size)
    print("ok:", saida_ico, f"({os.path.getsize(saida_ico)} bytes)")


if __name__ == "__main__":
    main()
