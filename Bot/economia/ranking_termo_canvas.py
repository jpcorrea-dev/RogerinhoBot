import io
import os
import re
import aiohttp
from PIL import Image, ImageDraw, ImageFont, ImageFilter

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# ── Paleta (tema Termo / Wordle) ───────────────────────────────────────────────
VERDE        = (106, 170, 100)   # tile "certo"
VERDE_ESCURO = ( 58,  92,  54)
VERDE_SUAVE  = (180, 220, 175)
AMARELO      = (201, 180,  88)   # tile "posição errada" — usado no 2º lugar
PRATA        = (192, 192, 192)
BRONZE       = (205, 127,  50)
BRANCO       = (255, 255, 255)
BG           = ( 12,  18,  14)
CINZA        = ( 90, 105,  90)
PONTOS_COR   = (150, 220, 140)
ROXO_NEON    = (157,  78, 221)   # segundo brilho de fundo -- mesma família visual do perfil/hall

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
        av = Image.new("RGBA", (t, t), VERDE_ESCURO)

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


def _tile(img, x, y, tamanho, cor):
    """Desenha um quadradinho estilo tile do Termo/Wordle (decoração)."""
    ImageDraw.Draw(img).rounded_rectangle(
        [x, y, x + tamanho, y + tamanho], radius=6, fill=cor
    )


def _separador(draw, y):
    draw.line([(70, y), (W - 70, y)], fill=(*VERDE_ESCURO, 90), width=1)


def _pontos_centralizado(draw, cx, y, valor_str, font, cor):
    draw_texto = f"{valor_str} pts"
    _sombra(draw, (cx, y), draw_texto, font, cor, anchor="mm")


def _pontos_direita(draw, right_x, y, valor_str, font, cor):
    draw_texto = f"{valor_str} pts"
    _sombra(draw, (right_x, y), draw_texto, font, cor, anchor="rm")


# ── Fundo ─────────────────────────────────────────────────────────────────────

def _fundo():
    img = Image.new("RGBA", (W, H), BG)
    draw = ImageDraw.Draw(img)

    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse([W // 2 - 360, -120, W // 2 + 360, 440],
                                  fill=(*VERDE, 30))
    # Segundo brilho, roxo neon, no rodapé -- une o visual com o perfil e o Hall da Fama
    ImageDraw.Draw(glow).ellipse([-250, H - 500, 250, H + 50],
                                  fill=(*ROXO_NEON, 20))
    glow = glow.filter(ImageFilter.GaussianBlur(100))
    img.paste(glow, (0, 0), glow)

    # Fileira de tiles decorativos no topo (assinatura visual do Termo)
    cores_deco = [VERDE, AMARELO, VERDE, VERDE, AMARELO]
    tam, gap = 34, 10
    largura_total = len(cores_deco) * tam + (len(cores_deco) - 1) * gap
    x0 = (W - largura_total) // 2
    for i, cor in enumerate(cores_deco):
        _tile(img, x0 + i * (tam + gap), 26, tam, cor)

    draw.rectangle([0, 0, W - 1, H - 1], outline=(*VERDE, 70), width=3)
    return img


# ── Gerador Principal ─────────────────────────────────────────────────────────

async def gerar_ranking_termo_canvas(bot, dados: list) -> io.BytesIO:
    img  = _fundo()
    draw = ImageDraw.Draw(img)

    f_titulo  = _fonte(70)
    f_sub     = _fonte(30)
    f_nome_g  = _fonte(52)
    f_nome_l  = _fonte(48)
    f_pts_g   = _fonte(40)
    f_pts_l   = _fonte(34)
    f_pos     = _fonte(40)

    # ── Cabeçalho ──────────────────────────────────────────────────────────────
    _sombra(draw, (W // 2, 90),  "RANKING DO TERMO", f_titulo, VERDE_SUAVE, anchor="mt")
    _sombra(draw, (W // 2, 168), "Pontos  •  Todos os servidores", f_sub, VERDE_SUAVE, anchor="mt")
    draw.line([(60, 218), (W - 60, 218)], fill=(*VERDE, 75), width=2)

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
    podio = {
        1: {"cx": 500, "cy": 320, "raio": 95, "cor": VERDE,   "lim": 13},
        2: {"cx": 195, "cy": 375, "raio": 78, "cor": AMARELO, "lim": 10},
        3: {"cx": 805, "cy": 395, "raio": 70, "cor": BRONZE,  "lim": 10},
    }

    max_y_podio = 0
    for pos, cfg in podio.items():
        if pos - 1 >= len(dados):
            continue
        row    = dados[pos - 1]
        cx, cy, raio = cfg["cx"], cfg["cy"], cfg["raio"]
        nome   = _limpar(row.get("nome") or f"User #{str(row.get('user_id',''))[:6]}", cfg["lim"])
        pontos = int(row.get("pontos", 0))

        _circulo(img, avatar_bytes_map.get(pos, b""), cx, cy, raio, cfg["cor"])

        nome_y = cy + raio + 34
        pts_y  = nome_y + 56

        _sombra(draw, (cx, nome_y), nome, f_nome_g, BRANCO, anchor="mt")
        _pontos_centralizado(draw, cx, pts_y, f"{pontos:,}", f_pts_g, cfg["cor"])

        max_y_podio = max(max_y_podio, pts_y + 32)

    # ── Separador entre pódio e lista ─────────────────────────────────────────
    sep_y    = max_y_podio + 20
    lista_y0 = sep_y + 32
    _separador(draw, sep_y)

    # ── Lista (posições 4–10) ──────────────────────────────────────────────────
    linha_h = 100

    for i in range(3, min(10, len(dados))):
        row    = dados[i]
        pos    = i + 1
        nome   = _limpar(row.get("nome") or f"User #{str(row.get('user_id',''))[:6]}", 18)
        pontos = int(row.get("pontos", 0))

        y   = lista_y0 + (i - 3) * linha_h
        cty = y + 38

        _separador(draw, y - 6)

        _circulo(img, avatar_bytes_map.get(pos, b""), cx=112, cy=cty, raio=32,
                 cor_anel=(*VERDE_ESCURO, 220))

        _sombra(draw, (168, cty), f"#{pos}", f_pos, VERDE_SUAVE, anchor="lm")
        _sombra(draw, (240, cty), nome, f_nome_l, BRANCO, anchor="lm")
        _pontos_direita(draw, W - 72, cty, f"{pontos:,}", f_pts_l, PONTOS_COR)

    # ── Rodapé ────────────────────────────────────────────────────────────────
    draw.line([(60, H - 72), (W - 60, H - 72)], fill=(*VERDE, 45), width=1)
    _sombra(draw, (W // 2, H - 38),
            "Rogerinho  •  r!termo",
            _fonte(26), VERDE_ESCURO, anchor="mm")

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf
