import io
import os
import math
from PIL import Image, ImageDraw, ImageFont, ImageFilter

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# ── Paleta ────────────────────────────────────────────────────────────────────
VITORIA_INOCENTES = {
    "bg_topo":    (20,  60,  20),
    "bg_base":    (10,  25,  10),
    "titulo":     (80, 220,  80),
    "subtitulo":  (150, 220, 150),
    "anel_inocente": (60, 200, 60),
    "anel_impostor": (220, 60, 60),
    "label_inocente": (60, 220, 60),
    "label_impostor": (220, 80, 80),
}
VITORIA_IMPOSTOR = {
    "bg_topo":    (60,  10,  10),
    "bg_base":    (25,   5,   5),
    "titulo":     (220,  60,  60),
    "subtitulo":  (180, 120, 120),
    "anel_inocente": (90, 90, 90),
    "anel_impostor": (220, 60, 220),
    "label_inocente": (120, 120, 120),
    "label_impostor": (220, 80, 220),
}

W = 1080

def carregar_fonte(tamanho):
    caminhos = [
        os.path.join(BASE_DIR, "fontes", "BebasNeue-Regular.ttf"),
        os.path.join(BASE_DIR, "fontes", "Jersey10-Regular.ttf"),
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]
    for c in caminhos:
        try:
            return ImageFont.truetype(c, tamanho)
        except Exception:
            pass
    return ImageFont.load_default()

def limpar(texto):
    return ''.join(c for c in texto if ord(c) < 65536
                   and not (0x1F300 <= ord(c) <= 0x1FBFF))

def desenhar_avatar_circular(img, avatar_bytes, cx, cy, raio, cor_anel, espessura=6):
    from PIL import Image as PI
    try:
        av = PI.open(io.BytesIO(avatar_bytes)).convert("RGBA").resize((raio*2, raio*2))
    except Exception:
        av = PI.new("RGBA", (raio*2, raio*2), (60, 60, 60, 255))

    # Anel com glow
    anel_r = raio + espessura + 6
    glow   = PI.new("RGBA", (anel_r*2+20, anel_r*2+20), (0,0,0,0))
    gd     = ImageDraw.Draw(glow)
    for i in range(10, 0, -1):
        alpha = int(25 * (i/10))
        gd.ellipse([10-i, 10-i, anel_r*2+10+i, anel_r*2+10+i],
                   outline=(*cor_anel, alpha), width=1)
    glow_blur = glow.filter(ImageFilter.GaussianBlur(4))
    img.paste(glow_blur,
              (cx - anel_r - 10, cy - anel_r - 10),
              glow_blur.split()[3])

    # Anel sólido
    anel_img = PI.new("RGBA", (anel_r*2, anel_r*2), (0,0,0,0))
    ImageDraw.Draw(anel_img).ellipse(
        [0, 0, anel_r*2, anel_r*2], outline=(*cor_anel, 255), width=espessura
    )
    img.paste(anel_img, (cx-anel_r, cy-anel_r), anel_img)

    # Avatar circular
    mask = PI.new("L", (raio*2, raio*2), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, raio*2, raio*2], fill=255)
    av.putalpha(mask)
    img.paste(av, (cx-raio, cy-raio), av)

def calcular_layout(n_jogadores):
    """Retorna lista de (cx, cy) para cada jogador e altura total da imagem."""
    if n_jogadores <= 4:
        cols, raio = 4, 100
    elif n_jogadores <= 6:
        cols, raio = 3, 90
    else:
        cols, raio = 4, 80

    linhas = math.ceil(n_jogadores / cols)
    pad_x  = 80
    pad_y  = 320  # espaço para o título
    gap_x  = (W - pad_x*2 - raio*2*cols) // max(cols-1, 1)
    gap_y  = raio*2 + 80

    posicoes = []
    for i in range(n_jogadores):
        col = i % cols
        lin = i // cols
        cx  = pad_x + raio + col*(raio*2 + gap_x)
        cy  = pad_y + raio + lin*gap_y
        posicoes.append((cx, cy, raio))

    altura = pad_y + linhas*gap_y + raio + 60
    return posicoes, altura

async def gerar_imagem_vitoria_final(jogadores_partida, impostor_obj, vitoria_inocentes: bool, idioma: str = "pt"):
    cores = VITORIA_INOCENTES if vitoria_inocentes else VITORIA_IMPOSTOR

    posicoes, H = calcular_layout(len(jogadores_partida))

    # Impostor sempre no slot 0
    outros      = [j for j in jogadores_partida if j.id != impostor_obj.id]
    ordem_final = [impostor_obj] + outros

    # ── Fundo com gradiente ───────────────────────────────────────────────────
    img  = Image.new("RGBA", (W, H), (0, 0, 0, 255))
    draw = ImageDraw.Draw(img)

    for y in range(H):
        t = y / H
        r = int(cores["bg_topo"][0] + (cores["bg_base"][0] - cores["bg_topo"][0]) * t)
        g = int(cores["bg_topo"][1] + (cores["bg_base"][1] - cores["bg_topo"][1]) * t)
        b = int(cores["bg_topo"][2] + (cores["bg_base"][2] - cores["bg_topo"][2]) * t)
        draw.line([(0, y), (W, y)], fill=(r, g, b))

    # ── Título ────────────────────────────────────────────────────────────────
    fonte_titulo    = carregar_fonte(110)
    fonte_subtitulo = carregar_fonte(52)
    fonte_nome      = carregar_fonte(38)
    fonte_label     = carregar_fonte(30)

    if vitoria_inocentes:
        titulo    = "VITÓRIA DOS INOCENTES" if idioma == "pt" else "CREWMATES WIN"
        subtitulo = "DESMASCARADO!" if idioma == "pt" else "UNMASKED!"
    else:
        titulo    = "VITÓRIA DO IMPOSTOR" if idioma == "pt" else "IMPOSTOR WINS"
        subtitulo = "ESCAPOU!" if idioma == "pt" else "GOT AWAY!"

    # Glow no título
    glow_txt = Image.new("RGBA", (W, H), (0,0,0,0))
    gd = ImageDraw.Draw(glow_txt)
    for i in range(8, 0, -2):
        alpha = int(20 * (i/8))
        gd.text((W//2, 80), limpar(titulo),
                fill=(*cores["titulo"], alpha),
                font=fonte_titulo, anchor="mm")
    glow_blur = glow_txt.filter(ImageFilter.GaussianBlur(8))
    img.paste(Image.alpha_composite(Image.new("RGBA", (W,H),(0,0,0,0)), glow_blur), mask=glow_blur.split()[3])
    draw = ImageDraw.Draw(img)

    draw.text((W//2, 80),  limpar(titulo),    fill=cores["titulo"],    font=fonte_titulo,    anchor="mm")
    draw.text((W//2, 160), limpar(subtitulo), fill=cores["subtitulo"], font=fonte_subtitulo, anchor="mm")

    # Linha decorativa
    for x in range(60, W-60):
        t = abs(x - W//2) / (W//2 - 60)
        alpha = int(180 * (1-t))
        draw.point((x, 195), fill=(*cores["titulo"], alpha))

    # ── Avatares ──────────────────────────────────────────────────────────────
    for i, jogador in enumerate(ordem_final):
        if i >= len(posicoes):
            break
        cx, cy, raio = posicoes[i]
        eh_impostor  = (i == 0)

        cor_anel = cores["anel_impostor"] if eh_impostor else cores["anel_inocente"]

        avatar_bytes = await jogador.display_avatar.replace(size=256, format="png").read()
        desenhar_avatar_circular(img, avatar_bytes, cx, cy, raio, cor_anel)
        draw = ImageDraw.Draw(img)

        # Nome
        nome = limpar(jogador.display_name.upper())[:16]
        draw.text((cx, cy + raio + 22), nome, fill=(255,255,255), font=fonte_nome, anchor="mm")

        # Label IMPOSTOR / INOCENTE
        if eh_impostor:
            label = "IMPOSTOR"
            cor_l = cores["label_impostor"]
        else:
            label = "INOCENTE" if idioma == "pt" else "INNOCENT"
            cor_l = cores["label_inocente"]
        draw.text((cx, cy + raio + 58), label, fill=cor_l, font=fonte_label, anchor="mm")

    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    buffer.seek(0)
    return buffer