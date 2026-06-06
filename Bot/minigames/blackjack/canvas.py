"""
canvas.py — Renderiza a mesa de Blackjack do Rogerinho
Mesa 900x560, fundo feltro verde, dealer Rogerinho em cima, jogador em baixo
"""

import io
import os
from PIL import Image, ImageDraw, ImageFont, ImageFilter

BASE_DIR   = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CARTAS_DIR = os.path.join(BASE_DIR, "img", "cartas")
IMG_DIR    = os.path.join(BASE_DIR, "img")

W, H = 900, 580

# Cores
VERDE_FELTRO  = (27,  94,  32)
VERDE_ESCURO  = (18,  66,  22)
VERDE_BORDA   = (46, 125,  50)
DOURADO       = (255, 215,   0)
BRANCO        = (255, 255, 255)
PRETO         = (0,     0,   0)
VERMELHO      = (200,  30,  30)
CINZA_CLARO   = (210, 210, 210)
SEMI_PRETO    = (0, 0, 0, 140)

CARTA_W = 90
CARTA_H = int(CARTA_W * 1.4)
CARTA_VIRADA_COR = (30, 50, 120)

NAIPE_SIMBOLO = {"paus": "♣", "espadas": "♠", "copas": "♥", "ouros": "♦"}
NAIPE_COR     = {"paus": PRETO, "espadas": PRETO, "copas": VERMELHO, "ouros": VERMELHO}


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


def limpar(texto):
    return "".join(c for c in str(texto) if ord(c) < 65536 and not (0x1F300 <= ord(c) <= 0x1FBFF))


def carregar_carta(valor, naipe):
    path = os.path.join(CARTAS_DIR, f"{valor}_{naipe}.png")
    try:
        return Image.open(path).convert("RGBA").resize((CARTA_W, CARTA_H), Image.LANCZOS)
    except Exception:
        # Fallback: desenha a carta
        img = Image.new("RGBA", (CARTA_W, CARTA_H), (252, 248, 235, 255))
        d   = ImageDraw.Draw(img)
        cor = NAIPE_COR.get(naipe, PRETO)
        sim = NAIPE_SIMBOLO.get(naipe, "?")
        d.rounded_rectangle([2, 2, CARTA_W-3, CARTA_H-3], radius=7, fill=(252,248,235,255), outline=cor, width=2)
        d.text((7, 5),  valor, fill=cor, font=carregar_fonte(14))
        d.text((7, 18), sim,   fill=cor, font=carregar_fonte(12))
        d.text((CARTA_W//2, CARTA_H//2), sim, fill=(*cor, 80), font=carregar_fonte(32), anchor="mm")
        return img


def carta_virada():
    img = Image.new("RGBA", (CARTA_W, CARTA_H), (252, 248, 235, 255))
    d   = ImageDraw.Draw(img)
    d.rounded_rectangle([2, 2, CARTA_W-3, CARTA_H-3], radius=7,
                        fill=CARTA_VIRADA_COR, outline=(20, 40, 100, 255), width=2)
    # Padrão xadrez sutil
    for i in range(0, CARTA_W, 8):
        for j in range(0, CARTA_H, 8):
            if (i + j) % 16 == 0:
                d.rectangle([i+2, j+2, i+5, j+5], fill=(40, 70, 150, 120))
    d.text((CARTA_W//2, CARTA_H//2), "?", fill=(255,255,255,180),
           font=carregar_fonte(28), anchor="mm")
    return img


def avatar_circular(img_bytes, size):
    try:
        av = Image.open(io.BytesIO(img_bytes)).convert("RGBA").resize((size, size), Image.LANCZOS)
    except Exception:
        av = Image.new("RGBA", (size, size), (80, 80, 120, 255))
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, size, size], fill=255)
    av.putalpha(mask)
    return av


def colar_com_sombra(base, elem, x, y):
    shadow = Image.new("RGBA", base.size, (0, 0, 0, 0))
    shadow_elem = Image.new("RGBA", elem.size, (0, 0, 0, 90))
    if elem.mode == "RGBA":
        shadow_elem.putalpha(elem.split()[3])
    shadow.paste(shadow_elem, (x+4, y+6), shadow_elem)
    shadow = shadow.filter(ImageFilter.GaussianBlur(5))
    base.paste(shadow, (0, 0), shadow)
    if elem.mode == "RGBA":
        base.paste(elem, (x, y), elem)
    else:
        base.paste(elem, (x, y))


def desenhar_fundo(img):
    draw = ImageDraw.Draw(img)

    # Feltro verde
    draw.rectangle([0, 0, W, H], fill=VERDE_FELTRO)

    # Textura sutil: linhas diagonais
    for i in range(-H, W, 20):
        draw.line([(i, 0), (i + H, H)], fill=(*VERDE_ESCURO, 60), width=1)

    # Mesa oval (área de jogo)
    draw.ellipse([60, 40, W-60, H-40], outline=VERDE_BORDA, width=4)

    # Linha divisória central (dealer x jogador)
    draw.line([(80, H//2), (W-80, H//2)], fill=(*VERDE_BORDA, 100), width=1)

    # Texto do cassino centralizado
    f = carregar_fonte(18)
    draw.text((W//2, H//2 - 1), "✦  ROGERINHO CASINO  ✦",
              fill=(*DOURADO, 60), font=f, anchor="mm")


def cole_rogerinho(img):
    """Carrega o PNG do Rogerinho dealer e cola no topo da mesa."""
    path = os.path.join(IMG_DIR, "rogerinho_dealer.png")
    try:
        roger = Image.open(path).convert("RGBA")
        # Redimensiona proporcionalmente para altura 130px
        rh = 130
        rw = int(roger.width * rh / roger.height)
        roger = roger.resize((rw, rh), Image.LANCZOS)
        x = W // 2 - rw // 2
        y = 8
        colar_com_sombra(img, roger, x, y)
    except Exception:
        # Fallback: círculo com "R"
        d = ImageDraw.Draw(img)
        d.ellipse([W//2-35, 10, W//2+35, 80], fill=(50, 50, 100, 220), outline=DOURADO, width=2)
        d.text((W//2, 45), "R", fill=DOURADO, font=carregar_fonte(32), anchor="mm")


async def gerar_mesa(
    jogador_nome: str,
    jogador_avatar: bytes,
    mao_jogador: list,        # lista de (valor, naipe)
    mao_dealer: list,         # lista de (valor, naipe)
    total_jogador: int,
    total_dealer: int,
    aposta: int,
    coins_jogador: int,
    mostrar_dealer: bool = False,  # False = segunda carta virada
    resultado: str = None,         # None | "vitoria" | "derrota" | "empate" | "blackjack"
) -> io.BytesIO:

    img  = Image.new("RGBA", (W, H), VERDE_FELTRO)
    draw = ImageDraw.Draw(img)

    # 1. Fundo
    desenhar_fundo(img)
    draw = ImageDraw.Draw(img)

    # 2. Rogerinho dealer
    cole_rogerinho(img)
    draw = ImageDraw.Draw(img)

    # ── Cartas do dealer (topo) ──────────────────────────────────────────────
    n_dealer    = len(mao_dealer)
    total_w_d   = n_dealer * CARTA_W + (n_dealer - 1) * 12
    start_x_d   = W // 2 - total_w_d // 2
    y_dealer    = 150

    for i, (val, nai) in enumerate(mao_dealer):
        cx = start_x_d + i * (CARTA_W + 12)
        # Segunda carta virada se ainda jogando
        if i == 1 and not mostrar_dealer:
            carta_img = carta_virada()
        else:
            carta_img = carregar_carta(val, nai)
        colar_com_sombra(img, carta_img, cx, y_dealer)

    # Total dealer
    draw = ImageDraw.Draw(img)
    total_d_txt = f"{total_dealer}" if mostrar_dealer else "?"
    draw.text((W//2, y_dealer + CARTA_H + 14), total_d_txt,
              fill=BRANCO, font=carregar_fonte(22), anchor="mm")

    # ── Avatar + nome do jogador (baixo) ─────────────────────────────────────
    AV_SIZE = 52
    av = avatar_circular(jogador_avatar, AV_SIZE)
    av_x = W // 2 - AV_SIZE // 2
    av_y = H - 185
    colar_com_sombra(img, av, av_x, av_y)
    draw = ImageDraw.Draw(img)

    # Anel dourado no avatar
    draw.ellipse([av_x-3, av_y-3, av_x+AV_SIZE+3, av_y+AV_SIZE+3],
                 outline=DOURADO, width=2)

    nome_limpo = limpar(jogador_nome)[:18]
    draw.text((W//2, av_y + AV_SIZE + 10), nome_limpo,
              fill=CINZA_CLARO, font=carregar_fonte(18), anchor="mm")

    # ── Cartas do jogador ─────────────────────────────────────────────────────
    n_jogador  = len(mao_jogador)
    total_w_j  = n_jogador * CARTA_W + (n_jogador - 1) * 12
    start_x_j  = W // 2 - total_w_j // 2
    y_jogador  = H - 175

    for i, (val, nai) in enumerate(mao_jogador):
        cx = start_x_j + i * (CARTA_W + 12)
        colar_com_sombra(img, carregar_carta(val, nai), cx, y_jogador)

    draw = ImageDraw.Draw(img)
    draw.text((W//2, y_jogador - 14), str(total_jogador),
              fill=BRANCO, font=carregar_fonte(22), anchor="mm")

    # ── HUD: aposta e coins (canto esquerdo) ──────────────────────────────────
    hud_x, hud_y = 18, H // 2 - 40
    draw.rounded_rectangle([hud_x, hud_y, hud_x+145, hud_y+70],
                            radius=10, fill=(0,0,0,120))
    draw.text((hud_x+10, hud_y+8),  "APOSTA",             fill=CINZA_CLARO, font=carregar_fonte(13))
    draw.text((hud_x+10, hud_y+22), f"🪙 {aposta:,}".replace(",", "."), fill=DOURADO, font=carregar_fonte(20))
    draw.text((hud_x+10, hud_y+44), "SALDO",              fill=CINZA_CLARO, font=carregar_fonte(13))
    draw.text((hud_x+10, hud_y+58), f"{coins_jogador:,}".replace(",", "."), fill=BRANCO, font=carregar_fonte(14))

    # ── Banner de resultado ───────────────────────────────────────────────────
    if resultado:
        configs = {
            "vitoria":   ("VOCÊ GANHOU!",   (30, 180, 30),  BRANCO),
            "derrota":   ("VOCÊ PERDEU!",   (180, 30, 30),  BRANCO),
            "empate":    ("EMPATE!",         (180, 140, 30), BRANCO),
            "blackjack": ("BLACKJACK! 🎉",  (212, 175, 55), PRETO),
            "bust":      ("ESTOUROU! 💥​",  (180, 30, 30),  BRANCO),
        }
        txt, bg, fg = configs.get(resultado, ("FIM DE JOGO", (80,80,80), BRANCO))
        bw, bh = 320, 54
        bx, by = W // 2 - bw // 2, H // 2 - bh // 2
        overlay = Image.new("RGBA", img.size, (0,0,0,0))
        ImageDraw.Draw(overlay).rounded_rectangle(
            [bx, by, bx+bw, by+bh], radius=14, fill=(*bg, 230)
        )
        overlay = overlay.filter(ImageFilter.GaussianBlur(1))
        img = Image.alpha_composite(img, overlay)
        draw = ImageDraw.Draw(img)
        draw.text((W//2, H//2), txt, fill=fg, font=carregar_fonte(34), anchor="mm")

    # ── Rodapé ────────────────────────────────────────────────────────────────
    draw = ImageDraw.Draw(img)
    from config import VERSAO
    draw.text((W//2, H-6), f"ROGERINHO {VERSAO}",
              fill=(*DOURADO, 50), font=carregar_fonte(11), anchor="mb")

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf
