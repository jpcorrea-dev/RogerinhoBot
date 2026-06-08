import io
import os
import aiohttp
from PIL import Image, ImageDraw, ImageFont, ImageFilter

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# ── Paleta de Cores ──────────────────────────────────────────────────────────
AZUL_ESCURO   = (10,  12,  28)
AZUL_DISCORD  = (88, 101, 242)
VERMELHO_SAIDA= (220,  50,  50)
BRANCO        = (255, 255, 255)
CINZA_CLARO   = (220, 225, 240)

W, H = 800, 300


def carregar_fonte(tamanho):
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


def carregar_fonte_nome(tamanho):
    """Fonte com suporte a caracteres especiais para nomes de usuário."""
    for nome in ["DejaVuSans-Bold.ttf", "DejaVuSans.ttf"]:
        caminho = os.path.join(BASE_DIR, "fontes", nome)
        if os.path.exists(caminho):
            try:
                return ImageFont.truetype(caminho, tamanho)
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
    return carregar_fonte(tamanho)


def limpar_texto(texto: str) -> str:
    return ''.join(
        c for c in texto
        if ord(c) < 65536
        and not (0x1F300 <= ord(c) <= 0x1FBFF)
        and not (0x2600  <= ord(c) <= 0x27BF)
        and not (0xFE00  <= ord(c) <= 0xFE0F)
    )


def desenhar_fundo_padrao(img, cor_acento):
    """Fundo padrão caso o servidor não tenha um fundo customizado configurado."""
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, 0, W, H], fill=AZUL_ESCURO)

    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    g    = ImageDraw.Draw(glow)
    g.ellipse([W - 300, -80, W + 80, 220], fill=(*cor_acento, 55))
    g.ellipse([-150, H - 180, 220, H + 80], fill=(*AZUL_DISCORD, 45))
    glow = glow.filter(ImageFilter.GaussianBlur(70))
    img.paste(glow, (0, 0), glow)


def desenhar_avatar(img, avatar_bytes, cx, cy, raio=65, cor_anel=AZUL_DISCORD):
    """Avatar circular centralizado com anel neon igual ao estilo do Koya."""
    try:
        av = Image.open(io.BytesIO(avatar_bytes)).convert("RGBA").resize((raio * 2, raio * 2))
    except Exception:
        av = Image.new("RGBA", (raio * 2, raio * 2), (40, 40, 80, 255))

    # Sombra sutil projetada por trás do avatar
    shadow = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(shadow).ellipse(
        [cx - raio - 6, cy - raio - 4, cx + raio + 6, cy + raio + 12],
        fill=(0, 0, 0, 120)
    )
    shadow = shadow.filter(ImageFilter.GaussianBlur(8))
    img.paste(shadow, (0, 0), shadow)

    # Máscara redonda
    mask = Image.new("L", (raio * 2, raio * 2), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, raio * 2, raio * 2], fill=255)
    av.putalpha(mask)
    img.paste(av, (cx - raio, cy - raio), av)

    # Anel colorido ao redor do avatar
    anel = Image.new("RGBA", img.size, (0, 0, 0, 0))
    esp  = 4
    ImageDraw.Draw(anel).ellipse(
        [cx - raio - esp, cy - raio - esp, cx + raio + esp, cy + raio + esp],
        outline=cor_anel, width=esp
    )
    img.paste(anel, (0, 0), anel)


def texto_sombra(draw, xy, texto, font, fill, anchor="mt"):
    """Desenha o texto com uma sombra preta para garantir legibilidade no fundo."""
    x, y = xy
    # Sombra ligeiramente deslocada
    draw.text((x + 2, y + 2), texto, fill=(0, 0, 0, 200), font=font, anchor=anchor)
    draw.text((x, y), texto, fill=fill, font=font, anchor=anchor)


async def _resolver_url_imgur(url: str, session) -> str:
    import re
    if "i.imgur.com" in url:
        return url
    match_img = re.search(r'imgur\.com/(?!a/|gallery/)([A-Za-z0-9]+)$', url)
    if match_img:
        return f"https://i.imgur.com/{match_img.group(1)}.png"
    match = re.search(r'imgur\.com/(?:a|gallery)/([A-Za-z0-9]+)', url)
    if match:
        album_id = match.group(1)
        for client_id in ["546c25a59c58ad7", "9aa5d74a0f41f5c"]:
            try:
                async with session.get(
                    f"https://api.imgur.com/3/album/{album_id}/images",
                    headers={"Authorization": f"Client-ID {client_id}"},
                    timeout=aiohttp.ClientTimeout(total=5)
                ) as r:
                    if r.status == 200:
                        data = await r.json()
                        imagens = data.get("data", [])
                        if imagens:
                            return imagens[0].get("link", url)
            except Exception:
                pass
    return url


async def _baixar_fundo(url: str) -> bytes | None:
    if not url:
        return None
    try:
        async with aiohttp.ClientSession() as s:
            url_resolvida = await _resolver_url_imgur(url, s)
            async with s.get(url_resolvida, timeout=aiohttp.ClientTimeout(total=8)) as r:
                if r.status == 200:
                    if "image" in r.headers.get("Content-Type", ""):
                        return await r.read()
    except Exception as e:
        print(f"[FUNDO] Erro ao baixar imagem de fundo: {e}")
    return None


def aplicar_fundo_customizado(img: Image.Image, fundo_bytes: bytes) -> Image.Image:
    """Aplica o fundo do painel totalmente nítido (sem blur), apenas com overlay super sutil."""
    try:
        fundo = Image.open(io.BytesIO(fundo_bytes)).convert("RGBA")
        fundo = fundo.resize((W, H), Image.LANCZOS)

        # Overlay bem suave (opacidade 45) apenas para destacar os textos brancos
        overlay = Image.new("RGBA", (W, H), (0, 0, 0, 45))
        fundo   = Image.alpha_composite(fundo, overlay)

        img.paste(fundo, (0, 0))
        return img
    except Exception:
        return img


# ── Gerador Principal (Estilo Koya Centralizado) ──────────────────────────────

async def gerar_boas_vindas_canvas(
    nome: str,
    avatar_bytes: bytes,
    nome_servidor: str,
    total_membros: int,
    entrada: bool = True,
    fundo_url: str = None,
) -> io.BytesIO:

    cor_acento = AZUL_DISCORD if entrada else VERMELHO_SAIDA
    cor_anel   = AZUL_DISCORD if entrada else VERMELHO_SAIDA

    img = Image.new("RGBA", (W, H), AZUL_ESCURO)

    # 1. Carrega o fundo (Totalmente limpo e sem desfoque)
    fundo_bytes = await _baixar_fundo(fundo_url)
    if fundo_bytes:
        img = aplicar_fundo_customizado(img, fundo_bytes)
    else:
        desenhar_fundo_padrao(img, cor_acento)

    draw = ImageDraw.Draw(img)

    # 2. Configura posições centralizadas (Eixo X no meio da imagem: W // 2)
    centro_x = W // 2
    
    # 3. Desenha o Avatar centralizado no topo
    avatar_y = 95
    desenhar_avatar(img, avatar_bytes, cx=centro_x, cy=avatar_y, raio=65, cor_anel=cor_anel)

    # 4. Carrega as fontes para o novo formato
    f_titulo = carregar_fonte(42)       # Para o "WELCOME" / "BEM-VINDO"
    f_nome   = carregar_fonte_nome(32)  # Para o Nickname do membro

    # 5. Define os textos baseados na entrada/saída
    if entrada:
        texto_titulo = "BEM-VINDO !!" 
    else:
        texto_titulo = "ATÉ LOGO"

    # 6. Desenha os textos centralizados abaixo do avatar usando anchor="mt" (Middle-Top)
    # Título ("WELCOME")
    texto_sombra(draw, (centro_x, 180), texto_titulo, f_titulo, BRANCO, anchor="mt")
    
    # Nickname do Usuário
    nome_limpo = limpar_texto(nome)[:25]
    texto_sombra(draw, (centro_x, 230), nome_limpo, f_nome, CINZA_CLARO, anchor="mt")

    # 7. Borda fina opcional nas extremidades da imagem para acabamento
    ImageDraw.Draw(img).rounded_rectangle(
        [0, 0, W - 1, H - 1], radius=0, outline=(*cor_acento, 30), width=2
    )

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf