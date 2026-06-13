import io
import os
import aiohttp
from PIL import Image, ImageDraw, ImageFont, ImageFilter

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# ── Paleta Dourada ────────────────────────────────────────────────────────────
OURO_BRILHANTE = (255, 215,   0)
OURO_ESCURO    = (180, 140,   0)
OURO_SUAVE     = (255, 240, 150)
BRONZE         = (205, 127,  50)
PRATA          = (192, 192, 192)
BRANCO         = (255, 255, 255)
PRETO_SUAVE    = ( 12,  10,  22)
CINZA_ESCURO   = ( 30,  25,  50)
CINZA_MEDIO    = (100,  90, 140)
CIANO_COINS    = (255, 200,  50)   # cor dos valores para posições 4-10

W, H = 1000, 1500


# ── Fontes ────────────────────────────────────────────────────────────────────

def _fonte(tamanho: int):
    """Jersey10 → DejaVuSans-Bold → default."""
    for nome in ["Jersey10-Regular.ttf", "DejaVuSans-Bold.ttf", "DejaVuSans.ttf"]:
        caminho = os.path.join(BASE_DIR, "fontes", nome)
        if os.path.exists(caminho):
            try:
                return ImageFont.truetype(caminho, tamanho)
            except Exception:
                pass
    return ImageFont.load_default()


# ── Helpers visuais ───────────────────────────────────────────────────────────

def _circulo(img: Image.Image, avatar: Image.Image, cx: int, cy: int,
             raio: int, cor_anel: tuple):
    """Cola avatar circular com anel colorido e sombra suave."""
    tamanho = raio * 2
    av = avatar.resize((tamanho, tamanho), Image.LANCZOS).convert("RGBA")

    # Sombra
    sombra = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(sombra).ellipse(
        [cx - raio - 6, cy - raio - 4, cx + raio + 6, cy + raio + 10],
        fill=(0, 0, 0, 120)
    )
    sombra = sombra.filter(ImageFilter.GaussianBlur(8))
    img.paste(sombra, (0, 0), sombra)

    # Máscara redonda
    mask = Image.new("L", (tamanho, tamanho), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, tamanho, tamanho], fill=255)
    av.putalpha(mask)
    img.paste(av, (cx - raio, cy - raio), av)

    # Anel
    esp = 5
    anel = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(anel).ellipse(
        [cx - raio - esp, cy - raio - esp, cx + raio + esp, cy + raio + esp],
        outline=cor_anel, width=esp
    )
    img.paste(anel, (0, 0), anel)


def _texto_sombra(draw: ImageDraw.Draw, xy: tuple, texto: str,
                  font, fill: tuple, anchor: str = "mm"):
    x, y = xy
    draw.text((x + 3, y + 3), texto, fill=(0, 0, 0, 200), font=font, anchor=anchor)
    draw.text((x, y), texto, fill=fill, font=font, anchor=anchor)


def _fundo_gradiente() -> Image.Image:
    """Cria o fundo escuro com glow dourado central."""
    img = Image.new("RGBA", (W, H), PRETO_SUAVE)
    draw = ImageDraw.Draw(img)

    # Faixas horizontais sutis
    for i in range(0, H, 60):
        alpha = 8 if (i // 60) % 2 == 0 else 0
        draw.rectangle([0, i, W, i + 59], fill=(*CINZA_ESCURO, alpha))

    # Glow central dourado
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    g = ImageDraw.Draw(glow)
    g.ellipse([W // 2 - 350, -100, W // 2 + 350, 400],
              fill=(*OURO_ESCURO, 35))
    glow = glow.filter(ImageFilter.GaussianBlur(90))
    img.paste(glow, (0, 0), glow)

    # Borda dourada tênue
    draw.rectangle([0, 0, W - 1, H - 1],
                   outline=(*OURO_ESCURO, 80), width=3)

    return img


def _linha_separadora(draw: ImageDraw.Draw, y: int):
    draw.line([(80, y), (W - 80, y)], fill=(*OURO_ESCURO, 60), width=1)


# ── Gerador Principal ─────────────────────────────────────────────────────────

async def gerar_ranking_global_canvas(bot, dados: list) -> io.BytesIO:
    """
    dados: lista de dicts com keys: user_id, nome, coins, partidas_jogadas
    Retorna BytesIO com PNG pronto para discord.File.
    """
    img  = _fundo_gradiente()
    draw = ImageDraw.Draw(img)

    f_titulo  = _fonte(72)
    f_sub     = _fonte(34)
    f_nomes   = _fonte(55)
    f_pontos  = _fonte(38)
    f_pos     = _fonte(42)
    f_coins   = _fonte(32)
    f_pequeno = _fonte(28)

    # ── Cabeçalho ─────────────────────────────────────────────────────────────
    _texto_sombra(draw, (W // 2, 58),
                  "RANKING GLOBAL", f_titulo, OURO_BRILHANTE, anchor="mt")
    _texto_sombra(draw, (W // 2, 132),
                  "Roger Coins • Todos os servidores", f_sub, OURO_SUAVE, anchor="mt")

    draw.line([(60, 178), (W - 60, 178)], fill=(*OURO_BRILHANTE, 90), width=2)

    # ── Avatares async ────────────────────────────────────────────────────────
    async with aiohttp.ClientSession() as session:

        for i, row in enumerate(dados[:10], start=1):
            user_id  = row.get("user_id", "")
            nome     = (row.get("nome") or f"Usuário #{str(user_id)[:6]}")[:15]
            coins    = int(row.get("coins", 0))
            partidas = int(row.get("partidas_jogadas", 0))

            # Busca user do Discord para avatar
            user = bot.get_user(int(user_id))
            if not user:
                try:
                    user = await bot.fetch_user(int(user_id))
                except Exception:
                    user = None

            avatar_url = (
                user.display_avatar.with_size(256).url
                if user else bot.user.display_avatar.url
            )

            try:
                async with session.get(avatar_url) as resp:
                    av_bytes = await resp.read() if resp.status == 200 else b""
            except Exception:
                av_bytes = b""

            try:
                avatar = Image.open(io.BytesIO(av_bytes)).convert("RGBA")
            except Exception:
                avatar = Image.new("RGBA", (256, 256), CINZA_ESCURO)

            # ── Top 3 — pódio ─────────────────────────────────────────────────
            if i <= 3:
                # Posições X dos três primeiros (1°centro, 2°esquerda, 3°direita)
                configs = {
                    1: {"cx": 500, "cy": 310, "raio": 90,
                        "cor_anel": OURO_BRILHANTE, "cor_pts": OURO_BRILHANTE,
                        "emoji": "🥇", "label_y_off": 220},
                    2: {"cx": 200, "cy": 355, "raio": 75,
                        "cor_anel": PRATA, "cor_pts": PRATA,
                        "emoji": "🥈", "label_y_off": 195},
                    3: {"cx": 800, "cy": 380, "raio": 68,
                        "cor_anel": BRONZE, "cor_pts": BRONZE,
                        "emoji": "🥉", "label_y_off": 185},
                }
                cfg = configs[i]
                cx, cy = cfg["cx"], cfg["cy"]

                _circulo(img, avatar, cx, cy, cfg["raio"], cfg["cor_anel"])

                # Nome
                _texto_sombra(draw,
                              (cx, cy + cfg["label_y_off"] - 45),
                              nome, f_nomes, BRANCO)
                # Coins
                _texto_sombra(draw,
                              (cx, cy + cfg["label_y_off"]),
                              f"🪙 {coins:,}", f_pontos, cfg["cor_pts"])
                # Partidas (menor)
                _texto_sombra(draw,
                              (cx, cy + cfg["label_y_off"] + 40),
                              f"{partidas} partidas", f_pequeno, CINZA_MEDIO)

            # ── Posições 4–10 — lista ──────────────────────────────────────────
            else:
                # Começa em y=610, cada linha tem ~122px
                base_y   = 610
                linha_h  = 122
                y        = base_y + (i - 4) * linha_h

                _linha_separadora(draw, y - 8)

                # Avatar pequeno
                _circulo(img, avatar, cx=120, cy=y + 45, raio=38,
                         cor_anel=(*OURO_ESCURO, 180))

                # Número da posição
                _texto_sombra(draw, (192, y + 45),
                              f"#{i}", f_pos, OURO_SUAVE, anchor="lm")

                # Nome
                _texto_sombra(draw, (265, y + 30),
                              nome, f_nomes, BRANCO, anchor="lm")

                # Partidas (abaixo do nome)
                draw.text((266, y + 68),
                          f"{partidas} partidas", fill=CINZA_MEDIO,
                          font=f_pequeno, anchor="lm")

                # Coins (alinhado à direita)
                _texto_sombra(draw, (W - 80, y + 45),
                              f"🪙 {coins:,}", f_coins, CIANO_COINS, anchor="rm")

    # ── Rodapé ─────────────────────────────────────────────────────────────────
    draw.line([(60, H - 80), (W - 60, H - 80)],
              fill=(*OURO_BRILHANTE, 60), width=1)
    _texto_sombra(draw, (W // 2, H - 46),
                  "Rogerinho  •  rogerinho-bot.vercel.app/coins",
                  f_pequeno, OURO_ESCURO, anchor="mm")

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf
