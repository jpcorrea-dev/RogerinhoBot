import io
import os
from PIL import Image, ImageDraw, ImageFont


BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W, H = 1100, 760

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

    draw.rounded_rectangle((18, 18, W - 18, H - 18), radius=28, fill=PAINEL, outline=BORDA, width=2)
    draw.rounded_rectangle((42, 42, W - 42, 118), radius=16, fill=(21, 27, 40), outline=(52, 62, 83), width=2)
    draw.text((72, 52), "FORCA", font=carregar_fonte(42), fill=DOURADO)
    draw.text((72, 101), "Descubra a palavra antes que o boneco seja completado", font=carregar_fonte(18), fill=SUAVE)
    draw.text((W - 72, 66), f"{len(erros)} / 6 ERROS", font=carregar_fonte(22), fill=VERMELHO if erros else TEXTO, anchor="ra")

    # Estrutura da forca e boneco progressivo.
    base_x, base_y = 175, 435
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

    area_x1, area_x2 = 430, W - 80
    largura = (area_x2 - area_x1) / max(1, len(palavra))
    for indice, letra in enumerate(palavra):
        x = area_x1 + largura * indice + largura / 2
        exibida = letra.upper() if letra in descobertas else "_"
        texto_central(draw, (x, 280), exibida, carregar_fonte(48), VERDE if exibida != "_" else TEXTO)
        draw.line((x - min(30, largura * 0.35), 322, x + min(30, largura * 0.35), 322), fill=VERDE if exibida != "_" else DOURADO, width=4)

    draw.text((430, 365), "LETRAS USADAS", font=carregar_fonte(17), fill=SUAVE)
    usadas = "  ".join(letra.upper() for letra in sorted(letras_usadas)) or "Nenhuma ainda"
    draw.text((430, 393), usadas, font=carregar_fonte(23), fill=VERMELHO if erros else TEXTO)

    draw.rounded_rectangle((55, 465, W - 55, 710), radius=20, fill=(20, 25, 37), outline=(52, 62, 83), width=2)
    draw.text((80, 490), "TECLADO", font=carregar_fonte(19), fill=DOURADO)
    draw.text((W - 80, 490), "clique nas letras abaixo", font=carregar_fonte(17), fill=SUAVE, anchor="ra")

    teclado = "abcdefghijklmnopqrstuvwxyz"
    tecla_w, tecla_h, gap = 54, 46, 8
    inicio_x = (W - (9 * tecla_w + 8 * gap)) // 2
    for indice, letra in enumerate(teclado):
        linha, coluna = divmod(indice, 9)
        x = inicio_x + coluna * (tecla_w + gap)
        y = 530 + linha * (tecla_h + 10)
        if letra in erros:
            fundo, contorno, cor = (74, 35, 43), VERMELHO, (238, 145, 145)
        elif letra in descobertas:
            fundo, contorno, cor = (30, 75, 57), VERDE, (160, 235, 185)
        else:
            fundo, contorno, cor = (34, 41, 57), BORDA, TEXTO
        draw.rounded_rectangle((x, y, x + tecla_w, y + tecla_h), radius=8, fill=fundo, outline=contorno, width=2)
        texto_central(draw, (x + tecla_w // 2, y + tecla_h // 2), letra.upper(), carregar_fonte(21), cor)

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf


def gerar_roleta(cor_resultado, cor_aposta, venceu):
    largura, altura = 1000, 620
    img = Image.new("RGB", (largura, altura), (12, 14, 19))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((18, 18, largura - 18, altura - 18), radius=28, fill=(24, 27, 34), outline=(116, 91, 43), width=3)
    texto_central(draw, (largura // 2, 58), "ROGERINHO CASINO", carregar_fonte(38), DOURADO)
    texto_central(draw, (largura // 2, 94), "ROLETA", carregar_fonte(22), SUAVE)

    cx, cy, raio = 350, 340, 220
    draw.ellipse((cx - raio - 12, cy - raio - 12, cx + raio + 12, cy + raio + 12), fill=(8, 9, 12), outline=DOURADO, width=5)
    draw.ellipse((cx - raio + 28, cy - raio + 28, cx + raio - 28, cy + raio - 28), fill=(18, 19, 23), outline=(185, 150, 69), width=3)

    cores = []
    for indice in range(37):
        if indice == 0:
            cores.append((43, 156, 91))
        elif indice % 2:
            cores.append((174, 35, 44))
        else:
            cores.append((18, 19, 23))
    for indice, cor in enumerate(cores):
        inicio = -90 + indice * (360 / 37)
        fim = inicio + 360 / 37 + 0.8
        draw.pieslice((cx - raio + 36, cy - raio + 36, cx + raio - 36, cy + raio - 36), inicio, fim, fill=cor, outline=(205, 180, 110), width=1)

    draw.ellipse((cx - 74, cy - 74, cx + 74, cy + 74), fill=(28, 31, 38), outline=DOURADO, width=4)

    # Ponteiro fixo no topo: indica a roleta, sem apontar para um número.
    draw.polygon([(cx, cy - raio - 25), (cx - 16, cy - raio + 8), (cx + 16, cy - raio + 8)], fill=(255, 213, 91))

    cor = (92, 200, 130) if cor_resultado == "verde" else (210, 47, 58) if cor_resultado == "vermelho" else (230, 230, 235)
    draw.rounded_rectangle((650, 190, 920, 440), radius=22, fill=(17, 20, 27), outline=cor, width=3)
    texto_central(draw, (785, 235), "SUA APOSTA", carregar_fonte(20), SUAVE)
    texto_central(draw, (785, 285), cor_aposta.upper(), carregar_fonte(30), TEXTO)
    texto_central(draw, (785, 350), "RESULTADO", carregar_fonte(20), SUAVE)
    texto_central(draw, (785, 400), cor_resultado.upper(), carregar_fonte(34), cor)
    texto_central(draw, (785, 455), "VOCÊ GANHOU" if venceu else "VOCÊ PERDEU", carregar_fonte(21), (92, 200, 130) if venceu else (220, 92, 92))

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