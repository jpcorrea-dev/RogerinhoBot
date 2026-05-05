import io
import os
import math
import time
from PIL import Image, ImageDraw, ImageFont, ImageFilter

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# ── Paleta ────────────────────────────────────────────────────────────────────
AZUL_ESCURO  = (15,  18,  40)    # fundo base
AZUL_MEDIO   = (30,  35,  80)    # camada secundária
AZUL_DISCORD = (88, 101, 242)    # accent principal
AZUL_CLARO   = (114, 137, 218)   # accent suave
ROXO         = (155,  89, 182)   # gradiente
DOURADO      = (255, 215,   0)   # título e destaque
BRANCO       = (255, 255, 255)
CINZA_CLARO  = (185, 192, 220)
CINZA_ESCURO = (80,  85, 110)

W, H = 620, 820

def carregar_fonte(tamanho, negrito=False):
    nomes = ["BebasNeue-Regular.ttf", "Jersey10-Regular.ttf"]
    for nome in nomes:
        try:
            return ImageFont.truetype(os.path.join(BASE_DIR, "fontes", nome), tamanho)
        except Exception:
            pass
    try:
        return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", tamanho)
    except Exception:
        return ImageFont.load_default()

def limpar_texto(texto: str) -> str:
    return ''.join(
        c for c in texto
        if ord(c) < 65536
        and not (0x1F300 <= ord(c) <= 0x1FBFF)
        and not (0x2600 <= ord(c) <= 0x27BF)
        and not (0xFE00 <= ord(c) <= 0xFE0F)
    )

def desenhar_fundo(draw, img):
    """Fundo com gradiente diagonal + partículas decorativas."""
    # Gradiente vertical escuro → médio
    for y in range(H):
        t = y / H
        r = int(AZUL_ESCURO[0] + (AZUL_MEDIO[0] - AZUL_ESCURO[0]) * t)
        g = int(AZUL_ESCURO[1] + (AZUL_MEDIO[1] - AZUL_ESCURO[1]) * t)
        b = int(AZUL_ESCURO[2] + (AZUL_MEDIO[2] - AZUL_ESCURO[2]) * t)
        draw.line([(0, y), (W, y)], fill=(r, g, b))

    # Círculo decorativo grande no canto superior direito (glow)
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd   = ImageDraw.Draw(glow)
    for r in range(220, 0, -10):
        alpha = int(18 * (1 - r / 220))
        gd.ellipse([W - 180 - r, -r, W - 180 + r, r], fill=(*AZUL_DISCORD, alpha))
    img.paste(glow, (0, 0), glow)

    # Linha decorativa inferior
    for r in range(180, 0, -8):
        alpha = int(15 * (1 - r / 180))
        gd2 = ImageDraw.Draw(Image.new("RGBA", (W, H), (0, 0, 0, 0)))

    # Pontos decorativos (estrelas)
    import random
    rng = random.Random(42)  # seed fixo para ser sempre igual
    for _ in range(35):
        x  = rng.randint(0, W)
        y  = rng.randint(0, H // 2)
        sz = rng.choice([1, 1, 1, 2])
        al = rng.randint(40, 140)
        draw.ellipse([x, y, x+sz, y+sz], fill=(*BRANCO, al))

def desenhar_borda_card(draw):
    """Borda arredondada com gradiente azul."""
    raio = 24
    espessura = 3
    cor_borda = AZUL_DISCORD

    # Cantos arredondados
    for i in range(espessura):
        draw.rounded_rectangle(
            [i, i, W - i - 1, H - i - 1],
            radius=raio - i,
            outline=(*cor_borda, 255 - i * 60),
            width=1
        )

def desenhar_avatar_circular(img, avatar_bytes, cx, cy, raio=85):
    """Cola o avatar circular com anel colorido."""
    from PIL import Image as PILImage
    try:
        av = PILImage.open(io.BytesIO(avatar_bytes)).convert("RGBA").resize((raio*2, raio*2))
    except Exception:
        av = PILImage.new("RGBA", (raio*2, raio*2), AZUL_MEDIO)

    # Anel externo — gradiente azul/roxo
    anel = PILImage.new("RGBA", (raio*2 + 16, raio*2 + 16), (0, 0, 0, 0))
    ad   = ImageDraw.Draw(anel)
    for i in range(8):
        t   = i / 8
        r   = int(AZUL_DISCORD[0] + (ROXO[0] - AZUL_DISCORD[0]) * t)
        g   = int(AZUL_DISCORD[1] + (ROXO[1] - AZUL_DISCORD[1]) * t)
        b   = int(AZUL_DISCORD[2] + (ROXO[2] - AZUL_DISCORD[2]) * t)
        ad.ellipse([i, i, anel.width-i, anel.height-i], outline=(r, g, b, 255), width=1)

    img.paste(anel, (cx - raio - 8, cy - raio - 8), anel)

    # Máscara circular
    mask = PILImage.new("L", (raio*2, raio*2), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, raio*2, raio*2], fill=255)
    av.putalpha(mask)
    img.paste(av, (cx - raio, cy - raio), av)

def desenhar_caixa(draw, x1, y1, x2, y2, cor_fundo=(255,255,255,18), cor_borda=None, raio=12):
    """Caixa com fundo semitransparente."""
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od      = ImageDraw.Draw(overlay)
    od.rounded_rectangle([x1, y1, x2, y2], radius=raio, fill=cor_fundo)
    if cor_borda:
        od.rounded_rectangle([x1, y1, x2, y2], radius=raio, outline=cor_borda, width=2)
    return overlay

def desenhar_linha_info(draw, y, icone, label, valor, fonte_label, fonte_valor):
    """Linha de informação: ícone + label à esquerda, valor à direita."""
    pad = 38
    draw.text((pad, y), limpar_texto(icone), fill=AZUL_CLARO, font=fonte_label)
    draw.text((pad + 30, y), limpar_texto(label), fill=CINZA_CLARO, font=fonte_label)
    draw.text((W - pad, y), limpar_texto(valor), fill=BRANCO, font=fonte_valor, anchor="ra")

async def gerar_perfil_canvas(
    usuario_nome: str,
    avatar_bytes: bytes,
    posicao,
    pontos: int,
    coins: int,
    partidas: int,
    titulo: str,
    boost_expira: int = 0,
    boost_valor: str = "",
) -> io.BytesIO:

    img  = Image.new("RGBA", (W, H), AZUL_ESCURO)
    draw = ImageDraw.Draw(img)

    # Fundo
    desenhar_fundo(draw, img)

    # Fontes
    fonte_titulo_grande = carregar_fonte(52)
    fonte_titulo_medio  = carregar_fonte(36)
    fonte_nome          = carregar_fonte(38)
    fonte_label         = carregar_fonte(26)
    fonte_valor         = carregar_fonte(30)
    fonte_pequena       = carregar_fonte(22)

    # ── Avatar centralizado ───────────────────────────────────────────────────
    cx, cy = W // 2, 155
    desenhar_avatar_circular(img, avatar_bytes, cx, cy, raio=85)
    draw = ImageDraw.Draw(img)  # redraw após paste

    # ── Nome do usuário ───────────────────────────────────────────────────────
    nome = limpar_texto(usuario_nome)[:20]
    draw.text((W // 2, cy + 100), nome, fill=BRANCO, font=fonte_nome, anchor="mm")

    # ── Caixa do Título ───────────────────────────────────────────────────────
    titulo_limpo = limpar_texto(titulo)
    titulo_box   = img.copy()
    overlay_titulo = desenhar_caixa(
        ImageDraw.Draw(titulo_box),
        W//2 - 160, cy + 118, W//2 + 160, cy + 150,
        cor_fundo=(*DOURADO, 25),
        cor_borda=(*DOURADO, 180),
        raio=10
    )
    img = Image.alpha_composite(img, overlay_titulo)
    draw = ImageDraw.Draw(img)
    draw.text((W // 2, cy + 134), titulo_limpo, fill=DOURADO, font=fonte_pequena, anchor="mm")

    # ── Separador ─────────────────────────────────────────────────────────────
    sep_y = cy + 165
    for xi in range(60, W - 60):
        t = abs(xi - W//2) / (W//2 - 60)
        alpha = int(180 * (1 - t))
        draw.point((xi, sep_y), fill=(*AZUL_DISCORD, alpha))

    # ── Caixa de stats ────────────────────────────────────────────────────────
    box_y1 = sep_y + 18
    overlay_stats = desenhar_caixa(
        ImageDraw.Draw(img.copy()),
        30, box_y1, W - 30, box_y1 + 245,
        cor_fundo=(255, 255, 255, 12),
        cor_borda=(*AZUL_CLARO, 60),
        raio=16
    )
    img = Image.alpha_composite(img, overlay_stats)
    draw = ImageDraw.Draw(img)

    # Medalha de posição
    if posicao == 1:   pos_txt = "1 Lugar"
    elif posicao == 2: pos_txt = "2 Lugar"
    elif posicao == 3: pos_txt = "3 Lugar"
    elif posicao == "-": pos_txt = "Sem ranking"
    else:              pos_txt = f"#{posicao}"

    linha_y = box_y1 + 22
    gap     = 52

    desenhar_linha_info(draw, linha_y,
        ">>", "Ranking",
        pos_txt,
        fonte_label, fonte_valor)

    # Linha divisória suave
    draw.line([(50, linha_y + 38), (W - 50, linha_y + 38)], fill=(*AZUL_CLARO, 40), width=1)

    desenhar_linha_info(draw, linha_y + gap,
        ">>", "Pontos",
        f"{pontos} pts",
        fonte_label, fonte_valor)

    draw.line([(50, linha_y + gap + 38), (W - 50, linha_y + gap + 38)], fill=(*AZUL_CLARO, 40), width=1)

    desenhar_linha_info(draw, linha_y + gap*2,
        ">>", "Roger Coins",
        f"{coins} RC",
        fonte_label, fonte_valor)

    draw.line([(50, linha_y + gap*2 + 38), (W - 50, linha_y + gap*2 + 38)], fill=(*AZUL_CLARO, 40), width=1)

    desenhar_linha_info(draw, linha_y + gap*3,
        ">>", "Partidas",
        str(partidas),
        fonte_label, fonte_valor)

    # ── Seção de Boost ────────────────────────────────────────────────────────
    boost_y1 = box_y1 + 265
    agora    = int(time.time())

    if boost_expira > agora:
        restante    = boost_expira - agora
        horas       = restante // 3600
        mins        = (restante % 3600) // 60
        boost_limpo = limpar_texto(boost_valor or "2x_ambos")

        overlay_boost = desenhar_caixa(
            ImageDraw.Draw(img.copy()),
            30, boost_y1, W - 30, boost_y1 + 75,
            cor_fundo=(255, 200, 0, 20),
            cor_borda=(255, 200, 0, 150),
            raio=14
        )
        img  = Image.alpha_composite(img, overlay_boost)
        draw = ImageDraw.Draw(img)

        draw.text((W//2, boost_y1 + 18), "BOOST ATIVO", fill=DOURADO, font=fonte_label, anchor="mm")
        draw.text((W//2, boost_y1 + 48), f"{boost_limpo}  —  {horas}h {mins}min restantes",
                  fill=CINZA_CLARO, font=fonte_pequena, anchor="mm")

        rodape_y = boost_y1 + 90
    else:
        rodape_y = boost_y1 + 15

    # ── Rodapé ────────────────────────────────────────────────────────────────
    draw.text((W // 2, rodape_y + 20), "Rogerinho V2.0.0",
              fill=(*CINZA_ESCURO, 180), font=fonte_pequena, anchor="mm")

    # Borda final
    borda_overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    desenhar_borda_card(ImageDraw.Draw(borda_overlay))
    img = Image.alpha_composite(img, borda_overlay)

    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    buffer.seek(0)
    return buffer
