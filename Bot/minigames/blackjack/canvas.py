import io
import os
from PIL import Image, ImageDraw, ImageFont, ImageFilter

BASE_DIR   = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CARTAS_DIR = os.path.join(BASE_DIR, "img", "cartas")
IMG_DIR    = os.path.join(BASE_DIR, "img")

W, H = 920, 600

# ── Paleta ────────────────────────────────────────────────────────────────────
VERDE_FELTRO = (22,  88,  30)
VERDE_ESCURO = (15,  62,  20)
VERDE_MEDIO  = (28, 110,  38)
VERDE_BORDA  = (52, 140,  60)
DOURADO      = (212, 175,  55)
DOURADO_VIV  = (255, 215,   0)
BRANCO       = (255, 255, 255)
PRETO        = (  0,   0,   0)
VERMELHO     = (200,  30,  30)
CINZA_CLARO  = (200, 205, 215)
CINZA_ESCURO = (100, 110, 120)

CARTA_W = 88
CARTA_H = int(CARTA_W * 1.42)

NAIPE_SIM = {"paus": "♣", "espadas": "♠", "copas": "♥", "ouros": "♦"}
NAIPE_COR = {"paus": PRETO, "espadas": PRETO, "copas": VERMELHO, "ouros": VERMELHO}

# Zonas verticais
Y_DEALER_CARTAS  = 148          # topo das cartas do dealer
Y_DIVISORIA      = H // 2       # linha central
Y_JOGADOR_CARTAS = H // 2 + 28  # topo das cartas do jogador
Y_AVATAR         = H - 72       # centro do avatar (abaixo das cartas)

AV_SIZE  = 44
HUD_X    = 12
HUD_Y    = H // 2 - 52
HUD_W    = 148
HUD_H    = 104


# ── Utilitários ───────────────────────────────────────────────────────────────

def carregar_fonte(tamanho):
    for nome in ["BebasNeue-Regular.ttf", "Jersey10-Regular.ttf", "DejaVuSans-Bold.ttf"]:
        try:
            return ImageFont.truetype(os.path.join(BASE_DIR, "fontes", nome), tamanho)
        except Exception:
            pass
    try:
        return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", tamanho)
    except Exception:
        return ImageFont.load_default()


def carregar_fonte_unicode(tamanho):
    """Fonte com suporte a ♣♠♥♦ e caracteres especiais."""
    for nome in ["DejaVuSans-Bold.ttf", "DejaVuSans.ttf"]:
        caminho_local = os.path.join(BASE_DIR, "fontes", nome)
        if os.path.exists(caminho_local):
            try:
                return ImageFont.truetype(caminho_local, tamanho)
            except Exception:
                pass
    for caminho in [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]:
        try:
            return ImageFont.truetype(caminho, tamanho)
        except Exception:
            pass
    return ImageFont.load_default()


def limpar_nome(texto):
    """Remove apenas emojis coloridos — mantém letras, acentos e símbolos de texto."""
    return "".join(c for c in str(texto)
                   if not (0x1F300 <= ord(c) <= 0x1FBFF)
                   and not (0x2600  <= ord(c) <= 0x27BF)
                   and not (0xFE00  <= ord(c) <= 0xFE0F)
                   and ord(c) < 65536)


def limpar(texto):
    return limpar_nome(texto)


def sombra(base: Image.Image, elem: Image.Image, x: int, y: int, blur=5, opacidade=100):
    sh = Image.new("RGBA", base.size, (0, 0, 0, 0))
    mask = elem.split()[3] if elem.mode == "RGBA" else None
    sombra_elem = Image.new("RGBA", elem.size, (0, 0, 0, opacidade))
    if mask:
        sombra_elem.putalpha(mask)
    sh.paste(sombra_elem, (x + 4, y + 7), sombra_elem)
    sh = sh.filter(ImageFilter.GaussianBlur(blur))
    base.paste(sh, (0, 0), sh)
    if elem.mode == "RGBA":
        base.paste(elem, (x, y), elem)
    else:
        base.paste(elem, (x, y))


def txt_sombra(draw, xy, texto, font, fill, anchor="mm"):
    x, y = xy
    draw.text((x+1, y+2), texto, fill=(0, 0, 0, 160), font=font, anchor=anchor)
    draw.text((x, y), texto, fill=fill, font=font, anchor=anchor)


# ── Componentes ───────────────────────────────────────────────────────────────

def carregar_carta(valor, naipe):
    path = os.path.join(CARTAS_DIR, f"{valor}_{naipe}.png")
    try:
        return Image.open(path).convert("RGBA").resize((CARTA_W, CARTA_H), Image.LANCZOS)
    except Exception:
        img = Image.new("RGBA", (CARTA_W, CARTA_H), (252, 248, 235, 255))
        d   = ImageDraw.Draw(img)
        cor = NAIPE_COR.get(naipe, PRETO)
        sim = NAIPE_SIM.get(naipe, "?")
        f_val  = carregar_fonte(15)
        f_naipe_sm = carregar_fonte_unicode(13)
        f_naipe_lg = carregar_fonte_unicode(34)
        d.rounded_rectangle([2, 2, CARTA_W-3, CARTA_H-3], radius=8,
                             fill=(252, 248, 235, 255), outline=cor, width=2)
        d.text((8, 6),   valor, fill=cor, font=f_val)
        d.text((8, 22),  sim,   fill=cor, font=f_naipe_sm)
        d.text((CARTA_W//2, CARTA_H//2), sim,
               fill=(*cor, 70), font=f_naipe_lg, anchor="mm")
        return img


def carta_virada():
    img = Image.new("RGBA", (CARTA_W, CARTA_H), (252, 248, 235, 255))
    d   = ImageDraw.Draw(img)
    # Fundo azul escuro estilo casino
    d.rounded_rectangle([2, 2, CARTA_W-3, CARTA_H-3], radius=8,
                         fill=(18, 35, 90, 255), outline=(30, 55, 140, 255), width=2)
    # Losangos decorativos
    for iy in range(8, CARTA_H - 8, 14):
        for ix in range(8, CARTA_W - 8, 14):
            pts = [(ix+7, iy), (ix+14, iy+7), (ix+7, iy+14), (ix, iy+7)]
            d.polygon(pts, outline=(40, 75, 170, 80))
    d.text((CARTA_W//2, CARTA_H//2), "?",
           fill=(255, 255, 255, 140), font=carregar_fonte(30), anchor="mm")
    return img


def avatar_circular(img_bytes: bytes, size: int) -> Image.Image:
    try:
        av = Image.open(io.BytesIO(img_bytes)).convert("RGBA").resize((size, size), Image.LANCZOS)
    except Exception:
        av = Image.new("RGBA", (size, size), (60, 70, 100, 255))
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, size, size], fill=255)
    av.putalpha(mask)
    return av


def desenhar_fundo(img: Image.Image):
    draw = ImageDraw.Draw(img)

    # Base feltro sólido
    draw.rectangle([0, 0, W, H], fill=VERDE_FELTRO)

    # Textura feltro: pontos mínimos espaçados (não linhas)
    for y in range(0, H, 6):
        for x in range(0, W, 6):
            if (x + y) % 12 == 0:
                draw.point((x, y), fill=(*VERDE_ESCURO, 55))

    # Vinheta: bordas levemente escuras
    for raio, alpha in [(30, 40), (60, 25), (90, 12)]:
        overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        od = ImageDraw.Draw(overlay)
        od.rectangle([0, 0, W, raio],        fill=(0, 0, 0, alpha))
        od.rectangle([0, H - raio, W, H],    fill=(0, 0, 0, alpha))
        od.rectangle([0, 0, raio, H],         fill=(0, 0, 0, alpha // 2))
        od.rectangle([W - raio, 0, W, H],     fill=(0, 0, 0, alpha // 2))
        img.paste(overlay, (0, 0), overlay)

    draw = ImageDraw.Draw(img)

    # Mesa oval — borda dupla estilo casino
    draw.ellipse([50, 30, W - 50, H - 30], outline=(*DOURADO, 50), width=1)
    draw.ellipse([54, 34, W - 54, H - 34], outline=VERDE_BORDA, width=4)
    draw.ellipse([58, 38, W - 58, H - 38], outline=(*VERDE_ESCURO, 160), width=2)

    # Divisória central com texto
    f_casino = carregar_fonte(16)
    txt      = "✦  ROGERINHO CASINO  ✦"
    tw       = int(draw.textlength(txt, font=f_casino))
    pad      = 20
    lx1      = W // 2 - tw // 2 - pad - 40
    lx2      = W // 2 + tw // 2 + pad + 40
    cy       = Y_DIVISORIA
    draw.line([(80, cy), (lx1, cy)],   fill=(*DOURADO, 50), width=1)
    draw.line([(lx2, cy), (W-80, cy)], fill=(*DOURADO, 50), width=1)
    txt_sombra(draw, (W // 2, cy), txt, f_casino, (*DOURADO, 65))

    # Marcadores decorativos nas bordas
    for bx in [120, W // 2, W - 120]:
        draw.ellipse([bx-4, 32, bx+4, 40],     fill=(*DOURADO, 35))
        draw.ellipse([bx-4, H-40, bx+4, H-32], fill=(*DOURADO, 35))


def cole_rogerinho(img: Image.Image):
    path = os.path.join(IMG_DIR, "rogerinho_dealer.png")
    try:
        roger = Image.open(path).convert("RGBA")
        rh    = 118
        rw    = int(roger.width * rh / roger.height)
        roger = roger.resize((rw, rh), Image.LANCZOS)
        sombra(img, roger, W // 2 - rw // 2, 6, blur=8, opacidade=80)
    except Exception:
        d = ImageDraw.Draw(img)
        d.ellipse([W//2 - 32, 8, W//2 + 32, 72], fill=(40, 45, 80, 210), outline=DOURADO, width=2)
        txt_sombra(d, (W // 2, 40), "R", carregar_fonte(36), DOURADO)


def desenhar_hud(img: Image.Image, aposta: int, coins: int):
    """Painel de aposta elegante no lado esquerdo."""
    draw = ImageDraw.Draw(img)

    # Fundo com vidro escuro
    painel = Image.new("RGBA", (HUD_W, HUD_H), (0, 0, 0, 0))
    pd     = ImageDraw.Draw(painel)
    pd.rounded_rectangle([0, 0, HUD_W, HUD_H], radius=12, fill=(8, 20, 12, 180))
    pd.rounded_rectangle([0, 0, HUD_W, HUD_H], radius=12,
                          outline=(*DOURADO, 80), width=1)

    # Separador interno
    pd.line([(10, HUD_H // 2), (HUD_W - 10, HUD_H // 2)],
            fill=(*DOURADO, 40), width=1)

    img.paste(painel, (HUD_X, HUD_Y), painel)
    draw = ImageDraw.Draw(img)

    f_label = carregar_fonte(13)
    f_valor = carregar_fonte(24)
    f_saldo = carregar_fonte(18)

    # Aposta
    txt_sombra(draw, (HUD_X + HUD_W // 2, HUD_Y + 14),
               "APOSTA", f_label, CINZA_ESCURO)
    txt_sombra(draw, (HUD_X + HUD_W // 2, HUD_Y + 36),
               f"{aposta:,}".replace(",", "."), f_valor, DOURADO_VIV)

    # Saldo
    txt_sombra(draw, (HUD_X + HUD_W // 2, HUD_Y + HUD_H // 2 + 14),
               "SALDO", f_label, CINZA_ESCURO)
    txt_sombra(draw, (HUD_X + HUD_W // 2, HUD_Y + HUD_H // 2 + 34),
               f"{coins:,}".replace(",", "."), f_saldo, CINZA_CLARO)


def desenhar_badge_total(draw, cx, y, total, visivel=True):
    """Badge circular com o total de pontos."""
    f  = carregar_fonte(20)
    txt = str(total) if visivel else "?"
    cor = DOURADO_VIV if visivel else CINZA_CLARO
    # Fundo do badge
    draw.ellipse([cx - 18, y - 14, cx + 18, y + 14],
                 fill=(0, 0, 0, 160), outline=(*cor, 120), width=1)
    txt_sombra(draw, (cx, y), txt, f, cor)


def desenhar_banner_resultado(img: Image.Image, resultado: str):
    configs = {
        "vitoria":   ("VOCÊ GANHOU!",  (20, 160,  40), BRANCO),
        "derrota":   ("VOCÊ PERDEU!",  (160, 20,  20), BRANCO),
        "empate":    ("EMPATE!",       (160, 130,  20), BRANCO),
        "blackjack": ("BLACKJACK! ✦", (180, 145,  20), PRETO),
        "bust":      ("PASSOU DE 21!", (160, 20,  20), BRANCO),
    }
    txt, bg, fg = configs.get(resultado, ("FIM DE JOGO", (60, 60, 60), BRANCO))

    bw, bh = 360, 58
    bx     = W // 2 - bw // 2
    by     = Y_DIVISORIA - bh // 2

    # Overlay com blur
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    od      = ImageDraw.Draw(overlay)
    od.rounded_rectangle([bx - 4, by - 4, bx + bw + 4, by + bh + 4],
                          radius=18, fill=(0, 0, 0, 100))
    overlay = overlay.filter(ImageFilter.GaussianBlur(6))
    img.paste(overlay, (0, 0), overlay)

    banner = Image.new("RGBA", img.size, (0, 0, 0, 0))
    bd     = ImageDraw.Draw(banner)
    bd.rounded_rectangle([bx, by, bx + bw, by + bh], radius=14,
                          fill=(*bg, 235), outline=(*DOURADO, 160), width=2)
    img.paste(banner, (0, 0), banner)

    draw = ImageDraw.Draw(img)
    txt_sombra(draw, (W // 2, by + bh // 2), txt, carregar_fonte(36), fg)


# ── Gerador principal ─────────────────────────────────────────────────────────

async def gerar_mesa(
    jogador_nome: str,
    jogador_avatar: bytes,
    mao_jogador: list,
    mao_dealer: list,
    total_jogador: int,
    total_dealer: int,
    aposta: int,
    coins_jogador: int,
    mostrar_dealer: bool = False,
    resultado: str = None,
) -> io.BytesIO:

    img  = Image.new("RGBA", (W, H), VERDE_FELTRO)

    # 1. Fundo
    desenhar_fundo(img)

    # 2. Rogerinho dealer
    cole_rogerinho(img)

    draw = ImageDraw.Draw(img)

    # ── Cartas dealer ─────────────────────────────────────────────────────────
    n_d     = len(mao_dealer)
    gap     = 10
    total_w = n_d * CARTA_W + (n_d - 1) * gap
    sx_d    = W // 2 - total_w // 2

    for i, (val, nai) in enumerate(mao_dealer):
        cx = sx_d + i * (CARTA_W + gap)
        carta_img = carta_virada() if (i == 1 and not mostrar_dealer) else carregar_carta(val, nai)
        sombra(img, carta_img, cx, Y_DEALER_CARTAS)

    draw = ImageDraw.Draw(img)
    # Badge total dealer (acima das cartas)
    desenhar_badge_total(draw, W // 2, Y_DEALER_CARTAS - 20,
                         total_dealer, visivel=mostrar_dealer)

    # ── Cartas jogador ────────────────────────────────────────────────────────
    n_j     = len(mao_jogador)
    total_w = n_j * CARTA_W + (n_j - 1) * gap
    sx_j    = W // 2 - total_w // 2

    for i, (val, nai) in enumerate(mao_jogador):
        cx = sx_j + i * (CARTA_W + gap)
        sombra(img, carregar_carta(val, nai), cx, Y_JOGADOR_CARTAS)

    draw = ImageDraw.Draw(img)
    # Badge total jogador (abaixo das cartas)
    y_badge_j = Y_JOGADOR_CARTAS + CARTA_H + 18
    desenhar_badge_total(draw, W // 2, y_badge_j, total_jogador)

    # ── Avatar + nome (abaixo do badge, no rodapé) ───────────────────────────
    av  = avatar_circular(jogador_avatar, AV_SIZE)
    # Anel dourado ao redor
    anel = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(anel).ellipse(
        [W//2 - AV_SIZE//2 - 3, Y_AVATAR - AV_SIZE//2 - 3,
         W//2 + AV_SIZE//2 + 3, Y_AVATAR + AV_SIZE//2 + 3],
        outline=DOURADO, width=2
    )
    img.paste(anel, (0, 0), anel)
    sombra(img, av, W//2 - AV_SIZE//2, Y_AVATAR - AV_SIZE//2, blur=4, opacidade=70)

    draw = ImageDraw.Draw(img)
    nome_limpo = limpar(jogador_nome)[:20]
    txt_sombra(draw, (W//2 + AV_SIZE//2 + 10, Y_AVATAR),
               nome_limpo, carregar_fonte(18), CINZA_CLARO, anchor="lm")

    # ── HUD ───────────────────────────────────────────────────────────────────
    desenhar_hud(img, aposta, coins_jogador)

    # ── Banner de resultado ───────────────────────────────────────────────────
    if resultado:
        desenhar_banner_resultado(img, resultado)

    # ── Rodapé versão ─────────────────────────────────────────────────────────
    draw = ImageDraw.Draw(img)
    from config import VERSAO
    txt_sombra(draw, (W//2, H - 6), f"ROGERINHO {VERSAO}",
               carregar_fonte(10), (*DOURADO, 45), anchor="mb")

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf
