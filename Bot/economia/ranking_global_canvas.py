import io
import os
import re
import aiohttp
from PIL import Image, ImageDraw, ImageFont, ImageFilter

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# ── Paleta ────────────────────────────────────────────────────────────────────
OURO         = (255, 215,   0)
OURO_ESCURO  = (160, 120,   0)
OURO_SUAVE   = (255, 240, 150)
BRONZE       = (205, 127,  50)
PRATA        = (192, 192, 192)
BRANCO       = (255, 255, 255)
BG           = ( 12,  10,  22)
CARD         = ( 26,  22,  46)
CINZA        = ( 90,  80, 130)
COINS_COR    = (255, 200,  50)
AZUL_NEON    = (  0, 229, 255)   # segundo brilho de fundo -- mesma família visual do perfil/hall

W, H = 1000, 1500


# ── Fontes ────────────────────────────────────────────────────────────────────

def _fonte(tamanho: int, negrito: bool = False):
    preferencia = (
        ["Jersey10-Regular.ttf", "DejaVuSans-Bold.ttf", "DejaVuSans.ttf"]
        if not negrito
        else ["DejaVuSans-Bold.ttf", "Jersey10-Regular.ttf", "DejaVuSans.ttf"]
    )
    for nome in preferencia:
        caminho = os.path.join(BASE_DIR, "fontes", nome)
        if os.path.exists(caminho):
            try:
                return ImageFont.truetype(caminho, tamanho)
            except Exception:
                pass
    return ImageFont.load_default()


# ── Limpeza de nomes ──────────────────────────────────────────────────────────

_EMOJI_RE = re.compile(
    "["
    "\U0001F300-\U0001FBFF"
    "\U00002600-\U000027BF"
    "\U0000FE00-\U0000FE0F"
    "\U0001F1E0-\U0001F1FF"
    "\U00002702-\U000027B0"
    "\U000024C2-\U0001F251"
    "]+",
    flags=re.UNICODE,
)

def _limpar(texto: str, limite: int = 16) -> str:
    texto = _EMOJI_RE.sub("", texto)
    texto = "".join(c for c in texto if ord(c) < 0x10000)
    return texto.strip()[:limite]


# ── Helpers visuais ───────────────────────────────────────────────────────────

def _sombra(draw, xy, texto, font, fill, anchor="mm"):
    x, y = xy
    draw.text((x + 3, y + 3), texto, fill=(0, 0, 0, 210), font=font, anchor=anchor)
    draw.text((x, y),         texto, fill=fill,            font=font, anchor=anchor)


def _circulo(img, avatar_bytes, cx, cy, raio, cor_anel):
    t = raio * 2
    try:
        av = Image.open(io.BytesIO(avatar_bytes)).convert("RGBA").resize((t, t), Image.LANCZOS)
    except Exception:
        av = Image.new("RGBA", (t, t), CARD)

    # Sombra
    sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse(
        [cx - raio - 7, cy - raio - 5, cx + raio + 7, cy + raio + 12],
        fill=(0, 0, 0, 130)
    )
    sh = sh.filter(ImageFilter.GaussianBlur(9))
    img.paste(sh, (0, 0), sh)

    mask = Image.new("L", (t, t), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, t, t], fill=255)
    av.putalpha(mask)
    img.paste(av, (cx - raio, cy - raio), av)

    esp = 5
    anel = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(anel).ellipse(
        [cx - raio - esp, cy - raio - esp, cx + raio + esp, cy + raio + esp],
        outline=cor_anel, width=esp
    )
    img.paste(anel, (0, 0), anel)


def _icone_coins(img, x, y, tamanho=28):
    caminho = os.path.join(BASE_DIR, "img", "perfil", "coins.png")
    try:
        icone = Image.open(caminho).convert("RGBA").resize((tamanho, tamanho), Image.LANCZOS)
        img.paste(icone, (x, y), icone)
    except Exception:
        pass


def _separador(draw, y):
    draw.line([(70, y), (W - 70, y)], fill=(*OURO_ESCURO, 70), width=1)


# ── Linha de coins com ícone centralizado ────────────────────────────────────

def _coins_centralizado(img, draw, cx, y, valor_str, font, cor):
    """Desenha [ícone moeda] + [texto valor] horizontalmente centrado em cx."""
    ic = 30
    gap = 7
    tw = draw.textlength(valor_str, font=font)
    bloco = ic + gap + tw
    ix = int(cx - bloco / 2)
    iy = y - ic // 2
    _icone_coins(img, ix, iy, ic)
    _sombra(draw, (ix + ic + gap, y), valor_str, font, cor, anchor="lm")


def _coins_direita(img, draw, right_x, y, valor_str, font, cor):
    """Desenha [ícone moeda] + [texto valor] alinhado à direita em right_x."""
    ic = 26
    gap = 6
    tw = draw.textlength(valor_str, font=font)
    bloco = ic + gap + tw
    ix = int(right_x - bloco)
    iy = y - ic // 2
    _icone_coins(img, ix, iy, ic)
    _sombra(draw, (ix + ic + gap, y), valor_str, font, cor, anchor="lm")


# ── Fundo ─────────────────────────────────────────────────────────────────────

def _fundo(altura=H):
    img = Image.new("RGBA", (W, altura), BG)
    draw = ImageDraw.Draw(img)

    # Glow dourado suave no topo
    glow = Image.new("RGBA", (W, altura), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse([W // 2 - 360, -120, W // 2 + 360, 440],
                                  fill=(*OURO_ESCURO, 28))
    # Segundo brilho, azul neon, no rodapé -- une o visual com o perfil e o Hall da Fama
    ImageDraw.Draw(glow).ellipse([-250, altura - 500, 250, altura + 50],
                                  fill=(*AZUL_NEON, 22))
    glow = glow.filter(ImageFilter.GaussianBlur(100))
    img.paste(glow, (0, 0), glow)

    # Borda dourada tênue
    draw.rectangle([0, 0, W - 1, altura - 1], outline=(*OURO_ESCURO, 70), width=3)
    return img


# ── Gerador Principal ─────────────────────────────────────────────────────────

async def gerar_ranking_global_canvas(bot, dados: list) -> io.BytesIO:
    # Layout do pódio (mesmos parâmetros usados mais abaixo) -- calculado aqui
    # primeiro só pra descobrir a altura necessária da imagem antes de criá-la,
    # assim a lista (posições 4-10) nunca invade o rodapé quando o servidor
    # tem o ranking cheio.
    podio_cfg = {
        1: {"cy": 290, "raio": 95},
        2: {"cy": 345, "raio": 78},
        3: {"cy": 365, "raio": 70},
    }
    n_podio = min(3, len(dados))
    max_y_podio = 0
    for pos in range(1, n_podio + 1):
        cfg = podio_cfg[pos]
        partidas_y = cfg["cy"] + cfg["raio"] + 34 + 56 + 42
        max_y_podio = max(max_y_podio, partidas_y + 32)
    if max_y_podio == 0:
        max_y_podio = 200

    sep_y_calc    = max_y_podio + 20
    lista_y0_calc = sep_y_calc + 32
    n_lista       = max(0, min(10, len(dados)) - 3)
    altura        = max(H, lista_y0_calc + n_lista * 120 + 170)

    img  = _fundo(altura)
    draw = ImageDraw.Draw(img)

    f_titulo  = _fonte(74)
    f_sub     = _fonte(30)
    f_nome_g  = _fonte(52)
    f_nome_l  = _fonte(48)
    f_coins_g = _fonte(40)
    f_coins_l = _fonte(34)
    f_detalhe = _fonte(26)
    f_pos     = _fonte(40)

    # ── Cabeçalho ──────────────────────────────────────────────────────────────
    _sombra(draw, (W // 2, 54),  "RANKING GLOBAL", f_titulo, OURO, anchor="mt")
    _sombra(draw, (W // 2, 134), "Roger Coins  •  Todos os servidores", f_sub, OURO_SUAVE, anchor="mt")
    draw.line([(60, 185), (W - 60, 185)], fill=(*OURO, 75), width=2)

    # ── Busca avatares ─────────────────────────────────────────────────────────
    avatar_bytes_map = {}
    async with aiohttp.ClientSession() as session:
        for i, row in enumerate(dados[:10], start=1):
            uid = row.get("user_id", "")
            try:
                user = bot.get_user(int(uid))
                if not user:
                    user = await bot.fetch_user(int(uid))
                url = user.display_avatar.with_size(256).url
            except Exception:
                url = ""
            try:
                async with session.get(url) as resp:
                    avatar_bytes_map[i] = await resp.read() if resp.status == 200 else b""
            except Exception:
                avatar_bytes_map[i] = b""

    # ── Pódio (top 3) ──────────────────────────────────────────────────────────
    # Layout: 1° centralizado (grande), 2° esquerda, 3° direita
    # Limites de nome para evitar overflow nas laterais:
    #   2° (cx=192): máx 10 chars;  3° (cx=808): máx 10 chars;  1° (cx=500): máx 14 chars
    podio = {
        1: {"cx": 500, "cy": 290, "raio": 95, "cor": OURO,   "lim": 13},
        2: {"cx": 195, "cy": 345, "raio": 78, "cor": PRATA,  "lim": 10},
        3: {"cx": 805, "cy": 365, "raio": 70, "cor": BRONZE, "lim": 10},
    }

    max_y_podio = 0
    for pos, cfg in podio.items():
        if pos - 1 >= len(dados):
            continue
        row    = dados[pos - 1]
        cx, cy, raio = cfg["cx"], cfg["cy"], cfg["raio"]
        nome   = _limpar(row.get("nome") or f"User #{str(row.get('user_id',''))[:6]}", cfg["lim"])
        coins  = int(row.get("coins", 0))
        parts  = int(row.get("partidas_jogadas", 0))

        _circulo(img, avatar_bytes_map.get(pos, b""), cx, cy, raio, cfg["cor"])

        # Posições verticais calculadas a partir do fundo do avatar
        nome_y     = cy + raio + 34
        coins_y    = nome_y + 56
        partidas_y = coins_y + 42

        _sombra(draw, (cx, nome_y), nome, f_nome_g, BRANCO, anchor="mt")
        _coins_centralizado(img, draw, cx, coins_y, f"{coins:,}", f_coins_g, cfg["cor"])
        draw.text((cx, partidas_y),
                  f"{parts} partida{'s' if parts != 1 else ''}",
                  fill=CINZA, font=f_detalhe, anchor="mt")

        max_y_podio = max(max_y_podio, partidas_y + 32)

    # ── Separador entre pódio e lista ─────────────────────────────────────────
    sep_y    = max_y_podio + 20
    lista_y0 = sep_y + 32
    _separador(draw, sep_y)

    # ── Lista (posições 4–10) ──────────────────────────────────────────────────
    linha_h = 120

    for i in range(3, min(10, len(dados))):
        row   = dados[i]
        pos   = i + 1
        nome  = _limpar(row.get("nome") or f"User #{str(row.get('user_id',''))[:6]}", 18)
        coins = int(row.get("coins", 0))
        parts = int(row.get("partidas_jogadas", 0))

        y   = lista_y0 + (i - 3) * linha_h
        cty = y + 46        # centro vertical da linha

        _separador(draw, y - 6)

        # Avatar
        _circulo(img, avatar_bytes_map.get(pos, b""), cx=112, cy=cty, raio=38,
                 cor_anel=(*OURO_ESCURO, 200))

        # Posição
        _sombra(draw, (185, cty), f"#{pos}", f_pos, OURO_SUAVE, anchor="lm")

        # Nome
        _sombra(draw, (260, y + 26), nome, f_nome_l, BRANCO, anchor="lm")

        # Partidas
        draw.text((261, y + 64),
                  f"{parts} partida{'s' if parts != 1 else ''}",
                  fill=CINZA, font=f_detalhe, anchor="lm")

        # Coins alinhado à direita
        _coins_direita(img, draw, W - 72, cty, f"{coins:,}", f_coins_l, COINS_COR)

    # ── Rodapé ────────────────────────────────────────────────────────────────
    draw.line([(60, altura - 72), (W - 60, altura - 72)], fill=(*OURO, 45), width=1)
    _sombra(draw, (W // 2, altura - 38),
            "Rogerinho  •  rogerinho-bot.vercel.app/coins",
            f_detalhe, OURO_ESCURO, anchor="mm")

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf
