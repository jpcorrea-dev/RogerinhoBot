import io
import os
from PIL import Image, ImageDraw, ImageFont, ImageFilter


BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W, H = 960, 620

FUNDO = (16, 20, 30)
PAINEL = (26, 32, 46)
BORDA = (70, 82, 108)
DOURADO = (232, 187, 78)
TEXTO = (242, 245, 250)
SUAVE = (157, 169, 193)
VERDE = (83, 190, 125)
VERMELHO = (220, 92, 92)


def carregar_fonte(tamanho):
    for nome in ("BebasNeue-Regular.ttf", "Jersey10-Regular.ttf", "DejaVuSans-Bold.ttf"):
        caminho = os.path.join(BASE_DIR, "fontes", nome)
        try:
            return ImageFont.truetype(caminho, tamanho)
        except Exception:
            pass
    return ImageFont.load_default()


def texto_central(draw, xy, texto, fonte, fill, anchor="mm"):
    x, y = xy
    draw.text((x + 2, y + 3), texto, font=fonte, fill=(0, 0, 0), anchor=anchor)
    draw.text((x, y), texto, font=fonte, fill=fill, anchor=anchor)


def gerar_forca(palavra, descobertas, erros, letras_usadas):
    img = Image.new("RGB", (W, H), FUNDO)
    draw = ImageDraw.Draw(img)

    draw.rounded_rectangle((18, 18, W - 18, H - 18), radius=24, fill=PAINEL, outline=BORDA, width=2)
    draw.line((42, 104, W - 42, 104), fill=(52, 62, 83), width=2)
    texto_central(draw, (W // 2, 60), "FORCA", carregar_fonte(38), DOURADO)
    texto_central(draw, (W - 74, 61), f"ERROS  {len(erros)}/6", carregar_fonte(19), VERMELHO if erros else SUAVE)

    # Estrutura da forca e boneco progressivo.
    base_x, base_y = 150, 410
    draw.line((base_x - 70, base_y, base_x + 120, base_y), fill=DOURADO, width=8)
    draw.line((base_x, base_y, base_x, 150), fill=DOURADO, width=8)
    draw.line((base_x, 150, base_x + 170, 150), fill=DOURADO, width=8)
    draw.line((base_x + 170, 150, base_x + 170, 190), fill=DOURADO, width=6)

    if len(erros) >= 1:
        draw.ellipse((base_x + 140, 190, base_x + 200, 250), outline=TEXTO, width=6)
    if len(erros) >= 2:
        draw.line((base_x + 170, 250, base_x + 170, 330), fill=TEXTO, width=6)
    if len(erros) >= 3:
        draw.line((base_x + 170, 270, base_x + 125, 305), fill=TEXTO, width=6)
    if len(erros) >= 4:
        draw.line((base_x + 170, 270, base_x + 215, 305), fill=TEXTO, width=6)
    if len(erros) >= 5:
        draw.line((base_x + 170, 330, base_x + 125, 385), fill=TEXTO, width=6)
    if len(erros) >= 6:
        draw.line((base_x + 170, 330, base_x + 215, 385), fill=TEXTO, width=6)

    inicio_x = 400
    largura = 480 / max(1, len(palavra))
    for indice, letra in enumerate(palavra):
        x = inicio_x + largura * indice + largura / 2
        exibida = letra.upper() if letra in descobertas else "_"
        texto_central(draw, (x, 270), exibida, carregar_fonte(42), VERDE if exibida != "_" else TEXTO)
        draw.line((x - 24, 305, x + 24, 305), fill=VERDE if exibida != "_" else BORDA, width=3)

    draw.text((400, 345), "LETRAS USADAS", font=carregar_fonte(17), fill=SUAVE)
    usadas = "  ".join(letra.upper() for letra in sorted(letras_usadas)) or "nenhuma"
    draw.text((400, 373), usadas, font=carregar_fonte(23), fill=VERMELHO if erros else TEXTO)

    draw.rounded_rectangle((55, 480, W - 55, 575), radius=16, fill=(20, 25, 37), outline=(52, 62, 83), width=2)
    draw.text((80, 510), "Escolha uma letra abaixo", font=carregar_fonte(20), fill=SUAVE)
    draw.text((W - 80, 510), "ROGERINHO BOT", font=carregar_fonte(16), fill=(91, 101, 125), anchor="ra")

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf


def gerar_painel(titulo, linhas, cor=DOURADO):
    img = Image.new("RGB", (900, 500), FUNDO)
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((18, 18, 882, 482), radius=24, fill=PAINEL, outline=BORDA, width=2)
    texto_central(draw, (450, 78), titulo, carregar_fonte(42), cor)
    draw.line((65, 125, 835, 125), fill=(52, 62, 83), width=2)
    for indice, linha in enumerate(linhas):
        draw.text((90, 170 + indice * 55), linha, font=carregar_fonte(24), fill=TEXTO)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf